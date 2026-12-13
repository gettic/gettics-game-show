// =====================================================================
// Gettic's Game Show - hub case, COMPACT VARIANT v2 (one clean rectangle)
// OpenSCAD 2021.01+.  All sizes in mm.
//
// No panel-mount extension cables: the Pi 3's own ports, all inside one
// rectangular box (same style as hub_case.scad), nothing sticking out.
//  - BACK (Pi's long side): HDMI + audio + power.
//      power_mode = "pi_micro_usb": Pi's own micro-USB straight through the
//        back wall (no switch). Smallest.
//      power_mode = "usbc": USB-C socket + rocker switch (BerryBase T1323015) on the back wall; a
//        back zone inside holds the micro-USB screw-terminal plug, and HDMI /
//        audio are reached through a short tunnel.
//  - LEFT (USB/LAN end): inner USB pair = SSD + radio (inside); outer USB pair
//    + LAN behind a flush, snap-shut hatch.
//  - RIGHT (SD end): flush, snap-shut hatch over the Pi's card and the spare
//    card slot.
//  - The 2.5" SSD lies UNDER the Pi, pressed down by the tray the Pi sits on.
//  - FRONT: the 2" screen, angled, as in the first design.
//  - RADIO: ESP32-WROOM-32U board (u.FL socket) in a snap cradle on the tray; its
//    flexible sticker antenna (FPC, 2.4 GHz) sits on the inside of the RIGHT wall,
//    upper part, held by a ledge + 2 end clips (plastic wall only, nothing metal near).
// Hatches: printed pivot pegs snap into the opening sides (no screws, no pin).
//
// Parts (each prints flat, no supports):
//   shell, tray, lid, front_panel, adapter_bar, port_hatch, sd_hatch
// Shared stand-ins/helpers come from hub_case.scad (first design, unchanged).
// Sizes marked GUESS are not confirmed. Fit of printed parts: not checked.
// =====================================================================
use <hub_case.scad>  // pi_dummy, esp32u_dummy, esp32u_ufl, ssd_dummy, rounded_box, csk, clamp_bar

/* [Show] */
part = "assembly"; // [assembly, exploded, section, shell, tray, lid, front_panel, adapter_bar, port_hatch, sd_hatch]
show_electronics = true;
hatch_open = false;
power_mode = "usbc"; // [usbc, pi_micro_usb]
$fn = 40;

/* [Case] */
wall = 3; floor_t = 3; lid_t = 3; corner_r = 4; clear = 0.3;
m3_pilot = 2.6; m3_clear = 3.4; m3_head = 6.4; m25_pilot = 2.1;  // m3_pilot GUESS for PLA

/* [Raspberry Pi 3 Model B] */
pi_l = 85; pi_w = 56; pi_t = 1.4;
pi_holes = [[3.5,3.5],[61.5,3.5],[3.5,52.5],[61.5,52.5]];
pi_standoff_h = 4;
sd_center_y = 28;      // GUESS
sd_overhang = 2.5;     // GUESS

/* [SSD under the Pi] */
ssd_l = 100; ssd_w = 69.85;
ssd_h = 7;             // GUESS: 7 or 9.5 mm drive (9.5 -> case 2.5 mm taller)
ssd_tape = 1;
tray_t = 2.5;
ad_l = 40; ad_w = 46; ad_h = 12;   // GUESS: head of the Elgiganten 56332 cable. Plug-on adapter board: ad_l ~ 12
ad_front = 12;

/* [ESP32 radio: ESP32-DevKitC-32U(E)-style board, WROOM-32U + u.FL, no mounting holes] */
esp_l = 54.4; esp_w = 27.9;   // GUESS: measure the real board
esp_standoff_h = 10;          // board bottom above the tray (header pins point down, ~8.5 mm)
esp_shift = 10;               // board kept this far back from the right wall (away from the antenna)
cradle_t = 1.6;               // cradle walls; the 2 front snap arms are 1.2 mm thick
snap_w = 10; lip = 1;         // snap arm width, lip over the board edge
end_rest = 3;                 // GUESS: free PCB at each short end (header pins start after it)

