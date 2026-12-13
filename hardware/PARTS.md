# Parts list

What you need to build **one buzzer** and **one hub**. The names are general, so you can buy them in any country;
the "Example" column shows what we bought for our first set (prices checked 2026-12-11, 1 EUR = 7.46 kr.).
Sizes marked **GUESS** are not confirmed on real parts yet. Fit of printed parts: not checked.

Pin names and the LED order are in `code\firmware\PINS.md`; the wiring is in `code\docs\wiring.md`.

## One buzzer (handheld buzzer, `code\hardware\buzzer\buzzer_case.scad`)

| # | Part | Qty | What to look for | Example (our shop, price each) |
|---|---|---|---|---|
| B1 | ESP32 board with 18650 battery holder | 1 | ESP32-WROOM-32, 18650 holder on the back, charger, on/off switch, micro-USB with **CH340** USB chip. Our boards were donated; size about 115 x 32 mm (GUESS, see the `.scad`) | donated (not priced) |
| B2 | 18650 Li-ion cell | 1 | **flat top**, 3000 mAh or more, from a known brand (EVE, Samsung, Molicel, LG) | NKON EVE INR18650-30P, EUR 2.45 = 18 kr. ([link](https://www.nkon.nl/en/eve-inr18650-30p-3000mah-30a.html)) |
| B3 | Main button: 30 mm arcade button, transparent | 1 | mounting hole 29.5-30 mm, microswitch with 2.8 mm spade tabs (COM + NO) | BerryBase AB30OLT, EUR 1.40 = 10 kr. ([link](https://www.berrybase.de/en/arcade-button-30mm-transparent-019234a4fef37351864071081083aef6)) |
| B4 | Side buttons A-D: 6x6 mm tactile switch, 7 mm tall | 4 | through-hole, 4 legs, button height 7 mm | BerryBase KHT66PV7, EUR 0.08 = 0.60 kr. ([link](https://www.berrybase.de/en/kurzhubtaster-vertikale-printmontage-6x6mm-h-7mm)) |
| B5 | WS2812B LEDs, 10 mm round, pre-wired string | 6 | "pre-wired WS2812B 10 mm" string; cut 6 LEDs off it | eBay.de 50-string, USD 9-11 per string (rate guessed) ([link](https://www.ebay.de/itm/255965417889)) |
| B6 | Resistor 100 kOhm, 1/4 W | 2 | for the battery level (see wiring) | small-parts pack (AliExpress, guess) |
| B7 | Dupont jumper wires, female-female, 10-20 cm | about 14 | 2.54 mm | small-parts pack |
| B8 | 2.8 mm female spade connectors (insulated) | 2 | for the main button's switch | small-parts pack |
| B9 | M3 screws, cylinder/pan head (head 6.5 mm or less), 12 mm | 4 | close the grip halves (+ 2 pieces of 1.75 mm filament, 10 mm, as locating pins at the top, where steel would sit next to the antenna) | small-parts pack |
| B10 | M3 screws, 12 mm | 2 | hold the key sled | small-parts pack |
| B11 | M3 countersunk screw, 8 mm | 1 | battery hatch (an M3 heat-set insert in the boss is optional) | small-parts pack |
| B12 | Heat shrink, about 2-3 mm | a few cm | LED string joints | small-parts pack |
| B13 | Fabric ribbon, 5 mm x 10 cm | 1 | pull tab under the cell (optional) | from home |
| B14 | PLA filament, any colour | about 120 g (GUESS) | grip, caps, hatch, sled; **no carbon-fibre, metal-filled or glitter filament** (blocks the radio) | from home |
| B15 | PLA filament, **clear or natural** | about 15 g (GUESS) | glow band + 4 key caps (lets the light through) | from home, or one spool about 120-150 kr. (guess) |
| B16 | USB-C socket board, "Type-C to 2.54 mm DIP" breakout | 1 | **5.1k resistors on CC1 and CC2** (so USB-C to USB-C cables charge), holes for VBUS, GND, **D+ and D-** (for flashing over USB-C); size about 14 x 16 mm (GUESS, see the `.scad`) | AliExpress 5-pack, DKK 8.33 ([link](https://www.aliexpress.com/item/1005013004590116.html)), or single DKK 3.92 ([link](https://www.aliexpress.com/item/1005006428770656.html)) (search page prices) |
| B17 | USB-A to micro-USB **data** cable with a **90-degree micro-USB plug**, short | 1 | gets cut: the plug end goes into the board, wired to B16 | AliExpress 25 cm, DKK 19.42 ([link](https://www.aliexpress.com/item/1005006184141981.html)); cheaper DKK 7.90, length unclear ([link](https://www.aliexpress.com/item/32882013837.html)) (search page prices) |
| B18 | M3 x 6 screw, pan head (head 6.5 mm or less) | 1 | holds the USB-C board in the bottom cap | small-parts pack |

B16-B18 are for the USB-C socket (`usbc = true` in the `.scad`, the default). Without them, set `usbc = false` and
charge over the board's micro-USB through the bottom. A multimeter is needed once to check the cable's wire colours
(see wiring, step 4).

Screw lengths are GUESSES from the model; check them before buying a lot.

## One hub (compact case, `code\hardware\hub\hub_case_compact.scad`)

| # | Part | Qty | What to look for | Example (our shop, price each) |
|---|---|---|---|---|
| H1 | Raspberry Pi 3 Model B (or 3B+) | 1 | | from home |
| H2 | 2.5" SATA SSD, 7 mm thick | 1 | 120 GB or more (a 9.5 mm drive makes the case 2.5 mm taller) | from home |
| H3 | USB to SATA cable for 2.5" drives | 1 | short cable; head about 40 x 46 x 12 mm (GUESS) | Elgiganten 56332 (from home) |
| H4 | microSD card, 8 GB or more | 2 | one in the Pi, one spare in the hub | from home |
| H5 | Hub radio: ESP32 dev board with **ESP32-WROOM-32U** (external antenna) | 1 | "ESP32-DevKitC" style, module **WROOM-32U or -32UE**: a small gold **u.FL/IPEX antenna socket** on the module and no zig-zag PCB antenna (check the photo), micro-USB; USB chip CP2102/CP2102N or CH340 (see flashing). Size about 54.4 x 27.9 mm (GUESS), no mounting holes needed (it clips in) | AliExpress DevKitC board, variant WROOM-32U, DKK 30.92 (search page, 2026-12-11) ([link](https://www.aliexpress.com/item/1005006069463644.html)); EU: Espressif ESP32-DevKitC-32UE at DigiKey DK, 85.25 kr. incl. VAT (read 2026-12-11) ([link](https://www.digikey.dk/en/products/detail/espressif-systems/ESP32-DEVKITC-32UE/12091813)) |
| H6 | Micro-USB cable, short | 1 | Pi to the hub radio | from home |
| H7 | 2" IPS screen, 240x320, ST7789 | 1 | Waveshare "2inch LCD Module" with its 8-wire cable | AliExpress, 74 kr. ([link](https://www.aliexpress.com/item/1005013459165170.html)) |
| H8 | Dupont jumper wires, female-female | 8 | only if the screen came without its cable | small-parts pack |
| H9 | USB-C panel socket with 5.1k CC resistors, 5 A, screw terminals or wires | 1 | panel mount, round hole about 12.5 mm (GUESS) | AliExpress, 5-20 kr. ([link](https://www.aliexpress.com/item/1005008920569506.html)) |
| H10 | Rocker switch, 13 x 19.2 mm hole (KCD1 size) | 1 | on/off, 1 pole | BerryBase T1323015, EUR 0.50 = 4 kr. ([link](https://www.berrybase.de/wippschalter-1-polig-schwarz-on-off-punkt-beschriftung)) |
| H11 | Micro-USB male plug with screw terminals | 1 | feeds the Pi from the switch | AliExpress 5-pack, 35 kr. ([link](https://www.aliexpress.com/item/1005012965762942.html)) |
| H12 | USB-A 90-degree adapter, male to female, left/right angle | 2 | SSD + radio plugs point along the Pi | AliExpress, DKK 6.15 ([link](https://www.aliexpress.com/item/1005009575810782.html)) |
| H13 | Wire 0.5 mm2, red + black | 20 cm each | USB-C socket to switch to plug | small-parts pack |
| H14 | M3 countersunk screws, 8-10 mm | 15 | tray 4, lid 5, front panel 4, adapter bar 2 | small-parts pack |
| H15 | M2.5 screws, 6 mm | 8 | Pi 4, screen 4 (the hub radio clips in) | small-parts pack |
| H16 | USB-C power supply, 5 V 3 A | 1 | official Raspberry Pi supply or a good phone charger | from home |
| H17 | HDMI cable | 1 | to the stage screen | from home |
| H18 | PLA filament | about 200 g (GUESS) | all hub parts; any normal colour, **no carbon-fibre, metal-filled or glitter filament** (blocks the radio) | from home |
| H19 | 2.4 GHz flexible sticker antenna (FPC) with u.FL/IPEX plug | 1 | 2.4 GHz WiFi/Bluetooth, about 50 x 10 mm or smaller (the holder size is set in the `.scad`: `fpc_l`, `fpc_w`), cable 10 cm or more. Sits inside the hub's right wall. **Firmware note:** with this 4 dBi antenna the hub radio's transmit power is capped: the firmware asks 16 dBm (GSB_HUB_TX_QDBM=64) and the ESP32 rounds down to 15 dBm, so 15 + 4 dBi = 19 dBm EIRP (EU limit 20 dBm EIRP) | BerryBase Elecrow WAW24040A, 4 dBi, EUR 0.90 = 7 kr. ([link](https://www.berrybase.de/en/elecrow-2.4g-wifi-antenne-4dbi-50-ohm-frequenz-2400-2500-mhz-400c-bis-650c)) (size and cable length not listed: GUESS) |

## Our first order

The full order for 1 hub + 4 buzzers (shops, shipping, totals) was about 716-935 kr. in December 2026 (with the
USB-C charging parts and the hub's inside antenna). Shipping and
some prices were guesses; see the release notes for the current list.
