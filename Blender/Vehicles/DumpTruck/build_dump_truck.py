import bpy
import bmesh
import math
import os
from mathutils import Vector, Euler

# ==============================================================================
# CONSTRUCTION SIMULATOR 2 — PHASE 1: MODULAR 3D DUMP TRUCK PROTOTYPE
# ==============================================================================
# Coordinate convention in Blender:
#   -Y = Forward (front of truck)
#   +Y = Backward (rear of truck)
#   +X = Right side, -X = Left side
#   +Z = Up (ground plane at Z = 0.0)
# Units: Metric (1 Blender unit = 1 meter)
# Target dimensions (Heavy 6x4 Construction Dump Truck):
#   Length: ~7.40 m, Width: ~2.50 m, Height: ~3.15 m, Wheel radius: 0.56 m
# ==============================================================================

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
RENDER_DIR = os.path.join(OUT_DIR, "Renders")
PROJECT_ROOT = os.path.abspath(os.path.join(OUT_DIR, "..", "..", ".."))
UNITY_MODEL_DIR = os.path.join(PROJECT_ROOT, "Assets", "_Project", "Models", "Vehicles", "DumpTruck")

os.makedirs(RENDER_DIR, exist_ok=True)
os.makedirs(UNITY_MODEL_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_material(name, base_color, metallic=0.0, roughness=0.5, alpha=1.0, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        if "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = 0.15
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def create_materials():
    return {
        "yellow": make_material("M_DumpTruck_PaintYellow", (0.85, 0.54, 0.03), metallic=0.12, roughness=0.38),
        "yellow_dark": make_material("M_DumpTruck_PaintYellowDark", (0.62, 0.38, 0.02), metallic=0.15, roughness=0.45),
        "chassis": make_material("M_DumpTruck_ChassisSteel", (0.06, 0.065, 0.075), metallic=0.65, roughness=0.52),
        "steel_bed": make_material("M_DumpTruck_BedInterior", (0.16, 0.165, 0.175), metallic=0.55, roughness=0.62),
        "chrome": make_material("M_DumpTruck_Chrome", (0.86, 0.88, 0.90), metallic=1.0, roughness=0.08),
        "rubber": make_material("M_DumpTruck_RubberTire", (0.035, 0.035, 0.038), metallic=0.0, roughness=0.82),
        "rim": make_material("M_DumpTruck_WheelRim", (0.55, 0.57, 0.60), metallic=0.85, roughness=0.28),
        "glass": make_material("M_DumpTruck_CabGlass", (0.04, 0.08, 0.11), metallic=0.18, roughness=0.05),
        "headlight": make_material("M_DumpTruck_Headlight", (1.0, 0.97, 0.88), metallic=0.0, roughness=0.1, emission=(1.0, 0.96, 0.85), emission_strength=3.5),
        "taillight": make_material("M_DumpTruck_Taillight", (0.75, 0.04, 0.03), metallic=0.0, roughness=0.2, emission=(0.9, 0.05, 0.02), emission_strength=2.2),
        "beacon": make_material("M_DumpTruck_AmberBeacon", (0.95, 0.45, 0.02), metallic=0.0, roughness=0.15, emission=(1.0, 0.5, 0.02), emission_strength=2.5),
        "grille": make_material("M_DumpTruck_Grille", (0.09, 0.09, 0.10), metallic=0.75, roughness=0.35),
    }


def make_empty(name, location=(0, 0, 0), parent=None):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = 'PLAIN_AXES'
    empty.empty_display_size = 0.25
    empty.location = location
    bpy.context.collection.objects.link(empty)
    if parent:
        empty.parent = parent
    return empty


def add_box(name, size, location, mat, parent=None, bevel_width=0.015, rotation=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()

    obj.location = location
    obj.rotation_euler = rotation
    obj.data.materials.append(mat)
    if bevel_width > 0:
        bev = obj.modifiers.new(name="Bevel", type='BEVEL')
        bev.width = bevel_width
        bev.segments = 2
        bev.limit_method = 'ANGLE'
    if parent:
        obj.parent = parent
    return obj


def add_cylinder(name, radius, depth, segments, location, mat, parent=None, rotation=(0, 0, 0), bevel_width=0.008):
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments, radius1=radius, radius2=radius, depth=depth)
    bm.to_mesh(mesh)
    bm.free()

    obj.location = location
    obj.rotation_euler = rotation
    obj.data.materials.append(mat)
    if bevel_width > 0:
        bev = obj.modifiers.new(name="Bevel", type='BEVEL')
        bev.width = bevel_width
        bev.segments = 1
        bev.limit_method = 'ANGLE'
    if parent:
        obj.parent = parent
    return obj


def build_wheel(name_prefix, radius, width, is_dual, is_left, mats, parent_spin):
    sign = -1.0 if is_left else 1.0

    def single_tire_and_rim(suffix, x_offset):
        # Tire main carcass (rotated so axle is along X)
        tire = add_cylinder(
            f"{name_prefix}_Tire{suffix}",
            radius=radius,
            depth=width,
            segments=28,
            location=(x_offset, 0, 0),
            mat=mats["rubber"],
            parent=parent_spin,
            rotation=(0, math.radians(90), 0),
            bevel_width=0.035,
        )
        # Heavy-duty tread lugs around circumference
        lug_count = 18
        for i in range(lug_count):
            angle = (2.0 * math.pi * i) / lug_count
            ly = math.cos(angle) * (radius - 0.005)
            lz = math.sin(angle) * (radius - 0.005)
            add_box(
                f"{name_prefix}_Lug{suffix}_{i}",
                size=(width * 0.78, 0.055, 0.032),
                location=(x_offset, ly, lz),
                mat=mats["rubber"],
                parent=parent_spin,
                bevel_width=0.004,
                rotation=(angle + math.radians(90), 0, 0),
            )
        # Steel rim (visible outer dish + lug ring)
        add_cylinder(
            f"{name_prefix}_Rim{suffix}",
            radius=radius * 0.56,
            depth=width * 1.02,
            segments=20,
            location=(x_offset, 0, 0),
            mat=mats["rim"],
            parent=parent_spin,
            rotation=(0, math.radians(90), 0),
            bevel_width=0.01,
        )
        # Hubcap
        add_cylinder(
            f"{name_prefix}_Hub{suffix}",
            radius=radius * 0.23,
            depth=width * 1.06,
            segments=14,
            location=(x_offset + sign * 0.02, 0, 0),
            mat=mats["chassis"],
            parent=parent_spin,
            rotation=(0, math.radians(90), 0),
            bevel_width=0.008,
        )

    if is_dual:
        single_tire_and_rim("_Outer", sign * (width * 0.58))
        single_tire_and_rim("_Inner", -sign * (width * 0.58))
    else:
        single_tire_and_rim("", 0.0)


def build_chassis(root, mats):
    chassis = make_empty("Chassis_Group", (0, 0, 0), parent=root)

    # Two longitudinal C-channel frame rails (6.7m long)
    for side, sx in [("L", -0.44), ("R", 0.44)]:
        add_box(f"Chassis_Rail_{side}", (0.10, 6.75, 0.26), (sx, 0.15, 0.78), mats["chassis"], parent=chassis, bevel_width=0.01)

    # Crossmembers
    for i, cy in enumerate([-2.95, -1.90, -0.50, 0.90, 2.15, 3.35]):
        add_box(f"Chassis_Crossmember_{i}", (0.82, 0.14, 0.20), (0, cy, 0.78), mats["chassis"], parent=chassis, bevel_width=0.008)

    # Front heavy-duty steel bumper + tow hooks
    add_box("Chassis_FrontBumper", (2.36, 0.28, 0.34), (0, -3.32, 0.64), mats["chassis"], parent=chassis, bevel_width=0.02)
    for sx in (-0.65, 0.65):
        add_box(f"Chassis_TowHook_{'L' if sx < 0 else 'R'}", (0.08, 0.14, 0.10), (sx, -3.48, 0.58), mats["yellow_dark"], parent=chassis, bevel_width=0.008)

    # Rear bumper / underride bar + taillights
    add_box("Chassis_RearBumper", (2.28, 0.18, 0.22), (0, 3.55, 0.62), mats["chassis"], parent=chassis, bevel_width=0.015)
    for side, sx in [("L", -0.92), ("R", 0.92)]:
        add_box(f"Chassis_Taillight_{side}", (0.28, 0.06, 0.12), (sx, 3.63, 0.64), mats["taillight"], parent=chassis, bevel_width=0.005)

    # Front & Rear mudguards / fenders
    for side, sx in [("L", -1.04), ("R", 1.04)]:
        add_box(f"Chassis_FrontFender_{side}", (0.44, 1.32, 0.06), (sx, -2.05, 1.24), mats["chassis"], parent=chassis, bevel_width=0.01)
        add_box(f"Chassis_RearFender_{side}", (0.68, 2.55, 0.05), (sx * 0.92, 1.85, 1.22), mats["chassis"], parent=chassis, bevel_width=0.01)

    # Fuel tank (left), DEF + battery box (right)
    add_cylinder("Chassis_FuelTank_L", 0.26, 1.05, 16, (-0.78, -0.35, 0.64), mats["rim"], parent=chassis, rotation=(math.radians(90), 0, 0), bevel_width=0.02)
    add_box("Chassis_BatteryBox_R", (0.38, 0.68, 0.34), (0.76, -0.45, 0.65), mats["chassis"], parent=chassis, bevel_width=0.015)
    add_box("Chassis_DEFTank_R", (0.34, 0.42, 0.34), (0.76, 0.18, 0.65), mats["chassis"], parent=chassis, bevel_width=0.015)

    # Vertical exhaust stack behind cab (right)
    add_cylinder("Chassis_ExhaustStack", 0.075, 1.95, 14, (0.72, -0.78, 1.95), mats["chrome"], parent=chassis, bevel_width=0.005)
    add_cylinder("Chassis_ExhaustShield", 0.105, 1.10, 14, (0.72, -0.78, 1.75), mats["rim"], parent=chassis, bevel_width=0.005)

    # Axles & Differentials (Front, Rear1, Rear2)
    add_cylinder("Chassis_FrontAxle", 0.07, 1.95, 12, (0, -2.05, 0.56), mats["chassis"], parent=chassis, rotation=(0, math.radians(90), 0))
    for i, ry in enumerate([1.25, 2.55]):
        add_cylinder(f"Chassis_RearAxle_{i}", 0.09, 1.90, 12, (0, ry, 0.56), mats["chassis"], parent=chassis, rotation=(0, math.radians(90), 0))
        add_cylinder(f"Chassis_RearDiff_{i}", 0.22, 0.36, 14, (0, ry, 0.56), mats["chassis"], parent=chassis, rotation=(math.radians(90), 0, 0))

    return chassis


def build_cabin(root, mats):
    cab = make_empty("Cabin_Group", (0, 0, 0), parent=root)

    # Main cab lower body + upper cab shell
    add_box("Cabin_LowerBody", (2.18, 1.45, 0.92), (0, -1.62, 1.38), mats["yellow"], parent=cab, bevel_width=0.04)
    add_box("Cabin_UpperShell", (2.08, 1.38, 0.96), (0, -1.56, 2.28), mats["yellow"], parent=cab, bevel_width=0.05)

    # Sloped engine hood (conventional heavy dump truck nose)
    add_box("Cabin_Hood", (1.92, 1.18, 0.84), (0, -2.76, 1.40), mats["yellow"], parent=cab, bevel_width=0.05, rotation=(math.radians(5.5), 0, 0))

    # Front Grille + Vertical Slats
    add_box("Cabin_GrilleFrame", (1.36, 0.10, 0.68), (0, -3.35, 1.36), mats["grille"], parent=cab, bevel_width=0.015)
    for gx in [-0.48, -0.32, -0.16, 0.0, 0.16, 0.32, 0.48]:
        add_box(f"Cabin_GrilleSlat_{gx:.2f}", (0.04, 0.12, 0.58), (gx, -3.36, 1.36), mats["chrome"], parent=cab, bevel_width=0.004)

    # Recessed Headlights
    for side, sx in [("L", -0.82), ("R", 0.82)]:
        add_box(f"Cabin_HeadlightBezel_{side}", (0.26, 0.08, 0.18), (sx, -3.33, 1.06), mats["chassis"], parent=cab, bevel_width=0.01)
        add_box(f"Cabin_Headlight_{side}", (0.20, 0.05, 0.13), (sx, -3.36, 1.06), mats["headlight"], parent=cab, bevel_width=0.005)

    # Windshield (angled) & Side/Rear Windows
    add_box("Cabin_Windshield", (1.84, 0.06, 0.68), (0, -2.23, 2.26), mats["glass"], parent=cab, bevel_width=0.008, rotation=(math.radians(-10), 0, 0))
    for side, sx in [("L", -1.03), ("R", 1.03)]:
        add_box(f"Cabin_SideWindow_{side}", (0.06, 0.96, 0.58), (sx, -1.58, 2.26), mats["glass"], parent=cab, bevel_width=0.008)
        # Entry steps
        add_box(f"Cabin_Step1_{side}", (0.22, 0.52, 0.05), (sx * 1.04, -1.68, 0.66), mats["rim"], parent=cab, bevel_width=0.005)
        add_box(f"Cabin_Step2_{side}", (0.22, 0.52, 0.05), (sx * 1.02, -1.68, 0.92), mats["rim"], parent=cab, bevel_width=0.005)
        # Side mirrors & brackets
        add_box(f"Cabin_MirrorArm_{side}", (0.24, 0.04, 0.04), (sx * 1.13, -2.06, 2.28), mats["chassis"], parent=cab, bevel_width=0.005)
        add_box(f"Cabin_Mirror_{side}", (0.06, 0.14, 0.34), (sx * 1.24, -2.06, 2.18), mats["chassis"], parent=cab, bevel_width=0.012)
        # Door handle
        add_box(f"Cabin_DoorHandle_{side}", (0.04, 0.14, 0.04), (sx * 1.07, -1.34, 1.56), mats["chassis"], parent=cab, bevel_width=0.005)

    # Rear cab window
    add_box("Cabin_RearWindow", (1.42, 0.06, 0.44), (0, -0.88, 2.28), mats["glass"], parent=cab, bevel_width=0.008)

    # Roof sun visor & amber warning beacon
    add_box("Cabin_RoofVisor", (2.02, 0.32, 0.12), (0, -2.26, 2.74), mats["yellow_dark"], parent=cab, bevel_width=0.015, rotation=(math.radians(15), 0, 0))
    add_cylinder("Cabin_BeaconBase", 0.09, 0.05, 14, (0, -1.55, 2.78), mats["chassis"], parent=cab)
    add_cylinder("Cabin_BeaconDome", 0.075, 0.12, 14, (0, -1.55, 2.86), mats["beacon"], parent=cab, bevel_width=0.015)

    return cab


def build_wheels(root, mats):
    wheel_radius = 0.56
    wheel_width = 0.34
    positions = [
        ("Wheel_FL", -1.04, -2.05, False, True, True),
        ("Wheel_FR",  1.04, -2.05, False, False, True),
        ("Wheel_RL1", -0.98, 1.25, True, True, False),
        ("Wheel_RR1",  0.98, 1.25, True, False, False),
        ("Wheel_RL2", -0.98, 2.55, True, True, False),
        ("Wheel_RR2",  0.98, 2.55, True, False, False),
    ]
    for name, x, y, is_dual, is_left, steerable in positions:
        if steerable:
            steer_empty = make_empty(f"{name}_Steer", (x, y, wheel_radius), parent=root)
            spin_empty = make_empty(f"{name}_Spin", (0, 0, 0), parent=steer_empty)
        else:
            spin_empty = make_empty(f"{name}_Spin", (x, y, wheel_radius), parent=root)
        build_wheel(name, wheel_radius, wheel_width, is_dual, is_left, mats, spin_empty)


def build_dump_bed_and_tailgate(root, mats):
    # Exact rear hinge pin location on chassis
    hinge_pos = Vector((0.0, 3.25, 1.02))
    bed_pivot = make_empty("DumpBed_Pivot", hinge_pos, parent=root)

    # Helper to convert world-space coords to local coords relative to hinge_pos
    def loc(wx, wy, wz):
        return (wx - hinge_pos.x, wy - hinge_pos.y, wz - hinge_pos.z)

    # Floor & sloped interior walls (length ~4.15m from y=-0.65 to y=3.50)
    add_box("DumpBed_Floor", (2.26, 4.15, 0.14), loc(0, 1.42, 1.12), mats["steel_bed"], parent=bed_pivot, bevel_width=0.015)

    # Longitudinal under-bed frame rails
    for side, sx in [("L", -0.44), ("R", 0.44)]:
        add_box(f"DumpBed_SubRail_{side}", (0.12, 3.95, 0.16), loc(sx, 1.40, 0.98), mats["chassis"], parent=bed_pivot, bevel_width=0.01)

    # Left and Right side walls + top rails + vertical stiffener ribs
    for side, sx in [("L", -1.10), ("R", 1.10)]:
        add_box(f"DumpBed_SideWall_{side}", (0.12, 4.15, 1.05), loc(sx, 1.42, 1.66), mats["yellow"], parent=bed_pivot, bevel_width=0.015)
        add_box(f"DumpBed_TopRail_{side}", (0.16, 4.20, 0.12), loc(sx, 1.42, 2.20), mats["yellow_dark"], parent=bed_pivot, bevel_width=0.015)
        for i, ry in enumerate([-0.35, 0.35, 1.05, 1.75, 2.45, 3.15]):
            add_box(f"DumpBed_Rib_{side}_{i}", (0.08, 0.14, 1.00), loc(sx + (-0.06 if sx < 0 else 0.06), ry, 1.64), mats["yellow_dark"], parent=bed_pivot, bevel_width=0.01)

    # Front bulkhead & cab shield (headache rack)
    add_box("DumpBed_FrontWall", (2.26, 0.14, 1.25), loc(0, -0.62, 1.76), mats["yellow"], parent=bed_pivot, bevel_width=0.02)
    add_box("DumpBed_CabShield", (2.26, 0.85, 0.10), loc(0, -1.04, 2.74), mats["yellow_dark"], parent=bed_pivot, bevel_width=0.02, rotation=(math.radians(-12), 0, 0))

    # Rear hinge ears (connecting bed to chassis hinge pin)
    for side, sx in [("L", -0.44), ("R", 0.44)]:
        add_cylinder(f"DumpBed_HingePin_{side}", 0.06, 0.22, 12, loc(sx, 3.25, 1.02), mats["chrome"], parent=bed_pivot, rotation=(0, math.radians(90), 0))

    # Upper hydraulic mount bracket (target for hydraulic piston)
    hyd_top_target = make_empty("Hyd_Top_Target", loc(0.0, 0.95, 1.06), parent=bed_pivot)
    add_box("DumpBed_HydBracket", (0.34, 0.26, 0.18), loc(0.0, 0.95, 1.04), mats["chassis"], parent=bed_pivot, bevel_width=0.01)

    # Articulated Tailgate (hinged at top rear of dump bed)
    tg_hinge_world = Vector((0.0, 3.46, 2.16))
    tg_pivot = make_empty("Tailgate_Pivot", loc(*tg_hinge_world), parent=bed_pivot)

    def tloc(wx, wy, wz):
        return (wx - tg_hinge_world.x, wy - tg_hinge_world.y, wz - tg_hinge_world.z)

    add_box("Tailgate_Panel", (2.14, 0.12, 1.04), tloc(0, 3.46, 1.64), mats["yellow"], parent=tg_pivot, bevel_width=0.015)
    for i, tx in enumerate([-0.68, 0.0, 0.68]):
        add_box(f"Tailgate_Rib_{i}", (0.12, 0.07, 0.96), tloc(tx, 3.52, 1.64), mats["yellow_dark"], parent=tg_pivot, bevel_width=0.008)
    for side, sx in [("L", -1.04), ("R", 1.04)]:
        add_cylinder(f"Tailgate_Hinge_{side}", 0.05, 0.16, 10, tloc(sx, 3.46, 2.16), mats["chrome"], parent=tg_pivot, rotation=(0, math.radians(90), 0))

    return bed_pivot, tg_pivot, hyd_top_target


def build_hydraulics(root, hyd_top_target, mats):
    # Base trunnion mount on chassis
    hyd_base_pos = Vector((0.0, -0.05, 0.72))
    hyd_base = make_empty("Hyd_Base_Pivot", hyd_base_pos, parent=root)
    add_cylinder("Hyd_TrunnionPin", 0.06, 0.42, 12, (0, 0, 0), mats["chrome"], parent=hyd_base, rotation=(0, math.radians(90), 0))

    # Aim base pivot +Z toward hyd_top_target
    track = hyd_base.constraints.new(type='TRACK_TO')
    track.target = hyd_top_target
    track.track_axis = 'TRACK_Z'
    track.up_axis = 'UP_X'

    # Outer barrel attached to base pivot (1.05m long)
    add_cylinder("Hyd_Barrel", 0.115, 1.05, 16, (0, 0, 0.525), mats["chassis"], parent=hyd_base, bevel_width=0.008)

    # Upper telescopic rod attached to hyd_top_target, tracking back to hyd_base
    hyd_rod_pivot = make_empty("Hyd_Rod_Pivot", (0, 0, 0), parent=hyd_top_target)
    rod_track = hyd_rod_pivot.constraints.new(type='TRACK_TO')
    rod_track.target = hyd_base
    rod_track.track_axis = 'TRACK_Z'
    rod_track.up_axis = 'UP_X'

    # Overlapping telescopic chrome stages: no gap at 45 deg, no bottom protrusion at 0 deg
    add_cylinder("Hyd_Stage1_Chrome", 0.088, 1.02, 16, (0, 0, 0.51), mats["chrome"], parent=hyd_rod_pivot, bevel_width=0.006)
    add_cylinder("Hyd_Stage2_Chrome", 0.068, 1.68, 16, (0, 0, 0.84), mats["chrome"], parent=hyd_rod_pivot, bevel_width=0.005)


def apply_modifiers_and_uv(root):
    bpy.ops.object.select_all(action='DESELECT')
    mesh_objs = [o for o in bpy.data.objects if o.type == 'MESH']
    for obj in mesh_objs:
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        # Apply bevel modifiers cleanly
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        # Smart UV Project
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.02)
        bpy.ops.object.mode_set(mode='OBJECT')
        obj.select_set(False)


def count_tris(objs):
    total = 0
    for o in objs:
        if o.type == 'MESH':
            for p in o.data.polygons:
                total += max(1, len(p.vertices) - 2)
    return total


def create_lods_and_export(root):
    # Count LOD0 tris
    all_meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    lod0_tris = count_tris(all_meshes)
    print(f"[DumpTruck] LOD0 Triangle Count: {lod0_tris}")

    # Export LOD0 FBX & GLB
    fbx_lod0 = os.path.join(UNITY_MODEL_DIR, "DumpTruck_LOD0.fbx")
    glb_lod0 = os.path.join(UNITY_MODEL_DIR, "DumpTruck_LOD0.glb")
    bpy.ops.export_scene.fbx(
        filepath=fbx_lod0,
        use_selection=False,
        apply_scale_options='FBX_SCALE_ALL',
        axis_forward='-Y',
        axis_up='Z',
        bake_anim=False,
        mesh_smooth_type='FACE',
    )
    bpy.ops.export_scene.gltf(filepath=glb_lod0, export_format='GLB')

    # Generate LOD1 (~50%) and LOD2 (~25%) via Decimate on a temporary pass
    for lod_name, ratio in [("LOD1", 0.50), ("LOD2", 0.25)]:
        for o in all_meshes:
            dec = o.modifiers.new(name="LOD_Decimate", type='DECIMATE')
            dec.ratio = ratio
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier="LOD_Decimate")
        tris = count_tris(all_meshes)
        print(f"[DumpTruck] {lod_name} Triangle Count: {tris}")
        bpy.ops.export_scene.fbx(
            filepath=os.path.join(UNITY_MODEL_DIR, f"DumpTruck_{lod_name}.fbx"),
            use_selection=False,
            apply_scale_options='FBX_SCALE_ALL',
            axis_forward='-Y',
            axis_up='Z',
            bake_anim=False,
        )


