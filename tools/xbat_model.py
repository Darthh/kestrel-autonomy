"""Sculpt the graphite X-BAT display model from the supplied photos.

All coordinates are artistic display units. This is an external visual mesh for
Kestrel. Its materials and lettering are geometry so the GLB needs no textures.
"""
import math

import bpy
from mathutils import Vector


FINISHES = {
    "XBAT Graphite": "35404b",
    "XBAT Bevel": "46525e",
    "XBAT Underside": "27313a",
    "XBAT Carbon": "202832",
    "XBAT Inlay": "49535e",
    "XBAT Edge": "626d78",
    "XBAT Shadow": "151e28",
    "XBAT Ink": "b3c1c7",
    "XBAT Ice": "77bcd4",
    "XBAT Gunmetal": "3c424a",
    "XBAT Black": "080c12",
}

# Half-outline of the swept, clipped-nose exhibition version. Each row is
# (distance from centre, rear edge, front edge) in the Blender XY plane.
OUTLINE = [
    (0, -1.099, 1.207),
    (.128, -1.085, 1.124),
    (.198, -1.026, 1.078),
    (.264, -.995, 1.032),
    (.281, -.987, 1.002),
    (.584, -.842, .265),
    (.620, -.825, .199),
    (.895, -.687, .002),
    (.926, -.679, -.020),
    (1.708, -1.050, -.582),
    (1.731, -1.047, -.599),
    (1.833, -.711, -.671),
    (1.835, -.691, -.676),
]


def edges(y):
    y = abs(y)
    for a, b in zip(OUTLINE, OUTLINE[1:]):
        if y <= b[0]:
            t = (y - a[0]) / (b[0] - a[0])
            return (a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2]))
    raise ValueError(f"Mark outside the X-BAT silhouette at {y}")


def ease(u):
    u = max(0., min(u, 1.))
    return u * u * (3 - 2 * u)


def skin(x, y, side=1):
    """Smooth the spine into the broad shoulders while keeping a thin rim."""
    d = abs(y)
    rear, front = edges(d)
    t = max(0., min(1., (x - rear) / (front - rear)))
    roll = math.sqrt(4 * t * (1 - t))
    bevel = math.sqrt(ease((front - x) / .14))
    span = d / OUTLINE[-1][0]
    root = math.exp(-((d / .53) ** 3))
    section = (.042 * (1 - .65 * span) + .054 * root) * roll
    width = .185 + .14 * ease((x + 1.04) / .97) - .175 * ease((x - .18) / 1.03)
    ridge = math.exp(-((d / width) ** 2.25))
    crown = .121 + .031 * ease((x + .8) / .9) - .138 * ease((x - .41) / .81)
    bulge = ridge * crown * bevel
    center = -.033 * span + .012 * math.sin(t * math.pi) * root
    return center + side * (.005 + section + bulge * (1 if side > 0 else .79))


