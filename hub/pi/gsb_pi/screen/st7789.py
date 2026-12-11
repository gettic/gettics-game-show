"""Minimal ST7789 driver (Waveshare 2inch LCD, 240x320) over SPI with lgpio for the control pins.

Wiring (plans\\hub-parts\\report.md "Screen facts"): DIN GPIO10, CLK GPIO11, CS GPIO8 (SPI0 CE0), DC GPIO25,
RST GPIO27, BL GPIO18. Needs dtparam=spi=on. On Bookworm, lgpio is the GPIO library that works.
The spi and gpio objects are passed in, so tests can use fakes (nothing on a PC talks to hardware).
"""
from __future__ import annotations

import time

DC, RST, BL = 25, 27, 18
MADCTL = {0: 0x00, 90: 0x60, 180: 0xC0, 270: 0xA0}      # landscape (320x240) is 90 or 270
CHUNK = 4096


class LgpioPins:
    def __init__(self, chip: int = 0):
        import lgpio
        self.lg = lgpio
        self.h = lgpio.gpiochip_open(chip)
        for pin in (DC, RST, BL):
            lgpio.gpio_claim_output(self.h, pin, 0)

    def write(self, pin: int, value: int):
        self.lg.gpio_write(self.h, pin, value)


def open_spi(bus: int = 0, device: int = 0, hz: int = 40_000_000):
    import spidev
    spi = spidev.SpiDev()
    spi.open(bus, device)
    spi.max_speed_hz = hz
    spi.mode = 0
    return spi


class ST7789:
    def __init__(self, spi, pins, rotation: int = 90, sleep=time.sleep):
        self.spi, self.pins, self.sleep = spi, pins, sleep
        self.rotation = rotation if rotation in MADCTL else 90
        self.width, self.height = (320, 240) if self.rotation in (90, 270) else (240, 320)

    def command(self, cmd: int, data: bytes = b""):
        self.pins.write(DC, 0)
        self.spi.writebytes([cmd])
        if data:
            self.pins.write(DC, 1)
            self.spi.writebytes(list(data))

    def init(self):
        self.pins.write(BL, 0)
        self.pins.write(RST, 1)
        self.sleep(0.01)
        self.pins.write(RST, 0)
        self.sleep(0.01)
        self.pins.write(RST, 1)
        self.sleep(0.12)
        self.command(0x01)                              # software reset
        self.sleep(0.15)
        self.command(0x11)                              # sleep out
        self.sleep(0.12)
        self.command(0x3A, bytes([0x55]))               # 16 bits per pixel
        self.command(0x36, bytes([MADCTL[self.rotation]]))
        self.command(0x21)                              # colors inverted: right for this IPS panel
        self.command(0x13)                              # normal display
        self.command(0x29)                              # display on
        self.sleep(0.02)
        self.pins.write(BL, 1)

    def window(self, x0: int, y0: int, x1: int, y1: int):
        self.command(0x2A, bytes([x0 >> 8, x0 & 0xFF, x1 >> 8, x1 & 0xFF]))
        self.command(0x2B, bytes([y0 >> 8, y0 & 0xFF, y1 >> 8, y1 & 0xFF]))
        self.command(0x2C)

    def show(self, frame: bytes):
        """frame = RGB565 big-endian bytes for the whole screen."""
        if len(frame) != self.width * self.height * 2:
            raise ValueError("frame has the wrong size")
        self.window(0, 0, self.width - 1, self.height - 1)
        self.pins.write(DC, 1)
        for i in range(0, len(frame), CHUNK):
            self.spi.writebytes2(frame[i:i + CHUNK]) if hasattr(self.spi, "writebytes2") \
                else self.spi.writebytes(list(frame[i:i + CHUNK]))

    def backlight(self, on: bool):
        self.pins.write(BL, 1 if on else 0)
