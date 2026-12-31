"""Find and eject the badge's USB drives on Windows, macOS and Linux."""

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import FlasherError


def _run(*args: str) -> str:
    try:
        return subprocess.check_output(args, stderr=subprocess.PIPE, text=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise FlasherError(f"Could not run {args[0]}: {exc}") from exc


def _find_windows(label: str) -> list[Path]:
    kernel = ctypes.windll.kernel32
    kernel.SetErrorMode(1)  # no "insert a disk" popups for empty card readers
    mask = kernel.GetLogicalDrives()
    found = []
    for index in range(26):
        if not mask & (1 << index):
            continue
        root = f"{chr(65 + index)}:\\"
        name = ctypes.create_unicode_buffer(256)
        if kernel.GetVolumeInformationW(root, name, len(name), None, None, None, None, 0):
            if name.value.upper() == label:
                found.append(Path(root))
    return found


def _find_macos(label: str) -> list[Path]:
    # A second drive with the same label is mounted as "<label> 1".
    return [
        path for path in Path("/Volumes").iterdir()
        if (path.name == label or path.name.startswith(label + " ")) and os.path.ismount(path)
    ]


def _find_linux(label: str) -> list[Path]:
    output = _run("lsblk", "--json", "--output", "NAME,LABEL,MOUNTPOINT")
    found = []
    pending = json.loads(output)["blockdevices"]
    while pending:
        item = pending.pop()
        pending += item.get("children") or []
        if item.get("label") != label:
            continue
        mount = item.get("mountpoint")
        if mount:
            found.append(Path(mount))
        elif shutil.which("udisksctl"):
            # Not every desktop mounts USB drives automatically; the next check sees the mount.
            subprocess.run(
                ["udisksctl", "mount", "--no-user-interaction", "-b", f"/dev/{item['name']}"],
                capture_output=True,
            )
    return found


def find(label: str) -> list[Path]:
    if sys.platform == "win32":
        return _find_windows(label)
    if sys.platform == "darwin":
        return _find_macos(label)
    return _find_linux(label)


def _eject_windows(root: Path) -> None:
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel.DeviceIoControl.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID,
    ]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW(f"\\\\.\\{root.drive}", 0xC0000000, 3, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        raise FlasherError(f"Could not open drive {root.drive} to eject it.")

    def control(code: int) -> bool:
        returned = wintypes.DWORD()
        return bool(kernel.DeviceIoControl(handle, code, None, 0, None, 0, ctypes.byref(returned), None))

    lock_volume, dismount_volume, eject_media = 0x00090018, 0x00090020, 0x002D4808
    try:
        # Locking fails while another program, such as Explorer, is still reading the drive.
        for _ in range(10):
            if control(lock_volume):
                break
            time.sleep(0.5)
        else:
            raise FlasherError(f"Drive {root.drive} is in use by another program.")
        if not control(dismount_volume) or not control(eject_media):
            raise FlasherError(f"Windows could not eject drive {root.drive}.")
    finally:
        kernel.CloseHandle(handle)


def eject(drive: Path) -> None:
    if sys.platform == "win32":
        _eject_windows(drive)
    elif sys.platform == "darwin":
        _run("diskutil", "eject", str(drive))
    else:
        device = _run("findmnt", "-no", "SOURCE", str(drive)).strip()
        _run("udisksctl", "unmount", "-b", device)