def build_xbat(solid, materials):
    """Build in the same object space as the rest of the Kestrel gallery."""
    def mesh(name, vertices, faces, paint, smooth=False):
        return solid("X-BAT | " + name, vertices, faces, "XBAT " + paint, smooth)

    # Closed shell with extra loops at the silhouette corners and rolled edge.
    half = []
    for a, b in zip(OUTLINE, OUTLINE[1:]):
        n = math.ceil((b[0] - a[0]) / (.016 if a[0] < .62 else .038))
        half.extend(a[0] + (b[0] - a[0]) * i / n for i in range(n))
    half.append(OUTLINE[-1][0])
    columns = [-p for p in reversed(half[1:])] + half
    steps = 58
    line = steps + 1
    plane = len(columns) * line
    points, faces, inks = [], [], []
    for sign in (1, -1):
        start = len(points)
        for i, y in enumerate(columns):
            rear, front = edges(y)
            for j in range(line):
                t = .5 - .5 * math.cos(math.pi * j / steps)
                x = rear + (front - rear) * t
                points.append((x, y, skin(x, y, sign)))
                if not i or not j:
                    continue
                a = start + i * line + j
                f = (a - line - 1, a - line, a, a - 1)
                faces.append(f if sign == 1 else f[::-1])
                if j > steps - 4:
                    inks.append("Bevel")
                elif j < 3 or abs(y) > 1.722:
                    inks.append("Carbon")
                else:
                    inks.append("Graphite" if sign > 0 else "Underside")
    boundary = (list(range(line)) + list(range(2 * line - 1, plane, line)) +
                list(range(plane - 2, plane - line - 1, -1)) +
                list(range(plane - 2 * line, 0, -line)))
    for a, b in zip(boundary, boundary[1:] + boundary[:1]):
        faces.append((b, a, a + plane, b + plane))
        inks.append("Carbon")
    shell = mesh("Blended shell", points, faces, "Graphite", True)
    swatches = list(dict.fromkeys(["Graphite", *inks]))
    for color in swatches[1:]:
        shell.data.materials.append(materials["XBAT " + color])
    for poly, ink in zip(shell.data.polygons, inks):
        poly.material_index = swatches.index(ink)
        if poly.index >= len(faces) - len(boundary):
            poly.use_smooth = False

    # Drape small markings onto the curved skin. Tessellating the paint keeps
    # fine lines from disappearing into the surface in a shallow camera view.
    def ribbons(name, strips, color, lift=.0024, side=1):
        vertices, polygons = [], []
        for a, b, c, d in strips:
            count = max(1, math.ceil(max(math.dist(a, b), math.dist(c, d)) / .019))
            for j in range(count + 1):
                for p, q in ((a, b), (d, c)):
                    x, y = (u + (v - u) * j / count for u, v in zip(p, q))
                    vertices.append((x, y, skin(x, y, side) + side * lift))
                if j:
                    k = len(vertices) - 4
                    polygons.append((k, k + 2, k + 3, k + 1))
        obj = mesh(name, vertices, polygons, color, True)
        for face in obj.data.polygons:
            if face.normal.z * side < 0:
                face.flip()
        obj.data.update()

    def stroke(name, paths, color, width, lift=.0036, side=1):
        strips = []
        for path in paths:
            for a, b in zip(path, path[1:]):
                u, v = (x - y for x, y in zip(b, a))
                w = width / (2 * math.hypot(u, v))
                strips.append([(x + s * v * w, y - s * u * w)
                               for (x, y), s in [(a, 1), (b, 1), (b, -1), (a, -1)]])
        ribbons(name, strips, color, lift, side)

    def loop(path):
        return [*path, path[0]]

    def polygon(name, pts, paint, lift=.0025, side=1):
        # A fan is appropriate for small convex stencil shapes.
        center = tuple(sum(x) / len(pts) for x in zip(*pts))
        verts = [(x, y, skin(x, y, side) + side * lift) for x, y in [center, *pts]]
        order = list(range(1, len(pts) + 1))
        obj = mesh(name, verts, [(0, i, j) for i, j in zip(order, order[1:] + order[:1])], paint)
        for face in obj.data.polygons:
            if face.normal.z * side < 0:
                face.flip()
        obj.data.update()

    for sign in (-1, 1):
        def mirror(path):
            return [(x, y * sign) for x, y in path]

        tip = mirror([(-.56, .934), (-.895, 1.65), (-1.005, 1.65), (-.672, .934)])
        slices = [[(x-.11*i/5, y) for x,y in tip[:2]] for i in range(6)]
        ribbons("Wing inset", [a+b[::-1] for a,b in zip(slices,slices[1:])], "Inlay")
        stroke("Inset outline", [loop(tip)], "Shadow", .005)
        stroke("Inset glint", [tip[:2]], "Edge", .0022, .005)
        stroke("Panel joints", [mirror([(.18, .619), (-.81, .619)]),
                                mirror([(-.444, .629), (-.643, .895)]),
                                mirror([(-.779, 1.405), (-.884, 1.405)])], "Carbon", .003)
        stroke("Shoulder seam", [mirror([(.183, .616), (.011, .695), (-.228, .695), (-.51, .624)])],
               "Inlay", .007)
        stroke("Ventral edging", [loop(tip)], "Edge", .004, side=-1)
        stroke("Ventral chine", [mirror([(.12, .525), (-.04, .68), (-.25, .68), (-.7, .525)])],
               "Inlay", .014, side=-1)
        for x, y in ((.55, .26), (.102, .144), (-.622, .098)):
            tri = mirror([(x, y+.016), (x+.017, y-.012), (x-.017, y-.012)])
            stroke("Ice stencils", [loop(tri)], "Ice", .0036, .0048)

    for idx, (x, scale) in enumerate(((.742, 1.), (.358, .876))):
        # Zig-zag top panels, explicitly curved across the spine.
        upper = [(.058, -.235), (.154, -.118), (.09, 0), (.154, .116), (.058, .235)]
        lower = [(-.144, -.19), (-.088, -.09), (-.139, 0), (-.088, .09), (-.144, .19)]
        def place(points):
            return [(x + a * scale, b * scale) for a, b in points]
        top, bottom = place(upper), place(lower)
        strips = []
        for i in range(len(top)-1):
            for j in range(9):
                def row(u, k):
                    return tuple(a+(b-a)*u/9 for a, b in zip(top[k],bottom[k]))
                strips.append([row(j,i), row(j,i+1), row(j+1,i+1), row(j+1,i)])
        ribbons("Crown inlay " + str(idx+1), strips, "Inlay")
        stroke("Crown edge", [loop(top + bottom[::-1])], "Gunmetal", .004)

    hatch = [(-.085, -.155), (-.085, .155), (-.30, .155), (-.30, -.155)]
    stroke("Centre cover", [loop(hatch)], "Carbon", .006)
    for x, height in ((-.21, .095), (-.619, .075)):
        cap = [(x+height, 0), (x+height*.6, .052), (x-height*.62, .052),
               (x-height, 0), (x-height*.62, -.052), (x+height*.6, -.052)]
        polygon("Hexagonal inlay", cap, "Inlay")
        stroke("Centre rim", [loop(cap)], "Carbon", .004)
    stroke("Lower spine", [[(.784, -.12), (-.74, -.098), (-.90, 0), (-.74, .098), (.784, .12)]],
           "Carbon", .007, side=-1)

    # Use Blender's built-in outline font. Bake as editable marks, independent
    # of installed fonts and external image textures.
    def lettering(text, x, y, width, angle):
        font = bpy.data.curves.new("Temporary lettering", "FONT")
        font.body, font.align_x, font.align_y = text, "CENTER", "CENTER"
        font.resolution_u = 3
        obj = bpy.data.objects.new("Label", font)
        bpy.context.scene.collection.objects.link(obj)
        graph = bpy.context.evaluated_depsgraph_get()
        shape = obj.evaluated_get(graph).to_mesh()
        coords = [v.co for v in shape.vertices]
        factor = width / (max(v.x for v in coords) - min(v.x for v in coords))
        verts = []
        for vert in coords:
            px = x + factor * (math.cos(angle) * vert.y + math.sin(angle) * vert.x)
            py = y + factor * (math.sin(angle) * vert.y - math.cos(angle) * vert.x)
            verts.append((px, py, skin(px, py) + .0048))
        mesh(text, verts, [tuple(p.vertices) for p in shape.polygons], "Ink")
        obj.evaluated_get(graph).to_mesh_clear()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(font)

    lettering("Shield AI", -.773, -1.522, .224, -.432)
    lettering("H I V E M I N D", -.861, -.405, .183, .442)
    for u, v in [(0,0), (1,0), (2,0), (.5,1), (1.5,1), (1,2)]:
        y = -1.383 - (u-1)*.02 + v*.008
        x = -.683 - .017*v - (u-1)*.009
        polygon("Wing wordmark", [(x+.006,y+.006),(x+.006,y-.004),(x-.005,y-.007),(x-.008,y+.004)],"Ink")
    x, y = -.756, 1.507
    def badge(u, v):
        return (x+.904*v+.427*u, y+.427*v-.904*u)
    stroke("Insignia bars", [[badge(-.107,0),badge(.107,0)]], "Ink", .035)
    stroke("Insignia rule", [[badge(-.104,0),badge(.104,0)]], "Graphite", .01, .0042)
    polygon("Roundel", [(x+.057*math.cos(i*math.tau/32),y+.057*math.sin(i*math.tau/32))
                        for i in range(32)], "Ink", .005)
    star = [badge(r*math.sin(i*math.pi/5),r*math.cos(i*math.pi/5))
            for i in range(10) for r in [.021 if i%2 else .049]]
    polygon("Star", star, "Carbon", .006)

    # Dark, closed tail silhouette with a satin perimeter and recessed disc.
    rings = [(-.74, .113), (-.944, .158), (-1.073, .143), (-1.205, .108),
             (-1.214, .104), (-1.214, .089), (-1.165, .082)]
    colors = ["Graphite", "Graphite", "Gunmetal", "Carbon", "Edge", "Shadow"]
    def ring(x, r, i):
        a = i * math.tau / 36
        return (x, r * math.cos(a), .005 + r * math.sin(a))
    for (x, r), (nx, nr), paint in zip(rings, rings[1:], colors):
        verts = [ring(u, radius, j) for u, radius in [(x, r), (nx, nr)] for j in range(36)]
        faces = [(i, i+36, (i+1)%36+36, (i+1)%36) for i in range(36)]
        mesh("Tail rim", verts, faces, paint, True)
    mesh("Tail recess", [ring(*rings[-1], j) for j in range(36)], [list(reversed(range(36)))], "Black")

