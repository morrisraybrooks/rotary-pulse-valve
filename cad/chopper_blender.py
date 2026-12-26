"""Rotary pulse valve - chopper assembly, for Blender.

Open Blender, go to the Scripting workspace, open this file, press Run.
Change the numbers in PARAMS and run it again; it clears its own objects
first, so you can iterate without tidying up.

Units are millimetres. The scene is set to millimetres so exported STL
lands at the right size in a slicer.

Flow path:

    tank -> port plate port -> (disc hole aligned) -> plenum -> cup
                                                        |
                                                        +-> bleed -> atmosphere

The disc seals against the port plate FACE. Vacuum in the plenum pulls the
disc onto the plate, so the pressure difference provides its own seal
force - which is why the shaft hole is a slip fit with axial float rather
than a rigid clamp.

US 4,881,574 (expired) seals on the disc PERIPHERY, with the holes inboard
of a continuous outer edge. That is kept here: the script refuses to build
a disc whose holes break the rim.

Print the disc and the port plate with their MATING FACES DOWN on the bed.
A smooth bed face seals far better than a printed top surface, and that
joint is the entire mechanism.
"""

import bpy
import bmesh
import math

PARAMS = {
    # Chopper disc
    "holes": 6,            # pulses per revolution
    "hole_d": 3.0,
    "hole_r": 14.0,        # hole circle radius
    "disc_d": 40.0,
    "disc_t": 2.0,
    "shaft_d": 2.05,       # slip fit on a 2 mm motor shaft

    # Port plate
    "plate_t": 4.0,
    "plate_d": 56.0,
    "port_d": 3.0,         # match hole_d
    "tank_barb_d": 6.0,
    "bolt_r": 24.0,
    "bolt_d": 3.2,         # M3 clearance

    # Plenum - every cm3 here costs amplitude, keep it mean
    "plenum_depth": 3.0,
    "plenum_d": 34.0,
    "cup_barb_d": 6.0,
    "bleed_d": 0.8,        # swap to tune mean pressure

    # Motor mount
    "motor_d": 24.2,       # N20-class can
    "mount_t": 4.0,

    "segments": 64,
}

COLLECTION = "chopper"


