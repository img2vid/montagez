# Montagez (OpenMukti Montage Studio)

A graphical desktop frontend for [mov3 by RanaAhmadGulabi](https://github.com/RanaAhmadGulabi/mov3), using its original engine at commit `9b7cfb376288334d8b09ee9a004aa3e700617492` for media selection, duration planning, motion effects, encoding and concatenation.

## Installation

Linux: install Python 3.10+, Tkinter, venv, FFmpeg/ffprobe with libx264, and Git. On Debian/Ubuntu: `sudo apt install python3 python3-tk python3-venv ffmpeg git`. On Fedora install equivalent packages using dnf; on Arch use pacman. Run `sh start-linux.sh` from the extracted repository.

Windows 10/11: install Python 3.10+ with Tk, Git for Windows, and FFmpeg/ffprobe with libx264 on PATH. Double-click `start-windows.bat`.

## First run

Open Engine & setup and install the pinned mov3 engine (or choose an existing checkout). Add audio and media folders to the queue, choose output and render settings, then render. The app operates offline after installation. CPU encoding is the default. Hardware encoding failures retry using CPU. Projects can be saved and loaded. Output is MP4 with optional JSON reports. Long transition chains use cuts to limit resource usage; the adapter preserves the source narration duration.

## Attribution and licensing

The original README names MIT but includes placeholder language and the linked LICENSE file is missing at the pinned revision. This repository distributes only newly authored frontend and adapter code; the original engine is obtained directly from its upstream repository. Confirm upstream licensing before redistributing its source or binaries containing it.

## Limitations

Source-based desktop application; no standalone installers yet. Windows and every Linux distribution have not been validated. Upstream's planned transcription, karaoke captions and real-time timeline preview are not implemented. Not every upstream documented TOML field is implemented by its engine.
