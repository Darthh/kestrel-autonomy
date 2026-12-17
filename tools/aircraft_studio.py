"""Blender studio for the editable, unarmed display models."""

import math

import bpy
from mathutils import Vector


def save_studio(scene, path, label, parts):
    """Save a camera-ready copy. Keep the backdrop and lights out of the GLB."""
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ v.co for obj in parts for v in obj.data.vertices]
    # Match Kestrel's front three-quarter Studio angle in Blender's Z-up axes.
    yaw, pitch = 2.51, 0.55
    eye = Vector((-math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), math.sin(pitch)))
    right = Vector((0, 0, 1)).cross(eye).normalized()
    up = eye.cross(right)

    def span(axis):
        values = [pt.dot(axis) for pt in points]
        return (max(values) + min(values)) / 2, max(values) - min(values)

    x, w = span(right)
    y, h = span(up)
    aim = x * right + y * up
    width = max(w, h * 1600 / 1050) / 0.81
    floor_z = min(p.z for p in points) - 0.085
    studio = bpy.data.collections.new("Studio | lights and camera")
    scene.collection.children.link(studio)

    def place(data, xyz, aim=(0, 0, 0)):
        item = bpy.data.objects.new(data.name, data)
        studio.objects.link(item)
        item.location = xyz
        item.rotation_euler = (Vector(aim) - item.location).to_track_quat("-Z", "Y").to_euler()
        return item

    def softbox(name, xyz, w, h, watts, rgb):
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.shape, lamp.size, lamp.size_y = "RECTANGLE", w, h
        lamp.energy, lamp.color = watts, rgb
        place(lamp, xyz)

    softbox("Key", (2.7, 3.1, 5.5), 3.7, 2.5, 305, (1, 0.96, 0.90))
    softbox("Rim", (-2.5, 1.0, 2.7), 0.65, 5.2, 260, (0.73, 0.85, 1))
    softbox("Fill", (1.1, -3.2, 1.9), 2.5, 3, 85, (0.68, 0.8, 1))
    softbox("Edge", (-1.6, -3.5, 0.45), 2.4, 0.45, 136, (0.95, 0.84, 0.70))
    view = bpy.data.cameras.new(label + " | Studio")
    view.type, view.ortho_scale = "ORTHO", width
    cam = place(view, aim + 7 * eye, aim)
    # A small studio floor gives the floating exhibit a soft contact shadow.
    floor_mesh = bpy.data.meshes.new("Studio floor")
    floor_mesh.from_pydata(
        [(x, y, floor_z) for x, y in [(-9, -9), (9, -9), (9, 9), (-9, 9)]], [], [(0, 1, 2, 3)]
    )
    floor = bpy.data.objects.new("Studio floor", floor_mesh)
    studio.objects.link(floor)
    floor_color = bpy.data.materials.new("Studio | ink")
    finish = floor_color.node_tree.nodes.get("Principled BSDF")
    finish.inputs["Base Color"].default_value = (0.021, 0.032, 0.042, 1)
    finish.inputs["Roughness"].default_value = 0.88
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