/* [Antenna: flexible 2.4 GHz FPC sticker, u.FL (Elecrow WAW24040A, size not listed)] */
fpc_l = 50; fpc_w = 10; fpc_t = 1;   // GUESS: measure the real antenna, then set these
fpc_y0 = 33; fpc_z0 = 27;            // on the right wall's inner face, upper part

/* [Screen panel] */
tilt = 30; panel_len = 40; panel_t = 3;
lcd_l = 58; lcd_w = 35; lcd_pcb_t = 1.6; lcd_glass_t = 2.5;
view_l = 40.8; view_w = 30.6; view_off = [0, 0];
lcd_hole_inset = 2.5;

/* [Inside zones and hatches] */
pocket_d = 22;   // GUESS: left zone width (right-angle USB-A plugs for SSD + radio)
bay_d    = 28;   // GUESS: back zone (straight micro-USB screw-terminal plug); ~15 with a right-angle plug
dock_d   = 6;    // right SD zone (card end + spare card slot behind the hatch)
dock_h   = 28;
usbc_d = 12.5;   // GUESS
switch_cut = [13, 19.2];  // BerryBase T1323015 rocker cut-out (w x h), from the listing
power_z = 26;
flap_t = 2.5; hc = 0.3; peg_d = 2.4; open_ang = 95;

// ---------------------------------------------------------------------
pi_x1  = wall + 0.1 + pi_l;
OX     = pi_x1 + 1 + wall;           // old right wall = SD partition (outer face)
PX0    = -pocket_d;                  // left outer face
OXn    = OX + dock_d;                // right outer face
W      = OXn - PX0;
ssd_x0 = wall + (OX - 2*wall - ssd_w)/2;
ssd_y0 = ad_front + ad_l;
y_bi   = ssd_y0 + ssd_l + clear;
OY     = y_bi + wall;
has_bay = (power_mode == "usbc");
OYn    = has_bay ? OY + bay_d : OY;
pi_y1  = y_bi - 0.1;
tray_bot = floor_t + ssd_h + ssd_tape;
tray_top = tray_bot + tray_t;
pi_bot = tray_top + pi_standoff_h;
pi_top = pi_bot + pi_t;
wall_h = max(ceil(pi_top + 15.6 + 3.5), 39);
dz = panel_len*cos(tilt); dy = panel_len*sin(tilt); z_low = wall_h - dz;

function piw(lx, ly) = [pi_x1 - lx, pi_y1 - ly];
pk_y1 = piw(0, 40.4).y + 1.3 + wall;   // divider between inner and outer USB pair
esp_x0 = OX - wall - 1 - esp_shift - esp_l; esp_y0 = pi_y1 - 56 - 33;   // in front of the Pi's GPIO side
esp_zb = tray_top + esp_standoff_h;                                        // radio board bottom
fpc_x = OXn - wall;                                                        // right wall inner face
sd = piw(0, sd_center_y);
d_y0 = sd.y - 10; d_y1 = sd.y + 26;
ph_y0 = pk_y1 + 1; ph_L = y_bi - 1 - ph_y0; ph_z = 12; ph_H = wall_h - 3 - ph_z;
sh_y0 = d_y0 + 2;  sh_L = d_y1 - d_y0 - 4;  sh_z = 4;  sh_H = dock_h - 2 - sh_z;
hd = piw(32, 0); au = piw(53.5, 0); mu = piw(10.6, 0);
niche = [au.x - 7.5, hd.x + 13];     // HDMI + audio tunnel x range (usbc version)
usbc_x = 18; switch_x = -4;

case_col = "#24407a"; panel_col = "#2c4d8f"; tray_col = "#3d5fa3"; hatch_col = "#e8b923";

