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
    **FINISHES,
}
materials = {}
for key, color in palette.items():
    m = bpy.data.materials.new(key)
    rgb = [(k / 255) ** 2.2 for k in bytes.fromhex(color)]
    m.diffuse_color = (*rgb, 1)
    m.roughness = 0.17 if key in ("Glass", "Lens") else 0.44
    m.metallic = 0.55 if key in ("Titanium", "Slate") else 0.05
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


def bolt():
    box("Upper shell",(.011,0,.003),(.808,.264,.161),"Pearl",.034)
    box("Inset belly",(.007,0,-.074),(.7,.248,.1),"Graphite",.026)
    box("Ribbed hatch",(-.035,0,.094),(.47,.209,.055),"Cloud",.012)
    box("Nose trim",(.411,0,.006),(.036,.257,.13),"Rubber",.011)
    for y in (-.055,.055):
        tube("Aperture",(.422,y,.01),(.448,y,.01),.035,"Slate")
        tube("Glass",(.448,y,.01),(.451,y,.01),.024,"Glass")
    for i in range(16):
        box("Hatch ridge",(-.212+i*.022,0,.124),(.008,.176,.009),"Ceramic",.002)
    for d in (-1,1):
        box("Side fillet",(-.08,d*.132,-.003),(.393,.01,.05),"Sea",.005)
        for j in (-1,1):
            x,y=.398*j,.465*d
            tube("Arm",(.25*j,.089*d,.042),(x,y,.088),.032,"Graphite",.022)
            tube("Hinge",(.25*j,.092*d,.042),(.281*j,.173*d,.052),.044,"Slate",.036)
            tube("Rotor mount",(x,y,.046),(x,y,.137),.04,"Rubber",.044)
            rotor((x,y,.149),.334,"Z",d*j)
            box("Foot",(.283*j,d*.106,-.126),(.08,.032,.037),"Rubber",.01)
    tube("Top post",(.275,0,.064),(.275,0,.183),.024,"Graphite",.017)


def ghost():
    box("Dark equipment shell",(.246,0,-.01),(.765,.209,.174),"Graphite",.025)
    box("Panel",(.175,0,.048),(.55,.228,.101),"Slate",.015)
    box("Deck",(.148,0,.107),(.499,.212,.029),"Rubber",.01)
    box("Fairing",(.535,0,.041),(.217,.183,.1),"Graphite",.012)
    for i in range(9):
        box("Rib",(-.04+i*.033,0,.124),(.012,.194,.008),"Slate",.001)
    tube("Boom",(-1.04,0,.046),(-.081,0,.047),.015,"Graphite",.039)
    tube("Rotor mast",(.161,0,.108),(.161,0,.313),.023,"Titanium")
    for z in (.162,.198,.257,.292):
        tube("Hub",(.161,0,z),(.161,0,z+.018),.051,"Graphite")
    for d in (-1,1):
        tube("Mast detail",(.213,d*.039,.158),(.138,d*.032,.271),.007,"Slate")
        tube("Front leg",(.429,d*.074,-.051),(.467,d*.226,-.34),.009,"Rubber")
        tube("Rear leg",(-.055,d*.07,-.05),(-.119,d*.206,-.34),.009,"Rubber")
        box("Panel inset",(.303,.114*d,.047),(.181,.004,.062),"Midnight")
        for j in (-1,1):
            orb("Fastener",(.301+j*.08,.118*d,.044),(.006,.006,.006),"Titanium")
    rotor((.161,0,.33),1.146,"Z",1)
    tube("Tail spar",(-1.048,0,.18),(-.992,0,-.19),.012,"Slate")
    tube("Tail end",(-1.032,-.036,.07),(-1.032,.044,.07),.026,"Graphite")
    rotor((-1.032,-.06,.07),.164,"Y",-1,3)
    camera(.552,-.198,1.23)


def shroud(x, radius, depth, paint):
    vertices,faces=[],[]
    ring=[(depth*.51,radius-.035),(depth*.52,radius-.012),(depth*.47,radius),
          (-depth*.48,radius-.003),(-depth*.51,radius-.035),(-depth*.48,radius-.048),(depth*.46,radius-.048)]
    for i in range(64):
        a=i*math.tau/64
        for j,(offset,r) in enumerate(ring):
            vertices.append((x+offset,r*math.cos(a),r*math.sin(a)))
            n=len(ring)
            faces.append((i*n+j,((i+1)%64)*n+j,((i+1)%64)*n+(j+1)%n,i*n+(j+1)%n))
    solid("Circular tail shroud",vertices,faces,paint,True)


