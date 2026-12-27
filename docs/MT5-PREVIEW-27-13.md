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
