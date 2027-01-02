"""Build the Kestrel's unarmed visual fleet. Run in Blender, in background mode.

Blender axes are +X nose, +Y port, +Z up. The glTF export uses +X nose, +Y up,
+Z starboard. Each rotor has its pivot at the motor shaft. Shapes, dimensions
and finishes are illustrative. These assets only drive the visual display.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import fine_allied
import fine_altius
import fine_anvil
import fine_asia
import fine_bombs
import fine_cameras
import fine_cockpits
import fine_deltas
import fine_f15
import fine_f16
import fine_f35
import fine_fury
import fine_hornets
import fine_jets
import fine_loiter
import fine_models
import fine_omen
import fine_reaper
import fine_roadrunner
import fine_russia
import fine_turkey
import fine_ukraine
import fine_us
from aircraft_studio import save_studio
from fleet_geometry import TRIM, Sculpt
from mathutils.bvhtree import BVHTree

OUT = ROOT / "dashboard/live/assets/aircraft"
OUT.mkdir(exist_ok=True, parents=True)
SOURCE = ROOT / "design"
SOURCE.mkdir(exist_ok=True)

palette = {
    "Slate": "555e65",
    "Glass": "213d52",
    "Rubber": "101922",
    **TRIM,
    **fine_models.PALETTE,
    **fine_jets.PALETTE,
    **fine_us.PALETTE,
    **fine_ukraine.PALETTE,
    **fine_russia.PALETTE,
    **fine_turkey.PALETTE,
    **fine_asia.PALETTE,
    **fine_allied.PALETTE,
    **fine_cameras.PALETTE,
    **fine_deltas.PALETTE,
    **fine_loiter.PALETTE,
    **fine_reaper.PALETTE,
}
ANDURIL = (fine_fury, fine_omen, fine_roadrunner, fine_anvil, fine_altius)
FIGHTERS = (fine_f16, fine_f35, fine_f15, fine_hornets, fine_cockpits, fine_bombs)  # with what they drop over Florida Sim
FINISH = {**fine_reaper.FINISH, **fine_models.FINISH}
CLEAR = {}
for _m in (*ANDURIL, *FIGHTERS):
    palette |= _m.PALETTE
    FINISH |= _m.FINISH
    CLEAR |= getattr(_m, "CLEAR", {})
GLASS = {"Glass", "Cobalt", "Frost", "Cerulean", "Lens", "LensBlue", "Gold"}
METAL = {"Slate", "Steel", "Bolt", "Copper", "Pewter", "Alloy", "Titanium", "CopperPipe", "CopperDark", "Burnt", "Liner", "Wire"}


def paint_library():
    materials = {}
    for key, color in palette.items():
        m = bpy.data.materials.new(key)
        rgb = [(k / 255) ** 2.2 for k in bytes.fromhex(color)]
        m.diffuse_color = (*rgb, 1)
        m.roughness = 0.17 if key in GLASS else 0.26 if key in ("CopperPipe", "Alloy") else 0.44
        m.metallic = 0.85 if key in ("CopperPipe", "Alloy", "Liner") else 0.55 if key in METAL else 0.05
        shader = m.node_tree.nodes.get("Principled BSDF")
        if key in FINISH:
            m.metallic, m.roughness, shader.inputs["Coat Weight"].default_value = FINISH[key]
        shader.inputs["Base Color"].default_value = m.diffuse_color
        shader.inputs["Metallic"].default_value = m.metallic
        shader.inputs["Roughness"].default_value = m.roughness
        shader.inputs["Alpha"].default_value = CLEAR.get(key, 1)
        materials[key] = m
    return materials


# Gallery paint names are shared across modules, so a reused name must keep its color.
_paints = [fine_models.PALETTE, fine_jets.PALETTE, fine_us.PALETTE,
           fine_ukraine.PALETTE, fine_russia.PALETTE, fine_turkey.PALETTE, fine_asia.PALETTE, fine_allied.PALETTE, fine_cameras.PALETTE, fine_deltas.PALETTE, fine_loiter.PALETTE, fine_reaper.PALETTE, TRIM, *(m.PALETTE for m in (*ANDURIL, *FIGHTERS))]
for _a in _paints:
    for _b in _paints:
        assert all(_b.get(k, v) == v for k, v in _a.items()), "Palette name reused with a new color"

# The models built in detail, undersides included.
fine = {
    "xbat": ("X-BAT", fine_models.xbat),
    "vbat": ("V-BAT", fine_models.vbat),
    "mq9": ("MQ-9", fine_reaper.reaper),
    **fine_jets.EXHIBITS,
    **fine_us.EXHIBITS,
    **fine_ukraine.EXHIBITS,
    **fine_russia.EXHIBITS,
    **fine_turkey.EXHIBITS,
    **fine_asia.EXHIBITS,
    **fine_allied.EXHIBITS,
    **fine_cameras.EXHIBITS,
    **fine_deltas.EXHIBITS,
    **fine_loiter.EXHIBITS,
    **{name: model for m in ANDURIL for name, model in m.EXHIBITS.items()},
}
fleet = {
    "xbat": fine["xbat"],
    "bolt": fine["bolt"],
    "vbat": fine["vbat"],
    "ghostx": fine["ghostx"],
    "mq9": fine["mq9"],
    "mq1b": fine["mq1b"],
    "mq8b": fine["mq8b"],
    "rq4b": fine["rq4b"],
    "rq7b": fine["rq7b"],
    "mq8c": fine["mq8c"],
}
exhibits = {name: model for name, model in fine.items() if name not in fleet}
catalogue = {**fleet, **exhibits}
# The crewed jets, which only KestrelBeam flies: the hangar's gallery and the shared scene leave them out.
jets = {name: model for m in FIGHTERS for name, model in m.EXHIBITS.items()}


def viewport(center, distance):
    bpy.ops.object.select_all(action="DESELECT")
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.shading.color_type = "MATERIAL"
                view.overlay.show_overlays = False
                view.region_3d.view_perspective = "ORTHO"
                view.region_3d.view_rotation = Matrix.Rotation(-math.pi / 2, 4, "Z").to_quaternion()
                view.region_3d.view_location = center
                view.region_3d.view_distance = distance


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    return scene


def bounds(objects):
    corners = [obj.matrix_world @ Vector(point) for obj in objects for point in obj.bound_box]
    return [[round(fn(v[k] for v in corners), 4) for k in range(3)] for fn in (min, max)]


def contact_shadows(parts, around, rays=40, reach=0.16):
    """Darken each corner by how much of the parts `around` it stands close, as vertex colors. Only the detailed models
    have crevices enough to need it. A part marked "lit" takes none: one half sunk in another would get a ragged edge."""
    verts, faces = [], []
    for obj in around:
        if obj.get("flat"):
            continue
        first = len(verts)
        verts += [obj.matrix_world @ v.co for v in obj.data.vertices]
        faces += [[first + i for i in p.vertices] for p in obj.data.polygons]
    tree = BVHTree.FromPolygons(verts, faces)
    # Directions spread evenly over a hemisphere, thicker towards its middle.
    spread = [(math.sqrt((i + 0.5) / rays), i * math.pi * (3 - math.sqrt(5))) for i in range(rays)]
    for obj in parts:
        mesh, world = obj.data, obj.matrix_world
        shade = mesh.color_attributes.new("Shade", "FLOAT_COLOR", "POINT")
        normals = [Vector() for _ in mesh.vertices]
        for p in mesh.polygons:
            for i in p.vertices:
                normals[i] += p.normal * p.area
        grime = mesh.attributes.get("Grime")
        for v, n in zip(mesh.vertices, normals):
            n = n.normalized() if n.length > 1e-12 else Vector((0, 0, 1))
            a = n.orthogonal().normalized()
            b = n.cross(a)
            start, near = world @ v.co + n * 0.0009, 0.0
            for r, turn in () if obj.get("lit") else spread:
                way = n * math.sqrt(1 - r * r) + r * (math.cos(turn) * a + math.sin(turn) * b)
                hit = tree.ray_cast(start, way, reach)[3]
                if hit is not None:
                    near += 1 - (hit / reach) ** 0.7
            light = (1 - 0.80 * near / rays) * (grime.data[v.index].value if grime else 1)
            shade.data[v.index].color = (light, light, light, 1)


def build(name):
    # Reset between models so Blender doesn't suffix shared part names. Standalone
    # files, including their lighting, must each have just one aircraft.
    scene = reset()
    label, constructor = {**catalogue, **jets}[name]
    materials = paint_library()
    parts = []
    spinners = {}
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)

    def solid(label, vertices, faces, paint, smooth=False):
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        mesh.materials.append(materials[paint])
        for face in mesh.polygons:
            face.use_smooth = smooth
        obj = bpy.data.objects.new(label, mesh)
        collection.objects.link(obj)
        parts.append(obj)
        return obj

    constructor(Sculpt(solid, materials, parts, spinners))
    bpy.context.view_layer.update()
    # Bake rotation, scale and stationary offsets in the Blender meshes. The
    # runtime only needs local translation for the propeller pivots.
    for obj in parts:
        matrix = obj.matrix_world.copy()
        if obj.name in spinners or obj.name.startswith("Hinge_"):
            matrix.translation = Vector((0, 0, 0))
        else:
            obj.location = (0, 0, 0)
        obj.data.transform(matrix)
        obj.rotation_euler = (0, 0, 0)
        obj.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    bounds_rest = bounds(parts)
    assert all(obj.data.polygons and obj.type == "MESH" for obj in parts)
    assert all(abs(obj.matrix_world.determinant() - 1) < 1e-5 for obj in parts)
    for obj in parts:
        if obj.name not in spinners:
            continue
        pivot = obj.location.copy()
        axis = spinners[obj.name]
        radii = [v.co.length for v in obj.data.vertices]
        assert max(radii) > 0.08
        for angle in (0, 0.73, math.pi, math.tau):
            matrix = Matrix.Rotation(angle, 4, axis)
            assert all(abs((matrix @ v.co).length - r) < 1e-5 for v, r in zip(obj.data.vertices, radii))
            assert ((matrix @ Vector()) + obj.location - pivot).length < 1e-6
    print("INSPECT", json.dumps({"name": name, "bounds": bounds_rest, "parts": len(parts), "rotors": spinners}))
    # Landing gear and shut bay doors take turns, so neither may leave its shadow on the airframe.
    gear, stowed = ([obj for obj in parts if obj.name.startswith(p)] for p in ("Gear_", "Stowed_"))
    airframe = [obj for obj in parts if obj not in gear and obj not in stowed]
    if name in fine or name in jets:
        contact_shadows(airframe, airframe)
        for own in filter(None, (gear, stowed)):
            contact_shadows(own, airframe + own)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)

    bpy.ops.export_scene.gltf(
        filepath=str(OUT / f"{name}.glb"),
        export_format="GLB",
        use_selection=True,
        export_animations=False,
        export_yup=True,
        export_texcoords=False,
        export_normals=True,
        export_vertex_color="ACTIVE",
        export_extras=name in jets,  # the hinges of what moves
    )
    if name in ("mq9", "vbat", "xbat", "fury", "omen", "roadrunner", "anvil", "altius600"):
        fine_reaper.weather(materials, FINISH)
    for label_, own in (("gear down", gear), ("gear up", stowed)):
        if own:
            layer = bpy.data.collections.new(f"{name} {label_}")
            collection.children.link(layer)
            for obj in own:
                collection.objects.unlink(obj)
                layer.objects.link(obj)
            layer.hide_viewport = layer.hide_render = own is stowed
    root = bpy.data.objects.new(name + " master", None)
    collection.objects.link(root)
    for obj in parts:
        obj.parent = root
    scene["About"] = f"Kestrel {label}. Illustrative exterior. +X forward, +Z up."
    viewport((0, 0, 0), 3.7)
    save_studio(scene, SOURCE / (label + ".blend"), label, parts)
    if name in catalogue:
        thumbnail(name)


def thumbnail(name):
    """A small picture of the saved scene for the hangar's gallery, which would otherwise have to load every model."""
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE / (catalogue[name][0] + ".blend")))
    render = bpy.context.scene.render
    bpy.data.objects["Studio floor"].hide_render = True
    render.film_transparent = True
    bpy.context.scene.view_settings.exposure = 0.7  # the cards are small and dark
    render.resolution_x, render.resolution_y = 384, 240
    render.image_settings.file_format, render.image_settings.color_mode, render.image_settings.quality = "WEBP", "RGBA", 88
    render.filepath = str(OUT / "thumb" / f"{name}.webp")
    bpy.ops.render.render(write_still=True)