def vbat():
    body([(-.89,.087,.089,0),(-.758,.139,.139,0),(-.34,.138,.134,0),
          (-.06,.115,.115,0),(.641,.093,.097,0),(.907,.077,.082,0),
          (.978,.049,.052,0),(1.018,.009,.009,0)],"Ceramic")
    for x in (-.702,-.663,-.625,-.587):
        tube("Ring seam",(x,0,0),(x+.009,0,0),.14,"Alloy")
    for d in (-1,1):
        foil("Straight wing",[(0,.295,.376,0,.041),(.801*d,.295,.372,0,.034),
                              (1.514*d,.276,.314,.023,.029),(1.601*d,.243,.253,.028,.019)],"Ceramic")
        tube("Trailing seam",(.013,.3*d,.019),(.017,1.522*d,.031),.004,"Sea")
        box("Tip inset",(.118,1.576*d,.025),(.234,.032,.044),"Pearl",.011)
        foil("Tailplane",[(0,-.653,.244,0,.029),(.546*d,-.749,.198,0,.021)],"Pearl")
        for j in (-1,1):
            tube("Shroud strut",(-.668,.074*d,.052*j),(-1.029,.281*d,.281*j),.019,"Pearl")
            tube("Landing foot",(-1.15,.221*d,.318*j),(-1.296,.275*d,.394*j),.013,"Slate")
            orb("Pad",(-1.296,.275*d,.394*j),(.022,.023,.022),"Rubber")
    shroud(-1.077,.425,.252,"Ceramic")
    tube("Hub",(-1.205,0,0),(-.84,0,0),.076,"Slate",.085)
    rotor((-1.069,0,0),.357,"X",1,5)
    for i in range(4):
        a=i*math.pi/2
        tube("Ring brace",(-1.18,0,0),(-1.18,.398*math.sin(a),.398*math.cos(a)),.014,"Graphite")
    orb("Nose housing",(.862,0,-.076),(.092,.084,.082),"Pearl")
    orb("Dark glass",(.91,0,-.119),(.052,.053,.04),"Glass")


def wheels(front, rear, track, low):
    for x,y in ((front,0),(rear,-track),(rear,track)):
        tube("Undercarriage",(x,y*.24,-.012),(x,y,low),.011,"Titanium")
        tube("Wheel",(x,y-.019,low),(x,y+.019,low),.048,"Rubber",sides=24)
        tube("Hubcap",(x,y-.021,low),(x,y+.021,low),.023,"Pearl")


def plane(name):
    large=name=="rq4b"
    slim=name=="mq1b"
    skin="Midnight" if large else "Dove" if slim else "Cloud"
    if large:
        stations=[(-.92,.019,.025,.059),(-.72,.091,.079,.049),(-.36,.137,.122,.01),
                  (.28,.155,.157,.012),(.54,.161,.201,.039),(.72,.145,.198,.044),
                  (.85,.107,.154,.029),(.924,.058,.091,.011),(.945,.012,.025,0)]
    else:
        stations=[(-.863,.041,.046,.014),(-.739,.083,.081,.012),(-.519,.1,.099,.002),
                  (-.104,.077,.088,-.001),(.356,.083,.09,.002),(.555,.108,.133,.032),
                  (.72,.098,.131,.039),(.81,.072,.1,.032),(.892,.026,.036,.023),(.904,.006,.011,.019)]
        if slim:
            stations=[(x,y*.8,z*.79,h*.86) for x,y,z,h in stations]
    body(stations,skin)
    for d in (-1,1):
        height=.06 if large else .014
        span=2.43 if large else 2.03 if slim else 1.92
        base=.15 if large else .204 if slim else .245
        foil("Long tapered wing",[(0,base,.379,height,.034),(.62*d,base-.062,.283,height,.026),
             (span*d*.93,.024,.133,height+.107,.012),(span*d,.003,.079,height+.149,.009)],skin)
        tube("Aileron seam",(-.072,d*.74,height+.041),(-.062,d*span*.926,height+.116),.0035,"Alloy")
        box("Tip light",(-.036,d*span,height+.147),(.068,.012,.012),"Pearl",.003)
        rise=-.309 if slim else .301 if large else .369
        foil("Canted tail",[(0,-.461,.312,.054,.022),(d*.347,-.776,.174,rise,.015)],skin)
        foil("Fin end",[(d*.347,-.776,.174,rise,.015),(d*.373,-.797,.151,rise*1.07,.013)],
             "Pearl" if large else "Slate")
        for x in (.014,.054,.094):
            box("Panel seam",(x,d*.076,.034),(.004,.007,.043),"Alloy")
    if large:
        body([(-.856,.065,.062,.134),(-.649,.104,.11,.141),(-.251,.127,.122,.169),
              (.025,.097,.094,.142)],"Slate","Dorsal fairing")
        tube("Inlet",(.022,0,.142),(.03,0,.142),.079,"Rubber",sides=32)
        tube("Exhaust rim",(-.898,0,.134),(-.853,0,.134),.059,"Graphite",.066)
    else:
        rotor((-.897,0,.012),.234,"X",1,2 if slim else 3)
        tube("Spinner",(-.942,0,.011),(-.84,0,.011),.014,"Slate",.052)
        camera(.652,-.112,.76 if slim else .91)
        if not slim:
            foil("Lower fin",[(0,-.529,.255,0,.019),(-.252,-.789,.089,0,.013)],"Slate",True)
    wheels(.51,-.104,.213,-.342 if not slim else -.404)


