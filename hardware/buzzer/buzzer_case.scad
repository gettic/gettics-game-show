// =====================================================================
// Gettic's Game Show - HANDHELD BUZZER (v2, variant C "oval remote")
// OpenSCAD 2021.01+.  All sizes in mm.  z = handle axis (z = 0 = table).
// Front = -y (A-D keys), back = +y (battery hatch).
//
//  - Oval grip 48 wide x 59 deep, about 184 mm tall incl. the thumb button.
//  - RADIO: the board's PCB antenna (top end) keeps ~12 mm clear of the thumb
//    button's switch (ant_clear); no steel screws by it (filament pins at the
//    top seam); leads to the top cap go through a notch in the +x rail below the
//    module and up a tunnel in the back half, never across the antenna.
//  - TOP: 30 mm clear arcade thumb button (BerryBase AB30OLT, hole 29.5 mm),
//    glows the player colour (WS2812 #0 beside its clear body).
//  - EMITTER BAND: translucent ring under the top cap (WS2812 #1).
//  - A-D: 4 x 20 mm translucent printed key caps in their answer colours
//    (A orange, B cyan, C pink, D green), spread down the length of the
//    donated board. Each cap: a 6x6 mm tactile switch + its own WS2812 under it.
//  - INSIDE: the donated ESP32 18650 board, flat side facing the keys, its
//    18650 holder facing the back.
//  - BATTERY HATCH on the back, like a TV remote: hook tongue at the bottom,
//    one M3 screw at the top. The cell lifts straight out of the holder.
//  - BOTTOM: flat pommel to stand on; USB-C socket in its back (charging +
//    flashing, stands while charging): a small USB-C board (5.1k CC) wired to
//    a cut 90-degree micro-USB cable plugged into the board's own micro-USB.
//    usbc = false: the old micro-USB slot + cable groove instead.
//    Power switch window in the side.
//
// Parts (each prints without supports; see "Print" notes per module):
//   half_front, half_back  - the grip, split front/back, 4 x M3 screws + 2 filament pins
//   hatch                  - battery cover, 1 x M3 screw (+ optional M3 insert)
//   top_cap                - holds the thumb button, 2 snap legs
//   band                   - translucent emitter ring (natural/clear PLA)
//   bottom_cap             - pommel, 2 snap legs, USB-C board pocket + 1 x M3 x 6 screw
//   key_sled               - 4 switches + 4 LEDs, 2 x M3 into the front half
//   key_cap                - x4, translucent PLA (key_cap_i selects the colour preview)
// The caps' snap legs are locked in grooves when the two halves close.
// Material: PLA first, PETG if parts break. Sizes marked GUESS: not confirmed.
// Fit of printed parts, light coupling and hand comfort: not checked.
// Firmware: 6 LEDs, chain order 0 thumb, 1 band, 2 A, 3 B, 4 C, 5 D.
// =====================================================================

/* [Show] */
part = "assembly"; // [assembly, exploded, hatch_open, section, hand, usbc_section, usbc_cap, half_front, half_back, hatch, top_cap, band, bottom_cap, key_sled, key_cap]
show_electronics = true;
player_col = "#ffb020";
key_cap_i = 0;     // which key colour the single key_cap part previews
$fn = 56;

/* [Grip section] */
sa = 24;           // half width (x): 48 mm wide
sb = 29.5;         // half depth (y): 59 mm front to back
sn = 2.6;          // section shape: 2 = ellipse, higher = fuller "remote" shape
wall = 3;
front_t = 6;       // front wall at the keys (key cap stem length)
base_h = 14; band_h = 10; cap_h = 8; panel_t = 3;

