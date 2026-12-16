#!/usr/bin/env bash
# Run as root by claude-desktop-update.service. The download and build run as an
# unprivileged user; only the final dnf install runs as root.
set -euo pipefail

readonly src=/usr/local/libexec/claude-desktop-update
readonly work=/var/lib/claude-desktop-updater
readonly user=claude-update

as_user() { setpriv --reuid="$user" --regid="$user" --clear-groups env HOME="$work" "$@"; }

# If you removed the app, don't bring it back.
rpm -q claude-desktop >/dev/null || { echo "claude-desktop is not installed"; exit 0; }

install -d -o "$user" -g "$user" -m 755 "$work"
cd "$work"
as_user rm -rf out
as_user cp "$src/build.sh" "$src/claude-desktop.spec" .

if as_user ./build.sh --check; then
  echo "Up to date."
  exit 0
fi

as_user ./build.sh
dnf -y install "$work"/out/claude-desktop-*.rpm
as_user rm -rf out cache
echo "Updated. Restart Claude to use the new version."
