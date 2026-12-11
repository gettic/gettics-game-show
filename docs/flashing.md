# Flashing the firmware

Every buzzer board and the hub radio (the ESP32 NodeMCU in the hub) need our firmware once. You do it from a PC
with **Chrome or Edge**, no programs to install, using Espressif's official web flasher:
**https://espressif.github.io/esptool-js/** (Espressif makes the ESP32 chip). Safari and Firefox don't work.

Do this **before** the board goes into its case: the USB socket is easier to reach.

## Which file

From the GitHub release, section "Assets":

| Board | File | Flash address |
|---|---|---|
| Buzzer (donated 18650 board) | `buzzer-<version>-factory.bin` | **0x0** |
| Hub radio (ESP32 NodeMCU) | `hub-radio-<version>.bin` | **0x0** |

Both are **complete images** (bootloader, partition table and program in one file), so they work on a new, empty
board. They start with the next release after v0.1.0.

> **v0.1.0 only:** its `buzzer-v0.1.0.bin` and `hub-radio-v0.1.0.bin` are program-only images. On an empty board
> they also need the bootloader (0x1000), partition table (0x8000) and boot_app0 (0xe000), which v0.1.0 doesn't
> include. Wait for the next release, or build the firmware yourself with PlatformIO (`code/firmware/`).

> **Careful:** writing a complete image at 0x0 **erases the saved settings**. A buzzer forgets its pairing (pair it
> with the hub again afterwards) and the hub radio goes back to radio channel 1. So use it for the first flash. Later
> updates come from the hub (buzzers over Wi-Fi, the radio from the Pi), without this guide.

## USB driver

| Board | USB chip | Driver |
|---|---|---|
| Buzzer | CH340 (USB ID 1A86:7523) | Windows 10/11 usually installs it by itself through Windows Update. If not: the official WCH CH340 driver from wch-ic.com |
| Hub radio | CP2102 (USB ID 10C4:EA60) | Windows usually installs it by itself. If not: the official Silicon Labs CP210x driver from silabs.com |

Linux has both built in. macOS: not checked; use the vendors' drivers above.

## Steps

1. **Plug in** the board with a micro-USB **data** cable (some cables only charge: if no port shows up in step 3,
   try another cable). Buzzer: switch it **on**; the cell may stay out.
2. Open **https://espressif.github.io/esptool-js/** in Chrome or Edge. Leave the baud rate at **460800** (use
   115200 if it fails).
3. Click **Connect**. A list of ports opens: pick the one named **USB-SERIAL CH340** (buzzer) or **CP210x** (hub
   radio) and click **Connect**. The page shows the chip (ESP32) and its flash size.
   - Nothing happens? Hold the board's **BOOT** button, click Connect, let go once it says connected.
4. In the **Flash Address** field type **0x0** and choose the `.bin` file next to it.
5. Settings (if the page shows them): **Flash Mode: dio**, **Flash Frequency: 40m** (or keep), **Flash Size: 4MB**
   (or detect). Leave "Erase all" off.
6. Click **Program**. Wait for 100 % and "Leaving..." (about 30-60 s).
7. Unplug and plug back in (or press **EN/RST**). Done.

Pairing a buzzer with the hub is done later, from the host page.

## If something goes wrong

- **"Failed to connect":** hold **BOOT** while clicking Connect; try 115200 baud; try another USB cable or socket.
- **No port in the list:** the driver is missing (see the table above) or the cable has no data wires.
- **The board keeps restarting after flashing:** flash again with "Erase all" switched on (this also erases the
  pairing).

Flash settings for people who use `esptool` directly: chip esp32, dio, 40 MHz, 4 MB, partition table Arduino
`default.csv`. Complete images go at 0x0; the separate files are bootloader 0x1000, partitions 0x8000,
boot_app0 0xe000, program 0x10000. The 4 MB flash size is what the build assumes; not checked on real boards.
