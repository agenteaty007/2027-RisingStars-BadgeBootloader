import configparser
import os
from pathlib import Path

from . import FlasherError

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config.ini"


def code_folder(config_file: Path = CONFIG_FILE) -> Path:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with config_file.open(encoding="utf-8-sig") as stream:
            parser.read_file(stream)
        value = parser.get("badge", "code_folder").strip().strip("\"'")
    except (OSError, UnicodeError, configparser.Error) as exc:
        raise FlasherError(f"Could not read {config_file}: {exc}") from exc
    if not value:
        raise FlasherError(f"code_folder is empty in {config_file}.")
    folder = Path(os.path.expandvars(value)).expanduser()
    if not folder.is_absolute():
        folder = config_file.parent / folder
    folder = folder.resolve()
    if not folder.is_dir():
        raise FlasherError(f"The code folder does not exist: {folder}\nFix code_folder in {config_file}.")
    return folder
