"""Deck - App launcher grid with global hotkey."""

import os
import sys
import json
import threading
import tempfile
import atexit
import subprocess
import time
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import filedialog
import customtkinter as ctk
from pynput import keyboard
from pynput.keyboard import Key
import pystray
from PIL import Image, ImageDraw
import psutil

# Debug logging
DEBUG_LOG = Path.home() / ".deck" / "debug.log"

def debug(msg):
    """Write timestamped debug message."""
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = f"[{timestamp}] {msg}"
    print(line)
    try:
        with open(DEBUG_LOG, 'a') as f:
            f.write(line + "\n")
    except:
        pass

# Windows-specific icon extraction
import win32gui
import win32ui
import win32con
import win32api

# Config
CONFIG_DIR = Path.home() / ".deck"
CONFIG_FILE = CONFIG_DIR / "config.json"
ICONS_DIR = CONFIG_DIR / "icons"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
ICONS_DIR.mkdir(parents=True, exist_ok=True)

# Grid settings
ICON_SIZE = 64
BUTTON_SIZE = 100
GRID_COLS = 6

# Single instance lock
LOCK_FILE = Path(tempfile.gettempdir()) / "deck.lock"


def load_config():
    """Load config from file."""
    defaults = {
        'apps': [],
        'hotkey': {'type': 'special', 'key': 'scroll_lock', 'vk': 145},
        'close_on_focus_lost': False
    }
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, 'r') as f:
                return {**defaults, **json.load(f)}
        except:
            pass
    return defaults


def save_config(config):
    """Save config to file."""
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)