/* [Donated ESP32 board - all GUESS, measure the real board] */
board_l = 115; board_w = 32; board_t = 1.6;
holder_l = 77; holder_w = 21; holder_h = 20;     // 18650 holder on the back of the PCB
parts_h = 3.5;     // tallest part on the PCB's key side
header_dir = "up"; // header pins: "up" (toward the keys) or "down" (beside the holder); both fit
// Radio: the board's PCB antenna is the top end of its WROOM-32 module (GUESS: module at the
// top end of the board, as on the common boards). Nothing metal and no wires within ~12 mm of it:
ant_clear = 10;    // extra room between the board's top end and the thumb button's microswitch
ant_zone = 27;     // GUESS: module length from the board's top end (no screws/wire crossings here)

/* [Buttons] */
tb_hole = 29.5; tb_bezel_d = 33; tb_body_d = 28;   // 30 mm thumb button (listing)
tb_depth = 33;     // GUESS depth below the panel incl. microswitch
key_d = 20;        // visible key cap
key_wire = 12;     // room behind the sled for Dupont plugs on the switch legs
sw = 6; sw_h = 7;  // 6x6 tactile switch, 7 mm tall (BerryBase KHT66 series)
led_d = 10.6; led_t = 3.2;   // 10 mm WS2812 module, GUESS thickness

/* [Hatch + screws] */
hatch_hw = 14;     // opening half width (holder 21 + finger room)
rebate = 1.5;      // hatch skin thickness = recess depth
m3_pilot = 2.6; m3_clear = 3.4; m3_head = 6.5;     // m3_pilot GUESS for PLA

/* [USB-C charging socket (bottom cap, back side)] */
usbc = true;       // false = old version: micro-USB plug through the bottom
// USB-C DIP breakout board with 5.1k on CC1/CC2 - board size GUESS, measure yours
usbc_pcb_w = 14; usbc_pcb_l = 16; usbc_pcb_t = 1.6;
usbc_sock_w = 8.94; usbc_sock_h = 3.26; usbc_sock_l = 7.4;   // receptacle, USB-C standard size
usbc_overhang = 0.8;   // GUESS: how far the socket sticks out past the PCB edge
usbc_z = 10;           // socket centre height above the table
usbc_flat_y = 30;      // flat face cut into the back of the pommel
usbc_wall = 1.2;       // wall left around the socket hole
usbc_hole_w = 9.6; usbc_hole_h = 3.9;   // socket hole (stadium)
usbc_plug_w = 13.5; usbc_plug_h = 8;    // recess for the cable plug's overmould (max 12.35 x 6.5 in the USB-C spec)

// ---------- derived ----------
cols = ["#ff8c1a", "#22d3ee", "#ff4fa3", "#3ddc5a"];   // A B C D
body_col = "#24407a"; cap_col = "#1c3366"; sled_col = "#3d5fa3"; hatch_col = "#2f5296";
board_z0 = base_h + 3; board_z1 = board_z0 + board_l;
holder_z0 = board_z0 + (board_l - holder_l)/2; holder_z1 = holder_z0 + holder_l;
pitch = (board_l - 28)/3;
key_z = [for (i = [0:3]) board_z1 - 14 - i*pitch];    // A B C D, top to bottom
key_x = -3;
led_dx = -4; sw_dx = key_d/2 - 4.5;
plane_y = -sb + front_t;
sled_y0 = plane_y + 0.3; sled_t = 9;
pcb_y = sled_y0 + sled_t + key_wire + parts_h;          // PCB key-side face
holder_y0 = pcb_y + board_t;
split_y = holder_y0 + 1;                                // halves split plane
col_z0 = key_z[3] - key_d/2 - 6; col_z1 = key_z[0] + key_d/2 + 6;
band_z0 = board_z1 + 2 + ant_clear + tb_depth - cap_h - band_h;   // thumb button switch ant_clear + 2 mm above the board
cap_z0 = band_z0 + band_h; top_z = cap_z0 + cap_h;
hz0 = holder_z0 - 6; hz1 = holder_z1 + 2;               // hatch opening (z)
hr0 = hz0 - 6; hr1 = hz1 + 11;                          // hatch outline
screw_z = hz1 + 5.5;
seam_z = [base_h + 26, board_z1 - ant_zone - 3, board_z1 + 6];   // bosses on the split plane
seam_screw_z = [seam_z[0], seam_z[1]];   // 4 x M3: 2 near the bottom, 2 just below the radio module (no steel by the antenna)
pin_z = seam_z[2];                       // top bosses: 1.75 mm filament pins (10 mm, plastic) align the halves; the top cap's snap legs lock the top
wire_x = [8, 14];                        // wire tunnel ribs (back half, above the holder): leads to the top cap stay
wire_gap = 10;                           //   this far behind the PCB, away from the antenna
notch_z = board_z1 - ant_zone - 15;      // notch in the +x PCB rail: leads pass from the header side to the back below the module
pin_d = 2.0;                             // hole for 1.75 mm filament, GUESS clearance
seam_x = board_w/2 + 4.5;
ring_z = [for (z = [hz0 + 6 : 10 : hz1 - 6]) z];