module at_panel() {
  multmatrix([[1,0,0,0],[0,sin(tilt),-cos(tilt),0],[0,cos(tilt),sin(tilt),z_low],[0,0,0,1]]) children();
}

// ---------- flush hatch. Local frame: wall outer face x=0 (outward +x, wall at x<0),
// opening y 0..L, z 0..H. Flap pivots on two pegs at its bottom edge.
axis_z = hc + flap_t/2;
module flap_local(L, H) {
  difference() {
    union() {
      translate([-flap_t, hc, hc]) cube([flap_t, L-2*hc, H-2*hc]);
      translate([-flap_t/2, -1.6, axis_z]) rotate([-90,0,0]) cylinder(d=peg_d, h=1.6+hc+0.5);
      translate([-flap_t/2, L-hc-0.5, axis_z]) rotate([-90,0,0]) cylinder(d=peg_d, h=1.6+hc+0.5);
      translate([-flap_t/2, L/3, H-hc]) rotate([-90,0,0]) cylinder(r=0.6, h=L/3);    // snap bump
    }
    translate([0.6, L/2, H-6]) resize([3.2, 16, 7]) sphere(1);                       // finger dimple
  }
}
module opening_local(L, H) {
  translate([-wall-1, 0, 0]) cube([wall+2, L, H]);
  translate([-flap_t/2, -2, axis_z]) rotate([-90,0,0]) cylinder(d=peg_d+0.3, h=L+4);   // peg holes
  translate([-flap_t/2, 0, axis_z]) rotate([-90,0,0]) cylinder(r=1.9, h=L);           // swing relief
  translate([-flap_t/2, L/3-1, H]) rotate([-90,0,0]) cylinder(r=0.8, h=L/3+2);        // snap dimple
}
module stop_lip_local(L, H) { translate([-wall-1, 0, H-3]) cube([1+wall-flap_t, L, 3.5]); } // flap can't be pushed in
module flap_placed(L, H) {
  if (hatch_open) translate([-flap_t/2, 0, axis_z]) rotate([0, open_ang, 0]) translate([flap_t/2, 0, -axis_z]) flap_local(L, H);
  else flap_local(L, H);
}
module at_port_hatch() { translate([PX0, ph_y0 + ph_L, ph_z]) rotate([0,0,180]) children(); }
module at_sd_hatch()   { translate([OXn, sh_y0, sh_z]) children(); }

// ============================ SHELL ==================================
module slope_cut() {
  cot = cos(tilt)/sin(tilt);
  translate([PX0-1,0,0]) rotate([90,0,90]) linear_extrude(W+2)
    polygon([[-10, z_low-10*cot], [dy, wall_h], [dy, wall_h+30], [-10, wall_h+30]]);
}

module back_ports_cut(yw) { // HDMI, audio, micro-USB through a wall starting at y=yw
  translate([hd.x-11, yw-1, pi_top+3.25-5.5]) cube([22, wall+2, 11]);
  translate([au.x, yw-1, pi_top+3]) rotate([-90,0,0]) cylinder(d=9, h=wall+2);
  translate([mu.x-6, yw-1, pi_top+1.5-4]) cube([12, wall+2, 8]);
}

