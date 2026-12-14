# Debian build: APT only

The Debian (Tabor/powerpcspe) build manages APT packages only: no Flatpak (no
runtimes exist for the target) and no APK bridge.

- Launcher `tools/enaptic-apt` sets `ENAPTIC_BACKEND=/usr/libexec/enaptic/apt_backend.py`
  and `ENAPTIC_NATIVE=APT`; the UI then labels the native provider APT and does
  not create the Flatpak provider selector.
- `backend/apt_backend.py`: same action/TSV protocol as `apk_backend.py`.
  Catalog from `dpkg-query`, `apt-cache dumpavail` (candidates) and `apt list`
  (suites, upgradable); details from `apt-cache show/policy/rdepends`, `dpkg-query -L`.
- `backend/apt_planner.py`: review through libapt (python3-apt). Preview and
  Apply mark the same request with the same code (`mark()`), so the reviewed
  change set and the committed one come from one solver. The review is bound to
  a fingerprint of dpkg status, auto marks, sources, pins, APT config and the
  cached indexes (stat identity), and to a hash of the exact change set.
- `backend/apt_helper.py` (pkexec or `sudo -A` via `src/enaptic_askpass.c` →
  `/usr/libexec/enaptic/enaptic-askpass` when no graphical polkit session agent
  is active, e.g. Enlightenment under `tabor-e-session.service`): Apply takes
  `apt_pkg.SystemLock` (dpkg frontend + inner lock), rechecks the fingerprint,
  re-resolves, and commits only if the change set matches the review exactly.
  Config files: `--force-confdef --force-confold`. Reload = `apt-get update`.
  Sources: one-line `/etc/apt/sources.list` entries (add/enable/disable/remove,
  digest-checked, backed up to `/var/lib/enaptic`; optional leading
  `[signed-by=/usr/share/keyrings/...]` or `/etc/apt/keyrings/...` allowed,
  `trusted=yes` rejected); deb822 and `sources.list.d` files are inspect-only.
  Signing keys come from keyring packages; Enaptic does not add keys. Known
  sources are distribution data in `/etc/enaptic/known-sources.json`.

Validated 2026-12-11 in a disposable debian:trixie container (helper run as
root in place of pkexec): reviewed install committed; review invalidated by a
state change after preview was rejected (STALE); a held APT lock was refused;
remove + upgrade mark kept the auto flag; source add saved and a stale digest
was rejected. Unit tests: tests/test_apt.py (fake cache; never touches the host).
