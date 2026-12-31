"""The per-badge steps. Each one is detected automatically."""

import os
import threading
import time
from pathlib import Path
from typing import Callable

from . import FlasherError, code_copy, config, drives, esp, firmware

HINT_AFTER = 45.0
FLASH_ATTEMPTS = 3
ENTER_FLASH_MODE = (
    "1. Hold the BOOT button.\n2. While holding it, plug the badge into its native USB port.\n"
    "3. Press and release RESET.\n4. Release BOOT."
)
NOT_IN_FLASH_MODE = (
    "Not detected yet. Unplug and repeat the steps. Use the native USB port (not the "
    "serial/COM port) and a cable that carries data."
)


class Stopped(Exception):
    pass


class Restarted(Exception):
    pass


class Devices:
    rom_ports = staticmethod(esp.rom_ports)
    serial_ports = staticmethod(esp.serial_ports)
    flash = staticmethod(esp.flash)
    find_drives = staticmethod(drives.find)
    eject = staticmethod(drives.eject)


def _marker_contains(drive: Path, name: str, *texts: str) -> bool:
    content = (drive / name).read_text(encoding="utf-8", errors="replace")
    return all(text in content for text in texts)


class Flow:
    def __init__(self, ui, devices=Devices, load_code=None, verify=firmware.verify,
                 poll: float = 0.5, settle: float = 1.0, stable: float = 3.0):
        # ui needs step(title, text), hint(text), log(text), done(count, detail), error(text, retry)
        self.ui = ui
        self.devices = devices
        self.load_code = load_code or (lambda: code_copy.load(config.code_folder()))
        self.verify = verify
        self.poll = poll
        self.settle = settle
        self.stable = stable
        self.include_code = True
        self.completed = 0
        self.stop = threading.Event()
        self.restart = threading.Event()

    def _check(self) -> None:
        if self.stop.is_set():
            raise Stopped
        if self.restart.is_set():
            raise Restarted

    def _sleep(self, seconds: float) -> None:
        self.stop.wait(seconds)
        self._check()

    def _wait(self, probe: Callable, hint: str):
        """Poll until probe returns something; after a while show the hint but keep watching."""
        started = time.monotonic()
        hinted = False
        while True:
            self._check()
            try:
                result = probe()
            except OSError:
                result = None  # drives and ports can fail while they are appearing
            if result:
                self.ui.hint("")
                return result
            if not hinted and time.monotonic() - started >= HINT_AFTER:
                self.ui.hint(hint)
                hinted = True
            self._sleep(self.poll)

    def _new_drive(self, label: str, before: set[Path], marker: str, *texts: str):
        def probe():
            for drive in self.devices.find_drives(label):
                if drive not in before and _marker_contains(drive, marker, *texts):
                    return drive
            return None
        return probe

    def _rom_port(self):
        ports = self.devices.rom_ports()
        if len(ports) > 1:
            self.ui.hint("More than one board is in flash mode. Leave only one connected.")
            return None
        return ports[0] if ports else None

    def _stable_rom_port(self):
        """A port that stays put; pressing RESET makes it disappear and come back."""
        seen, since = None, 0.0

        def probe():
            nonlocal seen, since
            port = self._rom_port()
            if port != seen:
                seen, since = port, time.monotonic()
            return port if port and time.monotonic() - since >= self.stable else None
        return probe

    def _flash(self) -> None:
        for attempt in range(1, FLASH_ATTEMPTS + 1):
            port = self._wait(self._stable_rom_port(), NOT_IN_FLASH_MODE)
            self.ui.step("Installing the bootloader", "Erasing and writing. Do not unplug or press any buttons.")
            try:
                self.devices.flash(port, firmware.TINYUF2, self.ui.log)
                return
            except esp.WrongBoard:
                raise
            except FlasherError as exc:
                if attempt == FLASH_ATTEMPTS:
                    raise
                self.ui.log(f"{exc}\nTrying again ({attempt + 1} of {FLASH_ATTEMPTS})")
                self.ui.step("Connection lost: trying again", ENTER_FLASH_MODE)
                self._sleep(self.settle)

    def _copy_code(self, files: dict, drive: Path) -> tuple[set, str]:
        """Copy and eject. Returns the ports seen and what the operator should do next."""
        self._sleep(self.settle)
        code_copy.copy(files, drive, self.ui.log)
        ports = self.devices.serial_ports()
        return ports, self._eject(drive)

    def _eject(self, drive: Path) -> str:
        try:
            self.devices.eject(drive)
        except FlasherError as exc:
            self.ui.log(str(exc))
            return "Eject the CIRCUITPY drive yourself, then unplug this badge."
        return "Unplug this badge."

    def copy_code_only(self) -> None:
        """Add the default code to a badge that already runs CircuitPython, without erasing it."""
        files = self.load_code()
        self.ui.step(
            "Copy code: plug in the badge",
            "Plug the badge into its native USB port. Do not press any buttons.",
        )

        def probe():
            found = [
                drive for drive in self.devices.find_drives(firmware.CIRCUITPY_LABEL)
                if _marker_contains(drive, "boot_out.txt", f"Board ID:{firmware.CIRCUITPY_BOARD_ID}")
            ]
            if len(found) > 1:
                self.ui.hint("More than one badge is connected. Leave only one.")
                return None
            return found[0] if found else None

        drive = self._wait(
            probe,
            f"No badge with a {firmware.CIRCUITPY_LABEL} drive found. Unplug it and plug it in again. "
            "A new badge needs the full setup with Start.",
        )
        self.ui.step("Copying your code", "Do not unplug the badge.")
        _, finished = self._copy_code(files, drive)
        self.ui.done(self.completed, f"Code copied. {finished}")

    def run_badge(self) -> None:
        self.verify()
        ui, devices = self.ui, self.devices

        ui.step("Step 1 of 4: enter flash mode", ENTER_FLASH_MODE)
        self._wait(self._rom_port, NOT_IN_FLASH_MODE)
        # Read the choice now, so the checkbox can be changed while waiting for a badge.
        files = self.load_code() if self.include_code else None
        self._flash()
        self._check()

        before = set(devices.find_drives(firmware.TINYUF2_LABEL))
        ui.step("Step 2 of 4: restart the badge", "Press and release RESET once.\nDo NOT hold BOOT.")
        boot_drive = self._wait(
            self._new_drive(firmware.TINYUF2_LABEL, before, "INFO_UF2.TXT", firmware.TINYUF2_BOARD_ID),
            f"The {firmware.TINYUF2_LABEL} drive has not appeared. Press RESET once more without BOOT. "
            "If it still does not appear, click 'Start this badge over'.",
        )

        before = set(devices.find_drives(firmware.CIRCUITPY_LABEL))
        ports_before = devices.serial_ports()
        ui.step("Step 3 of 4: installing CircuitPython", "No buttons needed. The badge restarts by itself.")
        self._sleep(self.settle)
        image = firmware.CIRCUITPYTHON.read_bytes()
        try:
            with (boot_drive / firmware.CIRCUITPYTHON.name).open("wb") as stream:
                stream.write(image)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            # The badge may restart before the computer finishes closing the file.
            ui.log(f"The boot drive disconnected while copying: {exc}")
        drive = self._wait(
            self._new_drive(
                firmware.CIRCUITPY_LABEL, before, "boot_out.txt",
                f"CircuitPython {firmware.CIRCUITPYTHON_VERSION} ",
                f"Board ID:{firmware.CIRCUITPY_BOARD_ID}",
            ),
            f"The {firmware.CIRCUITPY_LABEL} drive has not appeared. Press RESET once (not twice). "
            "If it still does not appear, click 'Start this badge over'.",
        )

        if files is None:
            ports = devices.serial_ports()
            detail = f"Default code NOT copied. {self._eject(drive)}"
        else:
            ui.step("Step 4 of 4: copying your code", "Do not unplug the badge. This can take a few minutes.")
            ports, finished = self._copy_code(files, drive)
            detail = f"Code copied. {finished}"
        badge_ports = ports - ports_before

        self.completed += 1
        ui.done(self.completed, detail)
        self._wait(
            lambda: not (badge_ports & devices.serial_ports())
            and drive not in devices.find_drives(firmware.CIRCUITPY_LABEL),
            "Unplug the finished badge to continue with the next one.",
        )

    def run_session(self) -> None:
        while not self.stop.is_set():
            self.restart.clear()
            self.ui.hint("")
            try:
                try:
                    self.run_badge()
                except (FlasherError, OSError) as exc:
                    self.ui.error(str(exc), "Fix the problem, then click 'Start this badge over'.")
                    while True:
                        self._sleep(self.poll)
            except Restarted:
                continue
            except Stopped:
                break

    def run_code_only(self) -> None:
        try:
            self.copy_code_only()
        except (FlasherError, OSError) as exc:
            self.ui.error(str(exc), "Fix the problem, then click 'Copy code only' again.")
        except Stopped:
            pass
