#!/usr/bin/env bash
set -euo pipefail
version="$1"
base="$PWD"
mkdir -p release
tar -C dist -czf "release/Montagez-$version-Linux-x86_64.tar.gz" Montagez
# Debian package
root="$(mktemp -d)"
mkdir -p "$root/DEBIAN" "$root/opt/montagez" "$root/usr/bin" "$root/usr/share/applications" "$root/usr/share/icons/hicolor/scalable/apps"
cp -a dist/Montagez/. "$root/opt/montagez/"
ln -s /opt/montagez/Montagez "$root/usr/bin/Montagez"
cp packaging/montagez.desktop "$root/usr/share/applications/"
cp packaging/montagez.svg "$root/usr/share/icons/hicolor/scalable/apps/"
cat > "$root/DEBIAN/control" <<EOF
Package: montagez
Version: $version
Architecture: amd64
Maintainer: Montagez <https://github.com/img2vid/montagez>
Depends: libc6 (>= 2.35), ffmpeg, git, libx11-6, libxext6, libxrender1, libxft2
Section: video
Priority: optional
Description: Turn audio into beautiful videos automatically
 Montagez arranges images and video clips to match your audio.
EOF
dpkg-deb --root-owner-group --build "$root" "release/Montagez-$version-Linux-amd64.deb"
# RPM package
rpmdir="$(mktemp -d)"
mkdir -p "$rpmdir"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
cat > "$rpmdir/SPECS/montagez.spec" <<EOF
Name: montagez
Version: $version
Release: 1
Summary: Turn audio into beautiful videos automatically
License: See upstream and bundled notices
URL: https://github.com/img2vid/montagez
BuildArch: x86_64
AutoReqProv: no
Requires: glibc >= 2.35, git, ffmpeg, libX11, libXext, libXrender, libXft
%global __os_install_post %{nil}
%description
Automatically arrange images and video clips to fit your audio.
%install
mkdir -p %{buildroot}/opt/montagez %{buildroot}/usr/bin %{buildroot}/usr/share/applications %{buildroot}/usr/share/icons/hicolor/scalable/apps
cp -a "$base/dist/Montagez/." %{buildroot}/opt/montagez/
ln -s /opt/montagez/Montagez %{buildroot}/usr/bin/Montagez
cp "$base/packaging/montagez.desktop" %{buildroot}/usr/share/applications/
cp "$base/packaging/montagez.svg" %{buildroot}/usr/share/icons/hicolor/scalable/apps/
%files
/opt/montagez
/usr/bin/Montagez
/usr/share/applications/montagez.desktop
/usr/share/icons/hicolor/scalable/apps/montagez.svg
EOF
rpmbuild --define "_topdir $rpmdir" -bb "$rpmdir/SPECS/montagez.spec"
cp "$rpmdir"/RPMS/x86_64/*.rpm "release/Montagez-$version-Linux-x86_64.rpm"
# AppImage
mkdir -p AppDir/usr/lib/montagez
cp -a dist/Montagez/. AppDir/usr/lib/montagez/
cp packaging/montagez.desktop packaging/montagez.svg AppDir/
cp packaging/montagez.svg AppDir/.DirIcon
cat > AppDir/AppRun <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/montagez/Montagez" "$@"
EOF
chmod +x AppDir/AppRun
curl --fail --location --retry 3 -o appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x appimagetool
./appimagetool --appimage-extract >/dev/null
ARCH=x86_64 ./squashfs-root/AppRun --no-appstream AppDir "release/Montagez-$version-Linux-x86_64.AppImage"
dpkg-deb --info release/*.deb
rpm -qpl release/*.rpm > /dev/null
tar -tzf release/*.tar.gz > /dev/null
