// Pictures for code\docs\build-hub.md (one picture per step), from the real compact hub model.
// Render one with (camera = eye x,y,z, centre x,y,z), output into code\docs\img\:
//   openscad.com -o hub_03_tray_pi_radio.png -D "step=3" --camera=-170,-200,300,45,90,45 --imgsize=1000,800
//     --colorscheme=Tomorrow --projection=p hub_steps.scad
// Cameras used: 1 -330,-420,480,45,85,55 | 2 -150,-170,260,45,90,25 | 3 -170,-200,300,45,90,45
//               4 -200,-330,300,45,80,30 | 5 230,420,200,45,150,25 | 6 -240,-290,420,45,90,60
include <../hub/hub_case_compact.scad>
part = "none";          // switch off the case file's own output
step = 1;
$fn = 40;

module arrow(len = 25, col = "#e53935") { color(col) { cylinder(d = 3, h = len - 8); translate([0, 0, len - 8]) cylinder(d1 = 8, d2 = 0, h = 8); } }
module arrow_down(p, len = 25) { translate(p) rotate([180, 0, 0]) arrow(len); }
module m3_down(p, l = 10) { color("#bbbbbb") translate(p) { cylinder(d = 6, h = 2); translate([0, 0, -l]) cylinder(d = 3, h = l); } }
module pi_placed(lift = 0) { translate([pi_x1, pi_y1, pi_bot + lift]) rotate([0, 0, 180]) pi_dummy(); }
module esp_placed(lift = 0) { translate([esp_x0 + esp_l, esp_y0 + esp_w, tray_top + esp_standoff_h + lift]) rotate([0, 0, 180]) esp_dummy(); }

// 1: every part, spread out
if (step == 1) {
  shell(); bar_in_place(20); hatches();
  translate([0, 0, 75]) lid();
  translate([0, 0, 35]) { tray(); pi_placed(12); esp_placed(12); }
  translate([0, -40*cos(tilt), 40*sin(tilt)]) { front_panel(); lcd_dummy(); }
  translate([ssd_x0, ssd_y0, floor_t + 8]) ssd_dummy(); power_dummies();
}
// 2: SSD into the floor, USB adapter clamped by the bar (2 screws)
if (step == 2) {
  shell(); hatches();
  translate([ssd_x0, ssd_y0, floor_t + 25]) ssd_dummy();
  bar_in_place(45);
  arrow_down([ssd_x0 + ssd_w/2, ssd_y0 + ssd_l/2, floor_t + 60], 25);
  for (xx = ad_pad_x()) m3_down([xx, ad_front + ad_l/2, floor_t + ad_h + 62]);
}
// 3: tray over the SSD (4 screws), then the Pi and the radio onto the tray (M2.5)
if (step == 3) {
  shell(); hatches(); bar_in_place();
  translate([ssd_x0, ssd_y0, floor_t]) ssd_dummy();
  translate([0, 0, 25]) tray();
  pi_placed(55); esp_placed(55);
  for (p = tray_holes()) m3_down([p.x, p.y, tray_top + 32]);
  arrow_down([OX/2, y_bi - 30, pi_top + 95], 25);
}
// 4: screen onto the front panel (4 x M2.5), panel onto the slope (4 x M3)
if (step == 4) {
  shell(); tray(); bar_in_place(); hatches();
  translate([ssd_x0, ssd_y0, floor_t]) ssd_dummy(); pi_placed(); esp_placed(); power_dummies();
  translate([0, -50*cos(tilt), 50*sin(tilt)]) { front_panel(); lcd_dummy(); }
}
// 5: power at the back: USB-C socket, switch, micro-USB plug
if (step == 5) {
  shell(); tray(); bar_in_place(); hatches(); front_panel(); lcd_dummy();
  translate([ssd_x0, ssd_y0, floor_t]) ssd_dummy(); pi_placed(); esp_placed();
  power_dummies();
}
// 6: lid on (5 screws); hatches snap shut
if (step == 6) {
  shell(); tray(); bar_in_place(); hatches(); front_panel(); lcd_dummy();
  translate([ssd_x0, ssd_y0, floor_t]) ssd_dummy(); pi_placed(); esp_placed(); power_dummies();
  translate([0, 0, 40]) lid();
  for (p = lid_holes()) m3_down([p.x, p.y, wall_h + lid_t + 62]);
}
