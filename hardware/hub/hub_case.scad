// =====================================================================
// Gettic's Game Show - hub case (Raspberry Pi 3 Model B hub)
// OpenSCAD 2021.01+.  All sizes in mm.
//
// Parts (each prints flat, no supports):
//   shell        floor + side walls + all inside mounts (print floor down)
//   lid          flat top with vents (print top face down)
//   front_panel  angled screen panel (print outer face down)
//   back_panel   connector panel (print outer face down)
//   ssd_bar      clamp bar for the SSD (print 2)
//   adapter_bar  clamp bar for the SATA-USB adapter head (print 1)
//
// Choose what to show with "part" (command line: -D 'part="lid"').
// Sizes marked GUESS are not confirmed: measure the real part and change
// the number here before printing. Fit of printed parts: not checked.
// =====================================================================

/* [Show] */
part = "assembly"; // [assembly, exploded, inside, shell, lid, front_panel, back_panel, ssd_bar, adapter_bar]
show_electronics = true; // grey/green stand-in parts in previews only
$fn = 40;

/* [Case] */
wall      = 3;     // side walls (strong for kids/stage)
floor_t   = 3;
lid_t     = 3;
corner_r  = 4;
inner_x   = 220;   // inside width
inner_y   = 160;   // inside depth (front lip to back panel)
wall_h    = 50;    // shell height, floor bottom to lid underside
clear     = 0.3;   // fit clearance

/* [Screws] */
m3_pilot  = 2.6;   // self-tapping M3 straight into the plastic (GUESS for PLA, test)
m3_clear  = 3.4;
m3_head   = 6.4;   // countersunk head
m25_pilot = 2.1;   // Pi / screen screws M2.5 self-tapping (GUESS)
bar_w     = 10;    // clamp bar width
bar_t     = 4;     // clamp bar thickness
pad       = 7;     // screw pad width beside the SSD / adapter

/* [Front screen panel] */
tilt      = 30;    // panel leans back this many degrees from vertical
panel_len = 50;    // panel length along the slope
panel_t   = 3;

/* [Raspberry Pi 3 Model B - official mechanical drawing] */
pi_l = 85; pi_w = 56; pi_t = 1.4;
pi_holes = [[3.5,3.5],[61.5,3.5],[3.5,52.5],[61.5,52.5]];
pi_standoff_h = 6;
pi_x = wall + 1;   // SD-card end 1 mm from the left wall -> card ends in the wall slot
pi_y = 60;         // HDMI / power side faces the front
sd_center_y  = 28;  // GUESS: SD slot centre along the short edge
sd_overhang  = 2.5; // GUESS: card sticks out past the board edge

/* [ESP32 hub radio - BerryBase NMCU-ESP32 48 x 26 mm] */
esp_l = 48; esp_w = 26;
esp_hole_inset = 2.5;   // GUESS (4 holes, positions not in the listing)
esp_standoff_h = 10;    // room for header pins pointing down (GUESS ~8.5 mm pins)
esp_x = wall + 3;       // antenna end next to the left plastic wall
esp_y = 122;

/* [2.5 inch SSD + SATA-USB adapter head] */
ssd_l = 100; ssd_w = 69.85;
ssd_h = 7;              // GUESS: 7 or 9.5 mm drive - measure
ssd_x = 141.5;
ssd_y = 48;             // SATA end faces the front
ssd_bar_y = [18, 82];   // clamp bar positions along the drive
rim_h = 3;
ad_l = 40; ad_w = 46; ad_h = 12;  // GUESS: adapter head size beyond the drive
ad_off_x = 0;                     // GUESS: head offset from drive centre

/* [Waveshare 2inch LCD Module (58 x 35 board, 40.8 x 30.6 picture)] */
lcd_l = 58; lcd_w = 35; lcd_pcb_t = 1.6;
lcd_glass_t = 2.5;            // GUESS: glass + frame height above the board
view_l = 40.8; view_w = 30.6; // picture area (Waveshare)
view_off = [0, 0];            // GUESS: picture offset from board centre
lcd_hole_inset = 2.5;         // GUESS: 4 corner holes

