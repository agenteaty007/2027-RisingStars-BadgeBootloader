"""Put a Badge Flasher shortcut on the desktop. Run setup first."""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "Badge Flasher"


def command_file(root: Path) -> str:
    """macOS: a script Terminal runs when double-clicked."""
    return f"#!/bin/sh\ncd {shlex.quote(str(root))} && exec .venv/bin/python -m badge_flasher\n"


def desktop_entry(root: Path) -> str:
    """Linux: a .desktop launcher, escaped as the Desktop Entry Specification requires."""
    python = str(root / ".venv" / "bin" / "python")
    for character in ('\\', '"', '`', '$'):
        python = python.replace(character, "\\" + character)
    command = f'"{python}" -m badge_flasher'.replace("\\", "\\\\").replace("%", "%%")
    folder = str(root).replace("\\", "\\\\")
    return (
        "[Desktop Entry]\nType=Application\n"
        f"Name={NAME}\nExec={command}\nPath={folder}\nTerminal=false\n"
    )


def _windows(desktop: Path | None) -> Path:
    # Windows knows where the desktop really is, including when OneDrive has moved it.
    script = (
        "$ErrorActionPreference = 'Stop';"
        "$folder = $env:SHORTCUT_DESKTOP;"
        "if (-not $folder) { $folder = [Environment]::GetFolderPath('Desktop') };"
        "$path = Join-Path $folder ($env:SHORTCUT_NAME + '.lnk');"
        "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($path);"
        "$link.TargetPath = $env:SHORTCUT_TARGET;"
        "$link.Arguments = '-m badge_flasher';"
        "$link.WorkingDirectory = $env:SHORTCUT_ROOT;"
        "$link.Save();"
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8;"
        "Write-Output $path"
    )
    environment = dict(
        os.environ,
        SHORTCUT_DESKTOP=str(desktop or ""),
        SHORTCUT_NAME=NAME,
        # pythonw starts the window without a console behind it.
        SHORTCUT_TARGET=str(ROOT / ".venv" / "Scripts" / "pythonw.exe"),
        SHORTCUT_ROOT=str(ROOT),
    )
    output = subprocess.check_output(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        env=environment, encoding="utf-8",
    )
    return Path(output.strip())


def _linux_desktop() -> Path:
    if shutil.which("xdg-user-dir"):  # the folder name is translated on some systems
        return Path(subprocess.check_output(["xdg-user-dir", "DESKTOP"], text=True).strip())
    return Path.home() / "Desktop"


def create(desktop: Path | None = None) -> Path:
    if sys.platform == "win32":
        if desktop:
            desktop.mkdir(parents=True, exist_ok=True)
        return _windows(desktop)
    mac = sys.platform == "darwin"
    desktop = desktop or (Path.home() / "Desktop" if mac else _linux_desktop())
    desktop.mkdir(parents=True, exist_ok=True)
    path = desktop / (f"{NAME}.command" if mac else "badge-flasher.desktop")
    path.write_text(command_file(ROOT) if mac else desktop_entry(ROOT), encoding="utf-8")
    path.chmod(0o755)
    if not mac and shutil.which("gio"):
        # GNOME only launches desktop files that are marked as trusted.
        subprocess.run(["gio", "set", str(path), "metadata::trusted", "true"], capture_output=True)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, help="create the shortcut here instead of the desktop")
    arguments = parser.parse_args()
    python = ROOT / ".venv" / ("Scripts/pythonw.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        print("Run setup first, then create the shortcut.")
        return 1
    try:
        path = create(arguments.folder.resolve() if arguments.folder else None)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not create the shortcut: {exc}")
        return 1
    print(f"Created {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
