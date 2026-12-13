# Build guides

Step-by-step guides for building Gettic's Game Show yourself: the hub and the handheld buzzers.
Made for beginners. You need only a little soldering: about 5 small wire-to-wire joints per buzzer (the LED string and
the battery-level wire, see the wiring guide). Everything else is plugs and screws.

Do them in this order:

| # | Guide | What you do |
|---|---|---|
| 1 | [Parts list](../hardware/PARTS.md) | Buy the parts for 1 hub and as many buzzers as you want |
| 2 | [Printing](printing.md) | Print the cases (PLA) |
| 3 | [Flashing](flashing.md) | Put the firmware on each buzzer board and on the hub radio, from your PC's browser |
| 4 | [Wiring](wiring.md) | Which wire goes to which pin |
| 5 | [Build a buzzer](build-buzzer.md) | Put a buzzer together, with its battery hatch |
| 6 | [Build the hub](build-hub.md) | Put the hub together |
| 7 | [Pi setup by hand](pi-setup-manual.md) | Optional: a simpler hand setup on one microSD card, instead of the ready-made SSD image from the release |

**Tools:** a 3D printer (we use a Bambu Lab A1, 256 x 256 mm bed; every part fits much smaller beds too), a small
Phillips screwdriver, a hex key for your M3 screws, a soldering iron for the few wire joints, side cutters, a lighter
or heat gun for the heat shrink, and a PC with Chrome or Edge for flashing.

**Safety:** 18650 cells hold a lot of energy. Never short them, never use a dented cell, charge only in the buzzer
(its board has the charger), and don't leave charging buzzers alone.

**What is not checked yet:** nothing here has been built from these guides yet. The case sizes of the donated ESP32
board, the screen and the USB-SATA cable are GUESSES in the `.scad` files, and the fit of printed parts is not
checked. If something doesn't fit, the sizes are parameters at the top of each `.scad` file.

The pictures in `img/` are made from the real models by `code/hardware/guide_renders/*.scad`, so they follow the
models when those change.

## Licence

The guides, pictures and wiring diagrams are licensed under **CC BY-NC-SA 4.0** (Creative Commons
Attribution-NonCommercial-ShareAlike 4.0), like the case designs: https://creativecommons.org/licenses/by-nc-sa/4.0/
