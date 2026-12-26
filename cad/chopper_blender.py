"""Rotary pulse valve - full assembly, for Blender.

Open Blender, go to the Scripting workspace, open this file, press Run.
Change PARAMS or MODE and run again; it clears its own objects first, so
you can iterate without tidying up.

Units are millimetres. The scene is set to millimetres so an STL export
lands at the right size in a slicer.

    MODE = "print"      parts laid flat, mating faces down, ready to slice
    MODE = "assembly"   stacked as built, with motor and hoses for reference

STACK, tank to body:

    tank hose -> port_plate -> [disc] -> plenum -> cup hose
                                           |
                                           +-> bleed insert -> atmosphere
                                           |
                                        shaft bore -> motor_mount -> motor

The disc seals against the port plate FACE. Vacuum in the plenum pulls the
disc onto the plate, so the pressure difference provides its own seal
force. That is why the disc's shaft hole is a slip fit with axial float
and not a rigid clamp: let it float and it seals itself.

US 4,881,574 (expired) seals on the disc PERIPHERY, with the holes inboard
of a continuous rim. Kept here, and the script refuses to build a disc
that breaks it.

THE SHAFT BORE IS A LEAK. The motor shaft passes through the plenum's back
wall, so that clearance bleeds plenum to atmosphere alongside the
calibrated bleed orifice. An O-ring groove is modelled for it. Whatever
leaks there ADDS to the bleed, so the real bleed is not the number
stamped on the insert until it has been measured.

Print the disc and the port plate with their MATING FACES DOWN on the bed.
A smooth bed face seals far better than a printed top surface, and that
joint is the entire mechanism.
"""

import bpy
import math

MODE = "assembly"          # "print" or "assembly"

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
    "bolt_r": 24.0,
    "bolt_d": 3.2,         # M3 clearance

    # Plenum - every cm3 here costs amplitude, keep it mean
    "plenum_depth": 3.0,
    "plenum_d": 34.0,
    "plenum_floor": 3.0,   # back wall, carries the shaft bore
    "bleed_boss_d": 10.0,  # socket the bleed insert pushes into
    "bleed_socket_d": 6.0,

    # Hose barbs - for 6 mm ID silicone
    "barb_id": 4.0,        # through-bore
    "barb_od": 6.4,        # ridge diameter
    "barb_len": 12.0,

    # Bleed inserts - print one of each and swap them
    "bleed_sizes": [0.5, 0.8, 1.2, 1.6],

    # Motor (reference geometry, not printed)
    "motor_d": 24.2,
    "motor_len": 30.0,
    "motor_shaft_d": 2.0,
    "motor_shaft_len": 10.0,   # PROCUREMENT SPEC - see check()

    # Motor mount
    "mount_t": 4.0,
    "standoff_d": 7.0,

    # Bracket - bolts the stack to a panel
    "bracket_t": 4.0,
    "bracket_w": 70.0,
    "bracket_h": 46.0,

    "shaft_pocket_depth": 2.5,  # blind, takes the shaft tip
    "oring_w": 1.2,        # shaft seal cord thickness
    "segments": 64,
}

COLLECTION = "chopper"

# ---------------------------------------------------------------- helpers


