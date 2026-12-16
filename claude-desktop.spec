# Repackages Anthropic's official Claude Desktop .deb for Fedora.
# The application files are installed byte-for-byte as Anthropic ships them.
# Use build.sh, which verifies the .deb and passes upstream_version and deb_arch.

%{!?upstream_version: %{error:upstream_version is not set; run build.sh}}
%{!?deb_arch: %{error:deb_arch is not set; run build.sh}}

# Prebuilt binaries: do not strip, rewrite or index them.
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none
%global _binary_payload w6T0.zstdio

# The app's private libraries must not satisfy, or be required from, the system.
%global appdir /usr/lib/claude-desktop
%global __provides_exclude_from ^%{appdir}/.*$
%global __requires_exclude ^(libffmpeg\\.so|libvk_swiftshader\\.so|libvulkan\\.so\\.1).*$

Name:           claude-desktop
Version:        %{upstream_version}
Release:        1%{?dist}
Summary:        Claude desktop app, repackaged from the official Debian build
License:        LicenseRef-Proprietary
URL:            https://claude.ai
Source0:        claude-desktop_%{upstream_version}_%{deb_arch}.deb
# Never let a source package carry the proprietary payload.
NoSource:       0
ExclusiveArch:  x86_64 aarch64

BuildRequires:  binutils
BuildRequires:  desktop-file-utils
BuildRequires:  tar
BuildRequires:  xz

# Most library dependencies are detected from the binaries. These are loaded
# at run time, or are programs, so RPM cannot detect them.
Requires:       gtk3
Requires:       hicolor-icon-theme
Requires:       libnotify
Requires:       libsecret
Requires:       shared-mime-info
Requires:       xdg-desktop-portal
Requires:       xdg-utils

Recommends:     bubblewrap
Recommends:     ca-certificates
Recommends:     libayatana-appindicator-gtk3
Recommends:     openssh-clients
Recommends:     socat
# Cowork runs its workspace in a local virtual machine.
Recommends:     virtiofsd
%ifarch x86_64
Recommends:     edk2-ovmf
Recommends:     qemu-system-x86-core
%endif
%ifarch aarch64
Recommends:     edk2-aarch64
Recommends:     qemu-system-aarch64-core
%endif

%description
Claude desktop app for chat, Cowork and Claude Code.

This is an unofficial Fedora package built locally from Anthropic's official
Debian package. Anthropic does not support it.

%prep
%setup -q -c -T
ar p %{SOURCE0} data.tar.xz | tar -xJf - --no-same-owner

%build

%install
cp -a usr %{buildroot}/
rm -rf %{buildroot}/usr/share/lintian

# The Debian package copies these into place from its post-install script.
# Shipping them as files lets RPM own, verify and remove them.
res=%{buildroot}%{appdir}/resources
install -Dpm0644 "$res/linux-mime/com.anthropic.Claude.xml" \
  %{buildroot}%{_datadir}/mime/packages/com.anthropic.Claude.xml
install -Dpm0644 "$res/gnome-search-provider/com.anthropic.Claude.search-provider.ini" \
  %{buildroot}%{_datadir}/gnome-shell/search-providers/com.anthropic.Claude.search-provider.ini
install -Dpm0644 "$res/gnome-search-provider/com.anthropic.Claude.SearchProvider.service" \
  %{buildroot}%{_datadir}/dbus-1/services/com.anthropic.Claude.SearchProvider.service

# Some builds include a terminal launcher.
if [ -x "$res/bin/ccd" ]; then
  ln -s ../lib/claude-desktop/resources/bin/ccd %{buildroot}%{_bindir}/ccd
fi

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.anthropic.Claude.desktop

%files
%{_bindir}/*
%dir %{appdir}
%{appdir}/*
# Chromium's fallback sandbox helper, setuid root as in the Debian package.
%attr(4755,root,root) %{appdir}/chrome-sandbox
%{_datadir}/applications/com.anthropic.Claude.desktop
%{_datadir}/dbus-1/services/com.anthropic.Claude.SearchProvider.service
%dir %{_datadir}/gnome-shell
%dir %{_datadir}/gnome-shell/search-providers
%{_datadir}/gnome-shell/search-providers/com.anthropic.Claude.search-provider.ini
%{_datadir}/icons/hicolor/*/apps/*
%{_datadir}/mime/packages/com.anthropic.Claude.xml
%{_datadir}/pixmaps/claude-desktop.png
%doc %{_datadir}/doc/claude-desktop
