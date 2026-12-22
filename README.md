# Emboss generator v0.5
Python 3 and OpenSCAD required. Run python3 emboss.py --help for all options.

Ice9: python3 emboss.py ice9-ai-logo.svg --size business-card --margin 10.335 15.875 --fit stretch --out ice9-tray

Defaults: base 1.2 mm (both plates), raised depth 0.8, recess depth 0.5, wall height 1.3 above tray floor, relief clearance 0.4 per side, paper clearance 0.2, plate clearance 0.15, notch 10. Override with --male-base and --female-base independently, --recess-depth, --depth, --wall-height. --vertical-gap adds to recess depth. --no-tray retains flat plates. All prior size, margin, fit and alignment options retained.

Minimum closed thickness 2.7 mm; conservative loaded estimate 3.1 mm with 0.4 mm paper. Actual thickness depends on deformation; no hard stop. Tray overall height 2.5 mm. Single-stage tray retained rather than copying original stepped tray. All four included meshes checked for watertightness, positive volume and single component. Physical fit and embossing untested. Print backs down, PLA, 0.4 mm nozzle, 0.1 mm layers, solid infill. Check nesting by hand, use tape hinge, start without extra shims and never force a resistant sandwich. SCAD files reference the SVG by absolute path at generation time; regenerate after moving files.
