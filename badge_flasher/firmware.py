import hashlib
from pathlib import Path

from . import FlasherError
from .config import ROOT

FOLDER = ROOT / "firmware"
TINYUF2 = FOLDER / "tinyuf2-yd_esp32_s3_n16r8-0.36.0-combined.bin"
CIRCUITPYTHON = FOLDER / "adafruit-circuitpython-yd_esp32_s3_n16r8-en_US-11.0.1.uf2"
CIRCUITPYTHON_VERSION = "11.0.1"

TINYUF2_LABEL = "YDESP32S3"
TINYUF2_BOARD_ID = "ESP32S3-N16R8"
CIRCUITPY_LABEL = "CIRCUITPY"
CIRCUITPY_BOARD_ID = "yd_esp32_s3_n16r8"


def verify(folder: Path = FOLDER, files: tuple[Path, ...] = (TINYUF2, CIRCUITPYTHON)) -> None:
    try:
        lines = (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        expected = {name: digest for digest, name in (line.split() for line in lines if line.strip())}
        for path in files:
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected.get(path.name):
                raise FlasherError(f"Firmware file is damaged or changed: {path}")
    except (OSError, ValueError) as exc:
        raise FlasherError(f"Could not check the firmware files: {exc}") from exc