def _clear():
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
        vertices=seg, radius=max(d, 0.01) / 2.0, depth=h,
        location=loc, rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _cone(name, d1, d2, h, loc=(0, 0, 0), rot=(0, 0, 0), seg=64):
    bpy.ops.mesh.primitive_cone_add(
        vertices=seg, radius1=d1 / 2.0, radius2=d2 / 2.0, depth=h,
        location=loc, rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _box(name, x, y, z, loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (x, y, z)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.transform_apply(scale=True)
    return ob


def _bool(target, cutter, op="DIFFERENCE"):
    m = target.modifiers.new(name="b", type="BOOLEAN")
    m.operation = op
    m.object = cutter
    m.solver = "EXACT"
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def _world_bbox(ob):
    """Measured extent, after every boolean and every move.

    Placing reference parts by re-deriving the arithmetic that placed the
    real ones put the cup hose 2.2 mm off its barb, then 4 mm short of it.
    Measuring the geometry cannot drift from the geometry.
    """
    import mathutils
    cs = [ob.matrix_world @ mathutils.Vector(c) for c in ob.bound_box]
    return (min(c.x for c in cs), max(c.x for c in cs),
            min(c.y for c in cs), max(c.y for c in cs),
            min(c.z for c in cs), max(c.z for c in cs))


def _bolts(body, p, h, zc):
    for i in range(4):
        a = math.pi / 2 * i
        x, y = p["bolt_r"] * math.cos(a), p["bolt_r"] * math.sin(a)
        _bool(body, _cyl("c", p["bolt_d"], h * 3, loc=(x, y, zc),
                         seg=p["segments"]))


def _barb(name, p, seg):
    """A stepped hose barb, pointing +Z from z=0, with a through bore."""
    L, od, rt = p["barb_len"], p["barb_od"], p["barb_od"] - 1.2
    body = _cyl(name, rt, L, loc=(0, 0, L / 2), seg=seg)
    n = 3
    for i in range(n):
        z = L * (i + 0.45) / n
        ridge = _cone("r", od, rt, L / (n * 2.2), loc=(0, 0, z), seg=seg)
        m = body.modifiers.new(name="u", type="BOOLEAN")
        m.operation, m.object, m.solver = "UNION", ridge, "EXACT"
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.modifier_apply(modifier=m.name)
        bpy.data.objects.remove(ridge, do_unlink=True)
    _bool(body, _cyl("c", p["barb_id"], L * 3, loc=(0, 0, L / 2), seg=seg))
    return body

# ------------------------------------------------------------------ parts


def build_disc(p):
    t, seg = p["disc_t"], p["segments"]
    body = _cyl("disc", p["disc_d"], t, loc=(0, 0, t / 2), seg=seg)
    _bool(body, _cyl("c", p["shaft_d"], t * 3, loc=(0, 0, t / 2), seg=seg))
    for i in range(p["holes"]):
        a = 2 * math.pi * i / p["holes"]
        _bool(body, _cyl("c", p["hole_d"], t * 3,
                         loc=(p["hole_r"] * math.cos(a),
                              p["hole_r"] * math.sin(a), t / 2), seg=seg))
    return body


def build_port_plate(p):
    """Tank side. Sealing face is z=0; barb stands off the back."""
    t, seg = p["plate_t"], p["segments"]
    body = _cyl("port_plate", p["plate_d"], t, loc=(0, 0, t / 2), seg=seg)
    barb = _barb("pp_barb", p, seg)
    barb.location = (p["hole_r"], 0, t)
    m = body.modifiers.new(name="u", type="BOOLEAN")
    m.operation, m.object, m.solver = "UNION", barb, "EXACT"
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(barb, do_unlink=True)
    # the one stationary port the disc holes sweep past, bored right through
    _bool(body, _cyl("c", p["port_d"], (t + p["barb_len"]) * 3,
                     loc=(p["hole_r"], 0, t), seg=seg))
    # The shaft overshoots the disc, so the plate needs somewhere to put the
    # tip. A BLIND pocket, opening on the sealing face only: bored through,
    # it would vent the plenum to atmosphere straight up the shaft, which is
    # a leak nobody would see and the O-ring below could not help with.
    pocket = p["shaft_pocket_depth"]
    _bool(body, _cyl("c", p["shaft_d"] + 2.0, pocket,
                     loc=(0, 0, pocket / 2), seg=seg))
    _bolts(body, p, t, t / 2)
    return body


def build_plenum(p):
    """Disc cavity, cup barb, bleed socket, and the shaft bore."""
    fl, dep, seg = p["plenum_floor"], p["plenum_depth"], p["segments"]
    h = fl + dep
    body = _cyl("plenum", p["plate_d"], h, loc=(0, 0, h / 2), seg=seg)

    # bleed boss, standing proud so the insert has something to grip
    boss = _cyl("bb", p["bleed_boss_d"], 8.0,
                loc=(0, p["plate_d"] / 2 - 2, fl + dep / 2),
                rot=(math.pi / 2, 0, 0), seg=seg)
    m = body.modifiers.new(name="u", type="BOOLEAN")
    m.operation, m.object, m.solver = "UNION", boss, "EXACT"
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(boss, do_unlink=True)

    # cup barb, out the side
    barb = _barb("pl_barb", p, seg)
    barb.location = (p["plate_d"] / 2 - 2, 0, fl + dep / 2)
    barb.rotation_euler = (0, math.pi / 2, 0)
    m = body.modifiers.new(name="u", type="BOOLEAN")
    m.operation, m.object, m.solver = "UNION", barb, "EXACT"
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(barb, do_unlink=True)

    # the cavity the aligned disc hole dumps into
    _bool(body, _cyl("c", p["plenum_d"], dep + 1,
                     loc=(0, 0, fl + (dep + 1) / 2), seg=seg))
    mid = fl + dep / 2
    # cup bore
    _bool(body, _cyl("c", p["barb_id"], (p["plate_d"] + p["barb_len"]) * 3,
                     loc=(0, 0, mid), rot=(0, math.pi / 2, 0), seg=seg))
    # bleed socket - the insert push-fits in here
    _bool(body, _cyl("c", p["bleed_socket_d"], 12.0,
                     loc=(0, p["plate_d"] / 2 + 1, mid),
                     rot=(math.pi / 2, 0, 0), seg=seg))
    # shaft bore through the back wall, with an O-ring groove
    _bool(body, _cyl("c", p["shaft_d"] + 0.3, fl * 3, loc=(0, 0, fl / 2), seg=seg))
    _bool(body, _cyl("c", p["shaft_d"] + 0.3 + p["oring_w"] * 2, p["oring_w"],
                     loc=(0, 0, fl - p["oring_w"]), seg=seg))
    _bolts(body, p, h, h / 2)
    return body


def build_bleed_inserts(p):
    """One push-fit insert per orifice size. Print the set, swap to tune."""
    seg, out = p["segments"], []
    for d in p["bleed_sizes"]:
        L = 10.0
        ob = _cyl(f"bleed_{str(d).replace('.', 'p')}",
                  p["bleed_socket_d"] - 0.15, L, loc=(0, 0, L / 2), seg=seg)
        # a grip flange so it can be pulled back out
        fl = _cyl("f", p["bleed_socket_d"] + 3.0, 2.0, loc=(0, 0, L - 1.0), seg=seg)
        m = ob.modifiers.new(name="u", type="BOOLEAN")
        m.operation, m.object, m.solver = "UNION", fl, "EXACT"
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier=m.name)
        bpy.data.objects.remove(fl, do_unlink=True)
        _bool(ob, _cyl("c", d, L * 3, loc=(0, 0, L / 2), seg=seg))
        out.append(ob)
    return out


def build_motor_mount(p):
    t, seg = p["mount_t"], p["segments"]
    body = _cyl("motor_mount", p["plate_d"], t, loc=(0, 0, t / 2), seg=seg)
    _bool(body, _cyl("c", p["motor_d"], t * 3, loc=(0, 0, t / 2), seg=seg))
    _bolts(body, p, t, t / 2)
    return body


def build_bracket(p):
    """Base plate. Joins the stack on the same four bolts, and the motor
    can hangs through its middle. Slots at the corners bolt it to a panel,
    so the whole valve can be shimmed square without redrilling.

    The first version was a side plate whose motor cradle sat at y=34 while
    the motor sat at y=0: it held nothing. Caught by looking at the render,
    not by the manifold check, because wrong-but-solid is still solid.
    """
    t, w, h, seg = p["bracket_t"], p["bracket_w"], p["bracket_h"], p["segments"]
    body = _box("bracket", w, h, t, loc=(0, 0, t / 2))
    # the motor can passes straight through
    _bool(body, _cyl("c", p["motor_d"] + 0.6, t * 3, loc=(0, 0, t / 2), seg=seg))
    # joins the stack on the same bolt circle
    _bolts(body, p, t, t / 2)
    # panel slots at the corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            _bool(body, _box("c", 11.0, p["bolt_d"], t * 3,
                             loc=(sx * (w / 2 - 8), sy * (h / 2 - 5), t / 2)))
    return body


