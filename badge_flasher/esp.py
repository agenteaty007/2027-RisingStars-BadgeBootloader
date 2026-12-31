"""Talk to the ESP32-S3 over its native USB port."""

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable

from serial.tools import list_ports

from . import FlasherError

ESPRESSIF_VID = 0x303A
ROM_PIDS = {0x1001, 0x0009}  # ESP32-S3 USB-Serial/JTAG and USB-OTG download modes


def serial_ports() -> set[tuple[str, int | None, int | None]]:
    return {(port.device, port.vid, port.pid) for port in list_ports.comports()}


def rom_ports() -> list[str]:
    return sorted(
        device for device, vid, pid in serial_ports() if vid == ESPRESSIF_VID and pid in ROM_PIDS
    )


class WrongBoard(FlasherError):
    """Retrying cannot help: the connected chip is not a badge."""


def _esptool(port: str, log: Callable[[str], None], *args: str) -> str:
    command = [
        sys.executable, "-m", "esptool", "--chip", "esp32s3", "--port", port,
        "--after", "no-reset", *args,
    ]
    environment = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", NO_COLOR="1")
    output = []
    try:
        with subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as process:
            for line in process.stdout:
                if line.strip():
                    output.append(line)
                    log(line.rstrip())
    except OSError as exc:
        raise FlasherError(f"Could not run esptool: {exc}") from exc
    if process.returncode:
        message = "Flashing failed. " + (output[-1].strip() if output else "")
        if sys.platform.startswith("linux") and "ermission" in "".join(output):
            message += "\nAdd yourself to the 'dialout' (or 'uucp') group, then log in again."
        raise FlasherError(message)
    return "".join(output)


def flash(port: str, image: Path, log: Callable[[str], None]) -> None:
    info = _esptool(port, log, "flash-id")
    size = re.search(r"Detected flash size:\s*(\S+)", info)
    if not size or size.group(1) != "16MB":
        found = size.group(1) if size else "unknown"
        raise WrongBoard(f"This is not a 16 MB badge (flash size: {found}). Nothing was erased.")
    _esptool(port, log, "--baud", "921600", "write-flash", "--erase-all", "0x0", str(image))