def setup_render_studio():
    scene = bpy.context.scene
    # Use EEVEE Next or EEVEE depending on Blender 5.2 build
    for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try:
            scene.render.engine = eng
            break
        except Exception:
            continue
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = 'PNG'

    # Studio ground plane
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0, 0, 0))
    ground = bpy.context.active_object
    ground.name = "Studio_Ground"
    gmat = make_material("M_StudioGround", (0.22, 0.23, 0.25), metallic=0.0, roughness=0.85)
    ground.data.materials.append(gmat)

    # World sky lighting
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.55, 0.65, 0.78, 1.0)
    bg.inputs["Strength"].default_value = 0.9

    # Sun light
    sun_data = bpy.data.lights.new(name="Sun", type='SUN')
    sun_data.energy = 3.2
    sun_obj = bpy.data.objects.new(name="Sun", object_data=sun_data)
    bpy.context.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(48), math.radians(18), math.radians(-35))

    # Camera
    cam_data = bpy.data.cameras.new(name="RenderCam")
    cam = bpy.data.objects.new(name="RenderCam", object_data=cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    return scene, cam, ground, sun_obj


def aim_camera(cam, location, target=(0, 0, 1.35)):
    cam.location = location
    direction = Vector(target) - Vector(location)
    cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()


def render_verification_views(scene, cam, bed_pivot, tg_pivot):
    # 1. Flat 0 deg - 3/4 Front-Right (full truck framing)
    bed_pivot.rotation_euler = (0, 0, 0)
    tg_pivot.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    aim_camera(cam, (8.2, -7.8, 3.4), (0.0, 0.0, 1.35))
    scene.render.filepath = os.path.join(RENDER_DIR, "01_flat_front_3quarter.png")
    bpy.ops.render.render(write_still=True)

    # 2. Tipped 45 deg + Tailgate open 35 deg - 3/4 Rear-Left (full truck framing)
    bed_pivot.rotation_euler = (math.radians(-45), 0, 0)
    tg_pivot.rotation_euler = (math.radians(35), 0, 0)
    bpy.context.view_layer.update()
    aim_camera(cam, (-8.4, 7.6, 3.8), (0.0, 0.5, 1.85))
    scene.render.filepath = os.path.join(RENDER_DIR, "02_tipped_rear_3quarter.png")
    bpy.ops.render.render(write_still=True)

    # 3. Tipped 45 deg - Side Profile (verify hydraulic cylinder & pivot alignment)
    aim_camera(cam, (8.8, 0.4, 2.3), (0.0, 0.4, 1.75))
    scene.render.filepath = os.path.join(RENDER_DIR, "03_tipped_side_hydraulics.png")
    bpy.ops.render.render(write_still=True)

    # Reset to 0 deg before saving .blend / exporting
    bed_pivot.rotation_euler = (0, 0, 0)
    tg_pivot.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()


def main():
    clear_scene()
    mats = create_materials()
    root = make_empty("DumpTruck_Root", (0, 0, 0))

    build_chassis(root, mats)
    build_cabin(root, mats)
    build_wheels(root, mats)
    bed_pivot, tg_pivot, hyd_top_target = build_dump_bed_and_tailgate(root, mats)
    build_hydraulics(root, hyd_top_target, mats)

    apply_modifiers_and_uv(root)

    # Save master .blend
    blend_path = os.path.join(OUT_DIR, "DumpTruck_Prototype.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    # Render verification views (with temporary studio objects, removed before export)
    scene, cam, ground, sun = setup_render_studio()
    render_verification_views(scene, cam, bed_pivot, tg_pivot)
    for studio_obj in (cam, ground, sun):
        bpy.data.objects.remove(studio_obj, do_unlink=True)

    # Export LOD0, LOD1, LOD2
    create_lods_and_export(root)
    print("[DumpTruck] Build, renders, and LOD exports completed successfully.")


if __name__ == "__main__":
    main()
