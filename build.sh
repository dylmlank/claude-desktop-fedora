#!/usr/bin/env bash
# Download Anthropic's official Claude Desktop .deb, verify it, and build a
# Fedora RPM from it. Run as a normal user; nothing is installed.
set -euo pipefail

readonly BASE_URL="https://downloads.claude.ai/claude-desktop"
readonly REPO_URL="$BASE_URL/apt/stable"
# Published at https://code.claude.com/docs/en/desktop-linux
readonly KEY_FPR="31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE"

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly here
readonly cache="$here/cache"
readonly out="$here/out"

usage() {
  cat <<USAGE
Usage: ./build.sh [--container | --check | --download-only] [--version X.Y.Z]

  (no option)       Build with the local rpmbuild
  --container       Build in a temporary Fedora container (needs podman)
  --check           Compare the installed version with the latest one
  --download-only   Download and verify the .deb, then stop
  --version X.Y.Z   Use a specific version instead of the latest
USAGE
}

die() { echo "error: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null || die "$1 is missing. Install it with: sudo dnf install $2"; }
fetch() { curl --proto '=https' --tlsv1.2 -fsSL --retry 3 -o "$2" "$1"; }

mode=build
want=""
while [ $# -gt 0 ]; do
  case "$1" in
    --container) mode=container ;;
    --check) mode=check ;;
    --download-only) mode=download ;;
    --version) [ $# -ge 2 ] || die "--version needs a value"; want="$2"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

[ "$(id -u)" -ne 0 ] || [ -n "${IN_BUILD_CONTAINER:-}" ] || die "run this as a normal user, not root"

case "$(uname -m)" in
  x86_64) deb_arch=amd64 ;;
  aarch64) deb_arch=arm64 ;;
  *) die "unsupported architecture: $(uname -m)" ;;
esac

if [ "$mode" = container ]; then
  need podman podman
  # shellcheck disable=SC1091
  release="$(. /etc/os-release && [ "${ID:-}" = fedora ] && echo "$VERSION_ID" || echo latest)"
  args=()
  [ -z "$want" ] || args=(--version "$want")
  exec podman run --rm -v "$here:/work:Z" -w /work -e IN_BUILD_CONTAINER=1 \
    "registry.fedoraproject.org/fedora:$release" bash -c '
      dnf -q -y install rpm-build binutils desktop-file-utils tar xz gnupg2 curl gawk >/dev/null
      exec ./build.sh "$@"' build "${args[@]}"
fi

need curl curl
need gpg gnupg2
[ "$mode" != build ] || need rpmbuild "rpm-build desktop-file-utils"

tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
mkdir -m 700 "$tmp/gnupg"
mkdir -p "$cache" "$out"
gpg_() { gpg --homedir "$tmp/gnupg" --batch --no-autostart "$@"; }

# 1. The signing key must be exactly the one Anthropic documents.
fetch "$BASE_URL/key.asc" "$tmp/key.asc"
fprs="$(gpg_ --show-keys --with-colons "$tmp/key.asc" 2>/dev/null | awk -F: '$1 == "fpr" {print $10}')"
[ "$fprs" = "$KEY_FPR" ] || die "unexpected signing key: ${fprs:-none}"
gpg_ --quiet --import "$tmp/key.asc" 2>/dev/null

# 2. That key must have signed the repository's Release file.
fetch "$REPO_URL/dists/stable/Release" "$tmp/Release"
fetch "$REPO_URL/dists/stable/Release.gpg" "$tmp/Release.gpg"
gpg_ --status-fd 3 --verify "$tmp/Release.gpg" "$tmp/Release" 3>"$tmp/status" 2>/dev/null \
  || die "the repository signature is not valid"
awk -v k="$KEY_FPR" '$2 == "VALIDSIG" && $NF == k {ok = 1} END {exit !ok}' "$tmp/status" \
  || die "the repository is not signed by the expected key"

# An expired index could be an old one replayed to hide an update.
valid_until="$(sed -n 's/^Valid-Until: //p' "$tmp/Release")"
if [ -n "$valid_until" ] && [ "$(date -d "$valid_until" +%s)" -lt "$(date +%s)" ]; then
  die "the repository index expired on $valid_until"
fi

# 3. The signed Release file must vouch for the package index.
index="main/binary-$deb_arch/Packages"
fetch "$REPO_URL/dists/stable/$index" "$tmp/Packages"
index_sha="$(awk -v f="$index" '/^[^ ]/ {on = ($1 == "SHA256:")} on && $3 == f {print $1}' "$tmp/Release")"
[ -n "$index_sha" ] || die "the Release file has no SHA-256 for $index"
echo "$index_sha  $tmp/Packages" | sha256sum --quiet -c - || die "the package index does not match"

# 4. The index must vouch for the .deb.
list="$(awk 'BEGIN {RS = ""; FS = "\n"} {
  v = f = s = p = ""
  for (i = 1; i <= NF; i++) {
    if ($i ~ /^Package: /) p = substr($i, 10)
    if ($i ~ /^Version: /) v = substr($i, 10)
    if ($i ~ /^Filename: /) f = substr($i, 11)
    if ($i ~ /^SHA256: /) s = substr($i, 9)
  }
  if (p == "claude-desktop" && v ~ /^[0-9]+(\.[0-9]+)+$/) print v, f, s
}' "$tmp/Packages" | sort -V)"
[ -n "$list" ] || die "no usable versions in the package index"
if [ -n "$want" ]; then
  entry="$(awk -v v="$want" '$1 == v' <<<"$list")"
  [ -n "$entry" ] || die "version $want is not in the repository"
else
  entry="$(tail -n 1 <<<"$list")"
fi
read -r version path deb_sha <<<"$entry"

if [ "$mode" = check ]; then
  installed="$(rpm -q --qf '%{VERSION}' claude-desktop 2>/dev/null)" || installed="not installed"
  echo "installed: $installed"
  echo "latest:    $version"
  [ "$installed" = "$version" ]
  exit
fi

deb="$cache/claude-desktop_${version}_${deb_arch}.deb"
if ! echo "$deb_sha  $deb" | sha256sum --status -c - 2>/dev/null; then
  echo "Downloading Claude Desktop $version ($deb_arch)"
  fetch "$REPO_URL/$path" "$deb.part"
  echo "$deb_sha  $deb.part" | sha256sum --quiet -c - || { rm -f -- "$deb.part"; die "the .deb does not match"; }
  mv -- "$deb.part" "$deb"
fi
echo "Verified: $deb"
[ "$mode" = build ] || exit 0

echo "Building the RPM"
rpmbuild -bb --quiet \
  --define "_topdir $tmp/rpmbuild" \
  --define "_sourcedir $cache" \
  --define "_rpmdir $out" \
  --define "_build_name_fmt %%{NAME}-%%{VERSION}-%%{RELEASE}.%%{ARCH}.rpm" \
  --define "upstream_version $version" \
  --define "deb_arch $deb_arch" \
  "$here/claude-desktop.spec"

echo
echo "Built:"
ls -1 "$out/claude-desktop-$version-"*.rpm
echo "Install it with: sudo dnf install ./out/claude-desktop-$version-*.rpm"