module shell_add() {
  // left: old left wall behind the hatch (port cut-outs) + divider
  translate([0, pk_y1, floor_t-0.1]) cube([wall, y_bi-pk_y1, wall_h-floor_t+0.1]);
  translate([PX0+wall-0.1, pk_y1-wall, floor_t-0.1]) cube([-PX0-wall+0.1+wall, wall, wall_h-floor_t+0.1]);
  // right: SD partition, dock end walls and roof
  translate([OX-wall, d_y0, floor_t-0.1]) cube([wall, d_y1-d_y0, dock_h-floor_t+0.1]);
  for (yy = [d_y0, d_y1-2]) translate([OX-wall, yy, floor_t-0.1]) cube([dock_d+wall, 2, dock_h-floor_t+0.1]);
  translate([OX-wall, d_y0, dock_h-2]) cube([dock_d+wall, d_y1-d_y0, 2]);
  translate([OX-0.1, sd.y+9, floor_t-0.1]) cube([dock_d-wall+0.1+0.1, 14, sh_z+2.5-floor_t+0.1+3]); // spare-card block
  // back zone (usbc): partition + HDMI/audio tunnel + corner post
  if (has_bay) {
    translate([PX0+wall-0.1, y_bi, floor_t-0.1]) cube([W-2*wall+0.2, wall, wall_h-floor_t+0.1]);
    translate([niche[0]-2, OY-0.1, pi_top-4]) cube([niche[1]-niche[0]+4, bay_d-wall+0.2, 21]);
    translate([OXn-wall-7, OYn-wall-7, floor_t-0.1]) cube([7, 7, wall_h-floor_t+0.1]);
  }
  // SSD rims, tray posts, adapter rails + pads
  for (xr = [ssd_x0-clear-2, ssd_x0+ssd_w+clear]) translate([xr, ssd_y0, floor_t-0.1]) cube([2, ssd_l, 3.1]);
  for (xp = [wall, OX-wall-5.5], yp = [ssd_y0, y_bi-8]) translate([xp, yp, floor_t-0.1]) cube([5.5, 8, tray_bot-floor_t+0.1]);
  ax0 = ssd_x0 + ssd_w/2 - ad_w/2 - clear; ax1 = ax0 + ad_w + 2*clear;
  for (xr = [ax0-2, ax1]) translate([xr, ad_front, floor_t-0.1]) cube([2, ad_l, 3.1]);
  for (xr = [ax0-7, ax1]) translate([xr, ad_front+ad_l/2-5, floor_t-0.1]) cube([7, 10, ad_h-0.5+0.1]);
  // ribs under the front panel + front lid blocks
  for (xr = [PX0+wall, OXn-wall-6]) {
    at_panel() translate([xr, 0, -8]) cube([6, panel_len, 8]);
    hull() {
      translate([xr, dy, 26]) cube([6, 8, wall_h-26]);
      translate([xr == PX0+wall ? PX0+wall : OXn-wall-0.01, dy, 20]) cube([0.01, 8, 0.01]);
    }
  }
  // back lid blocks hanging from the back wall / partition
  for (xb = [23, OX-wall-8]) hull() {
    translate([xb, y_bi-8, 28]) cube([7, 8, wall_h-28]);
    translate([xb, y_bi-0.01, 22]) cube([7, 0.01, 0.01]);
  }
}
function ad_pad_x() = [ssd_x0+ssd_w/2-ad_w/2-clear-3.5, ssd_x0+ssd_w/2+ad_w/2+clear+3.5];
function tray_holes() = [for (xp = [wall+2.75, OX-wall-2.75], yp = [ssd_y0+4, y_bi-4]) [xp, yp]];
function lid_holes() = concat([[PX0+wall+3, dy+4], [OXn-wall-3, dy+4], [26.5, y_bi-4], [OX-wall-4.5, y_bi-4]],
                              has_bay ? [[OXn-wall-3.5, OYn-wall-3.5]] : []);

