#!/usr/bin/env bash
# Install the newest built RPM in a clean Fedora container and check it.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
rpm="$(find "$here/out" -name 'claude-desktop-*.rpm' -printf '%f\n' 2>/dev/null | sort -V | tail -n 1)"
[ -n "$rpm" ] || { echo "error: build the RPM first" >&2; exit 1; }
release="$(sed -n 's/.*\.fc\([0-9]*\)\..*/\1/p' <<<"$rpm")"

podman run --rm -i --shm-size=1g -v "$here:/work:ro,z" "registry.fedoraproject.org/fedora:${release:-latest}" \
  bash -s -- "$rpm" <<'INNER'
set -uo pipefail
rpm="/work/out/$1"; version="$(rpm -qp --qf '%{VERSION}' "$rpm")"; fail=0
check() { local name="$1"; shift; if "$@"; then echo "PASS  $name"; else echo "FAIL  $name"; fail=1; fi; }

dnf -q -y install binutils xz tar diffutils findutils procps-ng xorg-x11-server-Xvfb dbus-daemon >/dev/null 2>&1
check "installs with Fedora dependencies" bash -c "dnf -q -y install '$rpm' >/tmp/dnf.log 2>&1 || { tail -20 /tmp/dnf.log; false; }"
check "rpm -V finds no changes" rpm -V claude-desktop

deb="$(find /work/cache -name "claude-desktop_${version}_*.deb" | head -n 1)"
mkdir /tmp/deb && ar p "$deb" data.tar.xz | tar -xJf - -C /tmp/deb
check "app files are identical to the .deb" diff -r --no-dereference /tmp/deb/usr/lib/claude-desktop /usr/lib/claude-desktop
check "sandbox helper is setuid root" [ "$(stat -c '%a %U' /usr/lib/claude-desktop/chrome-sandbox)" = "4755 root" ]

missing() { find /usr/lib/claude-desktop -type f -exec sh -c 'head -c4 "$1" | grep -q ELF && LD_LIBRARY_PATH=/usr/lib/claude-desktop ldd "$1" 2>/dev/null | grep "not found"' _ {} \; ; }
check "no missing libraries" [ -z "$(missing)" ]
for f in /usr/bin/qemu-system-x86_64 /usr/share/OVMF/OVMF_CODE.fd /usr/libexec/virtiofsd; do
  [ "$(uname -m)" = x86_64 ] && check "Cowork dependency $f" [ -e "$f" ]
done
check "MIME type registered" grep -q 'anthropic.mcpb' /usr/share/mime/globs2

# Containers block Chromium's sandbox, so it is off here only.
useradd -m tester
runuser -u tester -- dbus-run-session -- xvfb-run -a timeout 30 claude-desktop --no-sandbox --disable-gpu >/tmp/app.log 2>&1 &
sleep 20
check "app still running after 20 seconds" pgrep -u tester -f 'claude-desktop.*--type=renderer' -c
wait
echo "----- app log"; tail -n 15 /tmp/app.log; echo "-----"

dnf -q -y remove claude-desktop >/dev/null 2>&1
check "uninstall leaves nothing behind" [ -z "$(find /usr /etc -iname '*claude*' -not -path '/usr/share/doc/*' 2>/dev/null)" ]
exit $fail
INNER
