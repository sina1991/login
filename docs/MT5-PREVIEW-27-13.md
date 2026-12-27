# Linux-MT5 27-13 Projects slot

Run from the pinned Login checkout on the existing Shared Login host. Pass the
preview directory from a pinned Linux-MT5 dashboard checkout. The installer
requires the existing per-project authorization subrequest, portal and registry.

```bash
clear
sudo python3 install_mt5_preview.py x.30na.top --install-from /var/tmp/linux-mt5-27-13/previews/27-13
printf '\a'
printf '\a'
printf '\a'
```

Open [Projects](https://x.30na.top/projects/), then open the simulation card.
Verify Yellow and Blue independently, the original 27-07 link and the existing
project cards. A signed-out request must redirect to login. A signed-in user
denied this project must receive 403, including on the individual preview pages.
Use the normal project grant controls for owner-approved access.

Run from the same pinned Login checkout to remove the slot.

```bash
clear
sudo python3 install_mt5_preview.py x.30na.top --remove
printf '\a'
printf '\a'
printf '\a'
```

The removal requires the matching slot entry and removes its exact route, card,
registry row and asset directory. Other project routes and declarations remain
in place. Nginx reloads after configuration validation.

## VPS acceptance · 2026-12-27

Sina confirmed the preview opened on x.30na.top after the 404 repair.
The Login installer revision is `744a68a319c2d3f0b5ceea91e77d30844721a644`.
The preview source is Linux-MT5 `a64e4b30bfa2186282dfe3094665cbc193a0c81e`.
The landing route now uses root and try_files for index.html. The installer
retries anonymous checks after reload and recognizes a matching legacy slot.
The owner confirmed page access. Per-user denial, all theme interactions and
removal on the live gateway still need separate evidence.
