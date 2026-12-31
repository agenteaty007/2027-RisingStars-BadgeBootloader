"""Read the default code folder and copy it onto a CIRCUITPY drive."""

import os
import shutil
from pathlib import Path
from typing import Callable

from . import FlasherError

# Files the operating system or CircuitPython creates; they are not part of the badge code.
SKIPPED = {
    ".ds_store", ".fseventsd", ".metadata_never_index", ".spotlight-v100", ".trashes",
    ".trash-1000", ".git", "__pycache__", "boot_out.txt", "desktop.ini",
    "system volume information", "thumbs.db",
}


def _is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def load(source: Path) -> dict[Path, bytes]:
    """Read every file up front, so problems are found before a badge is erased."""
    files: dict[Path, bytes] = {}

    def visit(folder: Path) -> None:
        for item in sorted(folder.iterdir()):
            name = item.name.casefold()
            if name in SKIPPED or name.startswith("._"):
                continue
            if _is_link(item):
                raise FlasherError(f"The code folder cannot contain links: {item}")
            if item.is_dir():
                visit(item)
            else:
                files[item.relative_to(source)] = item.read_bytes()

    try:
        visit(source)
    except OSError as exc:
        raise FlasherError(f"Could not read the code folder: {exc}") from exc
    if Path("code.py") not in files:
        raise FlasherError(f"There is no code.py in {source}.")
    return files


def copy(files: dict[Path, bytes], drive: Path, log: Callable[[str], None]) -> None:
    needed = sum(len(data) for data in files.values())
    # code.py goes last: CircuitPython restarts it on changes, so its files must already be there.
    order = sorted(files, key=lambda name: (name == Path("code.py"), name.as_posix()))
    try:
        replaced = sum((drive / name).stat().st_size for name in files if (drive / name).is_file())
        free = shutil.disk_usage(drive).free + replaced
        if needed > free:
            raise FlasherError(f"The code needs {needed} bytes but the badge only has {free} free.")
        for name in order:
            log(f"Copying {name.as_posix()}")
            target = drive / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("wb") as stream:
                stream.write(files[name])
                stream.flush()
                os.fsync(stream.fileno())
        log("Checking the copied files")
        for name in order:
            if (drive / name).read_bytes() != files[name]:
                raise FlasherError(f"{name.as_posix()} did not copy correctly.")
    except OSError as exc:
        raise FlasherError(f"Could not copy the code to the badge: {exc}") from exc
