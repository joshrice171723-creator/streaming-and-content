"""Export and re-open the exact V4 dressed master without saving over it."""

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

import bpy
from mathutils import Matrix


CLOTHES = ("Hoodie", "Crewneck", "Vest", "CargoPants", "Gloves")
GEAR = ("Goggles", "Headset_Teal", "Headset_B")
FACE = ("Blink_L", "Blink_R", "BlinkArc_L", "BlinkArc_R", "JawOpen", "MouthSmile",
        "GazePitchUp_L", "GazePitchDown_L", "GazePitchUp_R", "GazePitchDown_R")


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def armature_bound(obj, rig):
    return obj.parent == rig or any(mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers)


def prepare_export(source):
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    rig = scene.objects["RaccoonRig"]
    body = scene.objects["RaccoonBody"]
    drawable = [obj for obj in scene.objects if obj.type == "MESH" and armature_bound(obj, rig)]
    names = {obj.name for obj in drawable}
    required = {"RaccoonBody", "Eyeball_L", "Eyeball_R", "Nose", "Whiskers",
                "UpperTeeth", "LowerTeeth", *CLOTHES, *GEAR}
    if required - names:
        raise ValueError("Missing bound V4 parts: " + ", ".join(sorted(required - names)))
    if len(rig.data.bones) != 25:
        raise ValueError("The V4 master must use its shared 25-bone rig.")

    for name in GEAR:
        obj = scene.objects[name]
        if obj.parent != rig or obj.parent_type != "BONE" or obj.parent_bone != "Head":
            raise ValueError(f"{name} must follow the Head bone directly.")
    for name in FACE:
        if name not in body.data.shape_keys.key_blocks:
            raise ValueError(f"The V4 face lacks {name}.")
    identity = Matrix.Identity(4)
    for bone in rig.pose.bones:
        difference = bone.matrix_basis - identity
        if any(abs(delta) > 1e-5 for row in difference for delta in row):
            raise ValueError(f"The master has a non-neutral pose on {bone.name}.")

    for obj in drawable:
        keys = obj.data.shape_keys
        if keys:
            for key in list(keys.key_blocks)[1:]:
                if abs(key.value) > 1e-6:
                    raise ValueError(f"{obj.name}/{key.name} does not start at neutral.")
    for mod in tuple(body.modifiers):
        if mod.type == "MASK" and mod.name.startswith("Hide under "):
            body.modifiers.remove(mod)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in [rig, *drawable]:
        for property in ("hide_render", "hide_viewport"):
            obj.driver_remove(property)
            setattr(obj, property, False)
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.context.view_layer.update()
    return sorted(names)


def glb_manifest(path):
    with path.open("rb") as source:
        label, version, length = struct.unpack("<4sII", source.read(12))
        chunk_size, chunk_type = struct.unpack("<I4s", source.read(8))
        if label != b"glTF" or version != 2 or length != path.stat().st_size or chunk_type != b"JSON":
            raise ValueError("Expected a self-contained glTF 2 export.")
        return json.loads(source.read(chunk_size))


def is_lens_material(name):
    name = name.lower()
    return "green" in name and ("optic" in name or "lens" in name) and "highlight" not in name


