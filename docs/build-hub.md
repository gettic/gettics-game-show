# Build the hub

About 1 hour. The hub uses the compact case: a Raspberry Pi 3 with an SSD under it, the hub radio, a 2" status screen
on the sloped front, and USB-C power with an on/off switch at the back.

**You need:** the printed hub parts ([printing](printing.md)), the parts from [the parts list](../hardware/PARTS.md)
(H1-H19), a flashed hub radio ([flashing](flashing.md)), 15 M3 countersunk screws, 8 M2.5 screws, a Phillips
screwdriver.

Sizes of the USB-SATA cable head, the screen, the radio board and the sticker antenna are GUESSES in the model. Fit of
printed parts: not checked.

## Step 1: know the parts

![All hub parts](img/hub_01_parts.png)

Shell (the case), adapter bar, tray, lid, sloped front panel with the screen, and the two snap hatches (port hatch on
the left, SD hatch on the right).

## Step 2: SSD and its USB cable

![SSD in](img/hub_02_ssd.png)

1. Plug the USB-SATA cable onto the SSD.
2. Lay the SSD in the floor of the shell between the two low rims, label up, the cable head toward the front.
3. Lay the **adapter bar** over the cable head and screw it down with **2 M3 screws**. It holds the head so the SSD
   can't slide.

## Step 3: tray, Pi and radio

![Tray, Pi and radio](img/hub_03_tray_pi_radio.png)

1. Lay the **tray** over the SSD on its 4 posts and screw it down with **4 M3 screws**.
2. Screw the **Pi** onto its 4 standoffs with **4 M2.5 screws**: USB/LAN end to the left (toward the port hatch), SD
   card end to the right.
3. Clip the **hub radio** into its holder on the tray (no screws): micro-USB end to the left, the end with the small
   gold antenna socket to the right. Slide the back edge under the back lip first, then press the front edge down
   until the 2 front clips snap over it.
4. **Antenna:** slide the flat sticker antenna down into the 2 slots on the inside of the right wall (above the SD
   hatch side), so it stands on the little ledge. Peel the sticker's backing first so it also sticks to the wall.
   Let its thin cable leave through the window at the end of a slot, run it down the wall and over to the radio, and
   press its tiny plug straight down onto the gold socket until it clicks. Plug it in **once**: these plugs wear
   out after about 30 plug-ins. Keep the cable off the antenna itself.
5. Put a 90-degree adapter into each socket of the Pi's **inner USB pair** (farthest from the LAN socket). Plug the
   SSD cable into one and the radio's micro-USB cable into the other ([wiring](wiring.md)).

Always plug the antenna in before the radio gets power.

## Step 4: the screen

![Screen on the front panel](img/hub_04_screen.png)

1. Screw the screen onto the back of the **front panel** with **4 M2.5 screws**, the display through the window.
2. Plug the screen's 8 wires onto the Pi's header ([wiring](wiring.md), table "Screen"). **VCC goes to pin 1
   (3V3), never 5V.**
3. Lay the panel onto the sloped front and screw it down with **4 M3 screws**.

## Step 5: power at the back

![Power parts at the back](img/hub_05_power.png)

1. Push the **USB-C socket** through the round hole in the back wall and tighten its nut.
2. Clip the **rocker switch** into the square hole from outside.
3. Wire USB-C + → switch → micro-USB plug +, and USB-C GND → plug GND, with the screw terminals
   ([wiring](wiring.md), "Power"). Check + and - twice.
4. Plug the micro-USB plug into the Pi's power socket.

## Step 6: lid and hatches

![Lid on](img/hub_06_lid.png)

1. Put the spare microSD card in the slot behind the SD hatch, and the Pi's card in the Pi.
2. Check the hatches snap shut: they pivot on 2 pegs at the bottom.
3. Lay the **lid** on and screw it down with **5 M3 screws**.

Now set up the software: write the ready-made SSD image and start card from the release
(`gameshow-ssd-<version>.img.xz` and `gameshow-startcard-<version>.img.xz`), or follow
[Pi setup by hand](pi-setup-manual.md) for a simpler setup on one microSD card.
