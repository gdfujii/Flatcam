"""
Ultra Fine Sharpie holder for the front center of the spindle housing: an arm from the
two screw slots in its side, along the side and across the front. Run with FreeCAD's Python:
    "%LOCALAPPDATA%\\Programs\\FreeCAD 1.1\\bin\\python.exe" pen_holder.py

mm. x: from the screws towards the front of the housing; y: out from its side
wall (y = 0); z: up, 0 midway between the screws. Turned upside down it fits
the other side, with the tube reaching down instead of up.
"""
import math, os
import FreeCAD, Part, MeshPart
from FreeCAD import Vector as V

BORES = [10.6, 11.0, 11.5]   # Pen barrel + about 0.4 (Ultra Fine Sharpie: 11.1 at most)
SCREW_SPACING = 10.0         # Slot to slot, measured on the photo
SCREW_HOLE = 3.4             # M3
HOLE_PLAY = 0.8              # Holes this much taller, for the photo's error
WALL = 3.0                   # Around the pen
TUBE = 40.0                  # Height of the guide tube
FLAT = 10.0                  # Half height of the arm: the wall is flat for 10.5
TAB = 2.0                    # Thickness under the screw heads
BACK = 4.5                   # Tab behind the screws
ARM = 4.5                    # Thickness of the arm
ARM_START = 7.0              # Thicker from here on: clear of screw heads and driver
STANDOFF = 0.5               # Arm off the side of the housing, past the foot, so it can't rock
FOOT = 16.0                  # Rests on the side of the housing up to here
RIM = 3.4                    # Screws to the back edge of the housing
HOUSING_DEPTH = 61.0         # Back edge to front face, measured
HOUSING_WIDTH = 70.0         # Outside, measured
TAPER_LENGTH = 16.0          # The sides taper in over this much before the front face
TAPER_ANGLE = 25.0           # From the side wall
TAPER_GAP = 1.0              # Arm off the tapered part
FRONT_GAP = 2.4
FRONT = HOUSING_DEPTH - RIM + FRONT_GAP   # Screws to the back of the arm across the front
COLLAR_H, COLLAR_GAP = 10.0, 4.0
COLLAR_TIGHTER = 0.4         # Than the tube: the barrel tapers, and the collar has to grip it


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def prism(points, direction):
    return Part.Face(Part.makePolygon([V(*p) for p in points + points[:1]])).extrude(V(*direction))


def bore_cut(bore, x, y, z0, z1, chamfer):
    """The pen's hole, with a lead-in at both ends."""
    r = bore / 2
    cut = Part.makeCylinder(r, z1 - z0, V(x, y, z0))
    cut = cut.fuse(Part.makeCone(r + chamfer, r, chamfer, V(x, y, z0)))
    return cut.fuse(Part.makeCone(r, r + chamfer, chamfer, V(x, y, z1 - chamfer)))


def pen_axis(bore):
    return FRONT + bore / 2 + WALL, -HOUSING_WIDTH / 2


def taper(off):
    """(point, direction) of the line ``off`` outside the tapered part of the side."""
    a = math.radians(TAPER_ANGLE)
    start = HOUSING_DEPTH - RIM - TAPER_LENGTH
    return (start + off * math.sin(a), off * math.cos(a)), (math.cos(a), -math.sin(a))


def taper_at(off, x=None, y=None):
    """Where that line has the given x or y."""
    (px, py), (dx, dy) = taper(off)
    t = (x - px) / dx if x is not None else (y - py) / dy
    return px + t * dx, py + t * dy


def holder(bore):
    r = bore / 2 + WALL
    tx, ty = pen_axis(bore)
    bottom, top = -FLAT, TUBE - FLAT   # Everything stands on one level, to print without support
    outside = STANDOFF + ARM
    # Bends of the inside and outside of the arm: into the taper, then across the front
    in1, in2 = taper_at(TAPER_GAP, y=STANDOFF), taper_at(TAPER_GAP, x=FRONT)
    out1, out2 = taper_at(TAPER_GAP + ARM, y=outside), taper_at(TAPER_GAP + ARM, x=FRONT + ARM)
    _, (dx, dy) = taper(0)
    c, brace = 4.0, 1.5      # Outside corner cut off, inside corner filled
    # Seen from above: tab, foot, along the side, along its taper, across the front
    outline = [(-BACK, 0), (-BACK, TAB), (ARM_START, TAB), (ARM_START + outside - TAB, outside),
               out1, (out2[0] - c * dx, out2[1] - c * dy), (out2[0], out2[1] - c), (FRONT + ARM, ty),
               (FRONT, ty), (in2[0], in2[1] - brace), (in2[0] - brace * dx, in2[1] - brace * dy), in1,
               (FOOT + STANDOFF, STANDOFF), (FOOT, 0)]
    arm = prism([(x, y, bottom) for x, y in outline], (0, 0, 2 * FLAT))
    tube = Part.makeCylinder(r, TUBE, V(tx, ty, bottom))
    web = box(FRONT, tx, ty - r * 0.8, ty + r * 0.8, bottom, FLAT)
    solid = arm.fuse([tube, web])
    # Plain holes, no recess for the heads
    for z in (-SCREW_SPACING / 2, SCREW_SPACING / 2):
        half, sr = HOLE_PLAY / 2, SCREW_HOLE / 2
        for dz in (-half, half):
            solid = solid.cut(Part.makeCylinder(sr, 20, V(0, -5, z + dz), V(0, 1, 0)))
        solid = solid.cut(box(-sr, sr, -5, 15, z - half, z + half))
    return solid.cut(bore_cut(bore, tx, ty, bottom, top, 1.0)).removeSplitter()


