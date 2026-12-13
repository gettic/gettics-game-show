# Printing the cases

The print files are in the release zip **`cases-<version>.zip`** (for example `cases-v0.1.0.zip`; the version already starts with "v"), folder `stl/`.
The `.scad` source files are in `scad/` if you want to change a size.

Fit of printed parts: **not checked yet** (no part has been printed from these files). Print one buzzer first and
check it before printing a whole set.

## Settings for every part

| Setting | Value |
|---|---|
| Material | **PLA** (switch to PETG only if parts crack in use). Any normal colour; **no carbon-fibre, metal-filled or glitter filament** and no metallic paint: they block the radio |
| Layer height | 0.2 mm |
| Walls (perimeters) | 4 |
| Top / bottom layers | 5 / 4 |
| Infill | 25 %, gyroid |
| Supports | **off** (no part needs them) |
| Brim | only for the tall grip halves if your bed is not sticky (5 mm) |
| Nozzle | 0.4 mm |

**Place each part on the right face.** Some STL files are saved standing the way they sit in the buzzer. In Bambu
Studio, OrcaSlicer or PrusaSlicer use **"Lay on face" / "Place on face"** (key `F`) and click the face named in the
tables below.

## Buzzer (one set per buzzer)

| File | Qty | Colour | Face on the bed | Special |
|---|---|---|---|---|
| `buzzer_half_front.stl` | 1 | body colour | the flat split face (the inside faces up) | |
| `buzzer_half_back.stl` | 1 | body colour | the flat split face | |
| `buzzer_hatch.stl` | 1 | body colour | as saved: standing upright on its flat bottom end | 5 walls, 5 mm brim |
| `buzzer_top_cap.stl` | 1 | body colour | the flat top (button hole) | |
| `buzzer_bottom_cap.stl` | 1 | body colour | the flat bottom | |
| `buzzer_key_sled.stl` | 1 | any | the flat front face | |
| `buzzer_band.stl` | 1 | **clear or natural PLA** | either flat ring edge | 100 % infill, so the light spreads evenly |
| `buzzer_key_cap.stl` | 4 | **clear/natural**, or translucent orange (A), cyan (B), pink (C), green (D) | the wide flange | 100 % infill |

The colours of the A-D keys come from their LEDs, so plain clear/natural caps work. Coloured translucent PLA makes
them look coloured when the buzzer is off, too.

## Hub (one set)

| File | Face on the bed | Special |
|---|---|---|
| `hub_shell.stl` | the floor (open top up), as saved | the biggest part |
| `hub_tray.stl` | as saved (flat underside down) | |
| `hub_lid.stl` | as saved (outside down; the engraved name is on the bed side, that is right) | |
| `hub_front_panel.stl` | as saved (outside down) | |
| `hub_adapter_bar.stl` | as saved | |
| `hub_port_hatch.stl` | as saved (inner face down) | |
| `hub_sd_hatch.stl` | as saved (inner face down) | |

## After printing

- Clean the screw holes with a 2.5 mm drill by hand if a screw is very tight. The M3 screws cut their own thread
  in the plastic; screw them in slowly and stop as soon as they are snug.
- Check that the hub's two hatches (port hatch and SD hatch) snap shut, and that the buzzer's battery hatch sits
  flush. If not, sand the edge lightly.
