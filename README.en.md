[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar System Information

The computer report: hardware, network and software in a tree, with per-item details and a text or JSON report.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Informações do Sistema**).

![System Information](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/informacoes-do-sistema.webp)

## What it does

- Hardware: processor, memory, storage, graphics and displays, audio, camera, Bluetooth, power and battery, PCI, SATA, a USB device tree, Thunderbolt and printers
- Network: interfaces, Wi-Fi with the current and nearby networks, locations (connections), firewall and network volumes
- Software: system, applications with version and source, extensions (kernel modules), fonts, startup items, logs and apt installations
- No password to open; what needs an administrator has an Authenticate… button (pkexec), and nothing is stored
- Hide Personal Information: serial numbers, MAC addresses and names leave the screen and the report
- Save the full report as .txt or .json (⌘S), search every section (⌘F), Refresh (⌘R)
- Lightweight: each section is read only when opened

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⌘S | save the report |
| ⌘R | refresh |
| ⌘F | search every section |
| ⌘C | copy the item or section |
| ⌥⇧⌘C | copy the section path |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

