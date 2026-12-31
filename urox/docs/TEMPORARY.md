# Temporary containers

Linux only. Run `python3 urox/scripts/temporary.py BINARY`. The whole profile, including downloads, is in memory and disappears on exit. Requires bubblewrap, Wayland and no disk-backed swap. Not for real accounts yet.

## Rules
- A temporary container belongs to the first site it loads.
- New container: an address, bookmark or start page shortcut for another site, and links to another site opened in a new tab or window.
- Same container: links and redirects in the same tab, form posts, and popups. This keeps sign-in and payments working, so a site reached that way shares the container.
- When the address changes container, the page opens in a new tab and the old tab stays open.
- A container is removed about 2 seconds after its last tab closes. Its data is cleared then and again 10 seconds later. Service workers can remain until the second pass.
- Containers created for downloads or cancelled loads are removed after 2 minutes.

## Limits
- HSTS is shared by all containers until exit.
- The download list, downloaded files and database journals keep data in memory until exit.
- Certificate exceptions, TLS sessions and image caches have no per-container cleanup. Container IDs are not reused.
- Copied text can reach the desktop clipboard history, which may be on disk.
- Session D-Bus and X11 are blocked. System D-Bus is not.
- Saved containers are not available in this mode.

## Test
`./mach python urox/scripts/canary.py BINARY` runs three cases. Use `--case routes`, `close` or `kill` to run one.