// ---------- section ----------
function sgn(v) = v < 0 ? -1 : 1;
module section2d() {
  polygon([for (i = [0:143]) let(t = i*2.5 + 1.25, c = cos(t), s = sin(t))
    [sa*sgn(c)*pow(abs(c), 2/sn), sb*sgn(s)*pow(abs(s), 2/sn)]]);
}
module sec(o = 0) { if (o == 0) section2d(); else offset(delta = o) section2d(); }
module ext(o, z0, h) { translate([0, 0, z0]) linear_extrude(h) sec(o); }

// ---------- grip ----------
// ribs = false leaves out the back-half wire tunnel: its ribs start exactly on the split
// plane, and cutting them there gives the front half zero-thickness faces (not 2-manifold).
module grip_solid(ribs = true) {
  difference() {
    union() {
      difference() { ext(0, base_h, band_z0 - base_h); ext(-wall, base_h - 1, band_z0 - base_h + 2); }
      intersection() {
        ext(-wall + 0.05, base_h, band_z0 - base_h);
        union() {
          // thickened front wall behind the keys
          translate([-30, -sb - 1, col_z0]) cube([60, plane_y + sb + 1, col_z1 - col_z0]);
          // seam bosses on the split plane
          for (s = [-1, 1], z = seam_z) translate([s*seam_x, split_y, z]) rotate([90, 0, 0]) cylinder(d = 7, h = 16, center = true);
          // PCB edge rails (front half)
          for (s = [-1, 1]) difference() {
            translate([s > 0 ? board_w/2 - 1.2 : -40, pcb_y - 2, base_h + 9]) cube([40 - board_w/2 + 1.2, split_y - pcb_y + 1.5, board_z1 + 2 - base_h - 9]);
            translate([s > 0 ? board_w/2 - 1.6 : -board_w/2 - 0.4, pcb_y - 0.2, board_z0]) cube([2, board_t + 0.4, board_l]);
            // wire notch (+x rail only), below the radio module
            if (s > 0) translate([board_w/2 + 0.5, pcb_y - 3, notch_z]) cube([30, split_y - pcb_y + 4, 6]);
          }
          // wire tunnel in the back half, above the holder: 2 ribs + a cover the leads pass behind
          // (prints from the split face up, the cover is a 5 mm bridge)
          if (ribs) {
            for (x = wire_x) translate([x, split_y, holder_z1 + 3]) cube([1.2, sb, band_z0 - 9 - holder_z1 - 3]);
            translate([wire_x[0], split_y + wire_gap, holder_z1 + 3]) cube([wire_x[1] - wire_x[0] + 1.2, 1.2, band_z0 - 9 - holder_z1 - 3]);
          }
          // hatch screw boss above the opening
          translate([0, sb + 1, screw_z]) rotate([90, 0, 0]) cylinder(d = 9, h = 11);
        }
      }
    }
    // keys: hole + flange recess
    for (z = key_z) {
      translate([key_x, -sb - 2, z]) rotate([-90, 0, 0]) cylinder(d = key_d + 0.4, h = front_t + 3);
      translate([key_x, plane_y - 1.9, z]) rotate([-90, 0, 0]) cylinder(d = key_d + 4.6, h = 2);
    }
    for (z = [col_z0 + 4, col_z1 - 4]) translate([key_x + 1, plane_y - 5, z]) rotate([-90, 0, 0]) cylinder(d = m3_pilot, h = 5.5);
    // seam screws: head from the front, pilot in the back half
    for (s = [-1, 1], z = seam_screw_z) translate([s*seam_x, split_y, z]) rotate([90, 0, 0]) {
      translate([0, 0, -9]) cylinder(d = m3_pilot, h = 9.5);
      cylinder(d = m3_clear, h = 40); translate([0, 0, 8]) cylinder(d = m3_head, h = 40); }
    // locating pins in the top bosses: a 10 mm piece of 1.75 mm filament, 6 mm into each half
    for (s = [-1, 1]) translate([s*seam_x, split_y, pin_z]) rotate([90, 0, 0]) cylinder(d = pin_d, h = 12, center = true);
    // battery hatch: opening, recess for the hatch skin, screw pilot
    translate([-hatch_hw, split_y + 0.5, hz0]) cube([2*hatch_hw, sb, hz1 - hz0]);
    intersection() {
      difference() { ext(1, hr0 - 1, hr1 - hr0 + 2); ext(-rebate, hr0 - 2, hr1 - hr0 + 4); }
      translate([-hatch_hw - 3, split_y + 0.5, hr0]) cube([2*hatch_hw + 6, sb, hr1 - hr0]);
    }
    translate([0, sb + 2, screw_z]) rotate([90, 0, 0]) cylinder(d = m3_pilot, h = 12);
    // snap-leg grooves for the caps
    for (z = [band_z0 - 6, base_h + 4.5]) translate([0, 0, z]) linear_extrude(3) difference() { sec(-wall + 1.1); sec(-wall - 0.5); }
    // grip rings on the sides only
    for (z = ring_z) translate([0, 0, z]) linear_extrude(2) difference() {
      sec(1); sec(-0.8); square([2*hatch_hw + 8, 140], center = true); }
    // power switch window (side), GUESS position
    translate([sa - 7, pcb_y - 4, board_z0 + 4]) cube([12, 9, 12]);
  }
}
// Print: lying on the split face (outside up), no supports.
module half_front() { color(body_col) intersection() { grip_solid(ribs = false);translate([-60, -60, -1]) cube([120, 60 + split_y, 300]); } }
// Print: lying on the split face (outside up), no supports.
module half_back()  { color(body_col) intersection() { grip_solid(); translate([-60, split_y, -1]) cube([120, 60, 300]); } }

