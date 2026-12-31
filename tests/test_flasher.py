import shlex
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import create_shortcut
from badge_flasher import FlasherError, code_copy, config, esp, firmware
from badge_flasher.flow import Flow


def write(folder: Path, name: str, text: str = "x") -> None:
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)


class TempTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()


class ConfigAndCopyTests(TempTest):
    def test_relative_quoted_path_starts_at_config_file(self):
        write(self.root, "my code/code.py")
        write(self.root, "config.ini", '[badge]\ncode_folder = "my code"\n')
        self.assertEqual(config.code_folder(self.root / "config.ini"), self.root / "my code")

    def test_missing_folder_is_reported(self):
        write(self.root, "config.ini", "[badge]\ncode_folder = nope\n")
        with self.assertRaisesRegex(FlasherError, "does not exist"):
            config.code_folder(self.root / "config.ini")

    def test_copy_skips_system_files_and_writes_code_last(self):
        source, drive = self.root / "source", self.root / "drive"
        for name in ("code.py", "lib/a.mpy", "sd/placeholder.txt", "boot_out.txt",
                     ".Trashes", ".fseventsd/no_log", "._code.py"):
            write(source, name, name)
        write(drive, "boot_out.txt", "from the badge")
        log = []
        code_copy.copy(code_copy.load(source), drive, log.append)
        self.assertEqual(
            log[:-1], ["Copying lib/a.mpy", "Copying sd/placeholder.txt", "Copying code.py"]
        )
        self.assertEqual((drive / "boot_out.txt").read_text(), "from the badge")
        self.assertFalse((drive / ".Trashes").exists())

    def test_folder_without_code_is_rejected(self):
        with self.assertRaisesRegex(FlasherError, "no code.py"):
            code_copy.load(self.root)

    def test_changed_firmware_is_rejected(self):
        write(self.root, "a.bin", "changed")
        write(self.root, "SHA256SUMS", "0" * 64 + "  a.bin\n")
        with self.assertRaisesRegex(FlasherError, "damaged"):
            firmware.verify(self.root, (self.root / "a.bin",))

    def test_wrong_flash_size_is_not_erased(self):
        with mock.patch.object(esp, "_esptool", return_value="Detected flash size: 4MB\n") as tool:
            with self.assertRaisesRegex(FlasherError, "Nothing was erased"):
                esp.flash("COM1", Path("x.bin"), print)
        tool.assert_called_once()


class ShortcutTests(unittest.TestCase):
    def test_launchers_keep_unusual_folder_names_intact(self):
        root = Path("/home/a b/100% $x's")
        self.assertIn(shlex.quote(str(root)), create_shortcut.command_file(root))
        command = create_shortcut.desktop_entry(root).split("Exec=")[1].splitlines()[0]
        self.assertIn("100%% \\\\$x's", command)


class FakeBadge:
    """A badge in flash mode, next to another CircuitPython board that stays plugged in."""

    def __init__(self, root: Path):
        self.root = root
        self.state = "rom"
        self.flashed = 0
        self.other = root / "other"
        write(self.other, "boot_out.txt", self.boot_out())

    @staticmethod
    def boot_out() -> str:
        return f"Adafruit CircuitPython 11.0.1 on 2026\nBoard ID:{firmware.CIRCUITPY_BOARD_ID}\n"

    def press_reset(self):
        write(self.root / "boot", "INFO_UF2.TXT", f"Board-ID: {firmware.TINYUF2_BOARD_ID}")
        self.state = "boot"

    def rom_ports(self):
        return ["COM7"] if self.state == "rom" else []

    def serial_ports(self):
        return {("COM8", 0x303A, 1)} if self.state == "circuitpy" else set()

    def flash(self, port, image, log):
        self.flashed += 1
        self.state = "flashed"

    def find_drives(self, label):
        boot = self.root / "boot"
        if self.state == "boot" and (boot / firmware.CIRCUITPYTHON.name).exists():
            write(self.root / "badge", "boot_out.txt", self.boot_out())
            self.state = "circuitpy"
        if label == firmware.TINYUF2_LABEL:
            return [boot] if self.state == "boot" else []
        return [self.other] + ([self.root / "badge"] if self.state == "circuitpy" else [])

    def eject(self, drive):
        self.state = "unplugged"


class FakeUi:
    def __init__(self, badge):
        self.badge, self.errors, self.completed, self.flow = badge, [], 0, None
        self.detail = ""

    def step(self, title, text):
        if title.startswith("Step 2"):
            self.badge.press_reset()

    def hint(self, text):
        pass

    def log(self, text):
        pass

    def done(self, count, detail):
        self.completed, self.detail = count, detail
        self.flow.stop.set()

    def error(self, text, retry):
        self.errors.append(text)
        self.flow.stop.set()


class FlowTests(TempTest):
    def run_session(self, load_code, badge=None, include_code=True, job=Flow.run_session):
        badge = badge or FakeBadge(self.root)
        ui = FakeUi(badge)
        ui.flow = Flow(ui, badge, load_code, lambda: None, poll=0.001, settle=0, stable=0)
        ui.flow.include_code = include_code
        # Fail instead of hanging if a step is never detected.
        timer = threading.Timer(10, ui.flow.stop.set)
        timer.start()
        self.addCleanup(timer.cancel)
        job(ui.flow)
        return badge, ui

    def test_lost_port_is_retried(self):
        badge = FakeBadge(self.root)
        working_flash = badge.flash
        attempts = []

        def flash(*args):
            attempts.append(args)
            if len(attempts) == 1:
                raise FlasherError("Could not open COM7")
            working_flash(*args)

        badge.flash = flash
        _, ui = self.run_session(lambda: {Path("code.py"): b""}, badge)
        self.assertEqual((ui.errors, ui.completed, len(attempts)), ([], 1, 2))

    def test_code_can_be_left_out(self):
        def load():
            raise AssertionError("the code folder must not be needed")

        badge, ui = self.run_session(load, include_code=False)
        self.assertEqual((ui.errors, ui.completed), ([], 1))
        self.assertIn("NOT copied", ui.detail)
        self.assertFalse((self.root / "badge" / "code.py").exists())

    def test_copy_code_only_does_not_flash(self):
        badge = FakeBadge(self.root)
        badge.state = "idle"
        _, ui = self.run_session(lambda: {Path("code.py"): b"new"}, badge, job=Flow.run_code_only)
        self.assertEqual((ui.errors, ui.completed, badge.flashed), ([], 0, 0))
        self.assertEqual((badge.other / "code.py").read_bytes(), b"new")

    def test_full_badge_uses_new_drive_not_one_already_connected(self):
        badge, ui = self.run_session(lambda: {Path("code.py"): b"print(1)"})
        self.assertEqual((ui.errors, ui.completed, badge.flashed), ([], 1, 1))
        self.assertEqual((self.root / "badge" / "code.py").read_bytes(), b"print(1)")
        self.assertFalse((badge.other / "code.py").exists())

    def test_bad_code_folder_stops_before_erasing(self):
        def load():
            raise FlasherError("no code.py")

        badge, ui = self.run_session(load)
        self.assertEqual((ui.errors, badge.flashed), (["no code.py"], 0))


if __name__ == "__main__":
    unittest.main()
