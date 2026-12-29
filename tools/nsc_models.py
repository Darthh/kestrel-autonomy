"""Build the three Legend-class national security cutters of V-BAT Sim.

Run with Blender 5.x in background mode:
    blender --background --python tools/nsc_models.py
    blender --background --python tools/nsc_models.py -- --ship 758 --preview preview.png

Blender axes are +X bow, +Y port, +Z up. The glTF export is +X bow, +Y up,
+Z starboard, metres, origin at the waterline amidships. Shapes follow public
photographs and dimensions of USCGC Stone (WMSL-758), Bertholf (WMSL-750) and
Waesche (WMSL-751); they are visual models only.
"""
import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dashboard/live/assets/ships"
FLEET = [(758, "STONE", "CHARLESTON"), (750, "BERTHOLF", "ALAMEDA"), (751, "WAESCHE", "ALAMEDA")]

# Material name: (sRGB hex, roughness, metal, coat)
PALETTE = {
    "HullWhite": ("e9ebe8", 0.5, 0.0, False),
    "SuperWhite": ("edf0ec", 0.48, 0.0, False),
    "DeckWhite": ("d7dcd9", 0.58, 0.0, False),
    "DeckSteel": ("636d72", 0.62, 0.15, False),
    "NonSkid": ("30353a", 0.86, 0.0, False),
    "NonSkidWorn": ("3c4348", 0.84, 0.0, False),
    "DeckMark": ("c8cbc2", 0.7, 0.0, False),
    "DeckMarkDim": ("8d938d", 0.76, 0.0, False),
    "HazardRed": ("b83227", 0.6, 0.0, False),
    "HazardYellow": ("d7a824", 0.58, 0.0, False),
    "BootBlack": ("0b0e11", 0.55, 0.0, False),
    "Antifoul": ("1b2328", 0.64, 0.0, False),
    "DarkSteel": ("1d2328", 0.42, 0.55, False),
    "Black": ("080b0e", 0.5, 0.2, False),
    "GreySteel": ("566167", 0.45, 0.6, False),
    "LightGrey": ("9ba4a7", 0.52, 0.2, False),
    "Aluminium": ("aeb5b8", 0.38, 0.85, False),
    "Brass": ("b28b45", 0.3, 0.95, False),
    "Orange": ("d85b1e", 0.48, 0.0, False),
    "OrangeDark": ("9c3e12", 0.52, 0.0, False),
    "Red": ("b5241c", 0.45, 0.0, False),
    "Blue": ("1c4387", 0.46, 0.0, False),
    "Navy": ("13233f", 0.48, 0.0, False),
    "NavyDark": ("0c1524", 0.5, 0.0, False),
    "Rubber": ("101214", 0.82, 0.0, False),
    "Net": ("a9ada9", 0.62, 0.15, False),
    "Interior": ("34322e", 0.82, 0.0, False),
    "InteriorDark": ("17181a", 0.84, 0.0, False),
    "InnerWall": ("a9a69c", 0.72, 0.0, False),
    "Glass": ("0a1821", 0.09, 0.25, True),
    "GlassDark": ("050c12", 0.07, 0.15, True),
    "GlowWarm": ("ffd49a", 0.5, 0.0, False),
    "GlowSoft": ("d8ad77", 0.5, 0.0, False),
    "GlowDim": ("8c7358", 0.5, 0.0, False),
    "GlowWhite": ("fff1d6", 0.5, 0.0, False),
    "GlowGreen": ("79ffad", 0.5, 0.0, False),
    "GlowRed": ("ff4c38", 0.5, 0.0, False),
    "GlowAmber": ("ffae45", 0.5, 0.0, False),
    "GlowBlue": ("7fb7ff", 0.5, 0.0, False),
}