// ---------- battery hatch ----------
// Print: outside down on a curved-surface-friendly brim, or inside down; small part.
module hatch() {
  color(hatch_col) difference() {
    union() {
      // skin in the recess
      intersection() {
        difference() { ext(0, hr0, hr1 - hr0); ext(-rebate, hr0 - 1, hr1 - hr0 + 2); }
        translate([-hatch_hw - 2.7, split_y + 0.5, hr0 + 0.3]) cube([2*hatch_hw + 5.4, sb, hr1 - hr0 - 0.6]);
      }
      // plug filling the opening (down to the inner wall)
      intersection() {
        difference() { ext(-0.2, hz0, hz1 - hz0); ext(-wall, hz0 - 1, hz1 - hz0 + 2); }
        translate([-hatch_hw + 0.3, split_y + 0.5, hz0 + 0.3]) cube([2*hatch_hw - 0.6, sb, hz1 - hz0 - 0.6]);
      }
      // hook tongue under the shell's bottom edge, joined to the plug
      intersection() {
        difference() { ext(-wall - 0.2, hz0 - 5, 8.3); ext(-wall - 1.7, hz0 - 6, 10.3); }
        translate([-8, split_y + 0.5, hz0 - 5]) cube([16, sb, 8.3]);
      }
      intersection() {
        difference() { ext(-1, hz0 + 0.3, 3); ext(-wall - 1.7, hz0, 4); }
        translate([-8, split_y + 0.5, hz0 + 0.3]) cube([16, sb, 3]);
      }
    }
    translate([0, sb + 2, screw_z]) rotate([90, 0, 0]) { cylinder(d = m3_clear, h = 10); translate([0, 0, 0.5]) cylinder(d1 = 7.5, d2 = 3.4, h = 2.05); }
  }
}

