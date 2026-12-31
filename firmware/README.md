# Bundled firmware

Stored here so badges can be flashed without internet. Both are MIT licensed
(`LICENSE-tinyuf2`, `LICENSE-circuitpython`; CircuitPython also includes
third-party components under their own licenses).

| File | Source |
|---|---|
| `tinyuf2-...-0.36.0-combined.bin` | `combined.bin` inside [tinyuf2-yd_esp32_s3_n16r8-0.36.0.zip](https://github.com/adafruit/tinyuf2/releases/tag/0.36.0), written at address `0x0` |
| `adafruit-circuitpython-...-11.0.1.uf2` | [circuitpython.org board page](https://circuitpython.org/board/yd_esp32_s3_n16r8/) |

To change versions, replace the file, then update its name in
`badge_flasher/firmware.py` and its hash in `SHA256SUMS`. Test on a real badge.
