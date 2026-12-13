// Pictures for code\docs\build-buzzer.md (one picture per step).
// Render one with (camera = eye x,y,z, centre x,y,z), output into code\docs\img\:
//   openscad.com -o buzzer_03_key_sled.png -D "step=3" --camera=230,330,260,0,10,75 --imgsize=1000,800
//     --colorscheme=Tomorrow --projection=p buzzer_steps.scad
// Cameras used: 1 -640,-600,430,0,0,85 | 2-4 230,330,260,0,10,75 | 5 150,-190,140,0,0,38 | 6 440,560,330,0,0,90
//               7 430,-200,260,0,15,85 | 8 210,430,280,0,20,80 | 9 330,330,220,0,20,80
//               10 (buzzer_05b_usbc.png) 110,-90,120,0,14,10
// Uses the real model, so the pictures follow every change to buzzer_case.scad.
include <../buzzer/buzzer_case.scad>
part = "none";          // switch off the case file's own output
step = 1;
$fn = 48;

module arrow(len = 25, col = "#e53935") { color(col) { cylinder(d = 3, h = len - 8); translate([0, 0, len - 8]) cylinder(d1 = 8, d2 = 0, h = 8); } }
module arrow_y(p, len = 25) { translate(p) rotate([90, 0, 0]) arrow(len); }          // points -y
module arrow_z(p, len = 25, down = true) { translate(p) rotate(down ? [180, 0, 0] : [0, 0, 0]) arrow(len); }
module m3(p, rot = [90, 0, 0], l = 12) { color("#bbbbbb") translate(p) rotate(rot) { cylinder(d = 6, h = 2); cylinder(d = 3, h = l); } }
module inside_front() { render() half_front(); key_caps_placed(); key_sled(); key_parts(); }

// 1: every part, spread out
if (step == 1) exploded();
// 2: key caps into the front half (from the inside)
if (step == 2) {
  render() half_front();
  translate([0, 30, 0]) key_caps_placed();
  for (z = key_z) arrow_y([key_x, 26, z], 18);
}
// 3: switches + LEDs into the sled, sled onto the caps, 2 screws
if (step == 3) {
  render() half_front(); key_caps_placed();
  translate([0, 35, 0]) { key_sled(); key_parts(); }
  for (z = [60, 100]) arrow_y([16, 40, z], 22);
  for (z = [col_z0 + 4, col_z1 - 4]) m3([key_x + 1, 60, z]);
}
// 4: the board slides into the rails, flat side toward the keys
if (step == 4) {
  inside_front();
  translate([0, 45, 0]) board_dummy();
  for (z = [50, 110]) arrow_y([sa - 4, 52, z], 30);
}
// 5: thumb button into the top cap, LED holders
if (step == 5) {
  translate([0, 0, -board_z1]) {
    top_cap();
    translate([0, 0, 40]) thumb_button();
    arrow_z([0, 0, top_z + 34], 22);
    translate([0, 0, -18]) { band(); top_leds(); }
  }
}
// 10 (picture buzzer_05b_usbc): USB-C board slides into the bottom cap's back wall, 1 x M3 x 6 screw behind it
if (step == 10) {
  bottom_cap();
  translate([0, -14, 10]) {
    color("#2a2a8a") translate([-usbc_pcb_w/2, usbc_py0, usbc_pz0]) cube([usbc_pcb_w, usbc_pcb_l, usbc_pcb_t]);
    color("#c8c8c8") translate([0, usbc_in_y + usbc_overhang, usbc_z]) rotate([90, 0, 0]) hull() for (s = [-1, 1])
      translate([s*(usbc_sock_w - usbc_sock_h)/2, 0, 0]) cylinder(d = usbc_sock_h, h = usbc_sock_l);
    color("#222222") for (i = [0:3]) translate([-3.81 + i*2.54, usbc_py0 + 1.5, usbc_pz0 + usbc_pcb_t]) cylinder(d = 1.2, h = 14);
  }
  translate([0, usbc_py0 - 2, usbc_z + 12]) rotate([-90, 0, 0]) arrow(16);
  m3([usbc_scr[0], usbc_scr[1], usbc_pz0 + 22], [180, 0, 0], 6);
}
// 6: caps + band onto the front half (the USB-C board's right-angle plug goes into the board's micro-USB first)
if (step == 6) {
  inside_front(); board_dummy();
  translate([0, 0, 30]) { top_cap(); band(); thumb_button(); top_leds(); }
  translate([0, 0, -30]) { bottom_cap(); if (usbc) usbc_parts(); }
  arrow_z([sa - 6, 0, top_z + 42], 22);
  arrow_z([sa - 6, 0, -32], 22, false);
}
// 7: 2 filament pins, close with the back half, 4 screws from the front
if (step == 7) {
  render() half_front(); key_caps_placed(); key_sled(); top_cap(); band(); bottom_cap(); thumb_button();
  translate([0, 45, 0]) render() half_back();
  for (z = [40, 120]) arrow_y([sa - 4, 40, z], 28);
  for (s = [-1, 1], z = seam_screw_z) m3([s*seam_x, -sb - 22, z], [-90, 0, 0], 14);
  for (s = [-1, 1]) color("#ffd400") translate([s*seam_x, split_y + 20, pin_z]) rotate([90, 0, 0]) cylinder(d = 1.75, h = 10);
}
// 8: battery in (+ end as marked in the holder)
if (step == 8) { assembly(true, false); }
// 9: hatch: hook in at the bottom, swing shut, 1 screw
if (step == 9) {
  assembly(false, false);
  translate([0, sb, hz0]) rotate([-22, 0, 0]) translate([0, -sb, -hz0]) render() hatch();
  m3([0, sb + 30, screw_z + 30], [-90, 0, 0], 10);
}
