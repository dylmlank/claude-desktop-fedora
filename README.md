# claude-desktop-fedora

Build a Fedora RPM of Claude Desktop from Anthropic's official Debian package.

Anthropic's Linux beta supports only Ubuntu and Debian. This project downloads
the official `.deb`, verifies it, and repackages it on your own machine. The
application files are not modified.

It has three parts. Use any of them on their own:

| Part | What it does | Needs |
| --- | --- | --- |
| [Package](#install) | Builds and installs the Fedora RPM | Fedora |
| [Automatic updates](#automatic-updates) | Rebuilds and installs each new release | Fedora, systemd |
| [Computer use](#computer-use) | Lets Claude use your desktop | KDE Plasma 6, Wayland |

On another desktop? See [GNOME and other desktops](#gnome-and-other-desktops).

> **Unofficial.** This project is not affiliated with, endorsed by or supported
> by Anthropic. Claude Desktop is proprietary software. This repository contains
> only packaging code and never distributes the app. Please don't upload the RPMs
> you build.

## Install

```sh
git clone https://github.com/dylmlank/claude-desktop-fedora
cd claude-desktop-fedora
sudo dnf install rpm-build desktop-file-utils
./build.sh
sudo dnf install ./out/claude-desktop-*.rpm
```

To avoid installing the build tools, use `./build.sh --container`, which builds
in a temporary Podman container.

## Update

The app does not update itself on Linux. Check for a new version with:

```sh
./build.sh --check
```

If there is one, run `./build.sh` again and install the new RPM.

### Automatic updates

```sh
sudo ./auto-update/install.sh
```

A systemd timer then checks daily. It downloads and builds as an unprivileged
user, with the same verification as `build.sh`, and installs the RPM as root.
Restart Claude to use a new version. Read the log with
`journalctl -u claude-desktop-update`, and turn updates off with
`sudo ./auto-update/install.sh --remove`.

## Computer use

Anthropic's Linux beta has no computer use. This add-on provides its own, as an
MCP server and a skill for Claude Code (in the app's Code tab or in a terminal).
It is written for this project and is not Anthropic's computer use.

```sh
./computer-use/install.sh
```

Then start a new session and ask Claude to "use desktop control". KDE asks you
to approve screen and input control, and a second dialog asks about each app.

- Screenshots and zoom; left, right, middle, double, triple and modifier clicks;
  drag; scrolling; typing and shortcuts; clipboard; open and focus apps.
- Background control: press buttons and fill fields without moving your pointer,
  in apps that support Linux accessibility.
- Terminals, password managers, Claude, system password prompts and launchers
  are refused. Browsers are view only.
- The controller stops after 15 idle minutes, and approvals end with it.

**Understand the risk before installing.** Screenshots show everything on your
screen. The blocked-app list and per-app dialogs are checks inside this
program, not a sandbox: any process running as you can use the controller while
it is running.

Limits: you and Claude share one pointer; background control cannot take
screenshots of hidden windows; apps started before the controller may need a
restart to support it; multiple monitors are untested; typing uses a US layout
and pastes anything it cannot type.

Remove it with `./computer-use/install.sh --remove`.

## GNOME and other desktops

| Part | On GNOME, Xfce, Cinnamon and others |
| --- | --- |
| Package | Should work; only tested in a container and on KDE Plasma |
| Automatic updates | Should work, as it does not depend on the desktop |
| Computer use | **Does not work.** It needs KDE Plasma 6 on Wayland |

These steps are for regular Fedora, not Atomic desktops such as Silverblue.

**If you want to stay on your desktop:**

1. Follow [Install](#install), then [Automatic updates](#automatic-updates) if
   you like.
2. Skip `./computer-use/install.sh`.
3. For tasks on websites, use the browser tools built into the app, or Claude in
   Chrome. They control web pages only, not your other apps.

**If you want computer use**, add KDE Plasma next to your current desktop. It is
a large download and adds KDE's apps to your menus.

1. Install it:

   ```sh
   sudo dnf install @kde-desktop-environment
   ```

2. Log out. On the login screen, pick **Plasma** from the session menu (the gear
   icon on GNOME's login screen), then log in.
3. Run `./computer-use/install.sh` from the Plasma session.

Computer use only works while you are logged in to Plasma. You can switch back to
your old desktop at the login screen.

## Uninstall

If you turned them on, first run `sudo ./auto-update/install.sh --remove` and
`./computer-use/install.sh --remove`. Then:

```sh
sudo dnf remove claude-desktop
```

Your settings in `~/.config/Claude` are kept.

## How the download is verified

The build stops if any step fails:

1. The signing key has the fingerprint
   [Anthropic documents](https://code.claude.com/docs/en/desktop-linux):
   `31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE`.
2. That key signed the repository's `Release` file, which has not expired.
3. The `Release` file's SHA-256 matches the package index.
4. The package index's SHA-256 matches the `.deb`.

## What differs from the Debian package

- Dependencies use Fedora package names.
- The MIME type and GNOME search files are owned by the RPM instead of being
  written by an install script. The RPM has no install scripts.
- The apt repository and AppArmor setup are left out, as Fedora uses neither.

## Cowork

Cowork runs in a local virtual machine, so it needs hardware virtualization
turned on in your firmware. The QEMU packages it needs are installed as weak
dependencies. If you have turned those off, install them yourself:

```sh
sudo dnf install qemu-system-x86-core edk2-ovmf virtiofsd
```

If tools are missing, the app suggests an `apt` command. Use the one above.

## Status

| Area | Status |
| --- | --- |
| Fedora 45, x86_64: build, install, launch, uninstall | Tested in a container |
| Cowork dependencies at the paths the app expects | Tested |
| Signing in, a full Cowork session, Quick Entry hotkey | Not tested yet |
| aarch64 | Not tested |
| Automatic updates | Upgrade tested in a Fedora 45 container; installed and run on Fedora 45 |
| Computer use add-on | Tested on Fedora 45, KDE Plasma 6.8, one monitor at 125% |
| Anthropic's own Computer Use and dictation | Not in the Linux beta |

## Tests

The computer use tests drive your real desktop, so run them by hand and leave
the mouse alone: start `python3 computer-use/ctl.py serve`, then run
`python3 computer-use/tests/test_actions.py` and
`python3 computer-use/tests/test_mcp.py`.

After building, `./tests/test-rpm.sh` installs the RPM in a clean Fedora
container, compares the app files with the `.deb`, launches the app and removes
it. It needs Podman.

## License

The packaging code is under the [MIT License](LICENSE). It does not cover Claude
Desktop, which remains under Anthropic's terms. "Claude" is a trademark of
Anthropic, used here only to say what the package contains.