// USB-C derived
usbc_in_y = usbc_flat_y - usbc_wall;                   // PCB outer edge sits against this wall
usbc_pz0 = usbc_z - usbc_sock_h/2 - usbc_pcb_t;        // PCB underside
usbc_py0 = usbc_in_y - usbc_pcb_l;                     // PCB inner edge
usbc_scr = [0, usbc_py0 - m3_head/2 - 0.3];            // M3 x 6 screw: its head stops the PCB sliding inward

// ---------- caps, band ----------
module snap_legs(z0, z1, zb) {
  for (s = [-1, 1]) intersection() {
    translate([s > 0 ? 0 : -60, -4, 0]) cube([60, 8, 400]);
    union() {
      translate([0, 0, z0]) linear_extrude(z1 - z0) difference() { sec(-wall - 0.15); sec(-wall - 3); }
      translate([0, 0, zb]) linear_extrude(2) difference() { sec(-wall + 0.95); sec(-wall - 1); }
    }
  }
}
// Print: top down (flat panel on the bed); the legs point up.
module top_cap() {
  color(cap_col) difference() {
    union() {
      difference() {
        hull() { ext(0, cap_z0, 0.01); ext(3, top_z - 2.5, 0.01); ext(0.5, top_z - 0.01, 0.01); }
        ext(-wall, cap_z0 - 1, cap_h - panel_t + 1);
      }
      snap_legs(band_z0 - 6, top_z - panel_t + 0.01, band_z0 - 5.5);
      // LED holders: #1 (band, faces out) front, #0 (thumb, faces the clear body) back
      translate([-6, -sb + wall + 3.5, band_z0 + 0.5]) cube([12, 2, top_z - panel_t - band_z0 - 0.49]);
      translate([-6, tb_body_d/2 + 4.2, band_z0 + 0.5]) cube([12, 2, top_z - panel_t - band_z0 - 0.49]);
    }
    translate([0, 0, cap_z0 - 20]) cylinder(d = tb_hole, h = cap_h + 25);
  }
}
// Print: flat, natural/clear PLA.
module band(c = player_col) { color(c, 0.75) difference() { ext(0, band_z0, band_h); ext(-wall + 0.1, band_z0 - 1, band_h + 2); } }
// Print: flat bottom on the bed.
module bottom_cap() {
  color(cap_col) difference() {
    union() {
      difference() {
        hull() { ext(2.5, 0, 0.01); ext(4, 1.5, 2); ext(0, base_h - 0.01, 0.01); }
        translate([0, 0, 3]) linear_extrude(base_h) sec(-wall - 3);
      }
      snap_legs(base_h - 1, base_h + 8, base_h + 5);
      if (usbc) {
        // rails under the PCB's side edges + screw boss behind its inner edge
        for (s = [-1, 1]) translate([s*(usbc_pcb_w/2 - 1.5) - 1.5, usbc_py0, 2]) cube([3, usbc_pcb_l, usbc_pz0 - 2]);
        translate([usbc_scr[0], usbc_scr[1], 2]) cylinder(d = 8, h = usbc_pz0 - 2);
      }
    }
    if (usbc) {
      // pocket for the PCB in the thick back wall (holds it at the outer end)
      translate([-usbc_pcb_w/2 - 0.3, usbc_py0, usbc_pz0]) cube([usbc_pcb_w + 0.6, usbc_pcb_l + 0.01, usbc_pcb_t + usbc_sock_h + 0.5]);
      // socket hole through the remaining wall
      translate([0, usbc_in_y - 1, usbc_z]) rotate([-90, 0, 0]) hull() for (s = [-1, 1])
        translate([s*(usbc_hole_w - usbc_hole_h)/2, 0, 0]) cylinder(d = usbc_hole_h, h = usbc_wall + 5);
      // flat face + recess so the cable plug goes all the way in
      translate([-usbc_plug_w/2, usbc_flat_y, usbc_z - usbc_plug_h/2]) cube([usbc_plug_w, 15, usbc_plug_h]);
      // pilot for the M3 x 6 screw (blind, 0.8 mm floor left under it)
      translate([usbc_scr[0], usbc_scr[1], 0.8]) cylinder(d = m3_pilot, h = 20);
    } else {
      translate([-6.5, pcb_y - 9, -1]) cube([13, 9.5, 10]);              // micro-USB plug opening (GUESS position)
      translate([-3, -sb - 6, -1]) cube([6, sb + 6 + pcb_y - 4, 4]);     // cable groove to the front (right-angle plug)
    }
    for (a = [30, 150, 270]) rotate(a) translate([sa - 7, 0, -0.01]) cylinder(d = 8.5, h = 1);   // rubber feet
  }
}

