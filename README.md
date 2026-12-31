<p align="center">
  <img src="src/assets/com.marley.cpupower-gtk.png" width="128" height="128" alt="cpupower-gtk logo" />
</p>

# cpupower-gtk

GTK4 frontend for cpupower. Just lets you adjust CPU governors, frequency limits, EPP/EPB preferences, and boost states without living in the terminal.

## What it does

- Dashboard showing active governor, driver, temperatures, and live core speeds
- Tune frequency limits dynamically (min/max range or fixed frequency override)
- Dynamic conflict resolution (adjusting one slider automatically clears conflicting settings, no grayed out inputs)
- Adjust energy preferences (EPP for AMD and Intel HWP, EPB for Intel) based on what CPU you have
- Toggles for Core Boost / Intel Turbo Boost
- Save custom configuration profiles and switch between them easily
- Auto switch profiles when you plug or unplug the charger (live switching runs while the app is open, and boot/wake applies via systemd)
- Works after sleep (restores your active settings automatically when the machine wakes up)
- Integrates directly with the official systemd `cpupower.service` to apply settings on boot
- Switchable Dark, Light, and Follow System appearance modes plus the same 7 accent colors as my other GTK4 apps (Adwaita Default, Ryzen Red, DLSS Green, 14nm+++ Blue, Archbtw Blue, Saints Purple, Noctua Brown)

## Requirements

- Python 3.11+
- `gtk4` >= 4.16 + `libadwaita` >= 1.6 + `python-gobject`
- `cpupower` installed (boot persistence uses `cpupower.service`, included on Arch/Fedora; other distros may need the service unit installed separately)
- `polkit` (`pkexec`) for applying hardware settings

## Install

**Arch (easiest):**

```bash
yay -S cpupower-gtk
```

Or build from this repo:

```bash
git clone https://github.com/marleylinux/cpupower-gtk
```
```bash
cd cpupower-gtk
makepkg -si
```

**Other distros:**

```bash
git clone https://github.com/marleylinux/cpupower-gtk
```
```bash
cd cpupower-gtk
sudo ./install.sh
```

Then launch "cpupower-gtk" from your menu or just run `cpupower-gtk`.

## Running without installing (for testing)

```bash
python3 src/app.py
```

## Shortcuts

- `Ctrl+F` or `Ctrl+K` → search sidebar
- `Ctrl+S` → apply settings
- `F5` → refresh CPU readings
- `F9` → toggle sidebar

## Uninstall

```bash
sudo ./uninstall.sh
```

## License

GPL-3.0

---

### Check out my other repos:

| [<img src="https://raw.githubusercontent.com/marleylinux/cpupower-gtk/main/src/assets/com.marley.cpupower-gtk.png" width="48" height="48" /><br/>cpupower-gtk](https://github.com/marleylinux/cpupower-gtk) | [<img src="https://raw.githubusercontent.com/marleylinux/Ryzenadj-gtk/main/src/assets/com.marley.ryzenadj-gtk.png" width="48" height="48" /><br/>Ryzenadj-gtk](https://github.com/marleylinux/Ryzenadj-gtk) | [<img src="https://raw.githubusercontent.com/marleylinux/FastFlowLM-gtk/main/src/assets/com.marley.FastFlowLM-gtk.png" width="48" height="48" /><br/>FastFlowLM-gtk](https://github.com/marleylinux/FastFlowLM-gtk) | [<img src="https://raw.githubusercontent.com/marleylinux/arch-gtk/main/src/assets/com.marley.arch-gtk.png" width="48" height="48" /><br/>arch-gtk](https://github.com/marleylinux/arch-gtk) | [<img src="https://raw.githubusercontent.com/marleylinux/bar-gtk/main/src/assets/com.marley.bar-gtk.png" width="48" height="48" /><br/>bar-gtk](https://github.com/marleylinux/bar-gtk) | [<img src="https://raw.githubusercontent.com/marleylinux/launcher-gtk/main/src/assets/com.marley.launcher-gtk.png" width="48" height="48" /><br/>launcher-gtk](https://github.com/marleylinux/launcher-gtk) |
|---|---|---|---|---|---|

