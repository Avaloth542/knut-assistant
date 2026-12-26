"""Where a finger on the small display lands. Each of these panels measures a little differently, so a few crosses are tapped once.
The result goes to labwc, the desktop of Raspberry Pi OS (~/.config/labwc/rc.xml)."""
import asyncio
import os
import re
import struct
import subprocess
import time
from pathlib import Path

import numpy as np

NAME = "ADS7846 Touchscreen"
CROSSES = [(.12, .15), (.88, .15), (.88, .85), (.12, .85), (.5, .5)]
WRONG = 0.05  # of the screen: more than this at any cross means that a tap went astray
RC = Path.home() / ".config" / "labwc" / "rc.xml"
EVENT = struct.Struct("llHHi")
BEGIN, END = "<!-- knut touch -->", "<!-- /knut touch -->"


def device(listing=None) -> str | None:
    """The panel's place under /dev/input, if there is one."""
    try:
        text = listing if listing is not None else Path("/proc/bus/input/devices").read_text()
    except OSError:
        return None
    for block in text.split("\n\n"):
        if f'Name="{NAME}"' in block and (m := re.search(r"Handlers=.*\b(event\d+)", block)):
            return "/dev/input/" + m[1]
    return None


class Taps:
    """Puts the panel's raw numbers together to taps: the middle of where the finger was, 0 to 1 on each axis."""

    def __init__(self):
        self.x = self.y = None
        self.points, self.rest = [], b""

    def feed(self, data: bytes) -> list[tuple[float, float]]:
        out, data = [], self.rest + data
        whole = len(data) // EVENT.size * EVENT.size
        self.rest = data[whole:]
        for _, _, kind, code, value in EVENT.iter_unpack(data[:whole]):
            if kind == 3 and code == 0:
                self.x = value / 4095
            elif kind == 3 and code == 1:
                self.y = value / 4095
            elif kind == 0 and None not in (self.x, self.y):
                self.points.append((self.x, self.y))
            elif kind == 1 and code == 330:  # touched or let go
                if not value and len(self.points) >= 3:
                    out.append(tuple(np.median(self.points, axis=0).tolist()))
                self.points = []
        return out


def fit(raw, wanted) -> tuple[list[float], float]:
    """The six numbers that turn what was measured into where it was, and how far the worst tap is off."""
    a = np.column_stack([np.array(raw), np.ones(len(raw))])
    m, *_ = np.linalg.lstsq(a, np.array(wanted), rcond=None)
    return m.T.flatten().round(5).tolist(), float(np.abs(a @ m - np.array(wanted)).max())


def write(matrix, path=RC):
    """Only this part of the file is ours; whatever else is in it stays."""
    text = path.read_text("utf-8") if path.exists() else '<?xml version="1.0"?>\n<openbox_config xmlns="http://openbox.org/3.4/rc">\n</openbox_config>\n'
    text = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END) + r"\n?", "", text, flags=re.S)
    part = (f'{BEGIN}\n<touch deviceName="{NAME}" mapToOutput="SPI-1" mouseEmulation="no"/>\n<libinput><device category="{NAME}">'
            f'<calibrationMatrix>{" ".join(f"{v:.5f}" for v in matrix)}</calibrationMatrix></device></libinput>\n{END}\n')
    at = text.rfind("</")
    if at < 0:
        raise RuntimeError(f"{path} is not a file for labwc")
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".part")
    new.write_text(text[:at] + part + text[at:], "utf-8")
    new.replace(path)
    subprocess.run(["pkill", "-HUP", "-x", "-u", str(os.getuid()), "labwc"], check=False)  # it reads the file again


async def calibrate(show, path=None, patience=90.0) -> bool:
    """show(cross or None): puts a cross on the screen. False if nobody tapped in time or the taps do not fit together."""
    path = path or device()
    if not path:
        raise RuntimeError("There is no touch panel.")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    loop, came = asyncio.get_running_loop(), asyncio.Queue()
    taps = Taps()

    def read():
        try:
            for t in taps.feed(os.read(fd, EVENT.size * 256)):
                came.put_nowait((time.monotonic(), t))
        except BlockingIOError:
            pass
        except OSError:
            loop.remove_reader(fd)
    loop.add_reader(fd, read)
    try:
        for _ in range(3):
            raw = []
            for cross in CROSSES:
                await show(cross)
                shown = time.monotonic()
                while True:
                    at, tap = await asyncio.wait_for(came.get(), patience)
                    if at - shown > 0.3:  # else it is the last tap bouncing
                        break
                raw.append(tap)
            matrix, off = fit(raw, CROSSES)
            if off <= WRONG:
                write(matrix)
                return True
        return False
    except asyncio.TimeoutError:
        return False
    finally:
        loop.remove_reader(fd)
        os.close(fd)
        await show(None)