module shell_holes() {
  for (p = tray_holes()) translate([p.x, p.y, floor_t+1]) cylinder(d=m3_pilot, h=tray_bot);
  for (xx = ad_pad_x()) translate([xx, ad_front+ad_l/2, floor_t+0.5]) cylinder(d=m3_pilot, h=ad_h);
  for (xx = [PX0+wall+3, OXn-wall-3], u = [8, 32]) at_panel() translate([xx, u, -8.5]) cylinder(d=m3_pilot, h=9);
  for (p = lid_holes()) translate([p.x, p.y, wall_h-10]) cylinder(d=m3_pilot, h=11);
  // left: LAN + outer USB pair through the old left wall
  lan = piw(0, 10.3); usb = piw(0, 29);
  translate([-1, lan.y-8.5, pi_top-0.5]) cube([wall+2, 17, 14.5]);
  translate([-1, usb.y-7.3, pi_top-0.5]) cube([wall+2, 14.6, 16.6]);
  // back
  back_ports_cut(y_bi);
  if (has_bay) {
    translate([niche[0], y_bi-1, pi_top-2]) cube([niche[1]-niche[0], bay_d+wall+2, 17]);   // tunnel to HDMI/audio
    translate([usbc_x, OYn-wall-1, power_z]) rotate([-90,0,0]) cylinder(d=usbc_d, h=wall+2);
    translate([switch_x-switch_cut[0]/2, OYn-wall-1, power_z-switch_cut[1]/2]) cube([switch_cut[0], wall+2, switch_cut[1]]);
  }
  // right: SD slot + scoop in the partition, spare-card slot
  translate([OX-wall-1, sd.y-7, pi_bot-4]) cube([wall+2, 14, 6]);
  translate([OX, sd.y, pi_bot-1]) resize([4, 26, 14]) sphere(1);
  translate([OX+(dock_d-wall)/2-0.7, sd.y+10.2, sh_z+3]) cube([1.4, 11.6, 10]);
  // hatches
  at_port_hatch() opening_local(ph_L, ph_H);
  at_sd_hatch() opening_local(sh_L, sh_H);
  // vents: right wall above the dock, left wall in front of the ports
  for (z = [31, 35], y = [y_bi-58, y_bi-24]) translate([OXn-wall-1, y, z]) cube([wall+2, 16, 2.5]);
  for (z = [24, 30], y = [40, 62]) translate([PX0-1, y, z]) cube([wall+2, 16, 2.5]);
}

module shell() {
  color(case_col) union() {
    difference() {
      union() {
        difference() {
          translate([PX0, 0, 0]) rounded_box(W, OYn, wall_h, corner_r);
          translate([PX0+wall, wall, floor_t]) cube([W-2*wall, OYn-2*wall, wall_h]);
        }
        shell_add();
      }
      slope_cut();
      shell_holes();
    }
    at_port_hatch() stop_lip_local(ph_L, ph_H);
    at_sd_hatch() stop_lip_local(sh_L, sh_H);
    fpc_holder();
  }
}

// Antenna holder on the right wall's inner face: a ledge the FPC stands on (45-degree
// underside, prints without supports) and a channel at each end the FPC slides down into.
// Each channel's end piece has a window for the cable, whichever end it leaves from.
module fpc_holder() {
  slot = fpc_t + 0.4; fx = fpc_x - slot - 1.2;
  hull() {   // ledge
    translate([fpc_x - 0.01, fpc_y0 - 3, fpc_z0 - 5]) cube([0.01, fpc_l + 6, 5]);
    translate([fx, fpc_y0 - 3, fpc_z0 - 1.5]) cube([slot + 1.2, fpc_l + 6, 1.5]);
  }
  for (e = [0, 1]) {
    y_in = e == 0 ? fpc_y0 : fpc_y0 + fpc_l;     // FPC end
    d = e == 0 ? -1 : 1;                          // outward
    // finger in front of the FPC end (3 mm overlap)
    translate([fx, e == 0 ? y_in - 1.5 : y_in - 3, fpc_z0 - 0.01]) cube([1.2, 4.5, fpc_w]);
    // end piece joining finger and wall, with a cable window (fpc_z0+2 .. +7)
    difference() {
      translate([fx, e == 0 ? y_in - 3 : y_in + 1.5, fpc_z0 - 0.01]) cube([slot + 1.21, 1.5, fpc_w]);
      translate([fx - 1, e == 0 ? y_in - 4 : y_in + 0.5, fpc_z0 + 2]) cube([slot + 3, 3.5, 5]);
    }
  }
}