def extract_icon(exe_path, save_path):
    """Extract icon from exe and save as PNG."""
    import ctypes
    from ctypes import wintypes

    # Try sizes from largest to smallest
    sizes_to_try = [256, 128, 64, 48, 32]

    for target_size in sizes_to_try:
        try:
            # Use PrivateExtractIconsW to request specific size
            user32 = ctypes.windll.user32

            hicon = wintypes.HANDLE()
            icon_id = ctypes.c_uint()

            # PrivateExtractIconsW(lpszFile, nIconIndex, cxIcon, cyIcon, phicon, piconid, nIcons, flags)
            result = user32.PrivateExtractIconsW(
                exe_path,  # File path
                0,         # Icon index
                target_size,  # Width
                target_size,  # Height
                ctypes.byref(hicon),
                ctypes.byref(icon_id),
                1,         # Number of icons
                0          # Flags
            )

            if result > 0 and hicon.value:
                # Successfully got icon at this size, draw to bitmap
                hdc = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
                hbmp = win32ui.CreateBitmap()
                hbmp.CreateCompatibleBitmap(hdc, target_size, target_size)

                hdc_mem = hdc.CreateCompatibleDC()
                hdc_mem.SelectObject(hbmp)

                # Fill with black/transparent first
                brush = win32gui.CreateSolidBrush(0)
                win32gui.FillRect(hdc_mem.GetSafeHdc(), (0, 0, target_size, target_size), brush)
                win32gui.DeleteObject(brush)

                # Draw the icon at full size
                win32gui.DrawIconEx(
                    hdc_mem.GetSafeHdc(),
                    0, 0,
                    hicon.value,
                    target_size, target_size,
                    0, None,
                    0x3  # DI_NORMAL
                )

                # Convert to PIL
                bmpinfo = hbmp.GetInfo()
                bmpstr = hbmp.GetBitmapBits(True)
                img = Image.frombuffer(
                    'RGBA',
                    (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
                    bmpstr, 'raw', 'BGRA', 0, 1
                )

                # Only resize if needed
                if target_size != ICON_SIZE:
                    img = img.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)

                img.save(save_path, 'PNG')
                win32gui.DestroyIcon(hicon.value)

                print(f"Extracted {target_size}x{target_size} icon from {exe_path}")
                return True

        except Exception as e:
            print(f"Failed to extract {target_size}x{target_size} from {exe_path}: {e}")
            continue

    # Final fallback: ExtractIconEx (32x32)
    try:
        large, small = win32gui.ExtractIconEx(exe_path, 0)
        if large:
            hicon = large[0]

            hdc = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
            hbmp = win32ui.CreateBitmap()
            hbmp.CreateCompatibleBitmap(hdc, 32, 32)

            hdc_mem = hdc.CreateCompatibleDC()
            hdc_mem.SelectObject(hbmp)
            hdc_mem.DrawIcon((0, 0), hicon)

            bmpinfo = hbmp.GetInfo()
            bmpstr = hbmp.GetBitmapBits(True)
            img = Image.frombuffer(
                'RGBA',
                (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
                bmpstr, 'raw', 'BGRA', 0, 1
            )

            img = img.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
            img.save(save_path, 'PNG')

            win32gui.DestroyIcon(hicon)
            for h in small:
                win32gui.DestroyIcon(h)

            print(f"Fallback: extracted 32x32 icon from {exe_path}")
            return True
    except Exception as e:
        print(f"Final fallback failed for {exe_path}: {e}")

    return False


def create_placeholder_icon(save_path, letter='?'):
    """Create a placeholder icon."""
    img = Image.new('RGBA', (ICON_SIZE, ICON_SIZE), (60, 60, 60, 255))
    draw = ImageDraw.Draw(img)
    # Simple centered letter
    draw.text((ICON_SIZE//2 - 10, ICON_SIZE//2 - 15), letter, fill='white')
    img.save(save_path, 'PNG')


def check_single_instance():
    """Ensure only one instance runs."""
    if LOCK_FILE.exists():
        try:
            with open(LOCK_FILE, 'r') as f:
                old_pid = int(f.read().strip())
            if psutil.pid_exists(old_pid):
                print("Deck already running.")
                sys.exit(0)
        except:
            pass

    with open(LOCK_FILE, 'w') as f:
        f.write(str(os.getpid()))

    atexit.register(lambda: LOCK_FILE.unlink(missing_ok=True))


class Deck:
    def __init__(self):
        self.running = True
        self.deck_window = None
        self.settings_window = None
        self.capturing_hotkey = False
        self.app_buttons = {}  # exe_path -> button widget
        self._drag_x = 0
        self._drag_y = 0
        self._focus_after_id = None

        # Load config
        self.config = load_config()
        self.hotkey = self.config.get('hotkey', {'type': 'special', 'key': 'scroll_lock', 'vk': 145})
        self.apps = self.config.get('apps', [])
        self.last_hotkey_time = 0  # For debouncing

        # Set appearance
        ctk.set_appearance_mode("dark")

        # Hidden root
        self.root = tk.Tk()
        self.root.withdraw()

        self._start_listener()
        self._create_tray()

        # Start running apps checker
        self._start_process_checker()

    def _start_listener(self):
        """Start keyboard listener."""
        self.listener = keyboard.Listener(on_release=self._on_key)
        self.listener.start()

    def _on_key(self, key):
        """Handle hotkey."""
        if self.capturing_hotkey:
            self.root.after(0, lambda: self._capture_hotkey(key))
            return

        if self._key_matches_hotkey(key):
            # Debounce - ignore if less than 500ms since last press
            now = time.time()
            if now - self.last_hotkey_time < 0.5:
                debug(f"Hotkey debounced (too fast): {key}")
                return
            self.last_hotkey_time = now
            debug(f"Hotkey pressed: {key}")
            self.root.after(0, self._toggle_deck)

    def _key_matches_hotkey(self, key):
        """Check if key matches configured hotkey."""
        hk = self.hotkey
        if hk['type'] == 'special':
            if hasattr(key, 'name') and key.name == hk['key']:
                return True
            if hasattr(key, 'vk') and key.vk == hk.get('vk'):
                return True
            try:
                if key == getattr(Key, hk['key'], None):
                    return True
            except:
                pass
        elif hk['type'] == 'char':
            if hasattr(key, 'char') and key.char == hk['key']:
                return True
        return False

    def _toggle_deck(self):
        """Toggle deck window."""
        debug(f"_toggle_deck called, window exists: {self.deck_window and self.deck_window.winfo_exists()}")
        if self.deck_window and self.deck_window.winfo_exists():
            self._close_deck()
        else:
            self._open_deck()

    def _open_deck(self):
        """Open deck window."""
        debug("_open_deck called")
        if self.deck_window and self.deck_window.winfo_exists():
            debug("  -> window already exists, lifting")
            self.deck_window.lift()
            self.deck_window.focus_force()
            return

        self.deck_window = ctk.CTkToplevel(self.root)
        self.deck_window.title("Deck")
        self.deck_window.attributes('-topmost', True)
        self.deck_window.resizable(False, False)

        # Remove title bar for cleaner look
        self.deck_window.overrideredirect(True)

        # Main frame with border
        main_frame = ctk.CTkFrame(self.deck_window, corner_radius=10, border_width=2)
        main_frame.pack(fill='both', expand=True, padx=2, pady=2)

        # Header (draggable)
        header = ctk.CTkFrame(main_frame, fg_color='transparent', height=40)
        header.pack(fill='x', padx=10, pady=(10, 5))
        header.pack_propagate(False)

        title_label = ctk.CTkLabel(header, text="Deck", font=('Segoe UI', 14, 'bold'))
        title_label.pack(side='left')

        # Make header draggable
        def start_drag(e):
            self._drag_x = e.x
            self._drag_y = e.y

        def do_drag(e):
            x = self.deck_window.winfo_x() + (e.x - self._drag_x)
            y = self.deck_window.winfo_y() + (e.y - self._drag_y)
            self.deck_window.geometry(f"+{x}+{y}")

        for widget in [header, title_label]:
            widget.bind('<Button-1>', start_drag)
            widget.bind('<B1-Motion>', do_drag)

        ctk.CTkButton(header, text="+", width=30, command=self._add_app).pack(side='right', padx=(5, 0))
        ctk.CTkButton(header, text="x", width=30, fg_color='#c42b1c', hover_color='#d43b2c',
                      command=self._close_deck).pack(side='right')

        # Grid frame
        self.grid_frame = ctk.CTkFrame(main_frame, fg_color='transparent')
        self.grid_frame.pack(fill='both', expand=True, padx=10, pady=10)

        self._rebuild_grid()

        # Calculate window size
        cols = min(len(self.apps) + 1, GRID_COLS) if self.apps else 3
        rows = max(1, (len(self.apps) + GRID_COLS - 1) // GRID_COLS)
        width = cols * (BUTTON_SIZE + 10) + 30
        height = rows * (BUTTON_SIZE + 40) + 80  # More room for labels
        width = max(width, 250)

        # Center on screen
        sw = self.deck_window.winfo_screenwidth()
        sh = self.deck_window.winfo_screenheight()
        x = (sw - width) // 2
        y = (sh - height) // 3

        self.deck_window.geometry(f"{width}x{height}+{x}+{y}")

        # Bindings
        self.deck_window.bind('<Escape>', lambda e: self._close_deck())

        # Close on focus lost if enabled
        if self.config.get('close_on_focus_lost', False):
            self.deck_window.bind('<FocusOut>', self._on_focus_lost)

        # Focus handling - store the after ID so we can cancel it
        self._focus_after_id = self.deck_window.after(150, self._focus_deck)

    def _focus_deck(self):
        """Focus the deck window."""
        debug("_focus_deck called")
        if self.deck_window and self.deck_window.winfo_exists():
            debug("  -> toggling topmost and focusing")
            self.deck_window.attributes('-topmost', False)
            self.deck_window.attributes('-topmost', True)
            self.deck_window.lift()
            self.deck_window.focus_force()

    def _on_focus_lost(self, event):
        """Handle focus lost - close deck if setting enabled."""
        # Only close if focus went to something outside our window
        if event.widget == self.deck_window:
            # Small delay to check if focus went to a child widget
            def check_focus():
                if self.deck_window and self.deck_window.winfo_exists():
                    try:
                        focused = self.root.focus_get()
                        # If focus is not on deck window or its children, close
                        if focused is None or not str(focused).startswith(str(self.deck_window)):
                            debug("Focus lost - closing deck")
                            self._close_deck()
                    except:
                        pass
            self.root.after(100, check_focus)

    def _rebuild_grid(self):
        """Rebuild the app grid."""
        # Clear existing
        for widget in self.grid_frame.winfo_children():
            widget.destroy()
        self.app_buttons = {}

        # Get running processes
        running = self._get_running_exes()

        # Create buttons
        for i, app in enumerate(self.apps):
            row = i // GRID_COLS
            col = i % GRID_COLS

            frame = ctk.CTkFrame(self.grid_frame, fg_color='transparent')
            frame.grid(row=row, column=col, padx=5, pady=5)

            # Load icon
            icon_path = ICONS_DIR / f"{Path(app['path']).stem}.png"
            if icon_path.exists():
                try:
                    img = Image.open(icon_path)
                    img = img.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
                    ctk_img = ctk.CTkImage(img, size=(ICON_SIZE, ICON_SIZE))
                except:
                    ctk_img = None
            else:
                ctk_img = None

            # Check if running
            is_running = app['path'].lower() in running

            # Button color based on running state
            fg_color = '#2d5a1d' if is_running else 'transparent'
            hover_color = '#3d7a2d' if is_running else '#3a3a3a'

            btn = ctk.CTkButton(
                frame,
                text="",
                image=ctk_img,
                width=BUTTON_SIZE,
                height=BUTTON_SIZE,
                fg_color=fg_color,
                hover_color=hover_color,
                corner_radius=10,
                command=lambda p=app['path']: self._launch_app(p)
            )
            btn.pack()

            # X button for removal (hidden by default)
            def make_remove_handler(path):
                def handler():
                    debug(f"Remove button clicked for {path}")
                    self._remove_app(path)
                return handler

            remove_btn = ctk.CTkButton(
                frame,
                text="x",
                width=20,
                height=20,
                corner_radius=10,
                fg_color='#c42b1c',
                hover_color='#d43b2c',
                font=('Segoe UI', 11, 'bold'),
                command=make_remove_handler(app['path'])
            )
            remove_btn.place_forget()  # Hide initially

            # Track hover state to prevent flashing
            frame._hover = False

            def on_frame_enter(e, f=frame, rb=remove_btn):
                f._hover = True
                rb.place(relx=1.0, y=0, anchor='ne', x=-5)

            def on_frame_leave(e, f=frame, rb=remove_btn):
                # Small delay to prevent flashing when moving between frame and X button
                def check_hide():
                    if not f._hover:
                        rb.place_forget()
                f._hover = False
                f.after(50, check_hide)

            def on_x_enter(e, f=frame):
                f._hover = True

            def on_x_leave(e, f=frame, rb=remove_btn):
                f._hover = False
                f.after(50, lambda: rb.place_forget() if not f._hover else None)

            frame.bind('<Enter>', on_frame_enter)
            frame.bind('<Leave>', on_frame_leave)
            btn.bind('<Enter>', on_frame_enter)
            btn.bind('<Leave>', on_frame_leave)
            remove_btn.bind('<Enter>', on_x_enter)
            remove_btn.bind('<Leave>', on_x_leave)

            # Label
            name = app.get('name', Path(app['path']).stem)
            if len(name) > 12:
                name = name[:10] + '..'
            ctk.CTkLabel(frame, text=name, font=('Segoe UI', 9)).pack()

            self.app_buttons[app['path']] = btn

    def _get_running_exes(self):
        """Get set of running exe paths (lowercase)."""
        running = set()
        try:
            for proc in psutil.process_iter(['exe']):
                try:
                    exe = proc.info['exe']
                    if exe:
                        running.add(exe.lower())
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
        except:
            pass
        return running

    def _start_process_checker(self):
        """Start background thread to check running processes."""
        def checker():
            while self.running:
                if self.deck_window and self.deck_window.winfo_exists():
                    self.root.after(0, self._update_running_status)
                threading.Event().wait(2)  # Check every 2 seconds

        debug("Starting process checker thread")
        thread = threading.Thread(target=checker, daemon=True)
        thread.start()

    def _update_running_status(self):
        """Update button colors based on running status."""
        if not self.deck_window or not self.deck_window.winfo_exists():
            return

        debug("_update_running_status called")
        running = self._get_running_exes()

        for app in self.apps:
            path = app['path']
            if path in self.app_buttons:
                btn = self.app_buttons[path]
                is_running = path.lower() in running
                fg_color = '#2d5a1d' if is_running else 'transparent'
                hover_color = '#3d7a2d' if is_running else '#3a3a3a'
                btn.configure(fg_color=fg_color, hover_color=hover_color)

    def _add_app(self):
        """Add an app to the deck."""
        filepath = filedialog.askopenfilename(
            title="Select Application",
            filetypes=[("Executables", "*.exe"), ("All files", "*.*")]
        )
        if not filepath:
            return

        # Check if already added
        for app in self.apps:
            if app['path'].lower() == filepath.lower():
                return

        # Extract icon
        icon_path = ICONS_DIR / f"{Path(filepath).stem}.png"
        if not extract_icon(filepath, str(icon_path)):
            create_placeholder_icon(str(icon_path), Path(filepath).stem[0].upper())

        # Add to list
        app = {
            'path': filepath,
            'name': Path(filepath).stem
        }
        self.apps.append(app)

        # Save config
        self.config['apps'] = self.apps
        save_config(self.config)

        # Rebuild grid
        self._rebuild_grid()

        # Resize window
        self._resize_deck()

    def _remove_app(self, path):
        """Remove an app from deck."""
        self.apps = [a for a in self.apps if a['path'] != path]
        self.config['apps'] = self.apps
        save_config(self.config)
        self._rebuild_grid()
        self._resize_deck()

    def _resize_deck(self):
        """Resize deck window to fit grid."""
        if not self.deck_window or not self.deck_window.winfo_exists():
            return

        cols = min(len(self.apps) + 1, GRID_COLS) if self.apps else 3
        rows = max(1, (len(self.apps) + GRID_COLS - 1) // GRID_COLS)
        width = cols * (BUTTON_SIZE + 10) + 30
        height = rows * (BUTTON_SIZE + 40) + 80  # More room for labels
        width = max(width, 250)

        # Keep centered
        sw = self.deck_window.winfo_screenwidth()
        sh = self.deck_window.winfo_screenheight()
        x = (sw - width) // 2
        y = (sh - height) // 3

        self.deck_window.geometry(f"{width}x{height}+{x}+{y}")

    def _launch_app(self, path):
        """Launch an application."""
        try:
            subprocess.Popen([path], shell=True)
            self._close_deck()
        except Exception as e:
            print(f"Failed to launch {path}: {e}")

    def _close_deck(self):
        """Close deck window."""
        debug("_close_deck called")
        if self.deck_window:
            # Cancel pending focus callback
            if hasattr(self, '_focus_after_id') and self._focus_after_id:
                debug("  -> cancelling pending focus callback")
                try:
                    self.deck_window.after_cancel(self._focus_after_id)
                except:
                    pass
                self._focus_after_id = None
            debug("  -> destroying window")
            self.deck_window.destroy()
            self.deck_window = None
            debug("  -> window destroyed")

    def _get_hotkey_display(self):
        """Get human-readable hotkey name."""
        hk = self.hotkey
        key_name = hk.get('key', 'scroll_lock')
        pretty = {
            'alt_gr': 'Right Alt',
            'alt_l': 'Left Alt',
            'ctrl_l': 'Left Ctrl',
            'ctrl_r': 'Right Ctrl',
            'shift_l': 'Left Shift',
            'shift_r': 'Right Shift',
            'caps_lock': 'Caps Lock',
            'scroll_lock': 'Scroll Lock',
            'pause': 'Pause',
            'insert': 'Insert',
        }
        if hk['type'] == 'special':
            return pretty.get(key_name, key_name.replace('_', ' ').title())
        else:
            return key_name.upper() if len(key_name) == 1 else key_name

    def _open_settings(self):
        """Open settings window."""
        if self.settings_window and self.settings_window.winfo_exists():
            self.settings_window.lift()
            return

        self.settings_window = ctk.CTkToplevel(self.root)
        self.settings_window.title("Deck Settings")
        self.settings_window.geometry("320x280")
        self.settings_window.attributes('-topmost', True)
        self.settings_window.resizable(False, False)

        # Center
        self.settings_window.update_idletasks()
        x = (self.settings_window.winfo_screenwidth() - 320) // 2
        y = (self.settings_window.winfo_screenheight() - 280) // 3
        self.settings_window.geometry(f"320x280+{x}+{y}")

        frame = ctk.CTkFrame(self.settings_window, fg_color='transparent')
        frame.pack(fill='both', expand=True, padx=20, pady=20)

        ctk.CTkLabel(frame, text="Hotkey", font=('Segoe UI', 14, 'bold')).pack(anchor='w')

        hotkey_frame = ctk.CTkFrame(frame, fg_color='transparent')
        hotkey_frame.pack(fill='x', pady=(10, 0))

        self.hotkey_label = ctk.CTkLabel(hotkey_frame, text=self._get_hotkey_display(),
                                          font=('Segoe UI', 12), width=120)
        self.hotkey_label.pack(side='left')

        self.capture_btn = ctk.CTkButton(hotkey_frame, text="Press to set",
                                          width=120, command=self._start_capture)
        self.capture_btn.pack(side='right')

        ctk.CTkLabel(frame, text="Press any key to set as hotkey",
                     font=('Segoe UI', 10), text_color='gray').pack(pady=(15, 0))

        # Close on focus lost checkbox
        self.focus_lost_var = ctk.BooleanVar(value=self.config.get('close_on_focus_lost', False))
        focus_checkbox = ctk.CTkCheckBox(
            frame,
            text="Close when focus lost",
            variable=self.focus_lost_var,
            command=self._toggle_focus_lost,
            font=('Segoe UI', 11)
        )
        focus_checkbox.pack(pady=(20, 0))

        # Refresh icons button
        ctk.CTkButton(frame, text="Refresh All Icons", width=200,
                      command=self._refresh_icons).pack(pady=(20, 0))

        self.settings_window.protocol("WM_DELETE_WINDOW", self._close_settings)

    def _toggle_focus_lost(self):
        """Toggle close on focus lost setting."""
        self.config['close_on_focus_lost'] = self.focus_lost_var.get()
        save_config(self.config)
        debug(f"Close on focus lost: {self.config['close_on_focus_lost']}")

    def _refresh_icons(self):
        """Re-extract all icons."""
        # Delete all cached icons
        for icon_file in ICONS_DIR.glob("*.png"):
            try:
                icon_file.unlink()
            except:
                pass

        # Re-extract for each app
        for app in self.apps:
            icon_path = ICONS_DIR / f"{Path(app['path']).stem}.png"
            if not extract_icon(app['path'], str(icon_path)):
                create_placeholder_icon(str(icon_path), Path(app['path']).stem[0].upper())

        # Rebuild grid if deck is open
        if self.deck_window and self.deck_window.winfo_exists():
            self._rebuild_grid()

    def _start_capture(self):
        """Start capturing hotkey."""
        self.capturing_hotkey = True
        self.capture_btn.configure(text="Press a key...", state='disabled')
        self.hotkey_label.configure(text="...")

    def _capture_hotkey(self, key):
        """Capture new hotkey."""
        if not self.capturing_hotkey:
            return

        self.capturing_hotkey = False

        if hasattr(key, 'char') and key.char:
            new_hotkey = {'type': 'char', 'key': key.char}
        else:
            key_name = getattr(key, 'name', None) or str(key).split('.')[-1]
            vk = getattr(key, 'vk', None)
            new_hotkey = {'type': 'special', 'key': key_name}
            if vk:
                new_hotkey['vk'] = vk

        self.hotkey = new_hotkey
        self.config['hotkey'] = new_hotkey
        save_config(self.config)

        if self.settings_window and self.settings_window.winfo_exists():
            self.hotkey_label.configure(text=self._get_hotkey_display())
            self.capture_btn.configure(text="Press to set", state='normal')

        self._recreate_tray()

    def _close_settings(self):
        """Close settings."""
        self.capturing_hotkey = False
        if self.settings_window:
            self.settings_window.destroy()
            self.settings_window = None

    def _build_tray_menu(self):
        """Build tray menu."""
        return pystray.Menu(
            pystray.MenuItem("Deck", None, enabled=False),
            pystray.MenuItem(f"{self._get_hotkey_display()} to open", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Open Deck", lambda: self.root.after(0, self._open_deck)),
            pystray.MenuItem("Settings...", lambda: self.root.after(0, self._open_settings)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", self._quit)
        )

    def _recreate_tray(self):
        """Recreate tray menu."""
        if self.tray:
            self.tray.menu = self._build_tray_menu()

    def _create_tray(self):
        """Create tray icon."""
        img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Grid icon
        for row in range(2):
            for col in range(2):
                x = 10 + col * 24
                y = 10 + row * 24
                draw.rounded_rectangle([x, y, x + 20, y + 20], radius=4,
                                        fill='#4a90d9', outline='#ffffff', width=1)

        self.tray = pystray.Icon("Deck", img, "Deck", self._build_tray_menu())

    def _quit(self):
        """Exit."""
        self.running = False
        if self.listener:
            self.listener.stop()
        if self.tray:
            self.tray.stop()
        self.root.destroy()
        sys.exit(0)

    def run(self):
        """Run."""
        tray_thread = threading.Thread(target=lambda: self.tray.run(), daemon=True)
        tray_thread.start()
        self.root.mainloop()


if __name__ == "__main__":
    # Clear debug log
    try:
        DEBUG_LOG.unlink(missing_ok=True)
    except:
        pass
    debug("=== Deck starting ===")
    check_single_instance()
    app = Deck()
    app.run()
