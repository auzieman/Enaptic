# Enaptic

A native EFL package manager for AlpinE, following Synaptic's compact layout
and queued-change workflow. APK and reviewed Flatpak transactions are implemented; meta-packages remain later work.

The current build browses installed/available packages, searches and filters,
queues multiple package marks, previews the selected provider's resolved transaction, and offers
confirmed authenticated Apply and Reload. Repositories now has configured
source controls and known compatible choices, with separate signing-key trust.
This is an early implementation, not a tagged release.

![Enaptic package browser and repository manager using the active Enlightenment theme](docs/images/shot-2026-10-18_07-59-55.jpg)

## Using Enaptic

Run `build/run.sh` after a native build. On this host, the desktop launcher
and `~/.local/bin/enaptic` point to this checkout. `--safe-theme` uses Elementary's
standard theme; the toolbar can switch between standard and system EFL themes.

- The Provider column shows APK or Flatpak and Flatpak installation scope.
  All/APK/Flatpak selection filters shared search and browsing. Flatpak details
  include runtime, sandbox permissions and cached metadata; see
  [the browsing adapter](docs/flatpak-browser.md).
- Ctrl-click selects several packages. Toolbar marks apply to the selection.
- Double-click toggles an install or available-upgrade mark. Removal is explicit.
- Search uses `+` for AND, `|` for OR, parentheses and quoted literals. AND binds
  first. Fields: `name:`, `description:`, `repo:`, `source:`, `license:`. Quote
  names containing operators, such as `"g++"`. Case folding currently covers ASCII.
- Preview Changes shows requested world changes, solver-added dependencies,
  retained required packages, estimated download size and installed-size delta.
- Apply requires confirmation and administrator authentication. It rejects stale
  package/source state or changed native package identities before committing.
- Reload fetches indexes from enabled repositories and refreshes results and
  available upgrades. It does not install updates. Read Cache only rereads indexes.
- Repositories enables, disables, adds and removes configured HTTPS sources.
  Comments/tags are retained and prior repository files backed up. Custom source
  URLs are supported; cross-release additions are rejected by the interface.
- Known choices include matching Alpine main/community and, on v3.24, the AlpinE
  companion feed. Trust Companion Key is a separate fingerprint-verified action.
  Additional repositories.d files are displayed for inspection, not edited here.

The GUI remains unprivileged. Install the reviewed helper separately with
`sudo sh auth/install-helper.sh`. This writes root-owned files under
`/usr/libexec/enaptic` and a Polkit action under `/usr/share/polkit-1/actions`.
Polkit retains successful active-session authorization temporarily; no password
is stored by Enaptic. Apply/Reload remain unavailable without this helper.
During an operation, progress is shown and normal window closure is blocked.
APK hooks and .apk-new configuration handling remain native APK behavior.
Failures may leave partial package changes; no rollback is promised.

## Build and validation

Maintainer native builds run through edge/BKC using a pinned Alpine/EFL compiler
image. `build/prototype/build.sh` is the pipeline entrypoint. It requires EFL
headers and libapk 3.0.8; retained API headers are under `native/apk-headers`.
The helper deliberately refuses Apply with another APK version until rebuilt.
The pipeline tests native search syntax plus stale-review rejection, installation
and mixed install/removal in a disposable APK root. Python adapter tests run with:

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
```

[Current acceptance](docs/task.md), [feature map](docs/feature-map.md),
[backend design](docs/backend-design.md), [product design](docs/product-design.md)
and [project skills](docs/skills.md) distinguish implementation from validation.
Sorting, broader source discovery, Flatpak transactions and additional native
package systems remain follow-ups.

## Local speech trial

The first host transaction installed eSpeak NG, Speech Dispatcher, its Python
bindings and Python ONNX Runtime. A local Australian female voice trial uses
**Kirra / magdalena** from Data Craftsman's en_AU LibriVox model. See
[speech setup](docs/speech.md). This is a separate development tool, not an
Enaptic screen reader or a global system voice setting.

## Licensing

Original GUI, Python adapter and tools: GPL-3.0-or-later; see LICENSE. The separate
native solver bridge and retained APK API headers: GPL-2.0-only, compatible with
the libapk they link to; see native/APK-LICENSE and native/UPSTREAM.md. They
communicate with the Python adapter through a process protocol. Voice weights
are not included in source; their CC BY 4.0 attribution stays alongside them.

Companions: [AlpinEifyd](https://github.com/auzieman/AlpinEifyd),
[E-Jamz](https://github.com/auzieman/E-Jamz),
[BlackKnight E Theme](https://github.com/auzieman/BlackKnight-E-Theme).
[Desktop walkthrough](https://youtu.be/JF7gO9Wty5I).


## Flatpak management

Flatpak rows now support Mark Install, Mark Upgrade, Mark Remove, double-click
marking, Preview Changes and confirmed Apply. Choose **Flatpak / user** or
**Flatpak / system** to manage one installation. Clear/apply APK marks before
marking Flatpaks; providers and Flatpak scopes require separate reviews.

The backend uses libflatpak through Python GObject introspection (`Flatpak 1.0`),
which must be installed alongside Flatpak. It resolves runtime dependencies and
shows commits, download estimates and sandbox metadata changes. Preview aborts
before deployment. Apply resolves again and rejects changed installed state,
remotes or operation sets. Flatpak handles system-installation authorization;
the GUI stays unprivileged. New remotes are never added automatically. Ambiguous
dependency sources and unsupported authentication/rebase flows may need the
Flatpak CLI. Failed transactions can leave partial changes; refresh and review.

**Reload** fetches APK indexes plus Flatpak summary/AppStream metadata. With a
Flatpak provider selected it refreshes only Flatpak metadata. **Read Cache** does
not fetch metadata. Updates are detected by native APK upgrade selection and
Flatpak refs/commits, not by comparing display version strings. The all-provider
Mark Upgrades action remains explicitly APK; choose Flatpak to mark its upgrades.

`python3 tests/check_flatpak_transaction.py` exercises real libflatpak in a
temporary user installation with a local fixture remote: preview, stale-review
rejection, install, upgrade and removal. It does not modify host apps or remotes.

## Alpine package

The signed AlpinE companion feed provides `enaptic 0.2.0-r0` for Alpine 3.24
x86_64. Follow the [repository and signing-key setup](https://github.com/auzieman/AlpinEifyd/blob/main/docs/companion-apks.md), then run:

```sh
sudo apk update
sudo apk add enaptic
```

The package includes the installed launcher and scoped authentication helper;
manual helper installation is unnecessary with the APK. Backend services still
need to be configured for your workstation. Installation does not apply settings.