def verify_manifest(data):
    images = data.get("images", [])
    if not images or any("bufferView" not in image or image.get("uri") for image in images):
        raise ValueError("The V4 GLB must contain its textures.")
    if any(buf.get("uri") for buf in data.get("buffers", [])):
        raise ValueError("The V4 GLB must embed its buffers.")

    nodes = data["nodes"]
    meshes = data["meshes"]
    names = {node.get("name") for node in nodes}
    if not {*CLOTHES, *GEAR} <= names:
        raise ValueError("The GLB did not retain every independent wardrobe and gear slot.")
    head = next(node for node in nodes if node.get("name") == "Head")
    head_children = {nodes[index].get("name") for index in head.get("children", [])}
    if not set(GEAR) <= head_children:
        raise ValueError("The export does not bind all three gear slots directly to Head.")
    skins = data.get("skins", [])
    joints = {frozenset(skin["joints"]) for skin in skins}
    if len(joints) != 1 or len(next(iter(joints))) != 25:
        raise ValueError("The exported skins must all use the same 25 joints.")
    morphs = {mesh["name"]: mesh.get("extras", {}).get("targetNames", []) for mesh in meshes}
    if not set(FACE) <= {name for targets in morphs.values() for name in targets}:
        raise ValueError("A required face control is missing in the export.")
    if any(any(abs(weight) > 1e-6 for weight in item.get("weights", [])) for item in [*meshes, *nodes]):
        raise ValueError("The GLB does not open at neutral.")
    material_data = data.get("materials", [])
    materials = [mat.get("name", "") for mat in material_data]
    for mesh in meshes:
        for primitive in mesh["primitives"]:
            if "material" not in primitive:
                continue
            material = material_data[primitive["material"]]
            pbr = material.get("pbrMetallicRoughness", {})
            slots = [pbr.get("baseColorTexture"), pbr.get("metallicRoughnessTexture"),
                     material.get("normalTexture"), material.get("occlusionTexture"), material.get("emissiveTexture")]
            for texture in (slot for slot in slots if slot):
                uv = texture.get("extensions", {}).get("KHR_texture_transform", {}).get(
                    "texCoord", texture.get("texCoord", 0))
                if uv < 0 or f"TEXCOORD_{uv}" not in primitive["attributes"]:
                    raise ValueError(f"{material.get('name')} has no runtime UV set {uv}.")
    covers = [name for name in materials if name.startswith("BodyCover_")]
    covered_slots = {slot for name in covers
                     for slot in re.sub(r"\.\d+$", "", name.removeprefix("BodyCover_")).split("_")}
    for slot in ("Hoodie", "Crewneck", "CargoPants"):
        if slot not in covered_slots:
            raise ValueError(f"The export lacks the skin coverage group for {slot}.")
    face_uv_layers = set()
    for index, material in enumerate(material_data):
        if not material.get("name", "").startswith("RaccoonFace_PBR"):
            continue
        shading = material.get("pbrMetallicRoughness", {})
        color = shading.get("baseColorTexture")
        if not color:
            raise ValueError("The final face surface must have an embedded base-color texture.")
        uv = color.get("texCoord", 0)
        for mesh in meshes:
            for primitive in mesh["primitives"]:
                if primitive.get("material") != index:
                    continue
                if f"TEXCOORD_{uv}" not in primitive["attributes"]:
                    raise ValueError("The face texture has no matching runtime UV layer.")
                face_uv_layers.add(uv)
    if not face_uv_layers:
        raise ValueError("The exported body lacks the finished face material.")
    return {"skin_count": len(skins), "shared_joints": 25, "gear": list(GEAR),
            "embedded_images": len(images), "morphs": morphs, "body_cover_materials": covers,
            "face_uv_layers": sorted(face_uv_layers),
            "lens_materials": [name for name in materials if is_lens_material(name)]}


def verify_reopened_lenses():
    goggles = bpy.context.scene.objects.get("Goggles")
    if goggles is None or goggles.type != "MESH":
        raise ValueError("The reopened GLB lost the independent goggles.")
    lens_slots = {index for index, material in enumerate(goggles.data.materials)
                  if material and is_lens_material(material.name)}
    # The exporter can split vertices along normal or UV seams. Join coincident lens edges.
    positions = [tuple(round(value, 6) for value in vertex.co) for vertex in goggles.data.vertices]
    neighbors = {}
    for polygon in goggles.data.polygons:
        if polygon.material_index not in lens_slots:
            continue
        loop = [positions[index] for index in polygon.vertices]
        for first, second in zip(loop, loop[1:] + loop[:1]):
            neighbors.setdefault(first, set()).add(second)
            neighbors.setdefault(second, set()).add(first)

    remaining = set(neighbors)
    count = 0
    while remaining:
        stack = [remaining.pop()]
        count += 1
        while stack:
            adjacent = neighbors[stack.pop()] & remaining
            remaining.difference_update(adjacent)
            stack.extend(adjacent)
    if count != 4:
        raise ValueError(f"The reopened goggles must have four green lenses. Found {count}.")
    return count


def reopen(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    rigs = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if len(rigs) != 1 or len(rigs[0].data.bones) != 25:
        raise ValueError("The reopened GLB does not use one shared 25-bone rig.")
    morphs = {key.name for obj in meshes if obj.data.shape_keys
              for key in obj.data.shape_keys.key_blocks}
    if not set(FACE) <= morphs:
        raise ValueError("The reopened GLB lost a face control.")
    return {"rig_count": len(rigs), "bones": len(rigs[0].data.bones),
            "mesh_count": len(meshes), "morphs": sorted(morphs),
            "green_lenses": verify_reopened_lenses()}


def export(source, expected, output, receipt):
    before = sha256(source)
    if before != expected.lower():
        raise ValueError("The dressed master does not match its verified revision.")
    if output.exists() or receipt.exists():
        raise FileExistsError("Use a new versioned export or receipt path.")
    objects = prepare_export(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    draft = output.with_name(output.stem + " - Export Check.glb")
    if draft.exists():
        raise FileExistsError(draft)
    bpy.ops.export_scene.gltf(filepath=str(draft), export_format="GLB", export_yup=True,
        export_materials="EXPORT", export_image_format="AUTO", export_animations=False,
        export_skins=True, export_morph=True, export_morph_normal=True, export_apply=False,
        export_all_influences=False, export_extras=False, use_selection=True)
    manifest = verify_manifest(glb_manifest(draft))
    imported = reopen(draft)
    if sha256(source) != before:
        raise RuntimeError("The dressed master changed during export validation.")
    draft.rename(output)
    report = {"source": str(source), "source_sha256": before, "source_unchanged": True,
              "glb": str(output), "glb_sha256": sha256(output), "bytes": output.stat().st_size,
              "selected_meshes": objects, "manifest": manifest, "reopened_in_blender": imported}
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    export(args.source.resolve(), args.sha256, args.output.resolve(), args.receipt.resolve())
