// =====================================================================
// Gettic's Game Show - HANDHELD BUZZER (v2, variant C "oval remote")
// OpenSCAD 2021.01+.  All sizes in mm.  z = handle axis (z = 0 = table).
// Front = -y (A-D keys), back = +y (battery hatch).
//
//  - Oval grip 48 wide x 59 deep, about 174 mm tall incl. the thumb button.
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
//  - BOTTOM: flat pommel to stand on; micro-USB slot + cable groove; power
//    switch window in the side.
//
// Parts (each prints without supports; see "Print" notes per module):
//   half_front, half_back  - the grip, split front/back, 4 x M3 screws + 2 filament pins
//   hatch                  - battery cover, 1 x M3 screw (+ optional M3 insert)
//   top_cap                - holds the thumb button, 2 snap legs
//   band                   - translucent emitter ring (natural/clear PLA)
//   bottom_cap             - pommel, 2 snap legs
//   key_sled               - 4 switches + 4 LEDs, 2 x M3 into the front half
//   key_cap                - x4, translucent PLA (key_cap_i selects the colour preview)
// The caps' snap legs are locked in grooves when the two halves close.
// Material: PLA first, PETG if parts break. Sizes marked GUESS: not confirmed.
// Fit of printed parts, light coupling and hand comfort: not checked.
// Firmware: 6 LEDs, chain order 0 thumb, 1 band, 2 A, 3 B, 4 C, 5 D.
// =====================================================================

/* [Show] */
part = "assembly"; // [assembly, exploded, hatch_open, section, hand, half_front, half_back, hatch, top_cap, band, bottom_cap, key_sled, key_cap]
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
band_z0 = board_z1 + 2 + tb_depth - cap_h - band_h;     // thumb button bottom just above the board
cap_z0 = band_z0 + band_h; top_z = cap_z0 + cap_h;
hz0 = holder_z0 - 6; hz1 = holder_z1 + 2;               // hatch opening (z)
hr0 = hz0 - 6; hr1 = hz1 + 11;                          // hatch outline
screw_z = hz1 + 5.5;
seam_z = [base_h + 26, (base_h + board_z1)/2 + 6, board_z1 + 6];   // bosses on the split plane
seam_screw_z = [seam_z[0], seam_z[2]];   // 4 x M3: 2 near the bottom, 2 near the top (the caps' snap legs lock the ends too)
pin_z = seam_z[1];                       // middle bosses: 1.75 mm filament pins (10 mm) keep the halves aligned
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
module grip_solid() {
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
    // locating pins in the middle bosses: a 10 mm piece of 1.75 mm filament, 6 mm into each half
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
module half_front() { color(body_col) intersection() { grip_solid(); translate([-60, -60, -1]) cube([120, 60 + split_y, 300]); } }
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
      hull() { ext(2.5, 0, 0.01); ext(4, 1.5, 2); ext(0, base_h - 0.01, 0.01); }
      snap_legs(base_h - 1, base_h + 8, base_h + 5);
    }
    translate([0, 0, 3]) linear_extrude(base_h) sec(-wall - 3);
    translate([-6.5, pcb_y - 9, -1]) cube([13, 9.5, 10]);              // micro-USB plug opening (GUESS position)
    translate([-3, -sb - 6, -1]) cube([6, sb + 6 + pcb_y - 4, 4]);     // cable groove to the front (right-angle plug)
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
module electronics(cell_out = false) { thumb_button(); top_leds(); key_parts(); board_dummy(cell_out); }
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
else if (part == "half_front") half_front();
else if (part == "half_back") half_back();
else if (part == "hatch") hatch();
else if (part == "top_cap") top_cap();
else if (part == "band") band();
else if (part == "bottom_cap") bottom_cap();
else if (part == "key_sled") key_sled();
else if (part == "key_cap") key_cap(key_cap_i);