/* [Back panel connectors] */
// [label, x centre, z centre, shape, width/diameter, height, ear screw pitch, ear hole]
conn_z = 32;
conns = [
  ["5V IN",  24, conn_z, "round", 12.5, 0,  0,  0  ],  // USB-C nut socket (GUESS hole)
  ["ON/OFF", 50, conn_z, "round", 20.2, 0,  0,  0  ],  // KCD1 round rocker, 20 mm hole
  ["USB",    80, conn_z, "rect",  15,   8,  30, 3.2],  // Delock-type 15 x 8, 30 mm ears (GUESS for AliExpress part)
  ["USB",   117, conn_z, "rect",  15,   8,  30, 3.2],
  ["HDMI",  155, conn_z, "rect",  16,   7,  30, 3.2],  // GUESS
  ["LAN",   195, conn_z, "rect",  16.5, 14, 32, 3.2]   // GUESS
];
label_z = 14;

// ---------------------------------------------------------------------
OX = inner_x + 2*wall;            // outer width
OY = inner_y + 2*wall;            // outer depth (incl. back panel)
dz = panel_len * cos(tilt);
dy = panel_len * sin(tilt);
z_low = wall_h - dz;              // panel bottom edge height at the front

case_col  = "#24407a";
panel_col = "#2c4d8f";
lid_col   = "#24407a";

// local frame of the front panel: x, u (up the slope), w (outward)
module at_panel() {
  multmatrix([[1, 0, 0, 0],
              [0, sin(tilt), -cos(tilt), 0],
              [0, cos(tilt),  sin(tilt), z_low],
              [0, 0, 0, 1]]) children();
}

module rounded_box(x, y, z, r) {
  hull() for (i = [r, x-r], j = [r, y-r]) translate([i, j, 0]) cylinder(r=r, h=z);
}

module csk(h=20) { // countersunk M3 hole, head at z=0 going down
  translate([0,0,-h]) cylinder(d=m3_clear, h=h+0.1);
  translate([0,0,-(m3_head-m3_clear)/2]) cylinder(d1=m3_clear, d2=m3_head, h=(m3_head-m3_clear)/2+0.01);
  cylinder(d=m3_head, h=2);
}

// ============================ SHELL ==================================
module slope_cut() {
  cot = cos(tilt)/sin(tilt);
  translate([-1,0,0]) rotate([90,0,90]) linear_extrude(OX+2)
    polygon([[-10, z_low - 10*cot], [dy, wall_h], [dy, wall_h+30], [-10, wall_h+30]]);
}

module ssd_cradle() {
  x0 = ssd_x - clear; x1 = ssd_x + ssd_w + clear; y1 = ssd_y + ssd_l + clear;
  translate([x0-2, ssd_y, floor_t-0.1]) cube([2, ssd_l+clear+2, rim_h+0.1]);
  translate([x1,   ssd_y, floor_t-0.1]) cube([2, ssd_l+clear+2, rim_h+0.1]);
  translate([x0-2, y1,    floor_t-0.1]) cube([x1-x0+4, 2, rim_h+0.1]);
  for (yb = ssd_bar_y) {
    translate([x0-pad, ssd_y+yb-bar_w/2, floor_t-0.1]) cube([pad, bar_w, ssd_h-0.5+0.1]);
    translate([x1,     ssd_y+yb-bar_w/2, floor_t-0.1]) cube([pad, bar_w, ssd_h-0.5+0.1]);
  }
  // adapter head: side rails + bar pads
  ax0 = ssd_x + ssd_w/2 + ad_off_x - ad_w/2 - clear;
  ax1 = ssd_x + ssd_w/2 + ad_off_x + ad_w/2 + clear;
  ayc = ssd_y - ad_l/2;
  translate([ax0-2, ssd_y-ad_l, floor_t-0.1]) cube([2, ad_l, rim_h+0.1]);
  translate([ax1,   ssd_y-ad_l, floor_t-0.1]) cube([2, ad_l, rim_h+0.1]);
  translate([ax0-pad, ayc-bar_w/2, floor_t-0.1]) cube([pad, bar_w, ad_h-0.5+0.1]);
  translate([ax1,     ayc-bar_w/2, floor_t-0.1]) cube([pad, bar_w, ad_h-0.5+0.1]);
}
function ssd_pad_x() = [ssd_x - clear - pad/2, ssd_x + ssd_w + clear + pad/2];
function ad_pad_x() = [ssd_x + ssd_w/2 + ad_off_x - ad_w/2 - clear - pad/2,
                       ssd_x + ssd_w/2 + ad_off_x + ad_w/2 + clear + pad/2];

