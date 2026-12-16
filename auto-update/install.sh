#!/usr/bin/env bash
# Turn automatic updates on:  sudo ./auto-update/install.sh
# Turn them off:              sudo ./auto-update/install.sh --remove
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "run this with sudo" >&2; exit 1; }
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
dest=/usr/local/libexec/claude-desktop-update
units=/etc/systemd/system

if [ "${1:-}" = --remove ]; then
  systemctl disable --now claude-desktop-update.timer
  rm -f "$units"/claude-desktop-update.{service,timer}
  rm -rf "$dest" /var/lib/claude-desktop-updater
  userdel claude-update
  systemctl daemon-reload
  echo "Automatic updates are off."
  exit 0
fi

dnf -y install rpm-build binutils desktop-file-utils tar xz gnupg2 curl gawk
id claude-update >/dev/null 2>&1 ||
  useradd --system --no-create-home --home-dir /var/lib/claude-desktop-updater --shell /sbin/nologin claude-update

# Root runs these copies, so they are owned by root: editing the project
# does not change what runs. Run this script again after pulling changes.
install -d -m 755 "$dest"
install -m 755 "$here/update.sh" "$here/../build.sh" "$dest/"
install -m 644 "$here/../claude-desktop.spec" "$dest/"
install -m 644 "$here"/claude-desktop-update.{service,timer} "$units/"
systemctl daemon-reload
systemctl enable --now claude-desktop-update.timer
echo "Checking for an update now..."
systemctl start claude-desktop-update.service
echo "Automatic updates are on. Log: journalctl -u claude-desktop-update"
