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
2. In **Engine & setup**, click **Install engine and FFmpeg** once. Montagez downloads missing components automatically.
3. In **Media workspace**, click **Add audio files** and select your TTS narration. Select the narration job and click **Add videos / images** or **Add folder**. No special folder names are needed.
4. Drag individual videos up or down in the list, use the arrow buttons, or sort by filename. Select one clip to adjust start, end and speed in the inline editor, then click **Apply**. Preview a frame, replace clips, and check the source and fitted durations without leaving the workspace. Choose **fit** (default), **trim**, or **legacy** in the mode selector.
5. Click **Render queue**. Your finished MP4 will be saved locally.

The Listen and Open source buttons use your default media player; Preview frame displays a still image inside Montagez. Original media files are never changed. You can work offline after setup, save projects, reorder jobs, monitor progress, and cancel a render whenever you need to.

## Make your videos fit the narration

Montagez accepts MP4, MOV, MKV and other supported videos, as well as images. It naturally sorts filenames (1, 2, 10), or you can arrange the order manually. With sequential selection the list is followed exactly.

- **fit:** use every selected clip once, proportionally adjust their playback speeds to match the audio, and respect trim points. Your chosen speed is a relative weighting; the final speed is calculated to fit.
- **trim:** keep each chosen speed, cut the last clip to the required length, and repeat the list if necessary and allowed.
- **legacy:** retain mov3's short-clip planning and effects; per-clip trim/speed is not used in this mode.

The fit and trim modes use clean cuts, preserve aspect ratio with padding, mute original video audio, and add your narration unchanged. Default output is 1920×1080 H.264 (libx264), AAC audio, MP4 with fast-start metadata. Original files are not modified. Video duration is checked within frame rounding tolerance. Extremely short or long inputs may result in very high or low playback speeds.

## A comfortable editing workspace

Resizable window, scrollable pages, light and dark themes, blue selection highlights, compact toolbars, and a dedicated log tab. Render controls remain at the bottom. Choose YouTube HD, 720p low-end PC, 480p preview, Shorts, square or 4K presets. Edit menu includes undo/redo (up to 30 media edits), duplicate jobs, copy sequences, and select all clips. Split, duplicate, reverse, shuffle and bulk-adjust clip speeds. Export a sequential timeline to CSV and check missing files before rendering. Render all jobs, selected jobs or failed jobs from the Render menu.

For fit and trim modes, rotate, mirror or grayscale clips, choose padding/crop/stretch and padding color, set CPU thread count, AAC bitrate, volume, narration fades and optional loudness normalization. Changes are non-destructive. The default preserves narration timing and volume. Legacy mode retains the original engine and does not apply these additional clip/audio transforms.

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

Packaged editions include Python and the graphical interface. Open **Engine & setup → Install engine and FFmpeg**. Montagez checks for FFmpeg and ffprobe and performs a real H.264 CPU encoding test. If needed, it downloads FFmpeg with libx264 directly from [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds), verifies the SHA256 checksum, and installs it privately for your account. The original mov3 engine is also downloaded once. No Git, administrator privileges or manual PATH changes are required for this setup. Internet access is needed only for missing components. FFmpeg is separately downloaded, not redistributed in Montagez's installers.

- Windows: double-click the installer or extract the portable ZIP.
- Debian/Ubuntu/Mint: install with `sudo apt install ./Montagez-*.deb`.
- Fedora/openSUSE: install the RPM using your package manager.
- AppImage: make it executable and double-click it. If FUSE is unavailable, use `--appimage-extract-and-run` or the portable tar.gz.
- Flatpak: add Flathub and install the Freedesktop 24.08 runtime if prompted, then use `flatpak install --user ./Montagez-*.flatpak`. The app can use private FFmpeg or host FFmpeg if available. It has host filesystem access and is **not a security sandbox**.

The Linux binary builds target glibc 2.35 or newer; very old Linux releases, musl-based distributions, ARM and 32-bit systems are not covered by these binary packages. Source installation is an option on other supported Python/Tk/FFmpeg platforms.

## Run from source

Linux: install Python 3.10+, Tkinter and venv, then run `sh start-linux.sh`.

Windows: install Python 3.10+ (with Tk), then double-click `start-windows.bat`.

## Designed for everyday computers

Montagez uses CPU rendering by default, so a powerful graphics card is not required. Optional hardware encoding is available on compatible devices. If hardware encoding fails, the app retries with CPU encoding. Long montages may use simple cuts instead of complex transitions to reduce resource usage.

## Credits

Built around the original [mov3 engine by RanaAhmadGulabi](https://github.com/RanaAhmadGulabi/mov3), pinned to commit `9b7cfb376288334d8b09ee9a004aa3e700617492`. Montagez distributes its own GUI and adapter; the upstream engine is downloaded separately because the upstream README mentions MIT but the linked LICENSE file is missing.

Automatic captions and karaoke are not implemented in the upstream engine. The new release workflow builds and tests x86-64 packages; see Actions for the actual result of each build.