// ---------- keys ----------
// Print: flange down, translucent PLA.
module key_cap(i = 0) { color(cols[i], 0.85) { cylinder(d = key_d, h = front_t + 1.2); cylinder(d = key_d + 4, h = 1.5); } }
module key_caps_placed() { for (i = [0:3]) translate([key_x, plane_y, key_z[i]]) rotate([90, 0, 0]) key_cap(i); }
// Print: front face down.
module key_sled() {
  color(sled_col) difference() {
    translate([key_x - 10.5, sled_y0, col_z0 + 0.5]) cube([21, sled_t, col_z1 - col_z0 - 1]);
    for (z = key_z) {
      translate([key_x + led_dx, sled_y0 - 0.01, z]) rotate([-90, 0, 0]) cylinder(d = led_d, h = led_t);
      translate([key_x + sw_dx - sw/2 - 0.1, sled_y0 - 0.01, z - sw/2 - 0.1]) cube([sw + 0.2, plane_y + sw_h - sled_y0, sw + 0.2]);
      for (dx = [-3.25, 3.25]) translate([key_x + sw_dx + dx - 0.6, sled_y0 - 0.5, z - 3.5]) cube([1.2, sled_t + 1, 7]);
      translate([key_x + led_dx - 2, sled_y0 + led_t - 0.5, z - 4]) cube([4, sled_t, 8]);
    }
    for (z = [col_z0 + 4, col_z1 - 4]) translate([key_x + 1, sled_y0 - 1, z]) rotate([-90, 0, 0]) { cylinder(d = m3_clear, h = sled_t + 2); translate([0, 0, sled_t - 2]) cylinder(d = m3_head, h = 5); }
  }
}