def _clear():
    """Remove anything this script made last time."""
    col = bpy.data.collections.get(COLLECTION)
    if col:
        for ob in list(col.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(col)
    col = bpy.data.collections.new(COLLECTION)
    bpy.context.scene.collection.children.link(col)
    return col


def _cyl(name, d, h, loc=(0, 0, 0), rot=(0, 0, 0), seg=64):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=seg, radius=d / 2.0, depth=h, location=loc, rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _boolean(target, cutter, op="DIFFERENCE"):
    m = target.modifiers.new(name="bool", type="BOOLEAN")
    m.operation = op
    m.object = cutter
    m.solver = "EXACT"
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def build_disc(p, col):
    t, seg = p["disc_t"], p["segments"]
    body = _cyl("disc", p["disc_d"], t, loc=(0, 0, t / 2), seg=seg)
    _boolean(body, _cyl("c", p["shaft_d"], t * 3, loc=(0, 0, t / 2), seg=seg))
    for i in range(p["holes"]):
        a = 2 * math.pi * i / p["holes"]
        x, y = p["hole_r"] * math.cos(a), p["hole_r"] * math.sin(a)
        _boolean(body, _cyl("c", p["hole_d"], t * 3, loc=(x, y, t / 2), seg=seg))
    return body


def build_port_plate(p, col):
    t, seg = p["plate_t"], p["segments"]
    body = _cyl("port_plate", p["plate_d"], t, loc=(0, 0, t / 2), seg=seg)
    # the one stationary port the disc holes sweep past
    _boolean(body, _cyl("c", p["port_d"], t * 3,
                        loc=(p["hole_r"], 0, t / 2), seg=seg))
    # tank fitting, counterbored from the back
    _boolean(body, _cyl("c", p["tank_barb_d"], t - 1.2,
                        loc=(p["hole_r"], 0, t - (t - 1.2) / 2 + 0.001), seg=seg))
    _boolean(body, _cyl("c", p["shaft_d"] + 2.0, t * 3, loc=(0, 0, t / 2), seg=seg))
    for i in range(4):
        a = math.pi / 2 * i
        x, y = p["bolt_r"] * math.cos(a), p["bolt_r"] * math.sin(a)
        _boolean(body, _cyl("c", p["bolt_d"], t * 3, loc=(x, y, t / 2), seg=seg))
    return body


def build_plenum(p, col):
    floor = 2.0
    h = p["plenum_depth"] + floor
    seg = p["segments"]
    body = _cyl("plenum", p["plate_d"], h, loc=(0, 0, h / 2), seg=seg)
    # the cavity the aligned disc hole dumps into
    _boolean(body, _cyl("c", p["plenum_d"], p["plenum_depth"] + 1,
                        loc=(0, 0, floor + (p["plenum_depth"] + 1) / 2), seg=seg))
    mid = floor + p["plenum_depth"] / 2
    # cup port, out the side
    _boolean(body, _cyl("c", p["cup_barb_d"], p["plate_d"] + 2,
                        loc=(0, 0, mid), rot=(0, math.pi / 2, 0), seg=seg))
    # bleed to atmosphere - this is the return stroke
    _boolean(body, _cyl("c", p["bleed_d"], p["plate_d"] + 2,
                        loc=(0, 0, mid), rot=(math.pi / 2, 0, 0), seg=seg))
    for i in range(4):
        a = math.pi / 2 * i
        x, y = p["bolt_r"] * math.cos(a), p["bolt_r"] * math.sin(a)
        _boolean(body, _cyl("c", p["bolt_d"], h * 3, loc=(x, y, h / 2), seg=seg))
    return body


def build_motor_mount(p, col):
    t, seg = p["mount_t"], p["segments"]
    body = _cyl("motor_mount", p["plate_d"], t, loc=(0, 0, t / 2), seg=seg)
    _boolean(body, _cyl("c", p["motor_d"], t * 3, loc=(0, 0, t / 2), seg=seg))
    for i in range(4):
        a = math.pi / 2 * i
        x, y = p["bolt_r"] * math.cos(a), p["bolt_r"] * math.sin(a)
        _boolean(body, _cyl("c", p["bolt_d"], t * 3, loc=(x, y, t / 2), seg=seg))
    return body


def check(p):
    """Refuse geometry that would break the seal or the print."""
    problems = []
    rim = p["disc_d"] / 2 - (p["hole_r"] + p["hole_d"] / 2)
    if rim < 2.0:
        problems.append(
            f"peripheral seal margin is {rim:.1f} mm; the holes break the rim "
            f"the disc seals on (want >= 2 mm)")
    gap = 2 * math.pi * p["hole_r"] / p["holes"] - p["hole_d"]
    if gap < p["hole_d"]:
        problems.append(
            f"only {gap:.1f} mm of land between holes against a {p['hole_d']} mm "
            f"hole; the port is never fully shut, so the cup sees a steady "
            f"draw instead of a pulse")
    if p["bleed_d"] >= p["hole_d"]:
        problems.append(
            f"bleed ({p['bleed_d']} mm) is not smaller than the chopper hole "
            f"({p['hole_d']} mm); the plenum will never reach vacuum")
    return problems


def report(p):
    vol = math.pi * (p["plenum_d"] / 2) ** 2 * p["plenum_depth"] / 1000.0
    rim = p["disc_d"] / 2 - (p["hole_r"] + p["hole_d"] / 2)
    gap = 2 * math.pi * p["hole_r"] / p["holes"] - p["hole_d"]
    print("--- chopper ---")
    print(f"  holes                 {p['holes']}")
    print(f"  peripheral seal rim   {rim:.1f} mm")
    print(f"  land between holes    {gap:.1f} mm")
    print(f"  plenum volume         {vol:.2f} cm3")
    for rpm in (500, 1000, 3000, 6000, 10000):
        print(f"  {rpm:6d} RPM           {p['holes'] * rpm / 60:7.0f} Hz")


def main():
    p = PARAMS
    problems = check(p)
    report(p)
    if problems:
        for s in problems:
            print("REFUSED: " + s)
        raise ValueError("geometry rejected; fix PARAMS and run again")

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001
    scene.unit_settings.length_unit = "MILLIMETERS"

    col = _clear()
    parts = [
        (build_disc(p, col), (0, 0)),
        (build_port_plate(p, col), (70, 0)),
        (build_plenum(p, col), (0, 70)),
        (build_motor_mount(p, col), (70, 70)),
    ]
    for ob, (x, y) in parts:
        ob.location.x += x
        ob.location.y += y
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        col.objects.link(ob)
    print(f"built {len(parts)} parts into collection '{COLLECTION}'")


if __name__ == "__main__":
    main()
