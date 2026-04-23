# Deck

App launcher grid with global hotkey. The biggest deck you've ever seen.

![Status](https://img.shields.io/badge/status-80%25-yellow)
![Platform](https://img.shields.io/badge/platform-Windows-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## What It Does

A grid of your favorite apps. One hotkey to summon, click to launch.

**Features:**
- Customizable app grid (6 columns default)
- Global hotkey to show/hide
- Auto-extracts icons from executables
- System tray icon
- Drag files to add apps
- Persists configuration

## Installation

```bash
pip install customtkinter pynput pystray pillow psutil pywin32
python main.py
```

## Usage

1. Run the app (sits in system tray)
2. Press the hotkey to show the launcher grid
3. Click an app to launch it
4. Right-click to configure/remove items
5. Drag .exe or .lnk files onto the grid to add them

## Configuration

Stored at `~/.deck/config.json`. Icons cached in `~/.deck/icons/`.

## Status

**~80% Complete - Probably Ready**

I love this app. Had some issues before but might be fixed now. Needs final testing.

### Test Checklist
- [ ] Hotkey works reliably
- [ ] Icon extraction works for all apps
- [ ] Grid reordering
- [ ] Search functionality (if implemented)

## Requirements

- Windows
- Python 3.8+
- `customtkinter`
- `pynput`
- `pystray`
- `pillow`
- `psutil`
- `pywin32`

## License

MIT
