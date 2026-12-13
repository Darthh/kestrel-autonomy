"""Build the Kestrel's unarmed visual fleet. Run in Blender, in background mode.

Blender axes are +X nose, +Y port, +Z up. The glTF export uses +X nose, +Y up,
+Z starboard. Each rotor has its pivot at the motor shaft. Shapes, dimensions
and finishes are illustrative. These assets only drive the visual display.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from xbat_model import FINISHES, build_xbat
from aircraft_studio import save_studio
from fleet_geometry import TRIM, Sculpt
import fleet_models

OUT = ROOT / "dashboard/live/assets/aircraft"
OUT.mkdir(exist_ok=True, parents=True)
SOURCE = ROOT / "design"
SOURCE.mkdir(exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
bpy.context.preferences.filepaths.save_version = 0

palette = {
    "Ceramic": "d6dadb", "Pearl": "b4bbc0", "Slate": "555e65", "Graphite": "282d31",
    "Cloud": "9da7af", "Sea": "868e95", "Dove": "c6cbd0", "Midnight": "3e4956", "Alloy": "707b83",
    "Rubber": "101922", "Saffron": "939a9c", "Ember": "843e33", "Mint": "53edc9",
    "Lens": "185579", "Glass": "213d52", "Titanium": "87959e", "White": "ffffff",
    **FINISHES, **TRIM,
}
materials = {}
for key, color in palette.items():
    m = bpy.data.materials.new(key)
    rgb = [(k / 255) ** 2.2 for k in bytes.fromhex(color)]
    m.diffuse_color = (*rgb, 1)
    m.roughness = 0.17 if key in ("Glass", "Lens", "Cobalt", "Frost", "Cerulean") else 0.44
    m.metallic = 0.55 if key in ("Titanium", "Slate", "Steel", "Bolt", "Copper", "Pewter") else 0.05
    if key in FINISHES:
        m.roughness = .40 if key.endswith(("Edge", "Gunmetal")) else .55
        m.metallic = .4 if key.endswith(("Graphite", "Gunmetal", "Bevel")) else .08
    shader = m.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = m.diffuse_color
    shader.inputs["Metallic"].default_value = m.metallic
    shader.inputs["Roughness"].default_value = m.roughness
    materials[key] = m

collection = None
parts = []
spinners = {}


def finish(obj, name, paint, smooth=False):
    obj.name = name
    obj.data.name = name
    obj.data.materials.append(materials[paint])
    for face in obj.data.polygons:
        face.use_smooth = smooth
    if obj.name not in collection.objects:
        collection.objects.link(obj)
        for folder in list(obj.users_collection):
            if folder != collection:
                folder.objects.unlink(obj)
    parts.append(obj)
    return obj


def solid(name, vertices, faces, paint, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    return finish(obj, name, paint, smooth)


def box(name, center, size, paint, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.data.transform(Matrix.Diagonal(Vector((*size, 1))))
    if bevel:
        mod = obj.modifiers.new("Edge radii", "BEVEL")
        mod.width, mod.segments = bevel, 3
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return finish(obj, name, paint)


def orb(name, center, radii, paint):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1, location=center)
    obj = bpy.context.object
    obj.data.transform(Matrix.Diagonal(Vector((*radii, 1))))
    return finish(obj, name, paint, True)


def tube(name, a, b, radius, paint, end=None, sides=16):
    axis = Vector(b) - Vector(a)
    bpy.ops.mesh.primitive_cone_add(vertices=sides, radius1=radius, radius2=end if end is not None else radius,
                                    depth=axis.length, location=(Vector(a) + Vector(b)) / 2)
    obj = bpy.context.object
    obj.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
    return finish(obj, name, paint)


def body(stations, paint, name="Fuselage"):
    # Ring loft along the centerline, with different cross sections for the
    # fairings, canopy, and tapered fuselage.
    verts, faces = [], []
    count = 28
    for j, (x, width, height, z) in enumerate(stations):
        for i in range(count):
            angle = math.tau * i / count
            verts.append((x, width * math.cos(angle), z + height * math.sin(angle)))
            if j:
                a = (j - 1) * count + i
                b = (j - 1) * count + (i + 1) % count
                faces.append((a, b, b + count, a + count))
    faces.extend([list(reversed(range(count))), list(range(len(verts) - count, len(verts)))])
    return solid(name, verts, faces, paint, True)


def foil(name, stations, paint, vertical=False):
    # Airfoil cross sections use rounded leading edges and fine trailing edges.
    verts, faces = [], []
    count = 24
    for j, (y, front, chord, z, thickness) in enumerate(stations):
        for i in range(count):
            angle = i / count * math.tau
            s = (1 - math.cos(angle)) / 2
            h = z + math.sin(angle)*thickness*(1 - .62*s) + thickness*.15*math.sin(math.pi*s)
            verts.append((front - chord*s, h, y) if vertical else (front - chord*s, y, h))
            if j:
                a = (j-1)*count + i
                b = (j-1)*count + (i+1) % count
                faces.append((a,b,b+count,a+count))
    faces.extend([list(reversed(range(count))), list(range(len(verts) - count,len(verts)))])
    if (stations[0][0] < stations[-1][0]) != vertical:
        faces = [tuple(reversed(face)) for face in faces]
    return solid(name, verts, faces, paint, True)


def rotor(center, radius, axis, sign, blades=2):
    # One mesh per spinning assembly, with the object origin on its shaft.
    x, y, z = center
    start = len(parts)
    for index in range(blades):
        d = 1
        blade = [(d * r * radius, -d * sweep * radius, chord * radius, 0, .008 * radius)
                 for r, sweep, chord in [(.045, -.064, .115), (.34, -.076, .153), (.76, -.07, .114), (.94, -.052, .087)]]
        foil("Blade", blade, "Graphite")
        foil("Painted tip", [blade[-1], (d*radius, .012*d*radius, .052*radius, 0, .004*radius)], "Saffron")
        angle = index*math.tau/blades
        for obj in parts[-2:]:
            obj.data.transform(Matrix.Rotation(angle,4,'Z'))
    orb("Rotor cap", (0,0,0), (.036,.036,.025), "Slate")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts[start:]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[-1]
    bpy.ops.object.join()
    obj = bpy.context.object
    del parts[start:]
    parts.append(obj)
    if axis == "X":
        obj.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Y'))
    elif axis == "Y":
        obj.data.transform(Matrix.Rotation(math.pi/2,4,'X'))
    obj.location = (x,y,z)
    obj.name = f"Rotor_{axis}_{'CW' if sign > 0 else 'CCW'}_{len(spinners)}"
    spinners[obj.name] = axis


def camera(x, z, scale=1):
    tube("Gimbal", (x,0,z+.03), (x,0,z+.135), .047*scale, "Titanium")
    orb("Stabilized survey camera", (x,0,z), (.09*scale,.087*scale,.09*scale), "Ceramic")
    for i, paint in enumerate(["Titanium", "Rubber", "Lens", "Glass"]):
        tube("Lens", (x+(.055+i*.012)*scale,0,z), (x+(.071+i*.012)*scale,0,z),
             (.063-i*.012)*scale, paint, sides=24)
    for d in (-1,1):
        tube("Gimbal bearing", (x,.078*d*scale,z), (x,.095*d*scale,z), .027*scale, "Pearl")


def helicopter(long):
    paint="Dove" if long else "Cloud"
    if long:
        rings=[(-.57,.078,.099,.093),(-.352,.161,.17,.029),(-.159,.203,.193,.017),
               (.238,.223,.219,.004),(.488,.215,.191,-.01),(.624,.174,.13,-.049),
               (.732,.106,.091,-.058),(.791,.037,.04,-.06)]
    else:
        rings=[(-.423,.083,.106,.056),(-.247,.175,.179,.005),(.115,.204,.196,.008),
               (.414,.195,.204,.023),(.579,.159,.163,.013),(.69,.11,.114,-.018),(.748,.025,.039,-.032)]
    body(rings,paint)
    body([(-.444,.077,.061,.181),(-.352,.117,.103,.198),(.153,.129,.104,.192),
          (.289,.106,.084,.157),(.36,.03,.042,.113)],"Pearl","Top housing")
    tube("Boom",(-1.288,0,.145),(-.19,0,.074),.026,paint,.122,24)
    foil("Tail fin",[(.011,-1.058,.182,0,.021),(.173,-1.105,.211,0,.029),(.446,-1.245,.119,0,.012)],paint,True)
    foil("Horizontal stabilizer",[(-.348,-.907,.131,.131,.012),(.348,-.907,.131,.131,.012)],paint)
    tube("Tail hub",(-1.224,-.059,.185),(-1.224,.041,.185),.022,"Graphite")
    rotor((-1.224,-.068,.185),.178,"Y",1)
    tube("Mast",(.078,0,.243),(.078,0,.421),.028,"Graphite")
    for z in (.289,.331,.371):
        tube("Hub",(.078,0,z),(.078,0,z+.027),.059,"Alloy")
    rotor((.078,0,.424),1.266,"Z",1,2 if long else 4)
    for d in (-1,1):
        for i in range(6):
            box("Top grille",(-.259+i*.035,.119*d,.228),(.017,.014,.056),"Slate",.003)
        tube("Side guard",(-.15,d*.184,-.05),(.308,d*.208,-.049),.008,"Sea")
        box("Inspection panel",(.099,d*.211,.039),(.175,.012,.087),"Cloud",.009)
        box("Latch",(.128,d*.22,.05),(.043,.009,.009),"Slate")
        tube("Lower rail",(-.29,d*.129,-.149),(.44,d*.129,-.158),.009,"Alloy")
    skids(.488,.244,-.362,"Slate")
    camera(.558,-.219,.883)
    if long:
        orb("Nose inset",(.749,0,-.092),(.054,.06,.047),"Alloy")
# Stylized display meshes in normalized scene space. No physical scale or
# performance parameters are derived from the geometry.
def skids(length, width, level, color="Slate"):
    for d in (-1,1):
        y=d*width
        tube("Runner",(-length,y,level),(length,y,level),.012,color)
        tube("Curved toe",(length,y,level),(length+.085,y,level+.045),.012,color)
        for j in (-1,1):
            tube("Support",(j*length*.61,y*.47,-.056),(j*length*.77,y,level),.014,color)


def bounds(objects):
    corners = [obj.matrix_world @ Vector(point) for obj in objects for point in obj.bound_box]
    return [[round(fn(v[k] for v in corners), 4) for k in range(3)] for fn in (min, max)]


args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
only = "xbat" if "--xbat-only" in args else args[args.index("--only")+1] if "--only" in args else None
refresh = set(args[args.index("--refresh")+1:]) if "--refresh" in args else set()


def build(name, constructor, offset):
    global collection
    parts.clear()
    spinners.clear()
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    constructor()
    bpy.context.view_layer.update()
    # Bake rotation, scale and stationary offsets in the Blender meshes. The
    # runtime only needs local translation for the propeller pivots.
    for obj in parts:
        matrix = obj.matrix_world.copy()
        if obj.name in spinners:
            matrix.translation = Vector((0, 0, 0))
        else:
            obj.location = (0, 0, 0)
        obj.data.transform(matrix)
        obj.rotation_euler = (0,0,0)
        obj.scale = (1,1,1)
    bpy.context.view_layer.update()
    bounds_rest = bounds(parts)
    assert all(obj.data.polygons and obj.type == "MESH" for obj in parts)
    assert all(abs(obj.matrix_world.determinant()-1)<1e-5 for obj in parts)
    for obj in parts:
        if obj.name not in spinners:
            continue
        pivot = obj.location.copy()
        axis = spinners[obj.name]
        radii = [v.co.length for v in obj.data.vertices]
        assert max(radii) > .08
        for angle in (0, .73, math.pi, math.tau):
            matrix = Matrix.Rotation(angle,4,axis)
            assert all(abs((matrix @ v.co).length-r) < 1e-5 for v,r in zip(obj.data.vertices,radii))
            assert ((matrix @ Vector())+obj.location-pivot).length < 1e-6
    print("INSPECT",json.dumps({"name":name,"bounds":bounds_rest,"parts":len(parts),"rotors":spinners}))
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    if not refresh or name in refresh:
        bpy.ops.export_scene.gltf(filepath=str(OUT / f"{name}.glb"),export_format="GLB",use_selection=True,
                              export_animations=False,export_yup=True,export_texcoords=False,export_normals=True)
    # Arrange the editable sources side-by-side with the individual parts intact.
    root = bpy.data.objects.new(name+" master",None)
    collection.objects.link(root)
    for obj in parts:
        obj.parent = root
    root.location.y = offset


art = Sculpt(solid, materials, parts, spinners)
catalogue = {
    "xbat": ("X-BAT", lambda: build_xbat(solid, materials)),
    "bolt": ("Bolt", lambda: fleet_models.bolt(art)),
    "vbat": ("V-BAT", lambda: fleet_models.vbat(art)),
    "ghostx": ("Ghost-X", lambda: fleet_models.ghost(art)),
    "mq9": ("MQ-9", lambda: fleet_models.fixed(art, "mq9")),
    "mq1b": ("MQ-1B", lambda: fleet_models.fixed(art, "mq1b")),
    "mq8b": ("MQ-8B", lambda: helicopter(False)),
    "rq4b": ("RQ-4B", lambda: fleet_models.fixed(art, "rq4b")),
    "rq7b": ("RQ-7B", lambda: fleet_models.shadow(art)),
    "mq8c": ("MQ-8C", lambda: helicopter(True)),
}


def viewport(center, distance):
    bpy.ops.object.select_all(action="DESELECT")
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.shading.color_type = "MATERIAL"
                view.overlay.show_overlays = False
                view.region_3d.view_perspective = "ORTHO"
                view.region_3d.view_rotation = Matrix.Rotation(-math.pi/2, 4, 'Z').to_quaternion()
                view.region_3d.view_location = center
                view.region_3d.view_distance = distance


if only and only not in catalogue or refresh.difference(catalogue):
    raise ValueError("Choose a model ID from " + ", ".join(catalogue))
for i,(name,(label,constructor)) in enumerate(catalogue.items(),start=-1):
    if only and only!=name:
        continue
    build(name,constructor,0)
    if only or (name=="xbat" and not refresh):
        scene["About"] = f"Kestrel {label}. Illustrative, unarmed exterior. +X forward, +Z up."
        viewport((0,0,0),3.7)
        save_studio(scene, SOURCE / (label+".blend"), label, parts)
    root=bpy.data.objects[name+" master"]
    root.location = (7.4,0,0) if i<0 else ((1-i//3)*3.7,(i%3-1)*5.3,0)

if not only:
    viewport((1.85,0,0),16)
    scene["About"] = "Kestrel unarmed visual fleet. Editable visual models. +X forward, +Z up."
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / "Kestrel-Fleet.blend"),compress=True)