def build_motor_ref(p):
    """Reference only - do not print. Shows the can and shaft."""
    seg = p["segments"]
    can = _cyl("motor_REF", p["motor_d"], p["motor_len"],
               loc=(0, 0, -p["motor_len"] / 2), seg=seg)
    sh = _cyl("shaft_REF", p["motor_shaft_d"], p["motor_shaft_len"],
              loc=(0, 0, p["motor_shaft_len"] / 2), seg=seg)
    return [can, sh]


def build_hose_refs(p, plate, plen, engage=6.0):
    """Reference only - shows where the tubes run and that they reach.

    Positions come from the MEASURED bounding boxes of the parts the hoses
    push onto, so they cannot drift from the barbs. `engage` is how far the
    tube swallows the barb.

    Hose length is not cosmetic. A quarter-wave resonance of 343/(4*L) sits
    inside the target band: 0.5 m peaks at 172 Hz. Keep it short, keep it
    fixed, and write its length on every measurement.
    """
    seg, L = p["segments"], 40.0
    bore = p["barb_od"] + 1.6
    pbb, lbb = _world_bbox(plate), _world_bbox(plen)
    # tank barb points +Z off the port plate
    tank = _cyl("hose_tank_REF", bore, L,
                loc=(p["hole_r"], 0, pbb[5] - engage + L / 2), seg=seg)
    # cup barb points +X off the plenum
    cz = (lbb[4] + lbb[5]) / 2
    cup = _cyl("hose_cup_REF", bore, L,
               loc=(lbb[1] - engage + L / 2, 0, cz),
               rot=(0, math.pi / 2, 0), seg=seg)
    return [tank, cup]