// ============================= TRAY ==================================
function pi_hole_w() = [for (h = pi_holes) piw(h.x, h.y)];
// Radio cradle (no screws): the board's short ends rest on 2 blocks; it hooks under the
// back lip first, then the front edge is pushed down until the 2 snap arms click over it.
// USB end and antenna end stay open (cable + u.FL), corner posts stop it sliding.
module radio_cradle() {
  x0 = esp_x0 - 0.3; x1 = esp_x0 + esp_l + 0.3; y0 = esp_y0 - 0.3; y1 = esp_y0 + esp_w + 0.3;
  zt = esp_zb + 1.6;                                   // board top
  h = zt + lip + 0.2 - tray_top + 0.1;
  for (xr = [x0, x1 - end_rest]) translate([xr, y0 + 4.5, tray_top - 0.1]) cube([end_rest, y1 - y0 - 9, esp_zb - tray_top + 0.1]);
  // back wall + fixed lip
  translate([x0 + 6, y1, tray_top - 0.1]) cube([x1 - x0 - 12, cradle_t, h]);
  translate([x0 + 6, y1 - lip, zt + 0.2]) cube([x1 - x0 - 12, lip + 0.01, 1.2]);
  // front snap arms with lead-in
  for (f = [0.25, 0.75]) {
    xa = x0 + f*(x1 - x0) - snap_w/2;
    translate([xa, y0 - 1.2, tray_top - 0.1]) cube([snap_w, 1.2, h]);
    hull() {
      translate([xa, y0 - 0.01, zt + 0.2]) cube([snap_w, lip, 0.4]);
      translate([xa, y0 - 0.01, zt + 0.2 + 1.4]) cube([snap_w, 0.01, 0.01]);
    }
  }
  // corner posts at both ends (outside the board, clear of the USB plug and the u.FL)
  for (xr = [x0 - cradle_t, x1], yr = [y0, y1 - 5]) translate([xr, yr, tray_top - 0.1]) cube([cradle_t, 5, h - 1.2]);
}
module tray() {
  color(tray_col) difference() {
    union() {
      translate([wall+clear, ssd_y0, tray_bot]) cube([OX-2*wall-2*clear, y_bi-clear-ssd_y0, tray_t]);
      for (p = pi_hole_w()) translate([p.x, p.y, tray_top-0.1]) cylinder(d=6, h=pi_standoff_h+0.1);
      radio_cradle();
    }
    for (p = tray_holes()) translate([p.x, p.y, tray_top]) csk(tray_t+1);
    for (p = pi_hole_w()) translate([p.x, p.y, tray_top+0.8]) cylinder(d=m25_pilot, h=pi_standoff_h);
  }
}

// ============================= LID ===================================
module lid() {
  color(case_col) difference() {
    intersection() {
      translate([PX0, 0, wall_h]) rounded_box(W, OYn, lid_t, corner_r);
      translate([PX0-1, dy, wall_h-1]) cube([W+2, OYn, lid_t+2]);
    }
    for (p = lid_holes()) translate([p.x, p.y, wall_h+lid_t]) csk();
    for (i = [0:7]) translate([10+i*9, y_bi-50, wall_h-1]) cube([3, 40, lid_t+2]);
    for (i = [0:7]) translate([10+i*9, dy+14, wall_h-1]) cube([3, 22, lid_t+2]);
    translate([PX0+W/2, OYn-14, wall_h+lid_t-0.6]) linear_extrude(1)
      text("GETTIC'S GAME SHOW", size=5.5, halign="center", valign="center", font="Liberation Sans:style=Bold");
  }
}