module tie_anchor(x, y) { // cable-tie loop
  translate([x, y, floor_t-0.1]) difference() {
    cube([10, 6, 5.1]);
    translate([3, -1, -0.1]) cube([4, 8, 2.7]);
  }
}

module card_holder() { // spare start card, stands in a slot (gravity keeps it)
  translate([55, 40, floor_t-0.1]) difference() {
    cube([16, 12, 12.1]);
    for (yy = [3, 7.6]) translate([2.2, yy, 1.1]) cube([11.6, 1.4, 12]);
  }
}

module shell_inside() {
  // Pi standoffs
  for (h = pi_holes) translate([pi_x+h.x, pi_y+h.y, floor_t-0.1]) cylinder(d=6, h=pi_standoff_h+0.1);
  // ESP32 standoffs
  for (i = [esp_hole_inset, esp_l-esp_hole_inset], j = [esp_hole_inset, esp_w-esp_hole_inset])
    translate([esp_x+i, esp_y+j, floor_t-0.1]) cylinder(d=6, h=esp_standoff_h+0.1);
  ssd_cradle();
  // ribs under the front panel (panel screws) + lid screw blocks
  for (xr = [wall, OX-wall-6]) {
    at_panel() translate([xr, 0, -8]) cube([6, panel_len, 8]);
    hull() {
      translate([xr, dy, 26]) cube([6, 8, wall_h-26]);
      translate([xr == wall ? wall : OX-wall-0.01, dy, 20]) cube([0.01, 8, 0.01]);
    }
  }
  // back corner posts (lid + back panel screws)
  for (xp = [wall, OX-wall-8]) translate([xp, OY-wall-10, floor_t-0.1]) cube([8, 10, wall_h-floor_t+0.1]);
  tie_anchor(105, 30); tie_anchor(105, 100); tie_anchor(95, 140);
  card_holder();
}

module shell_holes() {
  for (h = pi_holes) translate([pi_x+h.x, pi_y+h.y, floor_t+1]) cylinder(d=m25_pilot, h=pi_standoff_h);
  for (i = [esp_hole_inset, esp_l-esp_hole_inset], j = [esp_hole_inset, esp_w-esp_hole_inset])
    translate([esp_x+i, esp_y+j, floor_t+1]) cylinder(d=m25_pilot, h=esp_standoff_h);
  for (xx = ssd_pad_x(), yb = ssd_bar_y) translate([xx, ssd_y+yb, floor_t+0.5]) cylinder(d=m3_pilot, h=ssd_h);
  for (xx = ad_pad_x()) translate([xx, ssd_y-ad_l/2, floor_t+0.5]) cylinder(d=m3_pilot, h=ad_h);
  // front panel screws into ribs
  for (xx = [wall+3, OX-wall-3], u = [10, 40]) at_panel() translate([xx, u, -8.5]) cylinder(d=m3_pilot, h=9);
  // lid screws
  for (p = lid_holes()) translate([p.x, p.y, wall_h-14]) cylinder(d=m3_pilot, h=15);
  // back panel screws (horizontal into posts)
  for (p = back_holes()) translate([p.x, OY-wall-11, p.y]) rotate([-90,0,0]) cylinder(d=m3_pilot, h=11.1);
  // SD card slot + finger scoop in the left wall
  translate([-1, pi_y+sd_center_y-7, floor_t+pi_standoff_h-4.5]) cube([wall+2, 14, 6]);
  translate([0, pi_y+sd_center_y, floor_t+pi_standoff_h-1.5]) resize([4, 26, 14]) sphere(1);
  // side vents (right wall, low) and left wall behind the Pi
  for (z = [9, 16], y = [60, 90, 120]) translate([OX-wall-1, y, z]) cube([wall+2, 25, 3]);
  for (z = [30, 37], y = [70, 100]) translate([-1, y, z]) cube([wall+2, 22, 3]);
}
function lid_holes()  = [[wall+4, OY-wall-5], [OX-wall-4, OY-wall-5], [wall+3, dy+4], [OX-wall-3, dy+4]];
function back_holes() = [[wall+4, 12], [wall+4, 30], [OX-wall-4, 12], [OX-wall-4, 30]];

