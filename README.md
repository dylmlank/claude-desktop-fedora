# claude-desktop-fedora

Build a Fedora RPM of Claude Desktop from Anthropic's official Debian package.

Anthropic's Linux beta supports only Ubuntu and Debian. This project downloads
the official `.deb`, verifies it, and repackages it on your own machine. The
application files are not modified.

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

## Uninstall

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
| Computer Use and dictation | Not in Anthropic's Linux beta |

## Tests

After building, `./tests/test-rpm.sh` installs the RPM in a clean Fedora
container, compares the app files with the `.deb`, launches the app and removes
it. It needs Podman.

## License

The packaging code is under the [MIT License](LICENSE). It does not cover Claude
Desktop, which remains under Anthropic's terms. "Claude" is a trademark of
Anthropic, used here only to say what the package contains.