# ------------------------------------------------------------------ checks


def check(p):
    """Refuse geometry that would quietly not work."""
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
    if max(p["bleed_sizes"]) >= p["hole_d"]:
        problems.append(
            f"largest bleed ({max(p['bleed_sizes'])} mm) is not smaller than the "
            f"chopper hole ({p['hole_d']} mm); the plenum will never reach vacuum")
    if p["plenum_d"] < p["hole_r"] * 2 + p["hole_d"]:
        problems.append(
            f"plenum cavity ({p['plenum_d']} mm) does not reach the hole circle "
            f"({p['hole_r'] * 2 + p['hole_d']:.1f} mm needed); an aligned hole "
            f"would open onto solid wall")
    # How far the shaft must reach from the motor's face, with the can
    # recessed into the mount bore: across the plenum back wall, the disc
    # cavity, the running gap, and fully through the disc.
    reach = (p["plenum_floor"] + p["plenum_depth"] + 0.3 + p["disc_t"])
    if p["motor_shaft_len"] < reach:
        problems.append(
            f"motor shaft is {p['motor_shaft_len']} mm but must reach "
            f"{reach:.1f} mm to pass the plenum and engage the disc; with a "
            f"shorter shaft the motor cannot turn the chopper at all. This is "
            f"a motor you BUY, so it is a purchase spec, not a print setting")
    elif p["motor_shaft_len"] < reach + 1.0:
        problems.append(
            f"motor shaft is {p['motor_shaft_len']} mm against a {reach:.1f} mm "
            f"reach: under 1 mm of engagement in the disc. Specify a longer "
            f"shaft or a coupler")
    # `reach` already spans the disc, so the overshoot past the sealing
    # face is simply what is left. Adding disc_t again double-counted it
    # and refused a stack that was fine.
    over = p["motor_shaft_len"] - reach
    if over > p["shaft_pocket_depth"]:
        problems.append(
            f"the shaft overshoots the disc by {over:.1f} mm into a "
            f"{p['shaft_pocket_depth']} mm pocket; it will bottom out and lift "
            f"the disc off its seal")
    if p["shaft_pocket_depth"] > p["plate_t"] - 1.0:
        problems.append(
            f"shaft pocket {p['shaft_pocket_depth']} mm leaves under 1 mm in a "
            f"{p['plate_t']} mm plate; bored through it vents the plenum to "
            f"atmosphere up the shaft")
    if p["bleed_socket_d"] >= p["bleed_boss_d"] - 1.5:
        problems.append(
            f"bleed socket ({p['bleed_socket_d']} mm) leaves under 0.75 mm of "
            f"wall in a {p['bleed_boss_d']} mm boss; it will split")
    if p["disc_d"] >= p["plenum_d"] + 2 and p["plenum_d"] < p["disc_d"]:
        pass  # disc overhangs the cavity by design - that is the seal land
    return problems