// ========================= FRONT PANEL ===============================
lcd_x0 = W/2 - lcd_l/2; lcd_u0 = panel_len/2 - lcd_w/2;
function lcd_holes() = [for (i = [lcd_hole_inset, lcd_l-lcd_hole_inset], j = [lcd_hole_inset, lcd_w-lcd_hole_inset]) [i, j]];
module front_panel_local() {
  difference() {
    union() {
      cube([W, panel_len, panel_t]);
      for (h = lcd_holes()) translate([lcd_x0+h.x, lcd_u0+h.y, -lcd_glass_t]) cylinder(d=5, h=lcd_glass_t+0.1);
    }
    translate([W/2+view_off.x, panel_len/2+view_off.y, 0]) hull() {
      translate([0,0,-0.1]) cube([view_l+1, view_w+1, 0.2], center=true);
      translate([0,0,panel_t+0.1]) cube([view_l+1+2*panel_t, view_w+1+2*panel_t, 0.2], center=true);
    }
    for (h = lcd_holes()) translate([lcd_x0+h.x, lcd_u0+h.y, -lcd_glass_t-0.1]) cylinder(d=m25_pilot, h=lcd_glass_t+panel_t-0.8);
    for (xx = [wall+3, W-wall-3], u = [8, 32]) translate([xx, u, panel_t]) csk(panel_t+1);
  }
}
module front_panel() { color(panel_col) translate([PX0, 0, 0]) at_panel() front_panel_local(); }
module adapter_bar() { clamp_bar(ad_w + 2*clear); }
module hatches() {
  color(hatch_col) at_port_hatch() flap_placed(ph_L, ph_H);
  color(hatch_col) at_sd_hatch() flap_placed(sh_L, sh_H);
}

// ===================== STAND-IN ELECTRONICS ==========================
module lcd_dummy() {
  translate([PX0, 0, 0]) at_panel() {
    color("#0d3d7a") translate([lcd_x0, lcd_u0, -lcd_glass_t-lcd_pcb_t]) cube([lcd_l, lcd_w, lcd_pcb_t]);
    color("#111") translate([W/2-23, panel_len/2-16, -lcd_glass_t]) cube([46, 32, lcd_glass_t-0.05]);
    color("#e8b923") translate([W/2+view_off.x-view_l/2, panel_len/2+view_off.y-view_w/2, -0.06]) cube([view_l, view_w, 0.05]);
    color("white") translate([W/2-4, lcd_u0+lcd_w-12, -lcd_glass_t-lcd_pcb_t-6]) cube([8, 10, 6]);
  }
}
module power_dummies() {
  if (has_bay) {
    color("#999") translate([usbc_x, OYn-wall-20, power_z]) rotate([-90,0,0]) cylinder(d=usbc_d-0.5, h=22);
    color("#bbb") translate([usbc_x, OYn-wall-3, power_z]) rotate([-90,0,0]) cylinder(d=17, h=3, $fn=6);
    color("#111") translate([switch_x-switch_cut[0]/2-1.5, OYn, power_z-switch_cut[1]/2-1.5]) cube([switch_cut[0]+3, 2, switch_cut[1]+3]);
    color("#c03030") translate([switch_x-switch_cut[0]/2+1, OYn+2, power_z-switch_cut[1]/2+1]) cube([switch_cut[0]-2, 2, switch_cut[1]-2]);
    color("#111") translate([switch_x-switch_cut[0]/2, OYn-wall-20, power_z-switch_cut[1]/2]) cube([switch_cut[0], 20, switch_cut[1]]);
    color("#2a7a2a") translate([mu.x-6, y_bi+1, pi_top-3]) cube([12, 24, 9]);   // micro-USB screw-terminal plug
  }
  for (ly = [44, 50]) {   // right-angle USB plugs (SSD + radio)
    p = piw(0, ly);
    color("#222") translate([-14, p.y-3.5, pi_top+(ly == 44 ? 2 : 9)]) cube([13, 7, 6]);
  }
  color("#c03030") translate([OX+(dock_d-wall)/2-0.4, sd.y+10.2, sh_z+4]) cube([0.8, 11, 15]);  // spare card
}
module radio_placed(lift = 0) { translate([esp_x0, esp_y0, esp_zb + lift]) esp32u_dummy(esp_l, esp_w); }
// FPC antenna + its u.FL cable (stand-ins). The cable runs down the wall and along the
// tray to the board's u.FL socket, never across the antenna.
module antenna_dummy() {
  color("#c62828") translate([fpc_x - fpc_t, fpc_y0, fpc_z0]) cube([fpc_t, fpc_l, fpc_w]);
  u = [esp_x0, esp_y0, esp_zb] + esp32u_ufl(esp_l, esp_w);
  pts = [[fpc_x - 0.8, fpc_y0 + fpc_l + 2, fpc_z0 + 4], [fpc_x - 1.5, fpc_y0 + fpc_l + 4, esp_zb - 4],
         [fpc_x - 1.5, esp_y0 + esp_w + 1, esp_zb - 4], [u.x + 3, esp_y0 + esp_w + 1, u.z + 2], u + [0, 0, 1.2]];
  color("#ff8a80") for (i = [0:len(pts)-2]) hull() { translate(pts[i]) sphere(d=1.4, $fn=8); translate(pts[i+1]) sphere(d=1.4, $fn=8); }
}
module electronics() {
  translate([pi_x1, pi_y1, pi_bot]) rotate([0,0,180]) pi_dummy();
  radio_placed();
  antenna_dummy();
  translate([ssd_x0, ssd_y0, floor_t]) ssd_dummy();
  lcd_dummy();
  power_dummies();
}
module bar_in_place(lift=0) {
  translate([ssd_x0+ssd_w/2-ad_w/2-clear-7, ad_front+ad_l/2-5, floor_t+ad_h+lift]) adapter_bar();
}
module cut_away() {
  difference() { children(); translate([-300, -100, -100]) cube([300 + ssd_x0 + ssd_w/2, 500, 300]); }
}