// ---------- stand-ins (not printed) ----------
module led_module(lit = undef) { color("#111111") cylinder(d = 10, h = 3); if (!is_undef(lit)) color(lit) translate([0, 0, -0.3]) cube([5, 5, 0.6], center = true); }
module thumb_button() {
  translate([0, 0, top_z]) { color("#eeeeee", 0.9) cylinder(d = tb_bezel_d, h = 3);
    color(player_col, 0.85) translate([0, 0, 3]) scale([1, 1, 0.35]) difference() { sphere(d = 25); translate([0, 0, -20]) cube(40, center = true); } }
  color("#dddddd", 0.6) translate([0, 0, top_z - tb_depth + 8]) cylinder(d = tb_body_d, h = tb_depth - 8 - 0.01);
  color("#333333") translate([-7, -5, top_z - tb_depth]) cube([14, 10, 8]);
}
module top_leds() {
  translate([0, -sb + wall + 0.5, band_z0 + band_h/2]) rotate([-90, 0, 0]) led_module(player_col);
  translate([0, tb_body_d/2 + 1.2, band_z0 + band_h/2]) rotate([-90, 0, 0]) led_module(player_col);
}
module key_parts() {
  for (i = [0:3]) {
    translate([key_x + led_dx, sled_y0, key_z[i]]) rotate([-90, 0, 0]) led_module(cols[i]);
    color("#222222") translate([key_x + sw_dx - sw/2, plane_y + 0.01, key_z[i] - sw/2]) cube([sw, sw_h, sw]);
    color("#555555") for (dx = [-3.25, 3.25]) translate([key_x + sw_dx + dx - 1.25, sled_y0 + sled_t, key_z[i] - 1.25]) cube([2.5, 12, 2.5]);
  }
}
module cell(lifted = false) {
  if (lifted) color("#2e9d4a") translate([0, holder_y0 + holder_h + 22, holder_z0 + 20]) rotate([-25, 0, 0]) cylinder(d = 18.4, h = 65);
  else color("#2e9d4a") translate([0, holder_y0 + holder_h/2 + 1, holder_z0 + (holder_l - 65)/2]) cylinder(d = 18.4, h = 65);
}
module board_dummy(cell_out = false) {
  color("#1f5f99") translate([-board_w/2, pcb_y, board_z0]) cube([board_w, board_t, board_l]);
  color("#222222") difference() {
    translate([-holder_w/2, holder_y0, holder_z0]) cube([holder_w, holder_h, holder_l]);
    translate([-holder_w/2 + 1.5, holder_y0 + 2, holder_z0 + 3]) cube([holder_w - 3, holder_h, holder_l - 6]);
  }
  cell(cell_out);
  color("#aaaaaa") translate([-9, pcb_y - parts_h, board_z1 - 27]) cube([18, parts_h, 25.5]);
  color("#999999") translate([-4, pcb_y - 3, board_z0 - 1]) cube([8, 3, 6]);
  for (s = [-1, 1]) {
    color("#111111") translate([s*14.5 - 1.25, header_dir == "down" ? holder_y0 : pcb_y - 8.5, board_z0 + 12]) cube([2.5, 8.5, 90]);
    color("#555555") for (z = [20, 32, 44, 56]) translate([s*14.5 - 1.3, header_dir == "down" ? holder_y0 + 2 : pcb_y - 17, board_z0 + z]) cube([2.6, 15, 2.6]);
  }
}
// USB-C board + short right-angle micro-USB cable into the board's own micro-USB socket
module usbc_parts() {
  color("#2a2a8a") translate([-usbc_pcb_w/2, usbc_py0, usbc_pz0]) cube([usbc_pcb_w, usbc_pcb_l, usbc_pcb_t]);
  color("#c8c8c8") translate([0, usbc_in_y + usbc_overhang, usbc_z]) rotate([90, 0, 0]) hull() for (s = [-1, 1])
    translate([s*(usbc_sock_w - usbc_sock_h)/2, 0, 0]) cylinder(d = usbc_sock_h, h = usbc_sock_l);
  color("#e0c060") for (i = [0:3]) translate([-3.81 + i*2.54, usbc_py0 + 1.5, usbc_pz0 + usbc_pcb_t]) cylinder(d = 1.4, h = 0.3);   // solder holes
  color("#888888") translate([usbc_scr[0], usbc_scr[1], usbc_pz0]) cylinder(d = m3_head, h = 2.5);      // M3 x 6 head
  // right-angle micro-USB plug (GUESS size) in the board's socket, cable to the USB-C board
  color("#333333") translate([-5.5, pcb_y - 6, board_z0 - 1 - 9]) cube([11, 7, 9]);
  color("#999999") translate([-3.8, pcb_y - 2.9, board_z0 - 1 - 0.5]) cube([7.6, 2.6, 1]);
  color("#222222") for (p = [[[0, pcb_y + 1, board_z0 - 6], [0, 6, 9]], [[0, 6, 9], [0, usbc_py0 + 1.5, usbc_pz0 + 3]]])
    hull() for (q = p) translate(q) sphere(d = 3.5, $fn = 12);
}
module electronics(cell_out = false) { thumb_button(); top_leds(); key_parts(); board_dummy(cell_out); if (usbc) usbc_parts(); }
module screw_head() { color("#bbbbbb") translate([0, sb - 0.8, screw_z]) rotate([-90, 0, 0]) cylinder(d = 6, h = 1.2); }