def report(p):
    vol = math.pi * (p["plenum_d"] / 2) ** 2 * p["plenum_depth"] / 1000.0
    rim = p["disc_d"] / 2 - (p["hole_r"] + p["hole_d"] / 2)
    gap = 2 * math.pi * p["hole_r"] / p["holes"] - p["hole_d"]
    print("--- chopper ---")
    print(f"  mode                  {MODE}")
    print(f"  holes                 {p['holes']}")
    print(f"  peripheral seal rim   {rim:.1f} mm")
    print(f"  land between holes    {gap:.1f} mm")
    print(f"  plenum volume         {vol:.2f} cm3")
    print(f"  bleed inserts         {p['bleed_sizes']} mm")
    for rpm in (500, 1000, 3000, 6000, 10000):
        print(f"  {rpm:6d} RPM           {p['holes'] * rpm / 60:7.0f} Hz")
    reach = p["plenum_floor"] + p["plenum_depth"] + 0.3 + p["disc_t"]
    print(f"  motor shaft needed    {reach:.1f} mm min, "
          f"{p['motor_shaft_len']:.1f} mm specified")
    for L in (0.25, 0.5, 1.0):
        print(f"  hose {L:4.2f} m resonance  {343 / (4 * L):7.0f} Hz  <- keep clear")

# -------------------------------------------------------------------- main


def main():
    p = PARAMS
    problems = check(p)
    report(p)
    if problems:
        for s in problems:
            print("REFUSED: " + s)
        raise ValueError("geometry rejected; fix PARAMS and run again")

    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 0.001
    sc.unit_settings.length_unit = "MILLIMETERS"

    col = _clear()
    made = []

    disc = build_disc(p)
    plate = build_port_plate(p)
    plen = build_plenum(p)
    mount = build_motor_mount(p)
    brack = build_bracket(p)
    inserts = build_bleed_inserts(p)

    if MODE == "print":
        layout = [(disc, (0, 0, 0)), (plate, (70, 0, 0)),
                  (plen, (0, 70, 0)), (mount, (70, 70, 0)),
                  (brack, (-80, 0, 0))]
        for i, ob in enumerate(inserts):
            layout.append((ob, (-80 + i * 16, 70, 0)))
        for ob, (x, y, z) in layout:
            ob.location += __import__("mathutils").Vector((x, y, z))
            made.append(ob)
    else:
        # Stacked as built. Tank at the top, body at the bottom.
        # port_plate sealing face at z=0, disc just under it, plenum below.
        import mathutils
        plate.location += mathutils.Vector((0, 0, 0))
        disc.location += mathutils.Vector((0, 0, -p["disc_t"] - 0.1))
        plen.location += mathutils.Vector(
            (0, 0, -p["disc_t"] - 0.2 - (p["plenum_floor"] + p["plenum_depth"])))
        zmount = (-p["disc_t"] - 0.3
                  - (p["plenum_floor"] + p["plenum_depth"]) - p["mount_t"])
        mount.location += mathutils.Vector((0, 0, zmount))
        zbrack = zmount - p["bracket_t"]
        brack.location += mathutils.Vector((0, 0, zbrack))
        made += [plate, disc, plen, mount, brack]
        for i, ob in enumerate(inserts):
            ob.location += mathutils.Vector(
                (-70 + i * 16, p["plate_d"] / 2 + 20, 0))
            made.append(ob)
        # The can slides UP into the mount's bore rather than hanging off
        # its underside. That is 4 mm less for the shaft to cross, which is
        # the difference between needing a special motor and not.
        for ob in build_motor_ref(p):
            ob.location += mathutils.Vector((0, 0, zmount + p["mount_t"]))
            made.append(ob)
        # Measured from the placed parts, so the tubes meet the barbs.
        made += build_hose_refs(p, plate, plen)

    for ob in made:
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        col.objects.link(ob)
    printed = [o for o in made if not o.name.endswith("_REF")]
    print(f"built {len(made)} objects ({len(printed)} printable) "
          f"into collection '{COLLECTION}'")


if __name__ == "__main__":
    main()
