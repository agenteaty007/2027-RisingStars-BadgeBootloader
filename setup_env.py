"""One-time setup (needs internet). Afterwards the flasher works offline."""

import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is required.")
        return 1
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print("Tkinter is missing. Install it, then run setup again:\n"
              "  Ubuntu/Debian: sudo apt install python3-tk\n"
              "  Fedora:        sudo dnf install python3-tkinter\n"
              "  Homebrew:      brew install python-tk")
        return 1

    environment = ROOT / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    try:
        venv.create(environment, with_pip=True)
        subprocess.check_call([python, "-m", "pip", "install", "-r", ROOT / "requirements.txt"])
        subprocess.check_call([python, "-m", "esptool", "version"])
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"\nSetup failed: {exc}\nCheck your internet connection and run setup again.")
        return 1

    print("\nSetup complete. You can now use the flasher without internet.")
    if sys.platform.startswith("linux"):
        print("Linux: to access the badge's port, run this once, then log out and in:\n"
              "  sudo usermod -aG dialout $USER     (Arch: use the uucp group)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