// rough adult hand for scale (palm ~85 mm wide)
module hand() {
  rr = max(sa, sb) + 8;
  color([0.93, 0.74, 0.62, 0.55]) {
    for (k = [0:3]) translate([0, 0, key_z[0] - 8 - k*21]) rotate_extrude(angle = 235, $fn = 40) translate([rr, 0]) circle(r = 9 - k*0.6);
    hull() { for (z = [key_z[0] - 8, key_z[0] - 70]) translate([sa + 12, sb*0.3, z]) sphere(r = 14); translate([sa + 6, -sb*0.4, key_z[0] - 60]) sphere(r = 12); }
    hull() { translate([sa + 8, -sb*0.4, key_z[0] - 20]) sphere(r = 11); translate([key_x + 12, -sb - 7, key_z[0] + 2]) sphere(r = 9); }
  }
}

// ---------- views ----------
module shell_parts() { render() half_front(); render() half_back(); top_cap(); band(); bottom_cap(); key_sled(); key_caps_placed(); }
module assembly(cell_out = false, hatch_on = true) {
  shell_parts();
  if (hatch_on) { render() hatch(); screw_head(); }
  if (show_electronics) electronics(cell_out);
}
module exploded() {
  e = 40;
  translate([0, -e, 0]) { render() half_front(); }
  translate([0, 2*e, 0]) { render() half_back(); }
  translate([0, 3.3*e, 0]) render() hatch();
  translate([0, 0, 1.3*e]) { top_cap(); if (show_electronics) thumb_button(); }
  translate([0, 0, 0.7*e]) { band(); if (show_electronics) top_leds(); }
  translate([0, 0, -e]) bottom_cap();
  translate([0, -2*e, 0]) { key_sled(); if (show_electronics) key_parts(); }
  translate([0, -3*e, 0]) key_caps_placed();
  if (show_electronics) board_dummy();
}
module cut_box() { translate([-100, -100, -10]) cube([100 + key_x, 200, 400]); }
if (part == "assembly") assembly();
else if (part == "exploded") exploded();
else if (part == "hatch_open") { assembly(true, false); translate([0, 45, -25]) rotate([-15, 0, 0]) render() hatch(); }
else if (part == "section") {
  color(body_col) render() intersection() { grip_solid(); cut_box(); }
  color(cap_col) render() intersection() { union() { top_cap(); bottom_cap(); } cut_box(); }
  color(hatch_col) render() intersection() { hatch(); cut_box(); }
  intersection() { union() { band(); key_sled(); key_caps_placed(); } cut_box(); }
  if (show_electronics) electronics();
}
else if (part == "hand") { assembly(); hand(); }
else if (part == "usbc_section") {   // bottom cap cut through x = 0, with the USB-C parts
  color(cap_col) render() intersection() { bottom_cap(); translate([-100, -100, -10]) cube([100, 200, 400]); }
  color(body_col) render() intersection() { grip_solid(); translate([-100, -100, -10]) cube([100, 200, 60]); }
  usbc_parts(); board_dummy();
}
else if (part == "usbc_cap") { bottom_cap(); usbc_parts(); }
else if (part == "half_front") half_front();
else if (part == "half_back") half_back();
else if (part == "hatch") hatch();
else if (part == "top_cap") top_cap();
else if (part == "band") band();
else if (part == "bottom_cap") bottom_cap();
else if (part == "key_sled") key_sled();
else if (part == "key_cap") key_cap(key_cap_i);
