# Build a buzzer

About 45-60 minutes per buzzer once the parts are printed and the board is flashed.

**You need:** the printed buzzer parts ([printing](printing.md)), a flashed board ([flashing](flashing.md)), the
wired LED string, buttons, divider and USB-C socket board ([wiring](wiring.md)), 8 M3 screws (4 for the halves, 2
for the key sled, 1 countersunk for the hatch, 1 short M3 x 6 for the USB-C board), two 10 mm pieces of 1.75 mm
filament (locating pins), an 18650 cell, and a Phillips screwdriver or hex key.

The sizes of the donated board are GUESSES in the model. Fit of printed parts: not checked. Don't force anything:
if a part doesn't fit, check the sizes at the top of `code/hardware/buzzer/buzzer_case.scad`.

## Step 1: know the parts

![All buzzer parts](img/buzzer_01_parts.png)

From top to bottom: top cap with the 30 mm main button, glow band (clear), the two grip halves (front with the key
holes, back with the battery hatch opening), the battery hatch, the key sled with its 4 switches and 4 LEDs, the 4
key caps, the board, and the bottom cap with its USB-C socket board.

## Step 2: key caps into the front half

![Key caps in](img/buzzer_02_key_caps.png)

Lay the **front half** on the table, inside up. Drop the 4 key caps into the 4 round holes **from the inside**, round
end first: A (orange) at the top, then B, C, D. The wide flange stays inside and stops them from falling out.

Check: each cap moves in and out freely. If one sticks, sand its side lightly.

## Step 3: the key sled

![Key sled on](img/buzzer_03_key_sled.png)

1. Press the 4 switches into the square pockets of the sled, legs through the slots.
2. Press one LED into each round pocket next to them, light side toward the caps: LED 2 at A, 3 at B, 4 at C, 5 at D
   (follow the string from LED 0 at its input end).
3. Plug the switch wires onto the legs ([wiring](wiring.md), step 2).
4. Lay the sled on the backs of the 4 caps and screw it down with **2 M3 screws**. Don't overtighten.

Check: press each key from the outside: you feel and hear a click.

## Step 4: the board

![Board in](img/buzzer_04_board.png)

Slide the board into the two side rails of the front half: **flat side (no battery holder) toward the keys**, the
battery holder facing up/back, the micro-USB socket at the **bottom**. Plug the Dupont ends onto the header pins
([wiring](wiring.md) table). Tuck the wires flat beside the sled.

**Keep the antenna clear.** The board's radio antenna is the top end of the silver module (the end with the zig-zag
line on the board). Nothing may lie over or right next to it, or the buzzer reaches less far:
- The wires that go up to the top cap (main button switch + the LED lead to LED 0) leave the board side through the
  **notch in the side rail on the power-switch side** (below the module), run up **beside the battery holder**, and go through the
  **wire tunnel** in the back half (2 ribs with a cover, above the battery opening) when you close the grip.
- The LED lead from the band (LED 1) down to key A runs along the **front wall**, behind the key sled, not across the
  module.

## Step 5: main button and top cap

![Main button into the top cap](img/buzzer_05_thumb_button.png)

1. Unscrew the main button's ring, push the button into the top cap from above, screw the ring back on from below,
   hand-tight.
2. Plug the spade connectors onto the button's switch tabs (**COM** and **NO**).
3. Clip LED 0 into the holder **behind** the button (it shines into the clear button body) and LED 1 into the holder
   at the **front** (it lights the glow band).
4. Put the clear **glow band** under the cap.

## Step 6: USB-C socket into the bottom cap

![USB-C board into the bottom cap](img/buzzer_05b_usbc.png)

1. Slide the USB-C board (wired in [wiring](wiring.md), step 4) into the slot in the **back wall** of the bottom cap,
   socket first, flat on the two rails. The socket looks out through the oval hole at the back.
2. Screw the **M3 x 6 screw** into the hole right behind the board. Its head stops the board from being pushed in
   when you plug in a cable. Snug is enough.

Check from the outside: the socket sits in the middle of the oval hole.

## Step 7: caps onto the front half

![Caps on](img/buzzer_06_caps.png)

1. Push the **right-angle micro-USB plug** (the cable from the USB-C board) all the way into the board's micro-USB
   socket at the bottom of the board. Lay its cable low inside the bottom cap.
2. Set the top cap with the band onto the top of the front half, and the bottom cap onto the bottom (USB-C socket on
   the **back**, the battery-hatch side): their snap legs drop into the grooves inside the grip.

## Step 8: close the grip

![Close with the back half](img/buzzer_07_close.png)

1. Check no wire is in the way of the split edges.
2. Push a **10 mm piece of 1.75 mm filament** into the small hole in each of the two **top** bosses of the front
   half (half of it sticks out). They line the halves up. (Plastic pins up there, not screws: steel next to the
   antenna would cost range.)
3. Lay the **back half** on, the filament pins into its matching holes, and the wires to the top cap through the
   **wire tunnel** (between the 2 ribs, behind the cover). It locks the snap legs of both caps.
4. Put in the **4 M3 screws** from the **front** side (2 holes in the middle, 2 near the bottom, beside the keys)
   and tighten them in turn until the seam is closed.

Check: turn the power switch on through the side window. The LEDs light up and the keys click.

## Step 9: the battery

![Battery in](img/buzzer_08_battery.png)

1. Switch the buzzer **off**.
2. Optional: lay the fabric ribbon across the holder first, so you can pull the cell out later.
3. Put the 18650 cell in the holder, **+ and - as marked in the holder**. Wrong way round can destroy the board.

## Step 10: the battery hatch

![Hatch on](img/buzzer_09_hatch.png)

1. Hook the hatch's **tongue at the bottom** under the edge of the opening.
2. Swing the hatch shut. It sits flush in its recess.
3. Screw in the **countersunk M3 screw** at the top. Snug is enough.

To change the battery later: one screw, swing the hatch open, lift the cell out. No need to open the grip.

## Step 11: charge and test

Plug a USB-C cable into the socket at the back of the bottom cap to charge it (USB-C or USB-A charger both work). It
stands while charging. The board's charge light is inside the case, so you can't see it. Switch it on and pair it with
the hub from the host page.

Built without the USB-C socket (`usbc = false` in the `.scad`)? Then the bottom cap has a micro-USB opening instead:
plug a micro-USB cable in from below (the cable groove runs to the front, so it can stand while charging), and skip
step 6.
