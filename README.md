# Montagez

**Turn your audio into beautiful videos — without editing every clip by hand.**

Have a podcast, audiobook, narration, song or voice recording? Add your favorite images and video clips, choose a style, and let Montagez arrange them into a video that fits your audio. Spend less time editing and more time creating.

[**Download Montagez for Windows or Linux**](https://github.com/img2vid/montagez/releases/latest)

## What you can create

- YouTube videos, narrated stories, video podcasts and audiobooks.
- Music montages, photo slideshows, reels and short-form videos.
- Multiple videos in one go, without manually placing every clip.
- Landscape, vertical or square videos for different platforms.

## Easy to use

1. Install or extract Montagez and open it.
2. In **Engine & setup**, install the original mov3 engine once.
3. Add your audio and a folder containing images or videos.
4. Choose your video size, clip length, effects and output folder.
5. Click **Render queue**. Your finished MP4 will be saved locally.

You can work offline after setup, save projects, reorder jobs, monitor progress, and cancel a render whenever you need to.

## Download options

| Platform | Download |
|---|---|
| Windows 10/11 (64-bit Intel/AMD) | Setup EXE or portable ZIP |
| Ubuntu, Debian, Mint (64-bit Intel/AMD) | DEB |
| Fedora, openSUSE and compatible systems (64-bit Intel/AMD) | RPM |
| Other modern 64-bit Linux distributions | AppImage or portable tar.gz |
| Flatpak-enabled Linux (64-bit Intel/AMD) | Flatpak bundle |

Choose a file from [Releases](https://github.com/img2vid/montagez/releases). If no release is listed yet, check [Actions](https://github.com/img2vid/montagez/actions) for build progress.

### One-time requirements

Packaged editions include Python and the graphical interface. Install FFmpeg (with ffprobe and the libx264 encoder) and Git on your system before using Montagez. The app downloads the pinned mov3 engine on first setup; no uploads or cloud rendering are involved.

- Windows: install Git for Windows and an FFmpeg build with libx264, ensure both are on PATH, then restart Montagez. For example, using Windows Package Manager: `winget install --id Git.Git -e` and `winget install --id Gyan.FFmpeg -e`.
- Debian/Ubuntu/Mint: `sudo apt install ffmpeg git`. Install the DEB using `sudo apt install ./Montagez-*.deb`.
- Fedora: install Git and a full FFmpeg build with libx264 (for example, via RPM Fusion where available), then install the RPM using your package manager. openSUSE users may need their multimedia repository.
- Arch: `sudo pacman -S ffmpeg git`. For the AppImage, make it executable and double-click it. If FUSE is unavailable, use `--appimage-extract-and-run` or the portable tar.gz.
- Flatpak: add the Flathub remote and install the Freedesktop 24.08 runtime if prompted. Install the downloaded bundle with `flatpak install --user ./Montagez-*.flatpak`. This edition uses host Git and FFmpeg through flatpak-spawn and has host filesystem access; it is **not a security sandbox**. Host tools must be installed first.

The Linux binary builds target glibc 2.35 or newer; very old Linux releases, musl-based distributions, ARM and 32-bit systems are not covered by these binary packages. Source installation is an option on other supported Python/Tk/FFmpeg platforms.

## Run from source

Linux: install Python 3.10+, Tkinter, venv, FFmpeg/ffprobe and Git, then run `sh start-linux.sh`.

Windows: install Python 3.10+ (with Tk), FFmpeg/ffprobe and Git, then double-click `start-windows.bat`.

## Designed for everyday computers

Montagez uses CPU rendering by default, so a powerful graphics card is not required. Optional hardware encoding is available on compatible devices. If hardware encoding fails, the app retries with CPU encoding. Long montages may use simple cuts instead of complex transitions to reduce resource usage.

## Credits

Built around the original [mov3 engine by RanaAhmadGulabi](https://github.com/RanaAhmadGulabi/mov3), pinned to commit `9b7cfb376288334d8b09ee9a004aa3e700617492`. Montagez distributes its own GUI and adapter; the upstream engine is downloaded separately because the upstream README mentions MIT but the linked LICENSE file is missing.

Automatic captions and karaoke are not implemented in the upstream engine. The new release workflow builds and tests x86-64 packages; see Actions for the actual result of each build.