module shell() {
  color(case_col) difference() {
    union() {
      difference() {
        rounded_box(OX, OY, wall_h, corner_r);
        translate([wall, wall, floor_t]) cube([inner_x, OY, wall_h]);
      }
      shell_inside();
    }
    slope_cut();
    shell_holes();
  }
}

// ============================= LID ===================================
module lid() {
  color(lid_col) difference() {
    intersection() {
      translate([0, 0, wall_h]) rounded_box(OX, OY, lid_t, corner_r);
      translate([-1, dy, wall_h-1]) cube([OX+2, OY, lid_t+2]);
    }
    for (p = lid_holes()) translate([p.x, p.y, wall_h+lid_t]) csk();
    // vents over the Pi and the cable area
    for (i = [0:8]) translate([16+i*8, 72, wall_h-1]) cube([3, 40, lid_t+2]);
    for (i = [0:3]) translate([97+i*8, 72, wall_h-1]) cube([3, 40, lid_t+2]);
    // engraved name on top
    translate([OX/2, OY-26, wall_h+lid_t-0.6]) linear_extrude(1)
      text("GETTIC'S GAME SHOW", size=7, halign="center", valign="center", font="Liberation Sans:style=Bold");
  }
}

// ========================= FRONT PANEL ===============================
lcd_x0 = OX/2 - lcd_l/2;
lcd_u0 = panel_len/2 - lcd_w/2;
function lcd_holes() = [for (i = [lcd_hole_inset, lcd_l-lcd_hole_inset], j = [lcd_hole_inset, lcd_w-lcd_hole_inset]) [i, j]];

module front_panel() { color(panel_col) at_panel() front_panel_local(); }
module front_panel_local() {
  difference() {
    union() {
      cube([OX, panel_len, panel_t]);
      for (h = lcd_holes()) translate([lcd_x0+h.x, lcd_u0+h.y, -lcd_glass_t]) cylinder(d=5, h=lcd_glass_t+0.1);
    }
    // window with outward chamfer
    translate([OX/2+view_off.x, panel_len/2+view_off.y, 0]) hull() {
      translate([0,0,-0.1]) cube([view_l+1, view_w+1, 0.2], center=true);
      translate([0,0,panel_t+0.1]) cube([view_l+1+2*panel_t, view_w+1+2*panel_t, 0.2], center=true);
    }
    for (h = lcd_holes()) translate([lcd_x0+h.x, lcd_u0+h.y, -lcd_glass_t-0.1]) cylinder(d=m25_pilot, h=lcd_glass_t+panel_t-0.8);
    for (xx = [wall+3, OX-wall-3], u = [10, 40]) translate([xx, u, panel_t]) csk(panel_t+1);
  }
}

// ========================== BACK PANEL ===============================
module back_panel() {
  color(panel_col) difference() {
    translate([wall+clear, OY-wall, floor_t]) cube([inner_x-2*clear, wall, wall_h-floor_t-0.2]);
    for (c = conns) {
      if (c[3] == "round")
        translate([c[1], OY-wall-1, c[2]]) rotate([-90,0,0]) cylinder(d=c[4], h=wall+2);
      else {
        translate([c[1]-c[4]/2, OY-wall-1, c[2]-c[5]/2]) cube([c[4], wall+2, c[5]]);
        for (s = [-1, 1]) translate([c[1]+s*c[6]/2, OY-wall-1, c[2]]) rotate([-90,0,0]) cylinder(d=c[7], h=wall+2);
      }
      translate([c[1], OY-0.6, label_z]) rotate([90,0,180]) linear_extrude(1)
        text(c[0], size=4.5, halign="center", valign="center", font="Liberation Sans:style=Bold");
    }
    for (p = back_holes()) translate([p.x, OY, p.y]) rotate([-90,0,0]) csk(wall+1);
  }
}

