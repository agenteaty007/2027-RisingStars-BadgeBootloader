# 2027-RisingStars-BadgeBootloader

Badge Flasher sets up the ESP32-S3 conference badge (YD-ESP32-S3 N16R8) on
Windows, macOS and Linux. For each badge it erases the chip, installs TinyUF2
0.36.0 and CircuitPython 11.0.1 (like the full install of the circuitpython.org
Open Installer), then copies your default code.

**Setting up a badge wipes it completely**, whether it is new, already
programmed or half set up.

## One-time setup (needs internet)

Install Python 3.10 or newer, then:

| System | Set up (once) | Run |
|---|---|---|
| Windows | double-click `setup.bat` | double-click `run.bat` |
| macOS | double-click `setup.command` | double-click `run.command` |
| Linux | `sh setup.sh` | `sh run.sh` |

After setup, no internet is needed. Run setup again if you move this folder or
change your Python version.

- **Linux:** install Tkinter and venv support (`sudo apt install python3-tk python3-venv`),
  and add yourself to the serial port group (`sudo usermod -aG dialout $USER`,
  `uucp` on Arch), then log out and in.
- **macOS:** with Homebrew Python, also run `brew install python-tk`. If macOS
  blocks a `.command` file, right-click it and choose **Open**.

## Desktop shortcut (optional)

After setup, double-click `create_shortcut.bat` on Windows, or run
`python3 create_shortcut.py` on macOS and Linux. This puts **Badge Flasher** on
your desktop. Run it again if you move this folder. On macOS the shortcut also
opens a Terminal window; on Linux you may need to right-click it and choose
**Allow Launching**. If the shortcut does nothing, start the app with the run
script to see the error.

## Where the default code comes from

Edit [`config.ini`](config.ini):

```ini
[badge]
code_folder = ../2027-IEEE-Rising-Stars-Badge/code
```

The default expects the two repositories to sit side by side. Everything in the
folder is copied unchanged, except system files such as `.Trashes`,
`.fseventsd` and `boot_out.txt`. The folder is re-read for each badge. If it is
in OneDrive or a similar service, mark it "Always keep on this device" so it is
available offline.

## Setting up badges

Unplug other ESP32 boards, start the app and click **Start**. Each step is
detected automatically.

1. **Hold BOOT**, plug the badge into its **native USB** port while holding it,
   press and release **RESET**, then release **BOOT**.
2. When asked, press and release **RESET** once. Do not hold BOOT.
3. Wait while CircuitPython and your code are copied. No buttons.
4. When the large green **BADGE DONE** sign appears, unplug it and start the
   next one.

The app waits for the flash mode port to stay connected for a few seconds before
erasing, and tries up to three times if the connection drops.

**Include default code** is ticked by default. Untick it to install only
TinyUF2 and CircuitPython. It takes effect for the next badge detected.

**Forgot the code?** Click **Stop** if a session is running, then **Copy code
only** and plug the badge in normally (no buttons). Nothing is erased: files
with the same names are overwritten and other files are kept.

A hint appears if a step takes a while; the app keeps watching. **Start this
badge over** goes back to step 1. **Stop** ends the session after the current
operation.

Any ESP32-S3 detected in flash mode is erased without asking. Some boards also
look like this while running their own firmware (they use the chip's built-in
USB serial port), so do not leave other ESP32 boards connected.

## Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

(`.venv/bin/python` on macOS and Linux.) Tests use fake devices and never touch
a real board.

## Check on real hardware

Before an event, set up one new badge and one already programmed badge, and try
unplugging one during flashing and then setting it up again. Do this on each
operating system you plan to use.