def linear(hex_value):
    v = hex_value.lstrip("#")
    return tuple((int(v[i : i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


def make_materials():
    out = {}
    for name, (color, rough, metal, coat) in PALETTE.items():
        mat = bpy.data.materials.new(name)
        rgb = linear(color)
        mat.diffuse_color = (*rgb, 1)
        mat.roughness = rough
        mat.metallic = metal
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*rgb, 1)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if coat:
            bsdf.inputs["Coat Weight"].default_value = 0.65
            bsdf.inputs["Coat Roughness"].default_value = 0.06
        out[name] = mat
    return out


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def v_norm(a):
    length = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
    return (a[0] / length, a[1] / length, a[2] / length) if length > 1e-9 else (0.0, 1.0, 0.0)


def basis_for(direction):
    """Two unit vectors across a rod whose axis is `direction`."""
    d = v_norm(direction)
    ref = (1.0, 0.0, 0.0) if abs(d[1]) > 0.9 else (0.0, 1.0, 0.0)
    a = v_norm(v_cross(d, ref))
    b = v_norm(v_cross(d, a))
    return a, b


class Ship:
    """Collects geometry in ship coordinates: x forward, y up, z starboard."""

    def __init__(self):
        self.parts = {}

    def add(self, group, mat, verts, faces, smooth=False):
        key = (group, mat)
        if key not in self.parts:
            self.parts[key] = {"verts": [], "faces": [], "smooth": []}
        part = self.parts[key]
        base = len(part["verts"])
        part["verts"].extend(verts)
        part["faces"].extend([[base + i for i in face] for face in faces])
        part["smooth"].extend([smooth] * len(faces))

    # Boxes and prisms -----------------------------------------------------
    def box(self, mat, x0, x1, y0, y1, z0, z1, group="Body"):
        verts = [
            (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
            (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1),
        ]
        faces = [
            [0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1],
            [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0],
        ]
        self.add(group, mat, verts, faces, False)

    def hexa(self, mat, base, top, group="Body"):
        """Eight corners: base x0,x1,z0,z1 at y0 and the same at y1 (a frustum)."""
        (x0, x1, y0, z0, z1), (X0, X1, y1, Z0, Z1) = base, top
        verts = [
            (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
            (X0, y1, Z0), (X1, y1, Z0), (X1, y1, Z1), (X0, y1, Z1),
        ]
        faces = [
            [0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1],
            [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0],
        ]
        self.add(group, mat, verts, faces, False)

    def extrude_y(self, mat, polygon, y0, y1, group="Body", smooth=False, top_scale=1.0):
        """Extrude an (x, z) footprint vertically; top_scale shrinks the upper cap about its centre."""
        cx = sum(p[0] for p in polygon) / len(polygon)
        cz = sum(p[1] for p in polygon) / len(polygon)
        n = len(polygon)
        bottom = [(x, y0, z) for x, z in polygon]
        top = [(cx + (x - cx) * top_scale, y1, cz + (z - cz) * top_scale) for x, z in polygon]
        verts = bottom + top
        faces = [list(range(n))[::-1], list(range(n, 2 * n))]
        for i in range(n):
            j = (i + 1) % n
            faces.append([i, j, n + j, n + i])
        self.add(group, mat, verts, faces, smooth)

    # Rods and round parts ------------------------------------------------
    def cyl(self, mat, p0, p1, r0, r1=None, sides=10, group="Body", smooth=True, caps=True):
        r1 = r0 if r1 is None else r1
        a, b = basis_for(v_sub(p1, p0))
        ring = lambda p, r: [v_add(p, v_add(v_scale(a, r * math.cos(2 * math.pi * k / sides)), v_scale(b, r * math.sin(2 * math.pi * k / sides)))) for k in range(sides)]
        lo, hi = ring(p0, r0), ring(p1, r1)
        verts = lo + hi
        faces = [[k, (k + 1) % sides, sides + (k + 1) % sides, sides + k] for k in range(sides)]
        self.add(group, mat, verts, faces, smooth)
        if caps:
            for p, ring_pts, flip in ((p0, lo, True), (p1, hi, False)):
                base = len(verts)
                cv = [p] + ring_pts
                cf = []
                for k in range(sides):
                    tri = [0, 1 + k, 1 + (k + 1) % sides]
                    cf.append(tri[::-1] if flip else tri)
                self.add(group, mat, cv, cf, False)
                # each cap gets its own vertices
                verts = lo + hi

    def rod(self, p0, p1, r=0.03, mat="Net", sides=4, group="Body"):
        self.cyl(mat, p0, p1, r, sides=sides, group=group, smooth=False, caps=True)

    def sphere(self, mat, c, r, scale=(1, 1, 1), sides=14, rings=8, group="Body"):
        rx, ry, rz = r * scale[0], r * scale[1], r * scale[2]
        theta = [math.pi * k / rings for k in range(rings + 1)]
        verts = []
        for t in theta:
            for k in range(sides):
                phi = 2 * math.pi * k / sides
                verts.append((c[0] + rx * math.sin(t) * math.cos(phi), c[1] + ry * math.cos(t), c[2] + rz * math.sin(t) * math.sin(phi)))
        faces = []
        for r in range(rings):
            for k in range(sides):
                n = (k + 1) % sides
                faces.append([r * sides + k, r * sides + n, (r + 1) * sides + n, (r + 1) * sides + k])
        self.add(group, mat, verts, faces, True)

    def ring(self, mat, c, radius, tube, axis=(0, 1, 0), segments=16, tube_sides=5, group="Body"):
        """A torus-like ring, for radome rims or the helicopter fenestron."""
        a, b = basis_for(axis)
        d = v_norm(axis)
        pts = []
        for k in range(segments):
            ang = 2 * math.pi * k / segments
            pts.append(v_add(c, v_add(v_scale(a, radius * math.cos(ang)), v_scale(b, radius * math.sin(ang)))))
        for k in range(segments):
            self.cyl(mat, pts[k], pts[(k + 1) % segments], tube, sides=tube_sides, group=group, smooth=True, caps=False)

    def rail(self, points, height=1.05, mat="Net", spacing=1.9, r=0.028, mid=True, posts=True):
        """Stanchions and two rails along a polyline of deck-edge points (x, y, z)."""
        for (a, b) in zip(points, points[1:]):
            dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            length = math.sqrt(dx * dx + dy * dy + dz * dz)
            if length < 1e-4:
                continue
            steps = max(1, round(length / spacing))
            if posts:
                for i in range(steps + 1):
                    t = i / steps
                    p = (a[0] + dx * t, a[1] + dy * t, a[2] + dz * t)
                    self.rod(p, (p[0], p[1] + height, p[2]), r, mat)
            for h in ((0.52, 1.0) if mid else (1.0,)):
                p0 = (a[0], a[1] + height * h, a[2])
                p1 = (b[0], b[1] + height * h, b[2])
                self.rod(p0, p1, r * 1.05, mat)

    def ladder(self, x, z, y0, y1, face, width=0.55, mat="GreySteel", rung=0.34, rail_r=0.032):
        """A vertical ladder flat against a wall: face is the outward z sign or 'x'."""
        if face == "x":
            a = (x, y0, z - width / 2)
            b = (x, y0, z + width / 2)
            for dz in (-width / 2, width / 2):
                self.rod((x, y0, z + dz), (x, y1, z + dz), rail_r, mat)
            n = max(1, int((y1 - y0) / rung))
            for i in range(1, n):
                y = y0 + (y1 - y0) * i / n
                self.rod((x, y, z - width / 2), (x, y, z + width / 2), rail_r * 0.85, mat)
        else:
            sx = 1 if face > 0 else -1
            for dx in (-width / 2, width / 2):
                self.rod((x + dx, y0, z), (x + dx, y1, z), rail_r, mat)
            n = max(1, int((y1 - y0) / rung))
            for i in range(1, n):
                y = y0 + (y1 - y0) * i / n
                self.rod((x - width / 2, y, z), (x + width / 2, y, z), rail_r * 0.85, mat)

    def quad(self, mat, pts, group="Body", smooth=False):
        self.add(group, mat, list(pts), [list(range(len(pts)))], smooth)

    def prism_x(self, mat, poly_zy, x0, x1, group="Body"):
        """Extrude a (z, y) polygon along +X between x0 and x1."""
        n = len(poly_zy)
        verts = [(x0, y, z) for z, y in poly_zy] + [(x1, y, z) for z, y in poly_zy]
        faces = [list(range(n)), list(range(n, 2 * n))[::-1]]
        for i in range(n):
            j = (i + 1) % n
            faces.append([j, i, n + i, n + j])
        self.add(group, mat, verts, faces, False)


def add_text(ship, text, height, center, mat, side=None, group="Body", hull=None, offset=0.05, width=None, plane="side", spacing=1.0):
    """Text as flat geometry, optionally wrapped onto the hull side.

    plane="side": letters read left to right on hull side `side` (+1 starboard, -1 port); center is (x, y).
    plane="deck": letters lie at height offset, their tops toward the bow; center is (x, z).
    plane="aft": letters face aft; center is (y, z), offset is the x of the face.
    """
    curve = bpy.data.curves.new("text", "FONT")
    curve.body = text
    curve.size = 1.0
    curve.space_character = spacing
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    obj = bpy.data.objects.new("text", curve)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.update()
    mesh = obj.to_mesh()
    xy = [(v.co.x, v.co.y) for v in mesh.vertices]
    faces = [list(p.vertices) for p in mesh.polygons]
    minx, maxx = min(p[0] for p in xy), max(p[0] for p in xy)
    miny, maxy = min(p[1] for p in xy), max(p[1] for p in xy)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    scale = (height / (maxy - miny)) if width is None else (width / (maxx - minx))
    xy = [((p[0] - cx) * scale, (p[1] - cy) * scale) for p in xy]
    verts = []
    if plane == "side":
        x0, y0 = center
        s = side if side is not None else 1
        for (u, v) in xy:
            x, y = x0 + s * u, y0 + v
            z = s * (hull(x, y) + offset) if hull is not None else s * offset
            verts.append((x, y, z))
    elif plane == "deck":
        x0, z0 = center
        for (u, v) in xy:
            verts.append((x0 + v, offset, z0 + u))
    else:
        y0, z0 = center
        for (u, v) in xy:
            verts.append((offset, y0 + v, z0 + u))
    ship.add(group, mat, verts, faces, False)
    obj.to_mesh_clear()
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(curve)


# Hull control stations: x, waterline half-beam, deck half-beam, deck height, keel height.
STATIONS = [
    (-63.70, 6.95, 7.15, 7.40, -4.90),
    (-60.00, 7.18, 7.42, 7.40, -5.45),
    (-55.00, 7.50, 7.72, 7.40, -5.95),
    (-50.00, 7.76, 7.96, 7.40, -6.25),
    (-40.00, 7.93, 8.10, 7.40, -6.42),
    (-24.00, 8.02, 8.17, 7.40, -6.50),
    (0.00, 8.06, 8.21, 7.40, -6.50),
    (15.00, 8.00, 8.15, 7.40, -6.46),
    (24.00, 7.74, 7.96, 7.60, -6.28),
    (32.00, 7.12, 7.48, 8.02, -5.90),
    (40.00, 6.20, 6.72, 8.62, -5.35),
    (48.00, 4.88, 5.55, 9.36, -4.60),
    (54.00, 3.38, 4.20, 10.06, -3.72),
    (59.00, 1.78, 2.62, 10.78, -2.65),
    (62.20, 0.58, 1.22, 11.26, -1.55),
    (63.70, 0.10, 0.16, 11.55, -0.70),
]
RAKE = 4.4


def station(x):
    """Linear interpolation of the hull control table."""
    if x <= STATIONS[0][0]:
        return STATIONS[0][1:]
    for a, b in zip(STATIONS, STATIONS[1:]):
        if x <= b[0]:
            t = (x - a[0]) / (b[0] - a[0])
            return tuple(a[i] + (b[i] - a[i]) * t for i in range(1, 5))
    return STATIONS[-1][1:]


def half_width(x_deck, y):
    wl, deck, deck_y, keel = station(x_deck)
    if y < 0:
        t = min(0.999, max(0.0, -y / max(0.1, -keel)))
        return wl * math.sqrt(max(0.0, 1.0 - t * t)) ** 0.7
    t = min(1.0, y / deck_y)
    return wl + (deck - wl) * (t**1.5)


def hull_half(x, y):
    """Half beam of the hull surface at an actual x and height y (accounting for the raked stem)."""
    xd = x
    nose_degree = 0.0
    for _ in range(4):
        nose = min(1.0, max(0.0, (xd - 24.0) / (63.7 - 24.0)))
        nose_degree = nose**1.7
        deck_y = station(xd)[2]
        drop = RAKE * nose_degree * max(0.0, 1.0 - min(1.0, max(0.0, y / deck_y)))
        xd = x + drop
    return half_width(min(63.7, xd), y)


def hull_x(x_deck, y):
    """Actual x of a hull point whose deck station is x_deck and height y."""
    nose = min(1.0, max(0.0, (x_deck - 24.0) / (63.7 - 24.0)))
    deck_y = station(x_deck)[2]
    return x_deck - RAKE * nose**1.7 * max(0.0, 1.0 - min(1.0, max(0.0, y / deck_y)))


def build_hull(ship, hull_number):
    xs = [-63.7 + i * (127.4 / 76) for i in range(77)]
    # The hull side, split by its three bands so the boot top stays crisp.
    bands = [
        ("Antifoul", lambda keel, deck_y: [keel, keel * 0.56, keel * 0.16, 0.10]),
        ("BootBlack", lambda keel, deck_y: [0.10, 0.68]),
        ("HullWhite", lambda keel, deck_y: [0.68, deck_y * 0.42, deck_y * 0.74, deck_y]),
    ]
    for mat, rows in bands:
        for side in (-1.0, 1.0):
            verts, faces = [], []
            grid = []
            for xd in xs:
                wl, deck, deck_y, keel = station(xd)
                row = []
                for y in rows(keel, deck_y):
                    yy = min(y, deck_y)
                    row.append((hull_x(xd, yy), yy, side * half_width(xd, yy)))
                grid.append(row)
            nrows = len(grid[0])
            for row in grid:
                verts.extend(row)
            for i in range(len(grid) - 1):
                for j in range(nrows - 1):
                    a = i * nrows + j
                    b = (i + 1) * nrows + j
                    quad = [a, b, b + 1, a + 1]
                    faces.append(quad if side > 0 else quad[::-1])
            ship.add("Body", mat, verts, faces, smooth=True)

    # Weather deck base (walkways, foredeck, stern); overlays add the non-skid and markings.
    verts, grid = [], []
    cols = [-1.0, -0.55, 0.0, 0.55, 1.0]
    for xd in xs:
        wl, deck, deck_y, keel = station(xd)
        row = [(xd, deck_y, c * deck) for c in cols]
        grid.append(row)
        verts.extend(row)
    faces = []
    n = len(cols)
    for i in range(len(grid) - 1):
        for j in range(n - 1):
            a = i * n + j
            b = (i + 1) * n + j
            faces.append([a, a + 1, b + 1, b])
    ship.add("Body", "DeckSteel", verts, faces, smooth=True)

    # Transom: white above the boot stripe, black and dark below.
    for mat, y0, y1 in (("Antifoul", -4.9, 0.10), ("BootBlack", 0.10, 0.68), ("HullWhite", 0.68, 7.38)):
        h0, h1 = hull_half(-63.7, y0), hull_half(-63.7, y1)
        x0, x1 = -63.70, -63.66
        if mat == "HullWhite":
            # tapered slightly in at the bottom, following the hull side
            x0 = -63.70
        ship.box(mat, x0, x1, y0, y1, -max(h0, h1), max(h0, h1))
    # A dark rubbing strake and scuppers break up the long white side.
    for side in (-1, 1):
        for x in range(-58, -26, 8):
            y = 7.22
            z = side * (hull_half(x, y) + 0.02)
            ship.box("DarkSteel", x - 0.42, x + 0.42, y - 0.14, y + 0.14, z - 0.03 * side, z + 0.03 * side)
        # Hull-side waterline fouling marks / draft marks around the midship.
        for x, y, h in ((6.0, 1.4, 1.1), (13.5, 1.5, 1.0)):
            z = side * (hull_half(x, y) + 0.03)
            ship.box("DarkSteel", x - 0.35, x + 0.35, y - h, y + h, z - 0.025 * side, z + 0.025 * side)
    # The Coast Guard racing stripe and the shield on both bows.
    def xc(y):
        return 36.2 + 0.46 * (y - 4.0)

    def band(ship_mat, off0, off1, y0=0.74, y1=7.28, rows=10, cols=2, offset=0.028):
        for side in (-1, 1):
            verts, faces = [], []
            yy = [y0 + (y1 - y0) * i / rows for i in range(rows + 1)]
            for iy, y in enumerate(yy):
                for ic in range(cols + 1):
                    dx = off0 + (off1 - off0) * ic / cols
                    x = xc(y) + dx
                    # keep the stripe from wrapping onto the forecastle bulwark
                    verts.append((x, y, side * (hull_half(x, y) + offset)))
            w = cols + 1
            for iy in range(rows):
                for ic in range(cols):
                    a = iy * w + ic
                    b = (iy + 1) * w + ic
                    faces.append([a, a + 1, b + 1, b] if side > 0 else [a, b, b + 1, a + 1])
            ship.add("Body", ship_mat, verts, faces)

    band("Blue", -1.42, -0.68)
    band("Red", -0.06, 3.42)

    # Shield on the red band, conforming to the hull.
    def shield_piece(points, mat, width, height, yc, xc0, offset=0.036):
        for side in (-1, 1):
            verts = [(xc0 + u * width, yc + v * height, side * (hull_half(xc0 + u * width, yc + v * height) + offset)) for u, v in points]
            ship.add("Body", mat, verts, [list(range(len(points)))], smooth=False)

    scx, scy = xc(6.25) + 1.52, 6.25
    outer = [(-0.82, 0.78), (-0.40, 0.88), (0.0, 0.80), (0.40, 0.88), (0.82, 0.78), (0.88, 0.12), (0.62, -0.48), (0.0, -1.0), (-0.62, -0.48), (-0.88, 0.12)]
    shield_piece(outer, "DeckWhite", 1.75, 1.62, scy, scx, 0.036)
    inner = [(u * 0.80, v * 0.80) for u, v in outer]
    shield_piece(inner, "Blue", 1.75, 1.62, scy, scx, 0.042)
    # White chief with tiny red/blue device, and the lower half's white eagle/stripes.
    shield_piece([(-0.60, 0.66), (0.60, 0.66), (0.60, 0.28), (0.0, 0.20), (-0.60, 0.28)], "DeckWhite", 1.75, 1.62, scy, scx, 0.048)
    for dx in (-0.34, 0.0, 0.34):
        shield_piece([(dx - 0.075, -0.04), (dx + 0.075, -0.04), (dx + 0.075, -0.55 + abs(dx) * 0.35), (dx - 0.075, -0.55 + abs(dx) * 0.35)], "DeckWhite", 1.75, 1.62, scy, scx, 0.046)
    shield_piece([(-0.22, 0.20), (0.22, 0.20), (0.30, 0.48), (0.0, 0.62), (-0.30, 0.48)], "Red", 1.75, 1.62, scy, scx, 0.052)
    shield_piece([(-0.14, -0.51), (0.14, -0.51), (0.0, -0.72)], "DeckWhite", 1.75, 1.62, scy, scx, 0.052)

    # Hull lettering.
    text = str(hull_number)
    for side in (-1, 1):
        add_text(ship, text, 2.2, (51.0, 5.55), "NavyDark", side=side, hull=hull_half, width=6.3, offset=0.055)
        add_text(ship, text, 0.92, (-59.8, 6.62), "NavyDark", side=side, hull=hull_half, width=2.9, offset=0.055)
    add_text(ship, "U.S. COAST GUARD", 1.16, (10.0, 5.55), "NavyDark", side=1, hull=hull_half, width=22.6, offset=0.055)
    add_text(ship, "U.S. COAST GUARD", 1.16, (10.0, 5.55), "NavyDark", side=-1, hull=hull_half, width=22.6, offset=0.055)
    add_text(ship, "STONE" if hull_number == 758 else ("BERTHOLF" if hull_number == 750 else "WAESCHE"), 0.56, (6.72, 0.0), "NavyDark", plane="aft", offset=-63.725, width=4.4)
    add_text(ship, "CHARLESTON" if hull_number == 758 else "ALAMEDA", 0.22, (6.15, 0.0), "NavyDark", plane="aft", offset=-63.727, width=2.5)


def deck_patch(ship, mat, x0, x1, y, inset=0.0, rows=12, cols=8, group="Body", smooth=True):
    verts, faces = [], []
    w = cols + 1
    for i in range(rows + 1):
        x = x0 + (x1 - x0) * i / rows
        half = max(0.05, station(x)[1] - inset)
        for j in range(cols + 1):
            z = -half + 2 * half * j / cols
            verts.append((x, y, z))
    for i in range(rows):
        for j in range(cols):
            a = i * w + j
            b = (i + 1) * w + j
            faces.append([a, a + 1, b + 1, b])
    ship.add(group, mat, verts, faces, smooth)


def deck_circle(ship, mat, cx, cz, r0, r1, y, segments=64, group="Body"):
    verts, faces = [], []
    for k in range(segments):
        a = 2 * math.pi * k / segments
        ca, sa = math.cos(a), math.sin(a)
        verts += [(cx + r0 * ca, y, cz + r0 * sa), (cx + r1 * ca, y, cz + r1 * sa)]
    for k in range(segments):
        n = (k + 1) % segments
        faces.append([2 * k, 2 * k + 1, 2 * n + 1, 2 * n])
    ship.add(group, mat, verts, faces, False)


def build_flight_deck(ship, hull_number):
    y = 7.418
    x0, x1, inset = -58.9, -24.02, 0.12
    deck_patch(ship, "NonSkid", x0, x1, y, inset=inset, rows=20, cols=8, smooth=True)
    # Non-skid walkway strip down the centre is slightly lighter, as on the real deck.
    deck_patch(ship, "NonSkidWorn", -58.4, -24.6, y + 0.006, inset=4.8, rows=12, cols=2, smooth=True)
    ink = y + 0.018
    # Landing circle and spot lines.
    deck_circle(ship, "DeckMark", -40.0, 0.0, 5.55, 5.95, ink, 72)
    deck_circle(ship, "DeckMarkDim", -40.0, 0.0, 5.05, 5.13, ink, 72)
    ship.box("DeckMark", -58.2, -24.35, ink - 0.006, ink + 0.004, -0.15, 0.15)
    for side in (-1, 1):
        ship.box("DeckMark", -56.9, -54.9, ink - 0.006, ink + 0.004, side * 1.25 - 0.12, side * 1.25 + 0.12)
        ship.box("DeckMark", -25.9, -24.3, ink - 0.006, ink + 0.004, side * 1.25 - 0.12, side * 1.25 + 0.12)
        # Dashed deck-edge line, following the widening hull.
        for k in range(18):
            xa = -57.6 + k * 1.86
            xb = xa + 1.15
            za = side * (station(xa)[1] - inset - 0.38)
            zb = side * (station(xb)[1] - inset - 0.38)
            ship.quad("DeckMarkDim", [(xa, ink, za - 0.07), (xb, ink, zb - 0.07), (xb, ink, zb + 0.07), (xa, ink, za + 0.07)])
    # Circular landing line for the V-BAT's pad, plus the deck number.
    add_text(ship, str(hull_number), 1.25, (-56.0, 0.0), "DeckMark", plane="deck", offset=ink)
    add_text(ship, "V-BAT", 0.36, (-45.4, 0.0), "DeckMarkDim", plane="deck", offset=ink, width=1.9)
    # Deck-edge lights: green flush boxes along both sides, a few amber ones near the hangar.
    for side in (-1, 1):
        for k in range(11):
            x = -57.2 + 3.0 * k
            z = side * (station(x)[1] - 0.22)
            mat = "GlowGreen" if k not in (0, 10) else "GlowAmber"
            ship.box(mat, x - 0.17, x + 0.17, y, y + 0.065, z - 0.09, z + 0.09, group="Glow")
    # Safety nets and their frames along both sides of the flight deck.
    for side in (-1, 1):
        xa, xb = -56.6, -26.2
        def inner(x):
            return side * (station(x)[1] + 0.02)
        def outer(x):
            return side * (station(x)[1] + 1.62)
        # Mesh: longitudinal wires and closely spaced cross wires.
        for frac, r in ((0.33, 0.016), (0.66, 0.016), (1.0, 0.045)):
            for k in range(7):
                xA = xa + (xb - xa) * k / 6
                xB = xa + (xb - xa) * (k + 1) / 6
                zA = inner(xA) + (outer(xA) - inner(xA)) * frac
                zB = inner(xB) + (outer(xB) - inner(xB)) * frac
                ship.rod((xA, 7.38 + (0.025 if frac == 1.0 else 0.0), zA), (xB, 7.38 + (0.025 if frac == 1.0 else 0.0), zB), r, "Net")
        k = 0
        x = xa
        while x <= xb + 0.01:
            ship.rod((x, 7.38, inner(x)), (x, 7.405 if side > 0 else 7.405, outer(x)), 0.018, "Net")
            x += 0.62
            k += 1
        # Wide-mesh inner diagonal rods, visible at night as a lattice.
        for k in range(24):
            xA = xa + (xb - xa) * k / 24
            xB = xa + (xb - xa) * (k + 1) / 24
            if k % 2 == 0:
                ship.rod((xA, 7.38, inner(xA)), (xB, 7.39, outer(xB)), 0.017, "Net")
        # Frame posts, outer rail and struts to the hull side.
        for k in range(8):
            x = xa + (xb - xa) * k / 6 if k <= 6 else xb
            if k > 6:
                break
            zi, zo = inner(x), outer(x)
            ship.rod((x, 7.4, zi), (x, 7.40, zo), 0.048, "DeckWhite")
            ship.rod((x, 7.4, zo), (x, 6.05, side * (hull_half(x, 6.05) + 0.06)), 0.055, "DeckWhite")
            ship.rod((x, 7.4, zo), (x, 7.85, zo), 0.035, "DeckWhite")
        ship.rod((xa, 7.84, outer(xa)), (xb, 7.84, outer(xb)), 0.036, "DeckWhite")
        # A short rail across the transom corners closes the deck edge.
        for xs in (xa, xb):
            ship.rod((xs, 7.4, side * station(xs)[1]), (xs, 8.22, side * station(xs)[1]), 0.035, "DeckWhite")
    # Stern quarter crane/davit on each side, orange like the real boats' gear.
    for side in (-1, 1):
        bx, bz, by = -57.3, side * 5.45, 7.42
        ship.box("Orange", bx - 0.42, bx + 0.42, by, by + 0.55, bz - 0.42, bz + 0.42)
        ship.cyl("Orange", (bx, by + 0.55, bz), (bx + 0.15, by + 1.35, bz), 0.25, 0.19, sides=10)
        ship.rod((bx + 0.1, by + 1.25, bz), (bx - 0.95, by + 2.65, side * 3.5), 0.12, "Orange", sides=8)
        ship.rod((bx - 0.95, by + 2.65, side * 3.5), (bx - 1.0, by + 1.45, side * 3.5), 0.026, "DarkSteel")
        ship.box("DarkSteel", bx - 1.14, bx - 0.86, by + 1.22, by + 1.44, side * 3.5 - 0.1, side * 3.5 + 0.1)
        # Life raft canisters beside the davit.
        for k in range(2):
            xx = -55.9 + 0.6 * k
            ship.cyl("DeckWhite", (xx - 0.45, 7.68, side * 6.62), (xx + 0.45, 7.68, side * 6.62), 0.22, sides=10)
            ship.box("DarkSteel", xx - 0.07, xx + 0.07, 7.9, 7.94, side * 6.62 - 0.16, side * 6.62 + 0.16)


def slatted_door(ship, x, z0, z1, y0, y1, slats=11, mat="DeckWhite"):
    """Hangar roller door facing aft (-X): horizontal Ribbed panels on a dark backing."""
    ship.box("DarkSteel", x - 0.045, x, y0, y1, z0, z1)
    step = (y1 - y0) / slats
    for k in range(slats):
        ya, yb = y0 + k * step + 0.035, y0 + (k + 1) * step - 0.035
        ship.box(mat, x - 0.075, x - 0.035, ya, yb, z0 + 0.04, z1 - 0.04)
    # Heavy bottom bar.
    ship.box("GreySteel", x - 0.11, x - 0.03, y0, y0 + 0.16, z0, z1)


def build_hangar(ship, hull_number):
    y0, roof = 7.42, 14.42
    xa, xb = -24.2, -8.0
    # Main hangar shell, with slight tumblehome.
    ship.hexa("SuperWhite", (xa, xb, y0, 7.58, 7.58), (xa, xb, roof, 7.3, 7.3))
    # Side shell panels: raised frames, doors, portholes, vents, awning lights.
    for side in (-1, 1):
        s = side
        def zs(y, off=0.0):
            t = (y - y0) / (roof - y0)
            return s * (7.58 + (7.3 - 7.58) * t + off)
        # Vertical structural ribs and watertight doorways.
        for x in (-23.6, -18.0, -12.4, -8.5):
            p0 = (x, y0, zs(y0, 0.03))
            p1 = (x, roof - 0.15, zs(roof - 0.15, 0.03))
            ship.rod(p0, p1, 0.07, "DeckWhite")
        # Weathertight doors.
        for x in (-21.2, -14.6, -10.3):
            dz = zs(9.5, 0.055)
            ship.box("GreySteel", x - 0.52, x + 0.52, 8.0, 10.0, dz - 0.04, dz + 0.04)
            ship.box("DeckWhite", x - 0.44, x + 0.44, 8.08, 9.92, dz + 0.04 * s, dz + 0.075 * s)
            ship.box("GlassDark", x - 0.26, x + 0.26, 9.1, 9.74, dz + 0.075 * s, dz + 0.09 * s)
            ship.box("GlowSoft", x - 0.16, x + 0.16, 10.2, 10.32, dz + 0.02 * s, dz + 0.13 * s)
        # Small scuttles / portholes along the hangar.
        for x in (-17.0, -15.6, -13.0, -11.8):
            yy = 11.6
            zz = zs(yy, 0.058)
            # round porthole: thin dark cylinder with steel rim facing outward
            p0 = (x, yy, zz)
            p1 = (x, yy, zz + 0.06 * s)
            ship.cyl("GreySteel", p0, p1, 0.34, sides=12)
            ship.cyl("GlassDark", (x, yy, p1[2]), (x, yy, p1[2] + 0.025 * s), 0.27, sides=12)
        # Vent louvres up near the roof.
        for x in (-22.0, -16.2, -9.4):
            yy = 13.25
            zz = zs(yy, 0.04)
            for k in range(6):
                yk = yy - 0.42 + k * 0.14
                ship.box("GreySteel", x - 0.55, x + 0.55, yk, yk + 0.055, zz, zz + 0.09 * s)
        # Narrow side deck walkway and rail at the base of the hangar.
        wx0, wx1 = -23.9, -8.2
        ship.box("DeckSteel", wx0, wx1, y0 - 0.03, y0 + 0.045, s * 7.62, s * 7.98)
        pts = [(wx0, y0 + 0.045, s * 7.96), (wx1, y0 + 0.045, s * 7.96)]
        ship.rail(pts, height=1.02, mat="Net", spacing=1.6, r=0.026)
        # Deck edge strip light.
        for k in range(8):
            x = wx0 + 1.1 + k * 2.0
            ship.box("GlowSoft", x - 0.16, x + 0.16, y0 + 0.045, y0 + 0.075, s * 7.72, s * 7.82, group="Glow")

    # Aft bulkhead around the two hangar bays.
    face = xa - 0.02
    zbay, wdoor = 2.96, 3.56
    door_top = 12.66
    # centre pier, outer piers, lintel
    ship.box("SuperWhite", face - 0.2, xa, y0, door_top, -1.18, 1.18)
    ship.box("SuperWhite", face - 0.2, xa, y0, door_top, 4.74, 7.45)
    ship.box("SuperWhite", face - 0.2, xa, y0, door_top, -7.45, -4.74)
    ship.box("SuperWhite", face - 0.2, xa, door_top, roof, -7.45, 7.45)
    # Slightly chamfered white corners framing the doors.
    for side in (-1, 1):
        for zz, d in ((1.14, 0.08), (4.78, -0.08)):
            ship.box("DeckWhite", face - 0.28, face - 0.18, y0, door_top + 0.1, side * zz - 0.12, side * zz + 0.12)
        ship.box("DeckWhite", face - 0.28, face - 0.18, door_top, door_top + 0.18, side * 1.14, side * 4.78)
        # Caution striping panels beside the door jamb.
        for k in range(6):
            ya = y0 + 0.15 + k * 0.36
            z0 = side * (4.88 if side > 0 else 5.22)
            z1 = z0 + side * 0.32
            ship.box("HazardYellow" if k % 2 == 0 else "Black", face - 0.06, face, ya, ya + 0.3, min(z0, z1), max(z0, z1))

    # Port bay: closed roller door, number 1.
    z0, z1 = -4.72, -1.2
    slatted_door(ship, xa - 0.06, z0, z1, y0 + 0.02, door_top, slats=12)
    add_text(ship, "1", 2.3, (y0 + 3.2, (z0 + z1) / 2), "DeckMarkDim", plane="aft", offset=xa - 0.085, width=1.15)
    # Small door number plate and warning lights above both doors.
    for zc in (-zbay, zbay):
        ship.box("GlowAmber", xa - 0.34, xa - 0.24, door_top + 0.36, door_top + 0.48, zc - 0.32, zc - 0.12, group="Glow")
        ship.box("GlowAmber", xa - 0.34, xa - 0.24, door_top + 0.36, door_top + 0.48, zc + 0.12, zc + 0.32, group="Glow")
    # Starboard bay: open, with recessed interior, rolled shutter, lights and an MH-65 tail.
    z0, z1 = 1.2, 4.72
    back_x, ceil_y = -17.0, 12.5
    ship.box("InteriorDark", back_x - 0.1, back_x, y0, ceil_y, z0 - 0.1, z1 + 0.1)  # rear wall
    ship.box("Interior", xa, back_x, y0, y0 + 0.03, z0, z1)  # floor
    ship.box("InteriorDark", xa, back_x, ceil_y, ceil_y + 0.1, z0, z1)  # ceiling
    ship.box("InnerWall", xa, back_x, y0, ceil_y, z0 - 0.1, z0)  # centre-side wall
    ship.box("InnerWall", xa, back_x, y0, ceil_y, z1, z1 + 0.1)  # outer-side wall
    # Ribs along the interior walls and a few equipment racks.
    for k in range(6):
        xx = xa + 0.9 + k * 1.05
        for zz, s in ((z0, 1), (z1, -1)):
            ship.box("GreySteel", xx - 0.05, xx + 0.05, y0, ceil_y, zz - 0.02 * s, zz + 0.06 * s)
    ship.box("GreySteel", back_x, back_x + 0.55, y0 + 0.05, y0 + 1.4, z0 + 0.15, z0 + 1.1)
    ship.box("Interior", back_x, back_x + 0.45, y0 + 1.4, y0 + 2.7, z0 + 0.15, z0 + 1.2)
    ship.box("HazardRed", back_x + 0.56, back_x + 0.585, y0 + 0.85, y0 + 1.15, z0 + 0.3, z0 + 0.75)
    # Ceiling strip lights inside the bay.
    for xx in (-22.6, -20.3, -18.2):
        ship.box("GlowWarm", xx - 0.8, xx + 0.8, ceil_y - 0.09, ceil_y, z0 + 0.7, z0 + 0.88, group="Glow")
    # Rolled-up shutter drum under the lintel.
    ship.cyl("LightGrey", (xa - 0.12, door_top - 0.22, z0 + 0.05), (xa - 0.12, door_top - 0.22, z1 - 0.05), 0.22, sides=12)
    for zz in (z0 + 0.3, z0 + 1.4, z0 + 2.5, z1 - 0.3):
        ship.box("DarkSteel", xa - 0.28, xa - 0.1, door_top - 0.48, door_top - 0.06, zz - 0.035, zz + 0.035)

    # Parked MH-65 Dolphin in the open bay: nose toward the hangar rear, tail toward the door.
    heli_x, heli_z, heli_floor = -20.5, 2.98, y0 + 0.16
    # simple dolly under the wheels
    ship.box("DarkSteel", heli_x - 1.8, heli_x + 1.3, y0 + 0.03, y0 + 0.14, heli_z - 0.85, heli_z + 0.85)

    def hp(x, y, z):
        return (heli_x + x, heli_floor + y, heli_z + z)

    # fuselage pods and nose (facing aft = -X, so the orange tail boom reaches out)
    ship.sphere("Orange", hp(0.1, 1.15, 0), 0.95, scale=(1.75, 0.95, 0.9), sides=14, rings=8)
    ship.sphere("DeckWhite", hp(-0.9, 1.2, 0), 0.72, scale=(1.25, 0.9, 0.85), sides=14, rings=8)
    ship.sphere("GlowBlue", hp(-1.62, 1.42, 0), 0.42, scale=(0.75, 0.72, 1.05), sides=12, rings=6)
    # tail boom to the door
    ship.cyl("Orange", hp(-1.5, 1.45, 0), hp(-3.9, 1.95, 0), 0.3, 0.15, sides=10)
    # fenestron and fins
    ship.ring("Orange", hp(-4.0, 1.95, 0), 0.52, 0.11, axis=(0.15, 0.1, 1), segments=14, tube_sides=6)
    ship.cyl("DarkSteel", hp(-4.0, 1.95, 0), hp(-4.0, 1.95, 0.05), 0.43, sides=14)
    ship.quad("Orange", [hp(-3.2, 2.0, 0), hp(-4.2, 2.0, 0), hp(-4.65, 3.05, 0), hp(-4.05, 3.15, 0)])
    ship.quad("Orange", [hp(-3.2, 2.0, 0), hp(-4.2, 2.0, 0), hp(-4.65, 3.05, 0), hp(-4.05, 3.15, 0)][::-1])
    # folded main rotor blades over the cabin
    ship.cyl("DarkSteel", hp(0.2, 2.28, 0), hp(0.2, 3.35, 0), 0.11, 0.08, sides=8)
    for ang in (0.35, 1.6, 2.9, 4.2):
        dx, dz = math.cos(ang) * 2.6, math.sin(ang) * 0.36
        ship.rod(hp(0.2, 3.28, 0), hp(0.2 + dx, 2.62, dz), 0.055, "DarkSteel", sides=4)
        ship.rod(hp(0.2, 3.25, 0), hp(0.2 - dx, 2.6, -dz), 0.045, "GreySteel", sides=4)
    # skids
    for zz in (-0.66, 0.66):
        ship.rod(hp(-1.0, 0.2, zz), hp(1.25, 0.2, zz), 0.055, "DarkSteel", sides=6)
        for xx in (-0.6, 0.6):
            ship.rod(hp(xx, 0.2, zz), hp(xx, 0.78, zz * 0.8), 0.04, "DarkSteel", sides=6)

    # Hangar roof surface and fittings.
    top = roof + 0.03
    ship.box("DeckSteel", xa + 0.12, xb - 0.12, roof, top, -7.15, 7.15)
    # Roof-edge safety rail.
    for side in (-1, 1):
        ship.rail([(xa + 0.2, top, side * 7.08), (xb - 0.25, top, side * 7.08)], height=0.95, mat="Net", spacing=1.7, r=0.024)
    ship.rail([(xa + 0.2, top, -7.08), (xa + 0.2, top, 7.08)], height=0.95, mat="Net", spacing=1.7, r=0.024)
    ship.rail([(xb - 0.25, top, -7.08), (xb - 0.25, top, -2.0)], height=0.95, mat="Net", spacing=1.7, r=0.024)
    ship.rail([(xb - 0.25, top, 2.0), (xb - 0.25, top, 7.08)], height=0.95, mat="Net", spacing=1.7, r=0.024)
    # Non-skid walking patches on the hangar roof.
    for x0, x1, z0, z1 in ((-19.0, -14.2, -6.6, -1.6), (-19.0, -14.2, 1.6, 6.6), (-13.4, -9.2, -6.5, 6.5)):
        ship.box("NonSkid", x0, x1, top, top + 0.015, z0, z1)
    # Aft Phalanx CIWS on a raised sponson, centered over the hangar.
    cx, cz, cy = -21.3, 0.0, top + 0.02
    ship.box("DeckWhite", cx - 1.55, cx + 1.55, cy, cy + 0.26, cz - 1.55, cz + 1.55)
    ship.cyl("DeckWhite", (cx, cy + 0.26, cz), (cx, cy + 1.15, cz), 0.92, 0.72, sides=14)
    ship.cyl("DeckWhite", (cx, cy + 1.15, cz), (cx + 0.1, cy + 2.9, cz), 0.6, 0.52, sides=12)
    # Phalanx white radome and its dark sensor face.
    ship.sphere("DeckWhite", (cx + 0.05, cy + 3.4, cz), 0.66, scale=(1.5, 0.9, 0.86), sides=14, rings=8)
    ship.box("DarkSteel", cx + 0.55, cx + 1.06, cy + 3.12, cy + 3.7, cz - 0.42, cz + 0.42)
    # 20mm barrel cluster pointing aft and slightly up over the flight deck.
    ship.cyl("GreySteel", (cx - 0.3, cy + 2.1, cz), (cx - 2.75, cy + 2.72, cz), 0.15, 0.12, sides=10)
    ship.cyl("DarkSteel", (cx - 2.7, cy + 2.71, cz), (cx - 3.35, cy + 2.88, cz), 0.07, 0.06, sides=8)
    # Ammo drum beside the mount.
    ship.cyl("DeckWhite", (cx - 0.35, cy + 0.55, cz - 1.18), (cx + 0.65, cy + 0.55, cz - 1.18), 0.48, sides=12)

    # Roof vents, mushroom vents and life-raft canisters.
    for x, z in ((-17.4, -4.7), (-17.4, 4.7), (-12.1, -4.4), (-12.1, 4.4), (-10.1, -2.4), (-10.1, 2.4)):
        ship.cyl("GreySteel", (x, top, z), (x, top + 0.55, z), 0.26, sides=10)
        ship.cyl("DeckWhite", (x, top + 0.55, z), (x, top + 0.74, z), 0.48, 0.14, sides=12)
    for side in (-1, 1):
        for k in range(2):
            xx = -13.0 + k * 1.3
            ship.cyl("DeckWhite", (xx, top + 0.32, side * 6.2), (xx + 1.05, top + 0.32, side * 6.2), 0.3, sides=10)
            ship.box("DarkSteel", xx + 0.2, xx + 0.85, top, top + 0.2, side * 6.2 - 0.32, side * 6.2 + 0.32)
    # Hangar roof floodlights over the flight deck (the warm pools on the non-skid).
    for z in (-4.7, 4.7):
        ship.box("DeckWhite", xa - 0.38, xa + 0.05, roof - 0.32, roof - 0.06, z - 0.36, z + 0.36)
        ship.box("GlowWarm", xa - 0.43, xa - 0.37, roof - 0.29, roof - 0.09, z - 0.3, z + 0.3, group="Glow")


def window_band(ship, x0, x1, y0, y1, w0, w1, yb, yt, panes, side, mullion="DeckWhite", glass="Glass"):
    """Row of bridge windows on a slightly tumbled-in side wall (z positive or negative)."""
    def z_at(y):
        return w0 + (w1 - w0) * (y - yb) / (yt - yb)
    span = (x1 - x0) / panes
    for k in range(panes):
        xa = x0 + k * span + 0.07
        xb = x0 + (k + 1) * span - 0.07
        for (xx, yy, zsign) in ((xa, y0, 1), (xb, y1, -1)):
            pass
        zb, zt = z_at(y0) + 0.045, z_at(y1) + 0.045
        s = side
        verts = [(xa, y0, s * zb), (xb, y0, s * zb), (xb, y1, s * zt), (xa, y1, s * zt)]
        ship.add("Body", glass, verts, [[0, 1, 2, 3]] if s > 0 else [[3, 2, 1, 0]])
    # sill and lintel trims
    zb, zt = z_at(y0) + 0.07, z_at(y1) + 0.07
    ship.add("Body", mullion, [(x0 - 0.05, y0 - 0.11, side * z_at(y0 - 0.11)), (x1 + 0.05, y0 - 0.11, side * z_at(y0 - 0.11)), (x1 + 0.05, y0, side * zb), (x0 - 0.05, y0, side * zb)],
             [[0, 1, 2, 3]] if side > 0 else [[3, 2, 1, 0]])
    ship.add("Body", mullion, [(x0 - 0.05, y1, side * zt), (x1 + 0.05, y1, side * zt), (x1 + 0.05, y1 + 0.11, side * z_at(y1 + 0.11)), (x0 - 0.05, y1 + 0.11, side * z_at(y1 + 0.11))],
             [[0, 1, 2, 3]] if side > 0 else [[3, 2, 1, 0]])


def front_window_band(ship, x0, x1, y0, y1, z_half, panes, mat_frame="DeckWhite", glass="Glass"):
    """Faceted bridge front glazing spanning z -z_half..z_half, slightly raked (x at y0 is x0, at y1 is x1)."""
    span = 2 * z_half / panes
    for k in range(panes):
        za = -z_half + k * span + 0.09
        zb = -z_half + (k + 1) * span - 0.09
        ship.add("Body", glass, [(x0, y0, za), (x0, y0, zb), (x1, y1, zb), (x1, y1, za)], [[0, 1, 2, 3]])
    # frame: bottom and top trim rails
    ship.box(mat_frame, min(x0, x0 - 0.06), max(x0, x0 - 0.06) + 0.02, y0 - 0.14, y0, -z_half - 0.08, z_half + 0.08)
    ship.box(mat_frame, min(x1, x1 - 0.06), max(x1, x1 - 0.06) + 0.02, y1, y1 + 0.14, -z_half - 0.08, z_half + 0.08)


def build_deckhouses(ship):
    y0 = 7.36
    # ---- Aft deckhouse / funnel casing base, from hangar to radar tower ----
    xa, xb = -8.0, 1.2
    yb, yt = 7.4, 17.25
    ship.hexa("SuperWhite", (xa, xb, y0, 7.34, 7.34), (xa, xb, yt, 5.65, 5.65))
    # dark shadow gap where hangar meets casing
    ship.box("DarkSteel", -8.08, -7.98, 14.45, yt - 0.3, -5.5, 5.5)
    for side in (-1, 1):
        # side windows on the 02 level, structural ribs, louvres
        window_band(ship, -6.9, -1.2, 13.6, 14.55, 7.34, 5.65, yb, yt, 1, side)
        for x in (-7.4, -5.2, -2.6, 0.4):
            wt = 7.34 + (5.65 - 7.34) * (16.9 - yb) / (yt - yb)
            ship.rod((x, 8.4, side * (7.34 + (5.65 - 7.34) * (8.4 - yb) / (yt - yb) + 0.04)),
                     (x, 16.9, side * (wt + 0.04)), 0.065, "DeckWhite")
        # Large ventilation grilles beside the funnel.
        for k in range(9):
            yy = 11.0 + k * 0.31
            w = 7.34 + (5.65 - 7.34) * (yy - yb) / (yt - yb) + 0.045
            ship.box("GreySteel" if k % 2 == 0 else "DarkSteel", -5.0, -2.9, yy, yy + 0.17, side * w, side * (w + 0.09))
        # Watertight door and lamp on the side alley.
        w95 = 7.34 + (5.65 - 7.34) * (9.4 - yb) / (yt - yb) + 0.05
        ship.box("GreySteel", -1.6, -0.55, 8.05, 9.95, side * (w95 - 0.02), side * (w95 + 0.05))
        ship.box("DeckWhite", -1.5, -0.65, 8.15, 9.85, side * (w95 + 0.05), side * (w95 + 0.085))
        ship.box("GlowSoft", -1.22, -0.92, 10.05, 10.17, side * (w95 + 0.05), side * (w95 + 0.16), group="Glow")

    # ---- Funnel casing rising above that roof ----
    fy0, fy1 = yt, 22.5
    ship.hexa("SuperWhite", (-6.9, -2.0, fy0, 2.75, 2.75), (-6.85, -2.25, fy1, 1.95, 1.95))
    # Black raked exhaust tops.
    for k in (-0.72, 0.72):
        p0 = (-4.55 + k * 0.1, fy1 - 0.1, k)
        ship.box("Black", -5.9 + k, -3.15 + k, fy1, fy1 + 0.22, k - 0.56, k + 0.56)
        ship.box("DarkSteel", -6.0 + k, -3.05 + k, fy1 + 0.22, fy1 + 0.34, k - 0.6, k + 0.6)
    # Side casing: louvres, ribs, a platform and rail at its base.
    for side in (-1, 1):
        for k in range(7):
            yy = 18.1 + k * 0.42
            w = 2.75 + (1.95 - 2.75) * (yy - fy0) / (fy1 - fy0)
            ship.box("GreySteel", -6.0, -3.6, yy, yy + 0.2, side * (w + 0.02), side * (w + 0.1))
        ship.rod((-4.5, fy0 + 0.1, side * 3.0), (-4.5, fy1 + 0.1, side * 2.15), 0.08, "DeckWhite", sides=6)
    # Funnel top details: antenna and a small dome aft of the uptakes.
    ship.rod((-4.4, fy1, 0.0), (-4.4, fy1 + 2.8, 0.0), 0.055, "GreySteel", sides=6)
    ship.box("GlowWhite", -4.52, -4.28, fy1 + 2.8, fy1 + 2.95, -0.12, 0.12, group="Glow")

    # ---- Radar tower deckhouse, between funnel and bridge ----
    rxa, rxb = 1.2, 10.8
    ryb, ryt = 7.4, 17.45
    ship.hexa("SuperWhite", (rxa, rxb, y0, 7.34, 7.34), (rxa, rxb, ryt, 5.5, 5.5))
    ship.box("DarkSteel", rxa - 0.06, rxa + 0.02, 14.4, ryt - 0.25, -5.4, 5.4)
    for side in (-1, 1):
        # 02-level windows and doors
        window_band(ship, 2.2, 8.9, 13.4, 14.35, 7.34, 5.5, ryb, ryt, 5, side)
        window_band(ship, 2.0, 9.8, 10.5, 11.45, 7.34, 5.5, ryb, ryt, 6, side)
        for x in (1.5, 5.6, 10.4):
            w1 = 7.34 + (5.5 - 7.34) * (16.9 - ryb) / (ryt - ryb)
            ship.rod((x, 8.3, side * 7.38), (x, 16.9, side * (w1 + 0.04)), 0.065, "DeckWhite")
        # Upper walkway along 02 deck, with railing and warm under-lamp.
        zout = side * 6.55
        ship.box("DeckSteel", 1.4, 10.6, 17.20, 17.27, min(side * 5.92, side * 7.08), max(side * 5.92, side * 7.08))
        ship.rail([(1.4, 17.27, side * 7.05), (10.6, 17.27, side * 7.05)], height=1.0, mat="Net", spacing=1.7, r=0.025)
        for k in range(5):
            x = 2.0 + k * 2.0
            ship.box("GlowSoft", x - 0.15, x + 0.15, 17.27, 17.31, side * 6.2, side * 6.32, group="Glow")
        # RIBs / doors on the main deck alley walls
        w95 = 7.34 + (5.5 - 7.34) * (9.4 - ryb) / (ryt - ryb) + 0.05
        ship.box("GreySteel", 6.2, 7.3, 8.05, 9.95, side * (w95 - 0.02), side * (w95 + 0.05))
        ship.box("DeckWhite", 6.3, 7.2, 8.15, 9.85, side * (w95 + 0.05), side * (w95 + 0.085))
        # vent louvres near base
        for k in range(5):
            yy = 8.6 + k * 0.3
            w = 7.34 + (5.5 - 7.34) * (yy - ryb) / (ryt - ryb) + 0.05
            ship.box("DarkSteel", 2.2, 4.4, yy, yy + 0.17, side * w, side * (w + 0.07))

    # Roof deck of radar deckhouse around the mast.
    ship.box("DeckSteel", 1.35, 10.65, ryt, ryt + 0.035, -5.35, 5.35)
    ship.rail([(1.4, ryt + 0.035, -5.3), (1.4, ryt + 0.035, 5.3)], height=0.95, mat="Net", spacing=1.7, r=0.024)
    ship.rail([(1.4, ryt + 0.035, -5.3), (2.7, ryt + 0.035, -5.3)], height=0.95, mat="Net", spacing=1.4, r=0.024)
    ship.rail([(1.4, ryt + 0.035, 5.3), (2.7, ryt + 0.035, 5.3)], height=0.95, mat="Net", spacing=1.4, r=0.024)
    # Two big white SATCOM radomes on the after corners of that roof.
    for side in (-1, 1):
        cx, cy, cz = 2.15, ryt + 1.12, side * 4.15
        ship.cyl("GreySteel", (cx, ryt, cz), (cx, ryt + 0.45, cz), 0.56, 0.4, sides=12)
        ship.sphere("SuperWhite", (cx, cy, cz), 1.08, scale=(1, 1.08, 1), sides=18, rings=10)
        ship.rod((cx, cy + 1.12, cz), (cx, cy + 1.35, cz), 0.025, "GreySteel")

    # ---- Bridge block ----
    bxa, bxb = 10.8, 24.2
    byb, byt = 7.4, 21.15
    ship.hexa("SuperWhite", (bxa, bxb, y0, 7.28, 7.28), (bxa, bxb - 0.55, byt, 6.05, 6.05))
    # side bridge glazing, two decks of windows below the bridge too.
    for side in (-1, 1):
        window_band(ship, 12.6, 22.9, 19.25, 20.65, 7.28, 6.05, byb, byt, 6, side)
        window_band(ship, 12.4, 22.1, 14.0, 15.0, 7.28, 6.05, byb, byt, 6, side)
        window_band(ship, 12.4, 22.4, 10.4, 11.3, 7.28, 6.05, byb, byt, 7, side)
        # mullion columns between panes
        for k in range(7):
            xk = 12.6 + k * (22.9 - 12.6) / 6
            za = side * (7.28 + (6.05 - 7.28) * (19.2 - byb) / (byt - byb) + 0.06)
            zb = side * (7.28 + (6.05 - 7.28) * (20.7 - byb) / (byt - byb) + 0.06)
            ship.rod((xk, 19.2, za), (xk, 20.7, zb), 0.085, "DeckWhite", sides=4)
        # 02 deck balcony around the bridge, rail and lights
        for (xa, xb) in ((10.9, 24.0),):
            ship.box("DeckSteel", xa, xb, 17.14, 17.22, min(side * 6.52, side * 7.55), max(side * 6.52, side * 7.55))
            ship.rail([(xa, 17.22, side * 7.52), (xb, 17.22, side * 7.52)], height=1.0, mat="Net", spacing=1.65, r=0.025)
            ship.rod((xb, 17.22, side * 7.52), (xb, 18.64, side * 6.6), 0.06, "DeckWhite")
            for k in range(6):
                x = xa + 1.0 + k * 2.2
                ship.box("GlowSoft", x - 0.16, x + 0.16, 17.22, 17.26, side * 6.8, side * 6.92, group="Glow")
        # Bridge wing, overhanging the side, with rail, searchlight and signal halyards.
        ship.box("DeckSteel", 16.2, 23.2, 20.95, 21.15, min(side * 6.0, side * 7.9), max(side * 6.0, side * 7.9))
        pts = [(16.2, 21.15, side * 7.86), (23.2, 21.15, side * 7.86)]
        ship.rail(pts, height=1.15, mat="Net", spacing=1.5, r=0.03)
        ship.rail([(16.2, 21.15, side * 6.05), (16.2, 21.15, side * 7.86)], height=1.15, mat="Net", spacing=1.4, r=0.03)
        ship.rail([(23.2, 21.15, side * 6.05), (23.2, 21.15, side * 7.86)], height=1.15, mat="Net", spacing=1.4, r=0.03)
        ship.box("DeckWhite", 22.2, 22.62, 21.15, 21.36, side * 7.45 - 0.2, side * 7.45 + 0.2)
        ship.cyl("DeckWhite", (22.41, 21.36, side * 7.45), (22.8, 21.85, side * 7.45), 0.23, 0.2, sides=12)
        ship.cyl("GlowWhite", (22.8, 21.85, side * 7.45), (22.82, 21.9, side * 7.45), 0.19, sides=12, group="Glow")
        # Bulwark / coaming under the bridge wing.
        ship.box("DeckWhite", 16.2, 23.2, 20.72, 20.95, side * 7.82 - 0.06, side * 7.82 + 0.06)

    # Bridge front glazing, slightly raked back; 7 panes.
    front_window_band(ship, 24.16, 23.7, 19.3, 20.65, 4.55, 7)
    for k in range(8):
        zk = -4.55 + k * 9.1 / 7
        ship.rod((24.19, 19.18, zk), (23.73, 20.76, zk), 0.075, "DeckWhite", sides=4)
    # Forward lower-deck fronts get window strips too.
    front_window_band(ship, 24.17, 24.12, 14.1, 15.0, 4.4, 6)
    front_window_band(ship, 24.17, 24.12, 10.5, 11.3, 5.0, 7)
    # White brow/visor over the bridge windows and a windshield wiper row.
    ship.box("DeckWhite", 23.2, 24.75, 20.86, 20.96, -5.4, 5.4)
    ship.box("DeckWhite", 23.5, 24.55, 20.96, 21.16, -5.9, 5.9)
    for k in range(7):
        zc = -3.8 + k * 1.27
        ship.rod((24.36, 19.28, zc), (24.33, 20.22, zc + 0.25), 0.025, "Black", sides=4)

    # Bridge roof: deck, rail, nav radars, sensors, small SATCOM dome, mast stub.
    roofy = 21.18
    ship.box("DeckSteel", 11.4, 23.6, roofy, roofy + 0.04, -5.9, 5.9)
    ship.rail([(17.0, roofy + 0.04, -5.84), (23.6, roofy + 0.04, -5.84), (23.6, roofy + 0.04, 5.84), (17.0, roofy + 0.04, 5.84)], height=0.92, mat="Net", spacing=1.55, r=0.024)
    # Two navigation radar scanners on short pedestals.
    for zz in (-2.5, 2.5):
        ship.cyl("DeckWhite", (19.0, roofy, zz), (19.0, roofy + 1.25, zz), 0.24, 0.19, sides=12)
        ship.box("DeckWhite", 18.35, 18.85, roofy + 1.25, roofy + 1.48, zz - 1.25, zz + 1.25)
        ship.box("DarkSteel", 18.3, 18.36, roofy + 1.29, roofy + 1.44, zz - 1.15, zz + 1.15)
    # Centre gyro/compass repeater and small dome.
    ship.cyl("DeckWhite", (21.3, roofy, 0.0), (21.3, roofy + 0.75, 0.0), 0.42, 0.34, sides=12)
    ship.sphere("SuperWhite", (21.3, roofy + 1.02, 0.0), 0.42, sides=12, rings=7)
    # Small SATCOM dome on the after port corner of the bridge roof.
    ship.cyl("GreySteel", (12.8, roofy, -4.2), (12.8, roofy + 0.45, -4.2), 0.52, 0.36, sides=12)
    ship.sphere("SuperWhite", (12.8, roofy + 1.0, -4.2), 0.74, sides=14, rings=8)
    # Life raft canisters on the bridge roof aft.
    for zz in (3.3, 4.2):
        ship.cyl("DeckWhite", (12.7, roofy + 0.3, zz), (14.1, roofy + 0.3, zz), 0.27, sides=10)
        ship.box("DarkSteel", 13.0, 13.3, roofy, roofy + 0.22, zz - 0.3, zz + 0.3)
        ship.box("DarkSteel", 13.8, 14.1, roofy, roofy + 0.22, zz - 0.3, zz + 0.3)
    # Structure under bridge wings (brackets).
    for side in (-1, 1):
        for xx in (16.6, 22.8):
            ship.rod((xx, 20.7, side * 6.1), (xx, 20.95, side * 7.75), 0.07, "DeckWhite", sides=4)

    # ---- Forward deckhouses: upper block, lower block ----
    uxa, uxb = 22.9, 30.4
    uyb, uyt = 8.0, 16.75
    ship.hexa("SuperWhite", (uxa, uxb, 7.36, 7.12, 7.12), (uxa, uxb - 0.8, uyt, 5.35, 5.35))
    lxa, lxb = 22.9, 35.1
    lyb, lyt = 8.0, 13.45
    ship.hexa("SuperWhite", (lxa, lxb, 7.36, 7.55, 7.55), (lxa, lxb - 1.0, lyt, 6.25, 6.25))
    # Windows and details on forward deckhouses.
    for side in (-1, 1):
        # upper block side windows (small) and ship's office door
        window_band(ship, 24.1, 28.4, 14.9, 15.7, 7.12, 5.35, uyb, uyt, 4, side)
        for k in range(4):
            xk = 24.1 + k * 1.075
            zb = side * (7.12 + (5.35 - 7.12) * (14.85 - uyb) / (uyt - uyb) + 0.03)
            ship.rod((xk, 14.85, zb), (xk + 0.1, 15.75, zb), 0.06, "DeckWhite", sides=4)
        # roof edge rail on upper block and a searchlight / vent.
        ship.rail([(23.05, uyt + 0.02, side * 5.25), (29.45, uyt + 0.02, side * 5.25)], height=0.9, mat="Net", spacing=1.6, r=0.022)
        # lower block: long row of cabin windows at two heights
        window_band(ship, 24.0, 33.8, 11.65, 12.45, 7.55, 6.25, lyb, lyt, 9, side)
        window_band(ship, 24.0, 33.4, 9.55, 10.25, 7.55, 6.25, lyb, lyt, 8, side)
        # doors with lamps from main deck up? put near 26.2
        w95 = 7.55 + (6.25 - 7.55) * (9.4 - lyb) / (lyt - lyb) + 0.04
        # portholes row
        for k in range(6):
            xk = 27.2 + k * 1.15
            p0 = (xk, 10.86, side * (7.55 + (6.25 - 7.55) * (10.86 - lyb) / (lyt - lyb) + 0.03))
            ship.cyl("GreySteel", p0, (xk, 10.86, p0[2] + side * 0.05), 0.22, sides=10)
            ship.cyl("GlassDark", (xk, 10.86, p0[2] + side * 0.05), (xk, 10.86, p0[2] + side * 0.068), 0.17, sides=10)
    # front faces of the forward deckhouses: bridge-front style windows
    # (upper block top front edge around x=29.6..30.4; lower block front around 34.1..35.1)
    for pane in range(4):
        za, zb = -3.1 + pane * 1.55 + 0.06, -3.1 + (pane + 1) * 1.55 - 0.06
        # upper block front is slightly raked in X-Z as width shrinks to 5.35
        ship.add("Body", "Glass", [(29.95, 12.0 - 0.7, za), (29.98, 12.0 - 0.7, zb), (29.6, 12.0 + 0.7, zb), (29.57, 12.0 + 0.7, za)], [[0, 1, 2, 3]])
    # bow-facing front of lower block at y 9.3..12.4 is actually a sloped wall from (35.1, 8.0) to (34.1, 13.45):
    # add a pair of dark bridge-style windows for the forward cabin.
    for pane in range(5):
        za, zb = -3.7 + pane * 1.48 + 0.07, -3.7 + (pane + 1) * 1.48 - 0.07
        y_a, xa = 11.62, 34.18
        y_b, xb = 12.46, 34.07
        ship.add("Body", "Glass", [(xa, y_a, za), (xa, y_a, zb), (xb, y_b, zb), (xb, y_b, za)], [[0, 1, 2, 3]])
    # Roof of upper forward deckhouse.
    ship.box("DeckSteel", 22.95, 29.55, uyt, uyt + 0.035, -5.25, 5.25)
    ship.rail([(22.95, uyt + 0.035, -5.25), (29.55, uyt + 0.035, -5.25), (29.55, uyt + 0.035, 5.25), (22.95, uyt + 0.035, 5.25)], height=0.9, mat="Net", spacing=1.65, r=0.022)
    # Forward roof deck with vents.
    ship.box("DeckSteel", 22.95, 34.05, lyt, lyt + 0.035, -6.15, 6.15)
    ship.rail([(29.7, lyt + 0.035, 6.1), (34.0, lyt + 0.035, 6.1)], height=0.9, mat="Net", spacing=1.55, r=0.022)
    ship.rail([(29.7, lyt + 0.035, -6.1), (34.0, lyt + 0.035, -6.1)], height=0.9, mat="Net", spacing=1.55, r=0.022)
    ship.rail([(34.0, lyt + 0.035, -6.1), (34.0, lyt + 0.035, 6.1)], height=0.9, mat="Net", spacing=1.55, r=0.022)
    for zz in (-3.4, 3.4):
        ship.cyl("GreySteel", (31.2, lyt + 0.035, zz), (31.2, lyt + 0.65, zz), 0.36, 0.26, sides=10)
        ship.cyl("DeckWhite", (31.2, lyt + 0.65, zz), (31.2, lyt + 0.82, zz), 0.52, 0.14, sides=12)
    # Davit base / crane on the 01 deck forward (small deck crane near the boat? subtle.)
    ship.cyl("DeckWhite", (32.6, lyt + 0.035, -4.6), (32.6, lyt + 1.2, -4.6), 0.22, 0.18, sides=10)
    ship.rod((32.6, lyt + 1.1, -4.6), (31.0, lyt + 2.6, -5.6), 0.1, "DeckWhite", sides=6)


def build_mast(ship):
    yb, yt = 17.48, 27.0
    x0b, x1b = 3.0, 9.4
    x0t, x1t = 4.1, 8.9
    z0b, z0t = 2.95, 1.75

    def xa(y):
        return x0b + (x0t - x0b) * (y - yb) / (yt - yb)

    def xb(y):
        return x1b + (x1t - x1b) * (y - yb) / (yt - yb)

    def zw(y):
        return z0b + (z0t - z0b) * (y - yb) / (yt - yb)

    ship.hexa("SuperWhite", (x0b, x1b, yb, z0b, z0b), (x0t, x1t, yt, z0t, z0t))
    # Tower windows / sensors and vertical corner pilasters.
    for side in (-1, 1):
        # dark sensor faces let into the tower flanks
        for (ya, Yb, offs) in ((21.0, 23.1, 0.05), (24.0, 25.6, 0.05)):
            xa0, xb0 = (xa(ya) + 0.45, xb(ya) - 0.45) if ya < 23.5 else (xa(ya) + 1.0, xb(ya) - 1.0)
            poly = [(xa0, ya, side * (zw(ya) + offs)), (xb0, ya, side * (zw(ya) + offs)),
                    (xb0 - 0.25 * (Yb - ya), Yb, side * (zw(Yb) + offs)), (xa0 + 0.25 * (Yb - ya), Yb, side * (zw(Yb) + offs))]
            ship.add("Body", "GreySteel" if ya < 23.5 else "GlassDark", poly, [[0, 1, 2, 3]] if side > 0 else [[3, 2, 1, 0]])
        # warm lamps on the tower
        for yy, xx in ((20.3, 5.0), (24.8, 6.2), (26.3, 6.3)):
            zz = side * (zw(yy) + 0.08)
            ship.box("GlowSoft", xx - 0.14, xx + 0.14, yy - 0.07, yy + 0.07, zz - side * 0.05, zz + side * 0.05, group="Glow")
        for xx in (xa(yt) + 0.05, xb(yt) - 0.05):
            ship.rod((xa(yb) + 0.1, yb, side * (z0b + 0.04)), (xx, yt, side * (z0t + 0.04)), 0.07, "DeckWhite", sides=4)
    # Front face: two big flat sensor panels and a vertical seam.
    for ya, Yb in ((20.6, 22.6), (23.4, 24.9)):
        xf = xb(ya) + 0.05
        xf2 = xb(Yb) + 0.05
        ship.add("Body", "LightGrey", [(xf, ya, -1.9), (xf, ya, 1.9), (xf2, Yb, 1.5), (xf2, Yb, -1.5)], [[0, 1, 2, 3]])
        ship.add("Body", "GreySteel", [(xf + 0.03, ya + 0.25, -1.55), (xf + 0.03, ya + 0.25, 1.55), (xf2 + 0.03, Yb - 0.2, 1.2), (xf2 + 0.03, Yb - 0.2, -1.2)], [[0, 1, 2, 3]])

    # 03 level platform around the tower at y 20.6.
    py = 20.55
    ship.box("DeckSteel", 2.15, 10.25, py, py + 0.06, -3.7, 3.7)
    for side in (-1, 1):
        ship.rail([(2.2, py + 0.06, side * 3.66), (10.2, py + 0.06, side * 3.66)], height=1.0, mat="Net", spacing=1.8, r=0.025)
    ship.rail([(2.2, py + 0.06, -3.66), (2.2, py + 0.06, 3.66)], height=1.0, mat="Net", spacing=1.8, r=0.025)
    ship.rail([(10.2, py + 0.06, -3.66), (10.2, py + 0.06, 3.66)], height=1.0, mat="Net", spacing=1.8, r=0.025)
    # Nulka / chaff launcher boxes on the platform corners.
    for side in (-1, 1):
        for xx in (3.0, 9.4):
            ship.box("DeckWhite", xx - 0.36, xx + 0.36, py + 0.06, py + 1.1, side * 3.28 - 0.3, side * 3.28 + 0.3)
            for k in range(3):
                ship.box("DarkSteel", xx - 0.27 + k * 0.2, xx - 0.17 + k * 0.2, py + 0.55, py + 1.04, side * (3.58 if side > 0 else 2.98), side * (2.98 if side > 0 else 3.58))
    # Top platform at the head of the tower.
    ship.box("DeckSteel", 3.7, 9.3, yt, yt + 0.07, -2.35, 2.35)
    ship.rail([(3.75, yt + 0.07, -2.3), (3.75, yt + 0.07, 2.3)], height=0.95, mat="Net", spacing=1.4, r=0.022)
    ship.rail([(3.75, yt + 0.07, -2.3), (4.6, yt + 0.07, -2.3)], height=0.95, mat="Net", spacing=1.2, r=0.022)
    ship.rail([(3.75, yt + 0.07, 2.3), (4.6, yt + 0.07, 2.3)], height=0.95, mat="Net", spacing=1.2, r=0.022)

    # TRS-3D air/surface search radar: pedestal, white housing, dark array face, IFF bar.
    cx, cy = 6.25, yt + 0.07
    ship.cyl("DeckWhite", (cx, cy, 0), (cx, cy + 1.1, 0), 1.1, 0.85, sides=16)
    ship.cyl("GreySteel", (cx, cy + 1.1, 0), (cx, cy + 1.45, 0), 0.95, 0.72, sides=16)
    ry = cy + 2.45  # radar centre height ~29.45
    outer = [(-2.28, -0.58), (-1.72, -1.06), (1.72, -1.06), (2.28, -0.58), (2.28, 0.58), (1.72, 1.06), (-1.72, 1.06), (-2.28, 0.58)]
    def radar_poly(scale=1.0, dy=0.0):
        return [(z * scale, ry + y * scale + dy) for z, y in outer]
    ship.prism_x("SuperWhite", radar_poly(1.0, 0.0), cx - 0.52, cx + 0.34)
    ship.prism_x("GreySteel", radar_poly(0.86, 0.04), cx + 0.34, cx + 0.43)
    inner = [(-2.0, -0.72), (-1.62, -0.9), (1.62, -0.9), (2.0, -0.72), (2.0, 0.72), (1.62, 0.9), (-1.62, 0.9), (-2.0, 0.72)]
    ship.prism_x("DarkSteel", [(z, ry + y) for z, y in inner], cx + 0.43, cx + 0.5)
    # horizontal seam lines across the array face
    for yy in (-0.3, 0.1, 0.5):
        ship.box("GreySteel", cx + 0.5, cx + 0.515, ry + yy - 0.018, ry + yy + 0.018, -1.72, 1.72)
    # pedestal neck and curved counterweight behind housing
    ship.cyl("DeckWhite", (cx - 0.25, ry - 0.25, 0), (cx - 0.25, ry + 0.25, 0), 0.48, sides=12)
    # IFF bar on top
    ship.rod((cx - 0.08, ry + 1.46, -1.35), (cx - 0.08, ry + 1.46, 1.35), 0.075, "DeckWhite", sides=6)
    ship.rod((cx - 0.08, ry + 1.1, -0.55), (cx - 0.08, ry + 1.42, -0.55), 0.045, "DeckWhite", sides=5)
    ship.rod((cx - 0.08, ry + 1.1, 0.55), (cx - 0.08, ry + 1.42, 0.55), 0.045, "DeckWhite", sides=5)

    # Main mast pole above the radar.
    top = 37.2
    ship.cyl("SuperWhite", (cx + 0.25, cy + 1.1, 0), (cx + 0.25, top, 0), 0.42, 0.11, sides=14)
    # pole sections / flanges
    for yy in (27.6, 30.7, 33.4, 35.4):
        r = 0.42 + (0.11 - 0.42) * (yy - cy - 1.1) / (top - cy - 1.1) + 0.05
        ship.cyl("DeckWhite", (cx + 0.25, yy - 0.05, 0), (cx + 0.25, yy + 0.05, 0), r, sides=12)
    # Yardarm and diagonal stays.
    yard_y = 33.2
    ship.rod((cx + 0.25, yard_y, -4.9), (cx + 0.25, yard_y + 0.15, 4.9), 0.095, "SuperWhite", sides=8)
    for side in (-1, 1):
        ship.rod((cx + 0.25, yard_y + 0.12, side * 4.85), (cx + 0.25, 31.0, side * 0.42), 0.045, "DeckWhite", sides=5)
        ship.rod((cx + 0.25, yard_y + 0.12, side * 3.1), (cx + 0.25, top - 1.7, side * 0.22), 0.038, "DeckWhite", sides=5)
        # yardarm antenna whips and small vertical dipoles
        ship.rod((cx + 0.25, yard_y + 0.15, side * 4.85), (cx + 0.25, yard_y + 1.7, side * 4.85), 0.05, "GreySteel", sides=5)
        ship.rod((cx + 0.25, yard_y + 0.12, side * 3.8), (cx + 0.25, yard_y + 3.0, side * 3.8), 0.022, "GreySteel", sides=4)
        ship.rod((cx + 0.25, yard_y + 0.12, side * 2.4), (cx + 0.25, yard_y + 2.4, side * 2.4), 0.022, "GreySteel", sides=4)
        # circular HF loop antenna and signal light
        ship.box("GlowWhite", cx + 0.05, cx + 0.45, yard_y - 0.15, yard_y + 0.02, side * 4.6 - 0.12, side * 4.6 + 0.12, group="Glow")
    # second, shorter yard lower down for antennas
    ship.rod((cx + 0.25, 30.9, -2.2), (cx + 0.25, 30.95, 2.2), 0.065, "SuperWhite", sides=6)
    # topmast fittings: anemometer, whip antennas, masthead light, AIS.
    ship.rod((cx + 0.25, top - 0.4, -1.05), (cx + 0.25, top - 0.4, 1.05), 0.04, "DeckWhite", sides=5)
    for side in (-1, 1):
        ship.rod((cx + 0.25, top - 0.4, side * 1.0), (cx + 0.25, top + 1.5, side * 1.0), 0.02, "GreySteel", sides=4)
    ship.rod((cx + 0.25, top - 0.1, 0), (cx + 0.25, top + 1.9, 0), 0.035, "GreySteel", sides=5)
    ship.sphere("GlowWhite", (cx + 0.25, top + 0.85, 0.0), 0.14, sides=10, rings=6, group="Glow")
    # wind anemometer cups on a short cross arm
    for side in (-1, 1):
        ship.rod((cx + 0.25, top - 1.0, side * 0.0), (cx + 0.25, top - 0.85, side * 0.55), 0.025, "GreySteel", sides=4)
        ship.sphere("DarkSteel", (cx + 0.25, top - 0.8, side * 0.55), 0.07, sides=8, rings=5)
    # Navigation lights on the yardarm: red to port (Blender -Z? ship -Z is port), green to starboard (+Z).
    ship.sphere("GlowRed", (cx + 0.25, yard_y + 0.32, -4.92), 0.12, sides=8, rings=5, group="Glow")
    ship.sphere("GlowGreen", (cx + 0.25, yard_y + 0.32, 4.92), 0.14, sides=8, rings=5, group="Glow")
    # Extra stay wires from yardarm to pole top.
    for side in (-1, 1):
        ship.rod((cx + 0.25, top - 0.05, 0), (cx + 0.25, yard_y + 0.18, side * 4.4), 0.014, "GreySteel", sides=4)
    # S-band / X-band small radome on the tower top beside the mast.
    ship.cyl("DeckWhite", (cx - 1.55, cy + 0.07, -0.9), (cx - 1.55, cy + 0.65, -0.9), 0.3, 0.22, sides=10)
    ship.sphere("SuperWhite", (cx - 1.55, cy + 0.95, -0.9), 0.38, sides=12, rings=7)


def build_weapons(ship):
    # 57 mm Mk 110 gun on the forecastle.
    gx = 44.0
    gy = station(gx)[2]
    ship.cyl("DeckSteel", (gx, gy, 0), (gx, gy + 0.18, 0), 2.15, 2.05, sides=24)
    ship.cyl("DeckWhite", (gx, gy + 0.18, 0), (gx, gy + 0.55, 0), 1.72, 1.52, sides=24)
    ship.cyl("GreySteel", (gx, gy + 0.55, 0), (gx, gy + 0.64, 0), 1.44, 1.38, sides=24)
    # Faceted stealth cupola: hexagonal footprint, narrowing toward the roof, sloped front/back.
    base_z = 1.32
    roof_z = 0.84
    y0 = gy + 0.64
    y1 = gy + 2.35
    # main body using stacked octagonal prism cross-sections with rotated yaw
    body_sections = []
    for (xx, sc) in ((gx - 2.1, 0.72), (gx - 1.55, 1.0), (gx + 1.45, 1.0), (gx + 2.25, 0.66)):
        body_sections.append((xx, sc))
    poly = [(-1.0, -0.55), (-0.62, -1.0), (0.62, -1.0), (1.0, -0.55), (1.0, 0.45), (0.58, 0.9), (-0.58, 0.9), (-1.0, 0.45)]
    rings = []
    for (xx, sc) in body_sections:
        for yfrac in (0.0, 1.0):
            ring = []
            for zz, yy in poly:
                s = sc * (1.0 if yfrac == 0 else 0.88)
                ring.append((xx if yfrac == 0 else xx - (0.28 if xx < gx else -0.2) * (sc * 0.4), y0 + (y1 - y0) * yfrac, zz * base_z * s))
            rings.append(ring)
    # Simpler: build hull-like box slices for the turret.
    ship.hexa("SuperWhite", (gx - 2.0, gx + 2.1, y0, 1.18, 1.18), (gx - 1.6, gx + 1.55, y1, 0.72, 0.72))
    # Add bevelled front and rear wedges (as smaller hexa).
    ship.hexa("SuperWhite", (gx + 2.0, gx + 2.55, y0, 0.7, 0.7), (gx + 1.5, gx + 1.8, y1, 0.5, 0.5))
    ship.hexa("SuperWhite", (gx - 2.55, gx - 1.95, y0, 0.76, 0.76), (gx - 1.75, gx - 1.6, y1, 0.62, 0.62))
    # Side cheek facets / panel seams.
    for side in (-1, 1):
        for (xa, xb, col) in ((gx - 1.65, gx - 0.25, "DeckWhite"), (gx - 0.2, gx + 1.35, "DeckWhite")):
            p = [(xa, y0 + 0.12, side * 1.195), (xb, y0 + 0.12, side * 1.195), (xb - 0.08, y1 - 0.12, side * 0.73), (xa - 0.08, y1 - 0.12, side * 0.73)]
            ship.add("Body", col, p, [[0, 1, 2, 3]] if side > 0 else [[3, 2, 1, 0]])
        # dark vision blocks on the roof corners
        ship.box("GlassDark", gx - 0.65, gx - 0.25, y1 - 0.02, y1 + 0.07, side * 0.56 - 0.14, side * 0.56 + 0.14)
        ship.box("GlowSoft", gx - 1.75, gx - 1.55, y0 + 0.22, y0 + 0.34, side * 1.16, side * 1.23, group="Glow")
    # Roof hatch and gunner sight.
    ship.box("DeckWhite", gx - 1.0, gx - 0.1, y1, y1 + 0.09, -0.38, 0.38)
    ship.box("DeckSteel", gx - 0.78, gx - 0.32, y1 + 0.09, y1 + 0.13, -0.2, 0.2)
    ship.cyl("DeckWhite", (gx + 0.35, y1, 0.38), (gx + 0.35, y1 + 0.44, 0.38), 0.17, 0.13, sides=10)
    ship.box("GlassDark", gx + 0.44, gx + 0.54, y1 + 0.26, y1 + 0.4, 0.29, 0.47)
    # Barrel: mantlet, sleeve, long barrel with slight elevation.
    by = gy + 1.38
    ship.box("GreySteel", gx + 2.05, gx + 2.72, by - 0.23, by + 0.23, -0.19, 0.19)
    ship.cyl("DarkSteel", (gx + 2.6, by, 0), (gx + 3.55, by + 0.035, 0), 0.13, 0.105, sides=12)
    ship.cyl("DarkSteel", (gx + 3.55, by + 0.035, 0), (gx + 7.25, by + 0.33, 0), 0.085, 0.066, sides=12)
    ship.cyl("GreySteel", (gx + 7.1, by + 0.32, 0), (gx + 7.62, by + 0.36, 0), 0.085, 0.08, sides=10)
    ship.cyl("Black", (gx + 7.6, by + 0.36, 0), (gx + 7.63, by + 0.36, 0), 0.045, sides=8)
    # Low safety rail arc around the gun mount.
    for k in range(14):
        ang = -math.pi * 0.5 + k * math.pi / 13
        xx = gx + 2.45 * math.cos(ang)
        zz = 2.45 * math.sin(ang)
        ship.rod((xx, gy + 0.03, zz), (xx, gy + 0.95, zz), 0.032, "Net", sides=4)
    # Tie rods at 2.45 radius.
    for h in (0.5, 0.95):
        for k in range(13):
            a0 = -math.pi * 0.5 + k * math.pi / 13
            a1 = -math.pi * 0.5 + (k + 1) * math.pi / 13
            ship.rod((gx + 2.45 * math.cos(a0), gy + h, 2.45 * math.sin(a0)), (gx + 2.45 * math.cos(a1), gy + h, 2.45 * math.sin(a1)), 0.03, "Net", sides=4)
    # Ammunition locker / ready service boxes beside the gun.
    for zz in (-2.9, 2.9):
        ship.box("DeckWhite", gx - 0.8, gx + 1.1, gy, gy + 0.85, zz - 0.5, zz + 0.5)
        ship.box("HazardRed", gx - 0.55, gx - 0.15, gy + 0.2, gy + 0.34, zz - 0.51, zz + 0.51)


def build_boats(ship):
    """Two 7 m RHIBs on side davits beside the funnel casing, plus davit frames."""
    for side in (-1, 1):
        bx, by, bz = -4.4, 12.25, side * 8.05
        # Davit arms anchored on the superstructure.
        for xx in (bx - 2.0, bx + 2.0):
            ship.cyl("DeckWhite", (xx, 13.9, side * 6.55), (xx, 14.8, side * 8.35), 0.17, 0.14, sides=10)
            ship.rod((xx, 16.4, side * 5.5), (xx, 14.8, side * 8.35), 0.075, "DeckWhite", sides=6)
            ship.rod((xx, 14.8, side * 8.35), (xx, by + 1.0, side * 8.0), 0.028, "DarkSteel", sides=4)
            ship.box("DeckWhite", xx - 0.22, xx + 0.22, 13.55, 14.2, side * 6.15, side * 6.72)
        # RHIB hull: orange with grey collar and white console.
        def boat_pt(u, v, w):
            return (bx + u, by + v, bz + w)
        # Hull as an elongated prism, pointed bow (+u = forward? boats face forward here).
        plan = [(-3.0, -0.95), (-2.6, -1.15), (1.5, -1.12), (2.55, -0.72), (3.12, 0.0), (2.55, 0.72), (1.5, 1.12), (-2.6, 1.15), (-3.0, 0.95), (-3.1, 0.2), (-3.1, -0.2)]
        # Plan is (u, w); extrude in y.
        def ring(v, sc, drop):
            return [(bx + u * sc, by + v, bz + w * sc) for u, w in plan]
        bottom = ring(-0.55, 0.62, 0)
        chine = ring(-0.25, 0.96, 0)
        gun = ring(0.42, 1.04, 0)
        n = len(plan)
        verts = bottom + chine + gun
        faces = [list(range(n))[::-1]]
        for k in range(n):
            j = (k + 1) % n
            faces.append([k, j, n + j, n + k])
            faces.append([n + k, n + j, 2 * n + j, 2 * n + k])
        ship.add("Body", "Orange", verts, faces, smooth=False)
        ship.add("Body", "DeckWhite", gun, [list(range(n))], smooth=False)
        ship.add("Body", "OrangeDark", bottom, [list(range(n))[::-1]], smooth=False)
        # Inflatable collar: tubes along both gunwales.
        collar = [(-2.75, 1.02), (-1.6, 1.12), (0.0, 1.12), (1.4, 1.08), (2.3, 0.74), (2.85, 0.24)]
        for wsign in (-1, 1):
            prev = None
            for u, w in collar:
                p = (bx + u, by + 0.46, bz + wsign * w)
                if prev is not None:
                    ship.cyl("Rubber", prev, p, 0.19, 0.19, sides=8)
                prev = p
        # Console, windscreen, seat and grab rail.
        ship.box("SuperWhite", bx - 0.55, bx + 0.45, by + 0.42, by + 1.22, bz - 0.46, bz + 0.46)
        ship.hexa("GlassDark", (bx - 0.25, bx + 0.1, by + 1.22, 0.35, 0.35), (bx - 0.45, bx - 0.2, by + 1.72, 0.3, 0.3))
        ship.rod((bx - 0.25, by + 1.24, -0.42), (bx - 0.25, by + 1.32, 0.42), 0.035, "GreySteel", sides=6)
        ship.box("Rubber", bx - 1.45, bx - 0.75, by + 0.4, by + 0.86, bz - 0.38, bz + 0.38)
        ship.box("Rubber", bx - 2.15, bx - 1.5, by + 0.4, by + 0.86, bz - 0.38, bz + 0.38)
        # Outboard motor at the stern.
        ship.box("DarkSteel", bx - 3.25, bx - 2.9, by + 0.05, by + 0.82, bz - 0.24, bz + 0.24)
        ship.box("Black", bx - 3.55, bx - 3.25, by - 0.45, by + 0.25, bz - 0.14, bz + 0.14)
        # Orange grab lines along the collar and small bow light.
        ship.sphere("GlowWhite", (bx + 2.65, by + 0.52, bz), 0.07, group="Glow")
        # Cradle chocks under the hull.
        for xx in (bx - 2.2, bx + 1.8):
            ship.rod((xx, 11.45, side * 7.0), (xx, by - 0.5, bz), 0.15, "DeckWhite", sides=6)


def build_forecastle(ship, hull_number):
    # Forecastle non-skid over the steel weather deck.
    x0, x1 = 34.9, 61.3
    rows, cols = 18, 8
    verts, faces = [], []
    for i in range(rows + 1):
        x = x0 + (x1 - x0) * i / rows
        y = station(x)[2] + 0.018
        half = max(0.08, station(x)[1] - 0.32)
        for j in range(cols + 1):
            verts.append((x, y, -half + 2 * half * j / cols))
    w = cols + 1
    for i in range(rows):
        for j in range(cols):
            a = i * w + j
            b = (i + 1) * w + j
            faces.append([a, a + 1, b + 1, b])
    ship.add("Body", "NonSkid", verts, faces, True)
    # Foredeck centre hatch cover / anchor windlass deck plate.
    wy = station(52.0)[2] + 0.05
    ship.cyl("DeckSteel", (52.0, wy, 0.0), (52.0, wy + 0.16, 0.0), 2.0, 2.0, sides=24)
    # Anchor windlass: two gypsies and a motor housing.
    for zz in (-0.95, 0.95):
        ship.cyl("DarkSteel", (50.8, wy + 0.55, zz), (51.7, wy + 0.55, zz), 0.62, 0.62, sides=16)
        ship.cyl("GreySteel", (50.7, wy + 0.55, zz), (50.82, wy + 0.55, zz), 0.72, 0.72, sides=16)
        ship.cyl("GreySteel", (51.7, wy + 0.55, zz), (51.82, wy + 0.55, zz), 0.72, 0.72, sides=16)
        # chain hauling out toward the hawse pipe.
        pts = []
        for k in range(9):
            t = k / 8
            pts.append((52.3 + 5.1 * t, wy + 0.55 - 0.4 * t, zz * (1.0 - 0.28 * t)))
        for (a, b) in zip(pts, pts[1:]):
            ship.cyl("DarkSteel", a, b, 0.1, sides=6)
    ship.box("DeckWhite", 51.0, 52.1, wy + 0.02, wy + 1.05, -0.55, 0.55)
    ship.cyl("DeckWhite", (51.55, wy + 0.8, 0.0), (51.55, wy + 1.2, 0.0), 0.36, 0.3, sides=10)
    # Hawse pipes on the bow sides.
    for side in (-1, 1):
        hx = 57.2
        hy = station(hx)[2] - 0.6
        hz = side * (hull_half(hx, hy) + 0.03)
        ship.cyl("Black", (hx, hy, hz - side * 0.05), (hx, hy, hz + side * 0.07), 0.5, sides=14)
        ship.cyl("DarkSteel", (hx, hy, hz + side * 0.07), (hx, hy, hz + side * 0.11), 0.42, sides=14)
    # Breakwater: two angled plates forming a V pointing forward, just aft of the gun.
    for side in (-1, 1):
        a = (36.0, station(36.0)[2] + 0.02, 0.0)
        b = (34.9, station(34.9)[2] + 0.02, side * 4.6)
        top = 1.25
        th = 0.08
        p0, p1 = a, b
        # thin plate as a quad pair with thickness
        verts = [(a[0], a[1], a[2]), (b[0], b[1], b[2]), (b[0], b[1] + top, b[2]), (a[0], a[1] + top, a[2]),
                 (a[0] + th, a[1], a[2]), (b[0] + th, b[1], b[2]), (b[0] + th, b[1] + top, b[2]), (a[0] + th, a[1] + top, a[2])]
        f = [[0, 1, 2, 3], [5, 4, 7, 6], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]]
        ship.add("Body", "DeckWhite", verts, f)
        # stiffener ribs
        for k in (0.33, 0.66):
            x = a[0] + (b[0] - a[0]) * k
            z = a[2] + (b[2] - a[2]) * k
            y = a[1] + (b[1] - a[1]) * k
            ship.rod((x, y, z), (x, y + top, z), 0.045, "DeckWhite", sides=4)
    # Bollards and fairleads along the forecastle.
    for bx in (37.2, 41.8, 47.0, 52.5, 56.3, 58.7):
        half = station(bx)[1] - 0.9
        y = station(bx)[2] + 0.02
        if bx < 50.5:
            continue  # keep the gun and its ready-service boxes clear
        for side in (-1, 1):
            zc = side * half
            for dz in (-0.42, 0.42):
                ship.cyl("DarkSteel", (bx, y, zc + dz), (bx, y + 0.62, zc + dz), 0.19, 0.17, sides=10)
                ship.cyl("DarkSteel", (bx, y + 0.62, zc + dz), (bx, y + 0.72, zc + dz), 0.24, 0.2, sides=10)
            ship.box("DarkSteel", bx - 0.1, bx + 0.1, y + 0.4, y + 0.58, zc - 0.52, zc + 0.52)
    # Chock rails / mooring fairleads near bow and breakwater bollards.
    for side in (-1, 1):
        for bx in (36.3, 40.5, 46.2):
            half = station(bx)[1] - 0.85
            y = station(bx)[2] + 0.02
            zc = side * half
            for dz in (-0.36, 0.36):
                ship.cyl("DarkSteel", (bx, y, zc + dz), (bx, y + 0.56, zc + dz), 0.16, sides=9)
            ship.box("DarkSteel", bx - 0.08, bx + 0.08, y + 0.38, y + 0.52, zc - 0.44, zc + 0.44)
    # Foredeck rail around the bow, on stanchions (white rails with netting rails in real ship: white rails).
    for side in (-1, 1):
        pts = []
        for x in (35.2, 38.0, 42.0, 46.0, 50.0, 54.0, 57.0, 59.3, 61.0, 62.2):
            pts.append((x, station(x)[2] + 0.02, side * (station(x)[1] - 0.18)))
        ship.rail(pts, height=1.08, mat="DeckWhite", spacing=1.75, r=0.033, mid=True)
    bow_pts = [(62.2, station(62.2)[2] + 0.02, -station(62.2)[1] + 0.18), (63.3, station(63.3)[2] + 0.02, -0.12), (63.3, station(63.3)[2] + 0.02, 0.12), (62.2, station(62.2)[2] + 0.02, station(62.2)[1] - 0.18)]
    ship.rail(bow_pts, height=1.08, mat="DeckWhite", spacing=1.2, r=0.033, mid=True)
    # Jackstaff at the stem with a small ensign.
    jx = 62.6
    jy = station(62.6)[2]
    ship.rod((jx, jy, 0), (jx + 0.35, jy + 4.4, 0), 0.045, "DeckWhite", sides=6)
    # small flag: thin cloth planes
    fx, fy = jx + 0.25, jy + 3.7
    ship.add("Body", "DeckWhite", [(fx, fy, 0), (fx - 0.55, fy - 0.35, 0.62), (fx - 1.65, fy - 0.2, 0.86), (fx - 1.72, fy + 0.38, 0.25)], [[0, 1, 2, 3]])
    ship.add("Body", "Red", [(fx, fy - 0.34, 0), (fx - 0.2, fy - 1.05, 0.68), (fx - 1.2, fy - 1.0, 0.82), (fx - 1.65, fy - 0.2, 0.86)], [[0, 1, 2, 3]])
    # Anchor detail at bow + capstans.
    for side in (-1, 1):
        ax = 60.6
        ay = station(ax)[2] - 0.2
        az = side * (hull_half(ax, ay) + 0.05)
        ship.box("DarkSteel", ax - 0.5, ax + 0.5, ay - 0.42, ay + 0.42, az - 0.1 * side, az + 0.14 * side)
    # Mooring lines from bollards to fairleads (coiled on deck) - small detail.
    for xx, zz in ((44.8, 4.6), (44.8, -4.6)):
        yy = station(xx)[2] + 0.08
        for r in (0.45, 0.36, 0.27):
            ship.ring("Net", (xx, yy + 0.03, zz), r, 0.055, axis=(0, 1, 0), segments=14, tube_sides=5)
    # Deck markings: anchor circle/hull number near bow, forecastle warning line.
    add_text(ship, str(hull_number), 2.0, (39.2, 0.0), "DeckMarkDim", plane="deck", offset=station(39.2)[2] + 0.07, width=4.8)


def build_stern(ship, hull_number):
    # Stern working deck (aft of the flight deck).
    y = 7.41
    verts, faces = [], []
    rows, cols = 4, 8
    for i in range(rows + 1):
        x = -63.55 + (63.55 - 58.95) * i / rows
        half = station(x)[1] - 0.15
        for j in range(cols + 1):
            verts.append((x, y, -half + 2 * half * j / cols))
    w = cols + 1
    for i in range(rows):
        for j in range(cols):
            a = i * w + j
            b = (i + 1) * w + j
            faces.append([a, a + 1, b + 1, b])
    ship.add("Body", "DeckSteel", verts, faces, True)
    # Transom rail across the stern, with a centre towing notch.
    for side in (-1, 1):
        pts = [(-63.62, 7.42, side * 1.5), (-63.62, 7.42, side * 5.3), (-63.2, 7.42, side * 6.95), (-62.0, 7.42, side * 7.52)]
        ship.rail(pts, height=1.08, mat="DeckWhite", spacing=1.5, r=0.034, mid=True)
        ship.rod((-63.62, 7.42, side * 1.5), (-63.62, 8.5, side * 1.5), 0.045, "DeckWhite", sides=6)
    # Stern capstans, bollards and towing bitts.
    for side in (-1, 1):
        for xx in (-62.2, -60.1):
            zc = side * 3.1
            ship.cyl("DarkSteel", (xx, y, zc), (xx, y + 0.55, zc), 0.26, 0.22, sides=10)
            ship.cyl("DarkSteel", (xx, y + 0.55, zc), (xx, y + 0.62, zc), 0.32, sides=10)
        # life rings on the aft rail
        ship.ring("Orange", (-63.7, 8.12, side * 4.2), 0.34, 0.085, axis=(1, 0, 0), segments=16, tube_sides=6)
        ship.ring("DeckWhite", (-63.71, 8.12, side * 4.2), 0.24, 0.04, axis=(1, 0, 0), segments=16, tube_sides=5)
    # Stern national ensign staff, centre.
    sx = -63.45
    ship.rod((sx, y, 0), (sx - 0.75, y + 4.0, 0), 0.05, "DeckWhite", sides=6)
    ship.box("DarkSteel", sx - 0.2, sx + 0.1, y, y + 0.4, -0.16, 0.16)
    # Flag: stylised US ensign (blue canton + red/white stripes).
    fx, fy = sx - 0.66, y + 3.7
    for k in range(7):
        col = "Red" if k % 2 == 0 else "DeckWhite"
        y0f, y1f = fy - k * 0.23, fy - (k + 1) * 0.23
        xb = -0.15 - 0.12 * (k % 3)
        ship.add("Body", col, [(fx, y0f, 0.01), (fx, y1f, 0.01), (fx + xb, y1f - 0.03, 0.62), (fx + xb, y0f + 0.04, 0.58)], [[0, 1, 2, 3]])
    ship.add("Body", "Navy", [(fx, fy, 0.025), (fx, fy - 1.0, 0.025), (fx - 0.2, fy - 1.02, 0.3), (fx - 0.16, fy - 0.04, 0.29)], [[0, 1, 2, 3]])
    # Aft refuelling / mooring deck markings and deck winch.
    ship.cyl("DarkSteel", (-60.9, y + 0.05, 0.0), (-60.9, y + 0.52, 0.0), 0.42, 0.38, sides=12)
    ship.box("GreySteel", -61.55, -60.25, y + 0.05, y + 0.98, -0.34, 0.34)
    ship.rod((-61.5, y + 0.85, -0.52), (-60.3, y + 0.85, 0.52), 0.045, "DarkSteel", sides=5)
    # Stern light on the transom post.
    ship.rod((-63.62, 8.5, 1.5), (-63.62, 9.0, 1.5), 0.04, "DeckWhite", sides=5)
    ship.sphere("GlowWhite", (-63.66, 8.98, 1.5), 0.1, group="Glow")


def build_ship(hull_number):
    ship = Ship()
    build_hull(ship, hull_number)
    build_flight_deck(ship, hull_number)
    build_hangar(ship, hull_number)
    build_deckhouses(ship)
    build_mast(ship)
    build_weapons(ship)
    build_boats(ship)
    build_forecastle(ship, hull_number)
    build_stern(ship, hull_number)
    return ship


def make_glow(materials):
    """Give the Glow* materials an emissive factor so any glTF viewer shows them lit."""
    for name, mat in materials.items():
        if not name.startswith("Glow"):
            continue
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        rgb = linear(PALETTE[name][0])
        for key in ("Emission Color", "Emission"):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*rgb, 1)
                break
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 4.0


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def ship_objects(ship, materials):
    """Turn collected ship geometry into Blender mesh objects, one per group."""
    groups = {}
    for (group, mat), part in ship.parts.items():
        groups.setdefault(group, []).append((mat, part))
    objects = []
    for group, chunks in groups.items():
        verts, faces, mat_names, smooth_flags = [], [], [], []
        for mat_name, part in chunks:
            base = len(verts)
            for (x, y, z) in part["verts"]:
                # ship (x forward, y up, z starboard) -> Blender (x forward, y port, z up)
                verts.append((x, -z, y))
            for face, smooth in zip(part["faces"], part["smooth"]):
                if len(set(face)) < 3:
                    continue
                faces.append([base + i for i in face])
                mat_names.append(mat_name)
                smooth_flags.append(smooth)
        mesh = bpy.data.meshes.new(f"NSC_{group}")
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        slot_index = {}
        for mat_name in sorted(set(mat_names)):
            slot_index[mat_name] = len(mesh.materials)
            mesh.materials.append(materials[mat_name])
        for poly, mat_name, smooth in zip(mesh.polygons, mat_names, smooth_flags):
            poly.material_index = slot_index[mat_name]
            poly.use_smooth = smooth
        obj = bpy.data.objects.new(f"NSC_{group}", mesh)
        bpy.context.collection.objects.link(obj)
        objects.append(obj)
    return objects


def export_glb(objects, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    kwargs = dict(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_normals=True,
        export_texcoords=False,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_extras=False,
    )
    bpy.ops.export_scene.gltf(**kwargs)


def render_preview(path, view="aft", width=1280, height=800, samples=24):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    # Dusk sky and water plane for the preview (not exported).
    world = bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.045, 0.085, 0.16, 1)
    bg.inputs["Strength"].default_value = 0.75

    water_pts = [(-3000, -3000, 0), (3000, -3000, 0), (3000, 3000, 0), (-3000, 3000, 0)]
    wmesh = bpy.data.meshes.new("Water")
    wmesh.from_pydata(water_pts, [], [[0, 1, 2, 3]])
    wobj = bpy.data.objects.new("Water", wmesh)
    bpy.context.collection.objects.link(wobj)
    wmat = bpy.data.materials.new("PreviewWater")
    wmat.use_nodes = True
    wb = wmat.node_tree.nodes.get("Principled BSDF")
    wb.inputs["Base Color"].default_value = (0.012, 0.03, 0.045, 1)
    wb.inputs["Roughness"].default_value = 0.16
    wb.inputs["Metallic"].default_value = 0.2
    wmesh.materials.append(wmat)

    sun_data = bpy.data.lights.new("Sun", "SUN")
    sun_data.energy = 3.2
    sun_data.angle = 0.09
    sun_data.color = (1.0, 0.82, 0.64)
    sun = bpy.data.objects.new("Sun", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (0.95, 0.15, -0.85)

    fill_data = bpy.data.lights.new("Fill", "SUN")
    fill_data.energy = 0.7
    fill_data.color = (0.55, 0.72, 1.0)
    fill = bpy.data.objects.new("Fill", fill_data)
    scene.collection.objects.link(fill)
    fill.rotation_euler = (1.05, 0.0, 2.3)

    # Camera positions in Blender coordinates (x bow, y port, z up).
    focus = Vector((0.0, 0.0, 12.5))
    views = {
        "aft": (Vector((-102.0, 38.0, 44.0)), focus, 50),
        "quarter": (Vector((-72.0, -62.0, 30.0)), focus, 46),
        "bow": (Vector((86.0, -42.0, 26.0)), Vector((8.0, 0.0, 11.0)), 48),
        "side": (Vector((-4.0, -125.0, 26.0)), focus, 52),
        "deck": (Vector((-62.0, 2.5, 12.2)), Vector((-22.0, 0.0, 11.0)), 32),
        "top": (Vector((0.0, -2.0, 175.0)), Vector((0.0, 0.0, 0.0)), 50),
    }
    cam_pos, cam_focus, lens = views[view]
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = lens
    cam_data.clip_end = 5000
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = cam_pos
    direction = cam_focus - cam_pos
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--ship", type=int, default=0, help="build only this hull number (default: both escorts, export only)")
    ap.add_argument("--preview", type=str, default="", help="render a PNG preview path instead of exporting")
    ap.add_argument("--view", type=str, default="aft", choices=["aft", "quarter", "bow", "side", "deck", "top"])
    ap.add_argument("--out", type=str, default=str(OUT))
    args = ap.parse_args(argv)
    out = Path(args.out)
    # Stone has an open stern and separate boat models in build_cutters.py.
    fleet = [f for f in FLEET if f[0] in ((args.ship,) if args.ship else (750, 751))]
    if not fleet:
        raise SystemExit(f"unknown hull {args.ship}")
    for hull, name, home in fleet:
        clear_scene()
        mats = make_materials()
        make_glow(mats)
        ship = build_ship(hull)
        objs = ship_objects(ship, mats)
        tris = sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)
        verts = sum(len(o.data.vertices) for o in objs)
        if args.preview:
            render_preview(Path(args.preview), view=args.view)
        else:
            path = out / f"nsc_{hull}.glb"
            export_glb(objs, path)
            print(f"wrote {path} ({path.stat().st_size / 1024:.0f} KiB, {verts} verts, {tris} tris)")


if __name__ == "__main__":
    main()