// ========================== CLAMP BARS ===============================
module clamp_bar(span) {
  color(panel_col) difference() {
    cube([span + pad*2, bar_w, bar_t]);
    for (xx = [pad/2, span + pad*1.5]) translate([xx, bar_w/2, bar_t]) csk(bar_t+1);
  }
}
ssd_span = ssd_w + 2*clear;
ad_span  = ad_w + 2*clear;
module ssd_bar() clamp_bar(ssd_span);
module adapter_bar() clamp_bar(ad_span);

// ===================== STAND-IN ELECTRONICS ==========================
module pi_dummy() {
  color("#1d7a3a") difference() {
    cube([pi_l, pi_w, pi_t]);
    for (h = pi_holes) translate([h.x, h.y, -1]) cylinder(d=2.75, h=4);
  }
  color("silver") {
    translate([66.3, 2.3, pi_t]) cube([21.3, 16, 13.5]);         // LAN
    for (yc = [29, 47]) translate([70, yc-6.6, pi_t]) cube([17.2, 13.2, 15.6]); // USB
    translate([32-7.5, -1, pi_t]) cube([15, 11.5, 6.5]);          // HDMI
    translate([10.6-4, -1, pi_t]) cube([8, 5.6, 3]);              // micro-USB
  }
  color("#111") translate([7.1, 50, pi_t]) cube([50.8, 5.1, 8.5]); // GPIO header
  color("#333") translate([23, 25, pi_t]) cube([14, 14, 1.2]);
  color("#222") translate([53.5-3.5, -2, pi_t]) cube([7, 14, 6]);   // audio
  color("#c03030") translate([-sd_overhang, sd_center_y-5.5, -1.6]) cube([15, 11, 0.8]); // SD card
}

module esp_dummy() {
  color("#1a1a1a") cube([esp_l, esp_w, 1.6]);
  color("#0b2a55") translate([0, 0.25, 1.6]) cube([6, 25.5, 0.8]);    // antenna part
  color("silver") translate([6, 3.5, 1.6]) cube([12, 19, 2.4]);       // shield can
  color("silver") translate([esp_l-5, esp_w/2-4, 1.6]) cube([6, 8, 3]); // micro-USB
  color("#111") for (yy = [0.8, esp_w-3.3]) translate([4, yy, -8.5]) cube([40, 2.5, 8.5]);
}

// Hub radio used by the compact case: ESP32-DevKitC-32U(E)-style board (ESP32-WROOM-32U,
// u.FL antenna socket, no PCB antenna, no mounting holes). Sizes GUESS (54.4 x 27.9 mm).
// Local frame: micro-USB end at x = 0, module + u.FL socket at x = l.
function esp32u_ufl(l = 54.4, w = 27.9) = [l - 3, w - 5, 1.6 + 3.2];   // u.FL socket (GUESS position)
module esp32u_dummy(l = 54.4, w = 27.9) {
  color("#1a1a1a") cube([l, w, 1.6]);
  color("silver") translate([l - 19.5, (w - 18)/2, 1.6]) cube([19.2, 18, 3.2]);   // WROOM-32U module
  color("gold") translate(esp32u_ufl(l, w) - [1.5, 1.5, 0]) cube([3, 3, 1.2]);   // u.FL socket
  color("silver") translate([-1, w/2 - 4, 1.6]) cube([6, 8, 3]);                // micro-USB
  color("#111") for (yy = [0.8, w - 3.3]) translate([4, yy, -8.5]) cube([l - 8, 2.5, 8.5]);
}

module ssd_dummy() {
  color("#555") cube([ssd_w, ssd_l, ssd_h]);
  color("#111") translate([ssd_w/2+ad_off_x-ad_w/2, -ad_l, 0]) cube([ad_w, ad_l, ad_h]);
  color("#111") translate([ssd_w/2+ad_off_x, -ad_l, ad_h/2]) rotate([90,0,0]) cylinder(d=4.5, h=10);
}

