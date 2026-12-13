# Wiring

Pin names come from `code/firmware/PINS.md` (buzzer) and the hub's screen driver. If you change a pin, change it
there too. Diagrams: `code/hardware/wiring/buzzer_wiring.svg` and `hub_wiring.svg`.

## Buzzer

![Buzzer wiring](img/wiring_buzzer.png)

| What | Board pin | Other end |
|---|---|---|
| Main button (30 mm thumb button; called `dome` in the firmware) | **GPIO27** | microswitch **NO** tab; **COM** tab to GND |
| Side button A | **GPIO25** | 6x6 switch A, other side to GND |
| Side button B | **GPIO26** | 6x6 switch B, other side to GND |
| Side button C | **GPIO32** | 6x6 switch C, other side to GND |
| Side button D | **GPIO33** | 6x6 switch D, other side to GND |
| LED data | **GPIO23** | DIN of the first WS2812 (LED 0) |
| LED power | **3V3** and **GND** | red and black wires of the LED string |
| Battery level | **GPIO34** | middle of the 2 x 100k divider |

The pin order in the diagram is **not** the order on your board: find each name printed next to the header pins.

**LED order** (the firmware counts along the string): **0 = main button, 1 = glow band, 2 = A, 3 = B, 4 = C, 5 = D.**

### Step 1: the LED string

1. Find the **input end** of the string: the arrows printed on the LEDs point away from it (DIN to DOUT).
2. Count 6 LEDs from the input end and cut the 3 wires halfway to LED 7. Keep the rest for other buzzers.
3. Cut 3 female-female Dupont jumpers in half. Strip 5 mm off each of the string's 3 input wires and 3 jumper
   halves. Slide on heat shrink, twist each pair, solder, shrink.
   - red → jumper to **3V3**, the data wire (often green or white) → jumper to **GPIO23**, black → jumper to **GND**.
4. Label the 3 Dupont ends with tape (3V3, 23, GND).

### Step 2: the buttons (no soldering)

The 6x6 switches have 4 legs: the 2 legs on the **same side** are always joined inside. So one side carries the
signal and the other side can pass GND on to the next switch:

1. Each switch: a Dupont jumper from one leg on the left side to its GPIO pin (A = 25, B = 26, C = 32, D = 33).
2. GND chain: board **GND** → switch D, right side, top leg. Switch D, right side, bottom leg → switch C, right side,
   top leg. Go on the same way to switch B and switch A.
3. From switch A's last free right leg to the main button's **COM** tab. For the button's tabs, crimp (or solder) a
   2.8 mm female spade onto a cut Dupont jumper end; squeeze insulated spades with pliers if you have no crimp tool.
4. The main button's **NO** tab → **GPIO27** the same way.

### Step 3: battery level

> **TODO (check your board):** where battery + can be reached on the donated board is not known yet.

1. Find battery + **after the on/off switch**: the 18650 holder's + tab or the charger chip's BAT pin, on the side
   that goes dead when the switch is off. (Before the switch the divider drains about 21 µA all the time.)
2. Solder a short wire there.
3. Twist one leg of each 100k resistor together, solder, and add a Dupont jumper to **GPIO34** at the same joint.
   Heat-shrink it all.
4. The free leg of resistor 1 → the battery + wire (solder + heat shrink). The free leg of resistor 2 goes into a
   Dupont female → **GND**.
5. With a full cell (4.2 V), GPIO34 sees 2.1 V. It must **never** see more than 3.3 V, so don't use other resistor
   values without changing the firmware's ratio constant.

> **TODO (count your GND pins):** you need 3 GND pins: button chain, LED string, divider. If your board has only 2,
> solder the divider's GND leg into the LED string's GND joint.

### Step 4: USB-C charging socket (4 easy solder joints, nothing on the ESP32 board)

The buzzer charges (and can be flashed) through a USB-C socket in the bottom cap. A short cable from the USB-C board
plugs into the board's **own micro-USB socket**, so the board charges exactly as it would from a normal micro-USB
cable. You need the USB-C board (with 5.1k resistors, see the parts list) and a 90-degree micro-USB **data** cable.

1. Cut the cable **8 cm from the right-angle micro-USB plug**. Keep the plug end. Strip the outer jacket 2 cm and each
   of the 4 thin wires 3 mm.
2. **Check the colours before soldering.** Usually red = 5 V, black = GND, green = D+, white = D-, but cheap cables
   sometimes differ. Easy check with a multimeter: strip the 4 wires of the **cut-off USB-A half** too, bend them
   apart so no bare ends touch, plug that USB-A plug into a phone charger and measure **DC volts** between red (red
   probe) and black (black probe). About **+5 V** = the colours are right (both halves are the same cable). Unplug
   the charger again. **Swapped 5 V and GND can destroy the board.** Swapped D+ and D- does no harm (only flashing
   over USB-C won't work).
3. Don't solder the loose header pins onto the USB-C board. Push each wire through its hole from the top and solder it
   underneath:

| Cable wire (usual colour) | USB-C board hole |
|---|---|
| red | VBUS (or V, 5V) |
| black | GND |
| green | D+ |
| white | D- |

4. Cut the wire ends short under the board.

Keep the cable inside the bottom cap and low down (it stays near the bottom of the board, away from the antenna at the
top). No second power source: the micro-USB socket is used by this plug, so it is the only way power gets in.

## Hub

![Hub wiring](img/wiring_hub.png)

### Screen (8 Dupont wires, no soldering)

| Screen pin | Pi pin (physical) | Pi name |
|---|---|---|
| VCC | 1 | 3V3 (**never** 5V) |
| GND | 6 | GND |
| DIN | 19 | GPIO10 (SPI MOSI) |
| CLK | 23 | GPIO11 (SPI SCLK) |
| CS | 24 | GPIO8 (SPI CE0) |
| DC | 22 | GPIO25 |
| RST | 13 | GPIO27 |
| BL | 12 | GPIO18 |

Pin 1 is the square pad at the SD-card end of the header; odd pins are on the inner row.

### USB

- The **inner** USB pair of the Pi (the stack of 2 USB sockets **farthest from the LAN socket**): the SSD's
  USB-SATA cable and the hub radio (ESP32-WROOM-32U board), each through a 90-degree adapter so the plugs point along
  the Pi.
- **Antenna:** the radio's sticker antenna (inside the right wall) plugs onto the small gold u.FL socket on the radio's
  module. Plug it in before power, once only, and keep its cable off the antenna.
- The outer USB pair (next to the LAN socket) and the LAN socket stay free behind the side hatch (LAN = backup way in
  and online updates).

### Power (screw terminals, no soldering)

USB-C socket **+ (VBUS)** → rocker switch (one pole) → micro-USB plug **+**. USB-C socket **GND** → micro-USB plug
**GND** (straight, not through the switch). Use 0.5 mm² wire and check + and - twice before plugging in: swapped
wires can destroy the Pi.
