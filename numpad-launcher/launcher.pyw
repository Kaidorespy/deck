"""
Numpad Launcher - Map numpad keys to programs
Ctrl+click a key in the menu to set it as the config toggle
"""

import json
import os
import queue
import subprocess
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, simpledialog

import keyboard
import pystray
from PIL import Image, ImageDraw

CONFIG_FILE = Path.home() / "numpad-launcher.json"
action_queue = queue.Queue()

# Numpad key mappings: scan_code -> display name
NUMPAD_KEYS = {
    82: '0',
    79: '1',
    80: '2',
    81: '3',
    75: '4',
    76: '5',
    77: '6',
    71: '7',
    72: '8',
    73: '9',
    83: '.',
    78: '+',
    74: '-',
    55: '*',
    53: '/',
}

# Reverse lookup: name -> scan_code
KEY_TO_SCAN = {v: k for k, v in NUMPAD_KEYS.items()}

# Layout for the UI
NUMPAD_LAYOUT = [
    ['7', '8', '9'],
    ['4', '5', '6'],
    ['1', '2', '3'],
    ['0', '.', '-'],
]

def load_config():
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    return {'_config_key': '5'}  # Default config key is 5

def save_config(config):
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)

def create_icon():
    size = 64
    img = Image.new('RGB', (size, size), '#1a1a2e')
    draw = ImageDraw.Draw(img)
    for i in range(4):
        y = 10 + i * 13
        for j in range(3):
            x = 12 + j * 14
            draw.rectangle([x, y, x+10, y+10], outline='#00d9ff', width=1)
    return img