module lcd_dummy() {
  at_panel() {
    color("#0d3d7a") translate([lcd_x0, lcd_u0, -lcd_glass_t-lcd_pcb_t]) cube([lcd_l, lcd_w, lcd_pcb_t]);
    color("#111") translate([OX/2-23, panel_len/2-16, -lcd_glass_t]) cube([46, 32, lcd_glass_t-0.05]);
    color("#e8b923") translate([OX/2+view_off.x-view_l/2, panel_len/2+view_off.y-view_w/2, -0.06]) cube([view_l, view_w, 0.05]);
    color("white") translate([OX/2-4, lcd_u0+3, -lcd_glass_t-lcd_pcb_t-6]) cube([8, 10, 6]);
  }
}

module back_dummies() {
  for (c = conns) {
    if (c[0] == "ON/OFF") {
      color("#111") translate([c[1], OY, c[2]]) rotate([-90,0,0]) cylinder(d=23, h=2);
      color("#c03030") translate([c[1]-6, OY+2, c[2]-7]) cube([12, 2, 14]);
      color("#111") translate([c[1], OY-wall-22, c[2]]) rotate([-90,0,0]) cylinder(d=19.5, h=22);
    } else if (c[3] == "round") {
      color("#999") translate([c[1], OY-wall-20, c[2]]) rotate([-90,0,0]) cylinder(d=c[4]-0.5, h=22.5);
      color("#bbb") translate([c[1], OY-wall-3, c[2]]) rotate([-90,0,0]) cylinder(d=17, h=3, $fn=6);
    } else {
      color("#bbb") translate([c[1]-c[6]/2-4, OY-wall-2, c[2]-c[5]/2-3]) cube([c[6]+8, 2, c[5]+6]);
      color("#222") translate([c[1]-c[4]/2-2, OY-wall-24, c[2]-c[5]/2-2]) cube([c[4]+4, 22, c[5]+4]);
      color("silver") translate([c[1]-c[4]/2+0.3, OY-wall-0.5, c[2]-c[5]/2+0.3]) cube([c[4]-0.6, wall+0.3, c[5]-0.6]);
    }
  }
}

module electronics() {
  translate([pi_x, pi_y, floor_t+pi_standoff_h]) pi_dummy();
  translate([esp_x, esp_y, floor_t+esp_standoff_h]) esp_dummy();
  translate([ssd_x, ssd_y, floor_t]) ssd_dummy();
  lcd_dummy();
  back_dummies();
}

module bars_in_place(lift=0) {
  for (yb = ssd_bar_y) translate([ssd_x-clear-pad, ssd_y+yb-bar_w/2, floor_t+ssd_h+lift]) ssd_bar();
  translate([ssd_x+ssd_w/2+ad_off_x-ad_w/2-clear-pad, ssd_y-ad_l/2-bar_w/2, floor_t+ad_h+lift]) adapter_bar();
}

// ============================ OUTPUT =================================
if (part == "assembly") {
  shell(); lid(); front_panel(); back_panel(); bars_in_place();
  if (show_electronics) electronics();
} else if (part == "inside") {
  shell(); front_panel(); back_panel(); bars_in_place();
  if (show_electronics) electronics();
} else if (part == "exploded") {
  shell(); bars_in_place(25);
  translate([0, 0, 60]) lid();
  translate([0, -45*cos(tilt), 45*sin(tilt)]) { front_panel(); if (show_electronics) lcd_dummy(); }
  translate([0, 50, 0]) { back_panel(); if (show_electronics) back_dummies(); }
  if (show_electronics) {
    translate([pi_x, pi_y, floor_t+pi_standoff_h+30]) pi_dummy();
    translate([esp_x, esp_y, floor_t+esp_standoff_h+30]) esp_dummy();
    translate([ssd_x, ssd_y, floor_t+12]) ssd_dummy();
  }
} else if (part == "shell") shell();
else if (part == "lid") translate([0, OY, wall_h+lid_t]) rotate([180,0,0]) lid();
// single parts are laid flat in print orientation (outer faces on the bed)
else if (part == "front_panel") translate([0, panel_len, panel_t]) rotate([180,0,0]) front_panel_local();
else if (part == "back_panel") translate([0, 0, OY]) rotate([-90,0,0]) back_panel();
else if (part == "ssd_bar") ssd_bar();
else if (part == "adapter_bar") adapter_bar();
