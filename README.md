# Embossing folder generator

Turn an SVG into a matched pair of 3D-printable embossing plates for a
die-cutting press. The raised plate nests inside an optional alignment tray on
the recessed plate. Use the local browser app to size the paper, position the
artwork, preview the layout, and export both plates together.

## Install and run on macOS

You need Python 3 and OpenSCAD. The browser app uses Python's standard library,
so there are no Python packages to install.

On an Apple Silicon Mac with Homebrew, use the
[OpenSCAD snapshot cask](https://formulae.brew.sh/cask/openscad%40snapshot).
Homebrew's stable OpenSCAD cask is currently disabled.

```sh
brew install --cask openscad@snapshot
openscad --version
```

If Homebrew reports a checksum mismatch, update its metadata and fetch a fresh
copy with verification enabled:

```sh
brew update
brew fetch --force --cask openscad@snapshot && brew install --cask openscad@snapshot
```

If the mismatch persists, use the macOS **Universal DMG** under
[OpenSCAD Development Snapshots](https://openscad.org/downloads.html#snapshots).
Verify the DMG against the SHA-256 value next to its download link, then drag
`OpenSCAD.app` into Applications. To verify the app installation, run:

```sh
/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD --version
```

The stable DMG may install as `OpenSCAD-2021.01.app`. Use that bundle name in
the version command if it matches the name in Finder. The generator detects
both names in `/Applications` and `~/Applications`.

To clone a fresh checkout over SSH and start the app:

```sh
git clone git@github.com:adunderwood/embossing.git
cd embossing
python3 emboss_web.py
```

If you already have the repo, run only the last command from the project
directory. The default branch is `main`.

Open [the browser interface](http://127.0.0.1:8765). If that port is busy, run
`python3 emboss_web.py --port 8766` and open the URL printed in the terminal.
If you installed OpenSCAD with the page already open, refresh the page. The
server checks your PATH, Homebrew's bin directories, and the OpenSCAD app in
Applications.

## Make a folder

1. Choose or drop an SVG. Use filled vector shapes and convert text and strokes
   to outlines. **Try the Ice9 business card** loads the included logo at
   **57.15 × 30.13 mm**, centered on an **88.9 × 50.8 mm** card.
2. Select a paper preset or enter custom dimensions. Set the margins and choose
   how the artwork fits inside them. Use **Fill margins** when the margins
   define an exact target width and height.
3. Choose whether to include the alignment tray. Expand **Plate dimensions and
   clearances** to adjust the bases, relief, recess, and fit.
4. Click **Export STL pair**. Extract the ZIP to get both STLs, both editable
   SCAD files, the source SVG, and a dimensions summary. Keep the source SVG
   alongside the SCAD files.

The browser preview estimates dimensions from the displayed SVG. OpenSCAD
measures the artwork for export. The app runs on localhost and writes the
uploaded SVG to a temporary directory during generation.

## Ice9 test settings

| Setting | Value |
| --- | ---: |
| Top and bottom margins | 10.335 mm each |
| Left and right margins | 15.875 mm each |
| Base thickness | 1.2 mm per plate |
| Relief height | 0.8 mm |
| Recess depth | 0.5 mm |
| Relief clearance | 0.4 mm per side |
| Paper clearance | 0.2 mm per side |
| Nesting plate clearance | 0.15 mm per side |
| Tray rim height above the floor | 1.3 mm |
| Finger notch diameter | 10 mm |

The tray is 2.5 mm tall. With these defaults, the folder's minimum closed
thickness is 2.7 mm empty. The loaded estimate is 3.1 mm with 0.4 mm paper.
Actual thickness depends on how much the paper deforms.

The sample meshes were checked for watertightness, positive volume, and one
connected component per plate. Physical fit and embossing are still untested.
For the first PLA print, start with the backs down, a 0.4 mm nozzle, 0.1 mm
layers, and solid infill. Check that the plates nest by hand, then add a tape
hinge. Try the Sizzix Big Kick without extra shims first and stop if the
sandwich resists.

## Command line

Run `python3 emboss.py --help` for all options. This reproduces the Ice9
business-card layout.

```sh
python3 emboss.py ice9-ai-logo.svg --size business-card \
  --margin 10.335 15.875 --fit stretch --out output/ice9-tray
```

Use `--no-tray` for flat plates. You can set each base thickness independently
with `--male-base` and `--female-base`. Use `--recess-depth` to set the nominal
recess and `--vertical-gap` to add depth. The CLI's SCAD files reference the
source SVG by its absolute path. Regenerate them if you move that SVG.

## Next improvements

- Generate a small clearance strip to test several relief and nesting
  clearances in one print with the intended cardstock.
- Flag details and recess floors that are too thin for the chosen extrusion
  width or layer height.
- Use OpenSCAD geometry for the preview so the layout shows the exported
  artwork bounds and the orientation of both plates.
