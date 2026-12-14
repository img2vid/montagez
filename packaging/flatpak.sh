#!/usr/bin/env bash
set -euo pipefail
version="$1"
mkdir -p flatpak-src/payload release
cp -a dist/Montagez/. flatpak-src/payload/
cp packaging/montagez.desktop flatpak-src/io.github.img2vid.montagez.desktop
sed -i 's/^Exec=.*/Exec=montagez/;s/^Icon=.*/Icon=io.github.img2vid.montagez/' flatpak-src/io.github.img2vid.montagez.desktop
cp packaging/montagez.svg flatpak-src/io.github.img2vid.montagez.svg
cat > flatpak-src/montagez <<'EOF'
#!/bin/sh
# Host FFmpeg/Git need host-visible temporary files.
export TMPDIR="$XDG_CACHE_HOME/montagez-tmp"
mkdir -p "$TMPDIR"
exec /app/lib/montagez/Montagez "$@"
EOF
for tool in ffmpeg ffprobe git xdg-open; do
  printf '#!/bin/sh\nexec env -u LD_LIBRARY_PATH flatpak-spawn --host %s "$@"\n' "$tool" > "flatpak-src/$tool"
done
cat > io.github.img2vid.montagez.json <<'EOF'
{
  "app-id": "io.github.img2vid.montagez",
  "runtime": "org.freedesktop.Platform",
  "runtime-version": "24.08",
  "sdk": "org.freedesktop.Sdk",
  "command": "montagez",
  "finish-args": ["--share=ipc","--share=network","--socket=x11","--filesystem=host","--talk-name=org.freedesktop.Flatpak"],
  "modules": [
    {
      "name": "montagez",
      "buildsystem": "simple",
      "build-commands": [
        "mkdir -p /app/lib/montagez",
        "cp -a payload/. /app/lib/montagez/",
        "install -Dm755 montagez /app/bin/montagez",
        "install -Dm755 ffmpeg /app/bin/ffmpeg",
        "install -Dm755 ffprobe /app/bin/ffprobe",
        "install -Dm755 git /app/bin/git",
        "install -Dm755 xdg-open /app/bin/xdg-open",
        "install -Dm644 io.github.img2vid.montagez.desktop /app/share/applications/io.github.img2vid.montagez.desktop",
        "install -Dm644 io.github.img2vid.montagez.svg /app/share/icons/hicolor/scalable/apps/io.github.img2vid.montagez.svg"
      ],
      "sources": [{"type":"dir","path":"flatpak-src"}]
    }
  ]
}
EOF
flatpak remote-add --user --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y --noninteractive flathub org.freedesktop.Platform//24.08 org.freedesktop.Sdk//24.08
flatpak-builder --user --force-clean --disable-rofiles-fuse --repo=flatpak-repo flatpak-build io.github.img2vid.montagez.json
flatpak build-bundle --runtime-repo=https://flathub.org/repo/flathub.flatpakrepo flatpak-repo "release/Montagez-$version-Linux-x86_64.flatpak" io.github.img2vid.montagez