def shadow():
    body([(-.433,.076,.079,.018),(-.31,.143,.155,0),(.216,.136,.13,.004),
          (.465,.096,.102,.015),(.561,.045,.068,.008),(.585,.012,.019,.006)],"Cloud")
    for d in (-1,1):
        y=.481*d
        tube("Twin boom",(-1.043,y,.064),(.109,y,.111),.022,"Slate",.044)
        foil("High wing",[(0,.297,.497,.123,.049),(1.176*d,.281,.469,.134,.042),
                          (1.569*d,.237,.317,.175,.028)],"Pearl")
        foil("Fin",[(.067,-.681,.389,y,.024),(.472,-.88,.19,y,.011)],"Cloud",True)
        tube("Wing seam",(-.086,.08*d,.152),(-.03,1.51*d,.189),.004,"Sea")
    foil("Tail",[(-.592,-.789,.237,.095,.025),(.592,-.789,.237,.095,.025)],"Pearl")
    rotor((-.473,0,.012),.335,"X",-1)
    camera(.264,-.192)
    wheels(.409,-.22,.262,-.351)

def bounds(objects):
    corners = [obj.matrix_world @ Vector(point) for obj in objects for point in obj.bound_box]
    return [[round(fn(v[k] for v in corners), 4) for k in range(3)] for fn in (min, max)]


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
    bpy.ops.export_scene.gltf(filepath=str(OUT / f"{name}.glb"),export_format="GLB",use_selection=True,
                              export_animations=False,export_yup=True,export_texcoords=False,export_normals=True)
    # Arrange the editable sources side-by-side with the individual parts intact.
    root = bpy.data.objects.new(name+" master",None)
    collection.objects.link(root)
    for obj in parts:
        obj.parent = root
    root.location.y = offset


build("xbat", lambda: build_xbat(solid, materials), 0)
bpy.ops.object.select_all(action="DESELECT")
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.shading.color_type = "MATERIAL"
            view.overlay.show_overlays = False
            view.region_3d.view_perspective = "ORTHO"
            view.region_3d.view_rotation = Matrix.Rotation(-math.pi/2, 4, 'Z').to_quaternion()
            view.region_3d.view_distance = 3.7
scene["About"] = "Kestrel X-BAT. Illustrative, unarmed exterior. +X forward, +Z up."
save_studio(scene, SOURCE / "X-BAT.blend", "X-BAT", parts)
if "--xbat-only" in sys.argv:
    sys.exit(0)
bpy.data.objects["xbat master"].location.x = 7.4

for i, (name,constructor) in enumerate([
    ("bolt",bolt),("vbat",vbat),("ghostx",ghost),
    ("mq9",lambda:plane("mq9")),("mq1b",lambda:plane("mq1b")),("mq8b",lambda:helicopter(False)),
    ("rq4b",lambda:plane("rq4b")),("rq7b",shadow),("mq8c",lambda:helicopter(True)),
]):
    build(name,constructor,(i%3-1)*5.3)
    bpy.data.objects[name+" master"].location.x=(1-i//3)*3.7
bpy.ops.object.select_all(action="DESELECT")
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.overlay.show_overlays = True
            view.region_3d.view_location = (1.85, 0, 0)
            view.region_3d.view_distance = 16
scene["About"] = "Kestrel unarmed visual fleet. Editable visual models. +X forward, +Z up."
bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / "Kestrel-Fleet.blend"),compress=True)
