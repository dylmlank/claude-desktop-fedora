#!/usr/bin/env bash
# Add computer use to Claude on KDE Plasma (Wayland). Run as your normal user.
#   ./computer-use/install.sh            install
#   ./computer-use/install.sh --remove   uninstall
set -euo pipefail

[ "$(id -u)" -ne 0 ] || { echo "run this as your normal user, not with sudo" >&2; exit 1; }
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
dest="$HOME/.claude/skills/desktop-control"
name=desktop-control

if [ "${1:-}" = --remove ]; then
  [ ! -f "$dest/ctl.py" ] || python3 -I "$dest/ctl.py" stop >/dev/null 2>&1 || true
  command -v claude >/dev/null && claude mcp remove --scope user "$name" >/dev/null 2>&1 || true
  rm -rf "$dest"
  echo "Computer use removed."
  exit 0
fi

case "${XDG_CURRENT_DESKTOP:-}" in
  *KDE*) ;;
  *)
    echo "Computer use needs KDE Plasma 6 on Wayland, so nothing was installed." >&2
    echo "See 'GNOME and other desktops' in README.md for your options." >&2
    exit 1
    ;;
esac

missing=()
command -v spectacle >/dev/null || missing+=(spectacle)
command -v kdialog >/dev/null || missing+=(kdialog)
command -v wl-copy >/dev/null || missing+=(wl-clipboard)
command -v magick >/dev/null || missing+=(ImageMagick)
command -v localectl >/dev/null || missing+=(systemd)
python3 -I -c 'import gi' 2>/dev/null || missing+=(python3-gobject)
python3 -I -c 'import gi; gi.require_version("Atspi", "2.0")' 2>/dev/null || missing+=(at-spi2-core)
if [ ${#missing[@]} -gt 0 ]; then
  echo "Missing packages. Install them, then run this again:" >&2
  echo "  sudo dnf install ${missing[*]}" >&2
  exit 1
fi

install -d "$dest/tests"
install -m 644 "$here"/{ctl.py,mcp_server.py,SKILL.md} "$dest/"
install -m 644 "$here"/tests/*.py "$dest/tests/"

if command -v claude >/dev/null; then
  claude mcp remove --scope user "$name" >/dev/null 2>&1 || true
  claude mcp add --scope user "$name" -- python3 -I "$dest/mcp_server.py"
else
  echo "The 'claude' command was not found, so only the skill was installed."
  echo "To add the tools too, register an MCP server that runs:"
  echo "  python3 -I $dest/mcp_server.py"
fi
echo "Done. Start a new Claude session and ask it to use desktop control."