def assemble():
    """Append only each model's collection to the shared scene."""
    scene = reset()
    rows = math.ceil(len(catalogue) / 3)
    for i, (name, (label, _)) in enumerate(catalogue.items()):
        path = SOURCE / (label + ".blend")
        with bpy.data.libraries.load(str(path), link=False) as (library, destination):
            if name not in library.collections:
                raise ValueError(f"Missing collection {name} in {path}")
            destination.collections = [name]
        collection = destination.collections[0]
        scene.collection.children.link(collection)
        root = collection.objects[name + " master"]
        root.location = (((rows - 1) / 2 - i // 3) * 3.8, (i % 3 - 1) * 5.3, 0)
    viewport((0, 0, 0), max(16, rows * 3.8))
    scene["About"] = "Kestrel unarmed visual fleet. Editable visual models. +X forward, +Z up."
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / "Kestrel-Fleet.blend"), compress=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--only", choices=[*catalogue, *jets], help="Rebuild a standalone scene and GLB.")
    mode.add_argument("--xbat-only", dest="only", action="store_const", const="xbat", help=argparse.SUPPRESS)
    mode.add_argument("--assemble", action="store_true", help="Combine the existing standalone scenes.")
    mode.add_argument("--exhibits", action="store_true", help="Only rebuild the display models and their GLBs.")
    mode.add_argument("--thumbs", action="store_true", help="Only redraw the hangar gallery's pictures.")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    if options.only:
        build(options.only)
    elif options.thumbs:
        for model_id in catalogue:
            thumbnail(model_id)
    elif options.exhibits:
        for model_id in exhibits:
            build(model_id)
    else:
        if not options.assemble:
            for model_id in catalogue:
                build(model_id)
        assemble()