def save_xbat(scene, path):
    """Save a camera-ready standalone copy. Keep the studio out of the fleet."""
    studio = bpy.data.collections.new("Studio | lights and camera")
    scene.collection.children.link(studio)

    def place(data, xyz, aim=(0, 0, 0)):
        item = bpy.data.objects.new(data.name, data)
        studio.objects.link(item)
        item.location = xyz
        item.rotation_euler = (Vector(aim) - item.location).to_track_quat('-Z', 'Y').to_euler()
        return item

    def softbox(name, xyz, w, h, watts, rgb):
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.shape, lamp.size, lamp.size_y = 'RECTANGLE', w, h
        lamp.energy, lamp.color = watts, rgb
        place(lamp, xyz)

    softbox("Key", (2.7, 3.1, 5.5), 3.7, 2.5, 305, (1, .96, .90))
    softbox("Rim", (-2.5, 1.0, 2.7), .65, 5.2, 260, (.73, .85, 1))
    softbox("Fill", (1.1, -3.2, 1.9), 2.5, 3, 85, (.68, .8, 1))
    softbox("Edge", (-1.6, -3.5, .45), 2.4, .45, 136, (.95, .84, .70))
    view = bpy.data.cameras.new("X-BAT | exhibition view")
    view.type, view.ortho_scale = "ORTHO", 4.55
    cam = place(view, (-3.66, -1.27, 5.6), (-.26, .24, 0))
    # A small studio floor gives the floating exhibit a soft contact shadow.
    floor_mesh = bpy.data.meshes.new("Studio floor")
    floor_mesh.from_pydata([(-9,-9,-.45), (9,-9,-.45), (9,9,-.45), (-9,9,-.45)], [], [(0,1,2,3)])
    floor = bpy.data.objects.new("Studio floor",floor_mesh)
    studio.objects.link(floor)
    floor_color = bpy.data.materials.new("Studio | ink")
    finish = floor_color.node_tree.nodes.get("Principled BSDF")
    finish.inputs["Base Color"].default_value = (.021, .032, .042, 1)
    finish.inputs["Roughness"].default_value = .88
    floor_mesh.materials.append(floor_color)
    # Hide studio helpers in the modelling viewport, keep them on for F12.
    studio.hide_viewport = True
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1050
    scene.render.resolution_percentage = 100
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, copy=True)
    scene.camera = None
    for obj in list(studio.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(studio)