def collar(bore):
    """Split ring, closed on the pen by an M3 screw and nut."""
    r = bore / 2 + WALL
    ear, reach = 5.5, r + 7.5
    ring = Part.makeCylinder(r, COLLAR_H).fuse(
        box(0, reach, -COLLAR_GAP / 2 - ear, COLLAR_GAP / 2 + ear, 0, COLLAR_H))
    ring = ring.cut(bore_cut(bore, 0, 0, 0, COLLAR_H, 0.6))
    ring = ring.cut(box(0, reach + 1, -COLLAR_GAP / 2, COLLAR_GAP / 2, -1, COLLAR_H + 1))
    sx, sz = r + 3.6, COLLAR_H / 2
    ring = ring.cut(Part.makeCylinder(1.7, 40, V(sx, -20, sz), V(0, 1, 0)))
    ny, nr = COLLAR_GAP / 2 + ear - 2.6, 5.8 / 2 / math.cos(math.radians(30))
    nut = [(sx + nr * math.cos(math.radians(a)), ny, sz + nr * math.sin(math.radians(a)))
           for a in range(30, 390, 60)]
    return ring.cut(prism(nut, (0, 10, 0))).removeSplitter()


def check(bore, body, ring):
    """Fails if anything is in the way of anything else."""
    def overlap(a, b):
        return a.common(b).Volume
    for shape in (body, ring):
        assert shape.isValid() and len(shape.Solids) == 1 and shape.isClosed()
    tx, ty = pen_axis(bore)
    # The housing, its sides tapering to the front, and flaring above and below the flat part
    front = HOUSING_DEPTH - RIM
    e = FLAT + 0.5
    start, end = taper_at(0, y=0), taper_at(0, x=front)
    housing = prism([(-RIM, 0, -40), start + (-40,), end + (-40,), (front, -HOUSING_WIDTH - end[1], -40),
                     (start[0], -HOUSING_WIDTH, -40), (-RIM, -HOUSING_WIDTH, -40)], (0, 0, 90))
    for s in (1, -1):
        housing = housing.fuse(prism([(-RIM, 0, s * e), (-RIM, 1.5, s * 20), (-RIM, 0, s * 20)],
                                     (start[0] + RIM, 0, 0)))
    assert overlap(body, housing) < 1e-6, "touches the housing"
    gap = body.distToShape(housing.common(box(FOOT + 1, 100, -100, 10, -FLAT, FLAT)))[0]
    assert gap > 0.4, "arm too close to the housing: %.2f" % gap
    pen = Part.makeCylinder(bore / 2 - 0.05, 120, V(tx, ty, -60))
    assert overlap(body, pen) < 1e-6, "pen does not pass"
    for z in (-SCREW_SPACING / 2, SCREW_SPACING / 2):
        driver = Part.makeCylinder(3.5, 100, V(0, TAB, z), V(0, 1, 0))  # And a washer
        assert overlap(body, driver) < 1e-6, "no room for the screwdriver"
        # Flat all round under the washer, but for the hole
        under = Part.makeCylinder(3.5, 0.5, V(0, TAB - 0.5, z), V(0, 1, 0))
        hole = 0.5 * (math.pi * SCREW_HOLE ** 2 / 4 + SCREW_HOLE * HOLE_PLAY)
        assert abs(overlap(body, under) - (under.Volume - hole)) < 0.05, "not flat under the head"
    # The collar must land on the tube, not slip into it, and clear the housing
    on_top = ring.copy()
    on_top.translate(V(tx, ty, TUBE - FLAT))
    assert overlap(on_top, body) < 1e-6 and overlap(on_top, housing) < 1e-6
    on_top.translate(V(0.5, 0, -0.01))   # And off center by more than the play
    assert overlap(on_top, body) / 0.01 > 60, "collar has nothing to rest on"


out = os.path.dirname(os.path.abspath(__file__))
for bore in BORES:
    body = holder(bore)
    ring = collar(bore - COLLAR_TIGHTER)
    check(bore, body, ring)
    # As printed: both standing on the bed, side by side
    body.translate(V(0, 0, FLAT))
    ring.translate(V(25, -20, 0))  # Inside the L
    plate = Part.makeCompound([body, ring])
    mesh = MeshPart.meshFromShape(Shape=plate, LinearDeflection=0.03, AngularDeflection=0.15)
    assert mesh.isSolid() and not mesh.hasNonManifolds() and not mesh.hasSelfIntersections()
    name = os.path.join(out, "sharpie_ultra_fine_holder_bore_%.1fmm.stl" % bore)
    mesh.write(name)
    bb = mesh.BoundBox
    print(os.path.basename(name), "facets", mesh.CountFacets, "size %.1f x %.1f x %.1f" % (bb.XLength, bb.YLength, bb.ZLength),
          "volume %.1f cm3" % (mesh.Volume / 1000), "pen %.1f in front of the screws, %.1f in from the side" % (pen_axis(bore)[0], -pen_axis(bore)[1]), "min z %.3f" % bb.ZMin)