class NumpadLauncher:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.popup = None
        self.icon = None
        self.config = load_config()

        self.root.after(100, self.check_queue)
        threading.Thread(target=self.run_tray, daemon=True).start()

        # Hook all keys, filter for numpad
        def on_key(e):
            if e.event_type != 'down':
                return

            # Must be from numpad (is_keypad check)
            # This filters out Delete, regular Enter, etc that share scan codes
            if not getattr(e, 'is_keypad', False):
                return

            import ctypes
            VK_NUMLOCK = 0x90
            numlock_on = ctypes.windll.user32.GetKeyState(VK_NUMLOCK) & 1

            # Only process numpad keys when NumLock is ON
            if not numlock_on:
                return

            # Get current config key
            config_key = self.config.get('_config_key', '5')
            config_scan = KEY_TO_SCAN.get(config_key, 76)

            # Config key opens config
            if e.scan_code == config_scan:
                action_queue.put('toggle_config')
                return

            # Check if it's a mapped numpad key
            if e.scan_code in NUMPAD_KEYS:
                key_name = NUMPAD_KEYS[e.scan_code]
                if key_name in self.config and not key_name.startswith('_'):
                    action_queue.put(('launch', self.config[key_name]))

        keyboard.hook(on_key)
        config_key = self.config.get('_config_key', '5')
        print(f"Numpad Launcher running. Numpad {config_key} to configure.")

    def check_queue(self):
        try:
            while True:
                msg = action_queue.get_nowait()
                if msg == 'toggle_config':
                    if self.popup:
                        self.close_popup()
                    else:
                        self.show_config()
                elif isinstance(msg, tuple) and msg[0] == 'launch':
                    self.launch_program(msg[1])
        except queue.Empty:
            pass
        self.root.after(100, self.check_queue)

    def launch_program(self, path):
        try:
            if os.path.isdir(path):
                subprocess.Popen(f'explorer "{path}"')
            elif path.lower().endswith('.vbs'):
                subprocess.Popen(f'wscript "{path}"', shell=True)
            elif path.lower().endswith('.pyw'):
                subprocess.Popen(f'pythonw "{path}"', shell=True)
            elif path.lower().endswith('.py'):
                subprocess.Popen(f'python "{path}"', shell=True)
            else:
                subprocess.Popen(f'"{path}"', shell=True)
            print(f"Launched: {path}")
        except Exception as ex:
            print(f"Failed to launch {path}: {ex}")

    def show_config(self):
        if self.popup:
            self.popup.destroy()

        self.popup = tk.Toplevel(self.root)
        self.popup.title("Numpad Launcher")
        self.popup.attributes('-topmost', True)
        self.popup.overrideredirect(True)

        w, h = 320, 400
        sw = self.popup.winfo_screenwidth()
        sh = self.popup.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.popup.geometry(f'{w}x{h}+{x}+{y}')
        self.popup.configure(bg='#1a1a2e')

        # Header
        header = tk.Label(self.popup, text="Numpad Launcher",
                         fg='#00d9ff', bg='#1a1a2e', font=('Consolas', 14, 'bold'))
        header.pack(pady=(20, 5))

        subtitle = tk.Label(self.popup, text="Click = assign  |  Ctrl+Click = config key  |  Right-Click = rename",
                           fg='#888', bg='#1a1a2e', font=('Consolas', 9))
        subtitle.pack(pady=(0, 15))

        # Numpad grid
        grid_frame = tk.Frame(self.popup, bg='#1a1a2e')
        grid_frame.pack(pady=10)

        config_key = self.config.get('_config_key', '5')

        self.key_buttons = {}
        for row_idx, row in enumerate(NUMPAD_LAYOUT):
            for col_idx, key in enumerate(row):
                btn_frame = tk.Frame(grid_frame, bg='#1a1a2e')
                btn_frame.grid(row=row_idx, column=col_idx, padx=4, pady=4)

                is_config_key = (key == config_key)
                assigned = self.config.get(key) if not is_config_key else None
                labels = self.config.get('_labels', {})

                if is_config_key:
                    display = "CONFIG"
                    bg_color = '#00d9ff'
                    fg_color = '#1a1a2e'
                elif assigned:
                    # Use custom label if set, otherwise use filename
                    display = labels.get(key, Path(assigned).stem)[:8]
                    bg_color = '#16213e'
                    fg_color = 'white'
                else:
                    display = key
                    bg_color = '#0d1117'
                    fg_color = 'white'

                btn = tk.Button(
                    btn_frame,
                    text=f"{key}\n{display}" if display != key else key,
                    font=('Consolas', 10),
                    width=8,
                    height=3,
                    bg=bg_color,
                    fg=fg_color,
                    activebackground='#00d9ff',
                    activeforeground='#1a1a2e',
                    relief='flat',
                    cursor='hand2',
                )
                btn.pack()

                # Bind clicks
                btn.bind('<Button-1>', lambda e, k=key: self.on_key_click(e, k))
                btn.bind('<Control-Button-1>', lambda e, k=key: self.set_config_key(e, k))
                btn.bind('<Button-3>', lambda e, k=key: self.rename_key(e, k))

                self.key_buttons[key] = btn

        # Clear all button
        clear_btn = tk.Button(
            self.popup,
            text="Clear All",
            font=('Consolas', 10),
            bg='#16213e',
            fg='#ff6b6b',
            activebackground='#ff6b6b',
            activeforeground='white',
            relief='flat',
            cursor='hand2',
            padx=20,
            command=self.clear_all
        )
        clear_btn.pack(pady=(20, 10))

        self.popup.bind('<Escape>', self.close_popup)
        self.popup.after(50, lambda: self.popup.focus_force())

    def on_key_click(self, event, key):
        # Don't assign if it's the config key
        config_key = self.config.get('_config_key', '5')
        if key == config_key:
            return "break"
        self.assign_key(key)
        return "break"

    def set_config_key(self, event, key):
        # Remove any program assignment from this key
        if key in self.config:
            del self.config[key]

        self.config['_config_key'] = key
        save_config(self.config)
        print(f"Config key set to numpad {key}")
        self.show_config()  # Refresh
        return "break"

    def rename_key(self, event, key):
        # Only rename if key has an assignment
        if key not in self.config or key == self.config.get('_config_key'):
            return "break"

        labels = self.config.get('_labels', {})
        current_label = labels.get(key, Path(self.config[key]).stem)

        new_label = simpledialog.askstring(
            "Rename",
            f"Label for numpad {key}:",
            initialvalue=current_label,
            parent=self.popup
        )

        if new_label is not None:
            if '_labels' not in self.config:
                self.config['_labels'] = {}
            self.config['_labels'][key] = new_label
            save_config(self.config)
            print(f"Renamed numpad {key} -> {new_label}")
            self.show_config()  # Refresh

        return "break"

    def assign_key(self, key):
        self.popup.attributes('-topmost', False)
        filepath = filedialog.askopenfilename(
            title=f"Select program for numpad {key}",
            filetypes=[
                ("Executables", "*.exe"),
                ("All files", "*.*")
            ]
        )
        self.popup.attributes('-topmost', True)

        if filepath:
            self.config[key] = filepath
            save_config(self.config)
            print(f"Assigned numpad {key} -> {filepath}")
            self.show_config()

    def clear_all(self):
        config_key = self.config.get('_config_key', '5')
        self.config = {'_config_key': config_key}
        save_config(self.config)
        print("Cleared all assignments")
        self.show_config()

    def close_popup(self, event=None):
        if self.popup:
            self.popup.destroy()
            self.popup = None

    def run_tray(self):
        self.icon = pystray.Icon(
            "numpad-launcher",
            create_icon(),
            "Numpad Launcher",
            menu=pystray.Menu(
                pystray.MenuItem("Configure", lambda: action_queue.put('toggle_config')),
                pystray.MenuItem("Quit", self.quit_app),
            )
        )
        self.icon.run()

    def quit_app(self, icon=None, item=None):
        if self.icon:
            self.icon.stop()
        self.root.quit()
        os._exit(0)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = NumpadLauncher()
    app.run()
