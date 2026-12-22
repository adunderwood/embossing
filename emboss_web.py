"""Serve the embossing interface on this computer with Python's standard library."""
import argparse
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

from emboss import build_parser, find_openscad, presets

ROOT = Path(__file__).resolve().parent
MAX_REQUEST = 4 * 1024 * 1024
LENGTHS = (
    "width", "height", "base", "male-base", "female-base", "depth",
    "recess-depth", "clearance", "vertical-gap", "bevel", "border",
    "paper-clearance", "plate-clearance", "wall-height", "wall-width",
    "notch", "paper-gap",
)
ASSETS = {
    "/": ("web/index.html", "text/html; charset=utf-8"),
    "/app.js": ("web/app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("web/style.css", "text/css; charset=utf-8"),
    "/sample.svg": ("ice9-ai-logo.svg", "image/svg+xml"),
}


def rendering_environment():
    paths = [
        Path("/opt/homebrew/bin"),
        Path("/usr/local/bin"),
    ]
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join([env.get("PATH", ""), *map(str, paths)])
    return env


def numeric(value):
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1000:
        raise ValueError("Enter a finite measurement of at most 1,000 mm.")
    return str(value)


def generator_args(settings):
    args = []
    for length in LENGTHS:
        if length in settings:
            args.extend(["--" + length, numeric(settings[length])])
    for name, options in (
        ("size", presets),
        ("fit", ("contain", "stretch", "actual")),
        ("align", ("center", *(
            f"{v}-{h}" for v in ("top", "middle", "bottom")
            for h in ("left", "center", "right")
        ))),
    ):
        if name in settings:
            if settings[name] not in options:
                raise ValueError(f"Choose a valid value for {name}.")
            args.extend(["--" + name, settings[name]])
    orientation = settings.get("orientation", "")
    if orientation not in ("", "portrait", "landscape"):
        raise ValueError("Choose a valid orientation.")
    if orientation:
        args.append("--" + orientation)
    if settings.get("no-tray") is True:
        args.append("--no-tray")
    if "margin" in settings:
        margins = settings["margin"]
        if not isinstance(margins, list) or len(margins) != 4:
            raise ValueError("Enter a margin for each edge.")
        args.extend(["--margin", *map(numeric, margins)])
    return args


def validate_svg(svg):
    if not isinstance(svg, str) or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", svg, re.I):
        raise ValueError("Choose a self-contained SVG without a document type or entities.")
    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError as error:
        raise ValueError("This file could not be read as SVG.") from error
    if root.tag not in ("svg", "{http://www.w3.org/2000/svg}svg"):
        raise ValueError("Choose an SVG file.")
    for element in root.iter():
        for key, value in element.attrib.items():
            if key.rsplit("}", 1)[-1] == "href" and not value.strip().startswith("#"):
                raise ValueError("Use a self-contained SVG with embedded vector paths.")


def generate(payload, env):
    if not isinstance(payload, dict) or not isinstance(payload.get("settings"), dict):
        raise ValueError("The export settings could not be read.")
    svg = payload.get("svg")
    validate_svg(svg)
    args = generator_args(payload["settings"])
    if not find_openscad(env["PATH"]):
        raise FileNotFoundError("Install OpenSCAD, then reload this page to export STL files.")
    with tempfile.TemporaryDirectory(prefix="emboss-") as directory:
        root = Path(directory)
        source = root / "artwork.svg"
        source.write_text(svg, encoding="utf-8")
        output = root / "output"
        result = subprocess.run(
            [sys.executable, str(ROOT / "emboss.py"), source.name, *args, "--out", str(output)],
            cwd=root, env=env, capture_output=True, text=True, timeout=120,
        )
        if result.returncode:
            diagnostic = result.stderr.strip()
            if "error: " in diagnostic and "usage:" in diagnostic:
                raise ValueError(diagnostic.rsplit("error: ", 1)[-1])
            raise ValueError("OpenSCAD could not render these plates. Check that the artwork contains filled vector shapes and fits the plate.")
        buffer = io.BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            archive.writestr(source.name, svg)
            archive.writestr("dimensions.txt", result.stdout)
            for side in ("male", "female"):
                stl = output / f"{side}.stl"
                if not stl.is_file() or not stl.stat().st_size:
                    raise ValueError("OpenSCAD returned an empty mesh.")
                archive.write(stl, stl.name)
                scad = (output / f"{side}.scad").read_text(encoding="utf-8")
                scad = scad.replace(json.dumps(str(source.resolve())), json.dumps(source.name))
                archive.writestr(f"{side}.scad", scad)
        return buffer.getvalue()


class Handler(BaseHTTPRequestHandler):
    def send_content(self, status, content, mime, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; object-src 'none'; frame-ancestors 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, value):
        self.send_content(status, json.dumps(value).encode(), "application/json")

    def local_host(self):
        return self.headers.get("Host") in (
            f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"
        )

    def do_GET(self):
        if not self.local_host():
            self.send_json(403, {"error": "Open the app from its localhost address."})
        elif self.path == "/api/config":
            parser = build_parser()
            defaults = {key: parser.get_default(key.replace("-", "_")) for key in LENGTHS}
            self.send_json(200, {
                "presets": presets, "defaults": defaults,
                "openscad": bool(find_openscad(rendering_environment()["PATH"])),
            })
        elif self.path in ASSETS:
            path, mime = ASSETS[self.path]
            self.send_content(200, (ROOT / path).read_bytes(), mime)
        else:
            self.send_json(404, {"error": "Page not found."})

    def do_POST(self):
        host = self.headers.get("Host")
        if not self.local_host() or self.headers.get("Origin") not in (None, f"http://{host}"):
            self.send_json(403, {"error": "Export from the local app."})
            return
        if self.path != "/api/export":
            self.send_json(404, {"error": "Page not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "Expected JSON export settings."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_REQUEST:
                self.send_json(413, {"error": "Choose a smaller SVG (up to 4 MB)."})
                return
            payload = json.loads(self.rfile.read(length))
            archive = generate(payload, rendering_environment())
            self.send_content(200, archive, "application/zip", "embossing-plates.zip")
        except FileNotFoundError as error:
            self.send_json(503, {"error": str(error)})
        except subprocess.TimeoutExpired:
            self.send_json(504, {"error": "Rendering timed out. Try simplifying the SVG."})
        except (ValueError, TypeError) as error:
            self.send_json(400, {"error": str(error)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        server = HTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as error:
        parser.exit(1, f"Could not start the local server on port {args.port}: {error.strerror}\n")
    with server:
        print(f"Open the embossing folder generator at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