// ============================ OUTPUT =================================
if (part == "assembly") {
  shell(); tray(); lid(); front_panel(); bar_in_place(); hatches();
  if (show_electronics) electronics();
} else if (part == "section") {
  cut_away() { shell(); tray(); lid(); front_panel(); bar_in_place(); hatches(); if (show_electronics) electronics(); }
} else if (part == "exploded") {
  shell(); bar_in_place(20); hatches();
  translate([0, 0, 75]) lid();
  translate([0, 0, 35]) { tray(); if (show_electronics) {
    translate([pi_x1, pi_y1, pi_bot+12]) rotate([0,0,180]) pi_dummy();
    radio_placed(12); } }
  translate([0, -40*cos(tilt), 40*sin(tilt)]) { front_panel(); if (show_electronics) lcd_dummy(); }
  if (show_electronics) { translate([ssd_x0, ssd_y0, floor_t+8]) ssd_dummy(); power_dummies(); }
} else if (part == "shell") shell();
else if (part == "tray") translate([0, 0, -tray_bot]) tray();
else if (part == "lid") translate([0, OYn, wall_h+lid_t]) rotate([180,0,0]) lid();
else if (part == "front_panel") translate([0, panel_len, panel_t]) rotate([180,0,0]) front_panel_local();
else if (part == "adapter_bar") adapter_bar();
else if (part == "port_hatch") rotate([0,-90,0]) translate([flap_t, 0, 0]) flap_local(ph_L, ph_H); // inner face down
else if (part == "sd_hatch")   rotate([0,-90,0]) translate([flap_t, 0, 0]) flap_local(sh_L, sh_H);

echo(str("COMPACT v2 (", power_mode, "): ", W, " x ", OYn, " x ", wall_h+lid_t));
echo(str("RADIO: board x ", esp_x0, "-", esp_x0+esp_l, ", y ", esp_y0, "-", esp_y0+esp_w,
         "; antenna y ", fpc_y0, "-", fpc_y0+fpc_l, ", board end to antenna ", fpc_x-fpc_t-(esp_x0+esp_l), " mm, Pi front edge y ", pi_y1-pi_w));
