"""
The Double-Sided PCB Tool: picking alignment holes on the plot.
"""

import math
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

from PyQt6 import QtWidgets

from FlatCAMApp import App


class PickAlignmentHolesTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.excellon = self.fc.collection.get_by_name('case1.drl')
        self.holes = [(d["point"].x, d["point"].y) for d in self.excellon.drills]
        self.tool = self.fc.dblsidedtool
        self.tool.run()
        self.messages = []
        self.fc.inform.connect(self.messages.append)

    def wait_for(self, name, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            self.app.processEvents()
            obj = self.fc.collection.get_by_name(name)
            if obj is not None:
                return obj
            time.sleep(0.05)
        self.fail("%s was not created" % name)

    def click(self, x, y, button=1):
        """A click on the plot at (x, y), as Matplotlib reports it."""
        self.tool.on_pick_click(SimpleNamespace(button=button, xdata=x, ydata=y))

    def test_clicks_pick_the_nearest_holes(self):
        self.tool.pick_button.setChecked(True)
        radius = self.tool.pick_radius()
        a, b = self.holes[0], self.holes[-1]
        # Slightly off each hole: still taken, at the hole's own position
        self.click(a[0] + radius / 3, a[1] - radius / 3)
        self.click(b[0] - radius / 3, b[1])
        self.assertEqual(self.tool.picked, [a, b])
        self.assertEqual(self.tool.typed_holes(), [(round(a[0], 4), round(a[1], 4)),
                                                   (round(b[0], 4), round(b[1], 4))])
        self.assertIn("2 picked", self.tool.pick_status.text())

        # Picked holes are marked and numbered on the plot
        ax = self.tool.marker_axes
        self.assertIn(ax, self.fc.plotcanvas.figure.axes)
        self.assertEqual([t.get_text() for t in ax.texts], ["1", "2"])
        self.assertEqual(ax.get_xlim(), self.fc.plotcanvas.axes.get_xlim())

    def test_reminder_to_turn_picking_off(self):
        reminder = self.tool.pick_reminder
        self.assertIn('click "Pick on Plot" again to turn picking off', reminder.text())
        self.assertIn("X0 Y0 at the first hole", reminder.text())
        self.assertFalse(reminder.text().startswith("<b>"))
        self.tool.pick_button.setChecked(True)
        self.assertTrue(reminder.text().startswith("<b>"))  # Stands out while picking
        self.click(*self.holes[0])
        self.click(*self.holes[1])
        self.assertIn("again to turn it off and set X0 Y0 at hole 1", self.tool.pick_status.text())
        self.tool.pick_button.setChecked(False)
        self.assertFalse(reminder.text().startswith("<b>"))

    def test_click_away_from_holes_picks_nothing(self):
        self.tool.pick_button.setChecked(True)
        radius = self.tool.pick_radius()
        # Beyond the last hole to the right
        x = max(h[0] for h in self.holes) + radius * 3
        self.click(x, self.holes[0][1])
        self.assertEqual(self.tool.picked, [])
        self.assertTrue(any("No drill hole there" in m for m in self.messages))
        self.assertIn("at least 2 more", self.tool.pick_status.text())

    def test_clicking_a_picked_hole_drops_it(self):
        self.tool.pick_button.setChecked(True)
        a, b = self.holes[0], self.holes[1]
        self.click(*a)
        self.click(*b)
        self.click(*a)
        self.assertEqual(self.tool.picked, [b])
        self.assertIn("1 picked", self.tool.pick_status.text())

    def test_other_buttons_do_not_pick(self):
        self.tool.pick_button.setChecked(True)
        self.click(*self.holes[0], button=2)  # Middle button pans
        self.click(*self.holes[0], button=3)
        self.assertEqual(self.tool.picked, [])

    def test_only_shown_drill_files_are_used(self):
        self.excellon.options["plot"] = False
        self.tool.pick_button.setChecked(True)
        self.click(*self.holes[0])
        self.assertEqual(self.tool.picked, [])
        self.assertTrue(any("No drill holes shown" in m for m in self.messages))

    def test_picking_continues_from_typed_holes_and_stops(self):
        a = self.holes[0]
        self.tool.alignment_holes.setText("(1.5, 2.5)")
        self.tool.pick_button.setChecked(True)
        self.click(*a)
        self.assertEqual(self.tool.picked, [(1.5, 2.5), a])

        self.tool.pick_button.setChecked(False)
        self.assertIsNone(self.tool.click_subscription)
        self.assertNotIn(self.tool.marker_axes, self.fc.plotcanvas.figure.axes)
        self.click(*self.holes[1])  # No longer picking
        self.assertEqual(len(self.tool.typed_holes()), 2)

    def test_picked_holes_make_alignment_drills_with_mirrors(self):
        self.tool.origin_cb.setChecked(False)  # Coordinates as they are
        self.tool.auto_axis_cb.setChecked(False)  # Axis as set here
        self.tool.mirror_axis.set_value('Y')
        self.tool.axis_location.set_value('point')
        self.tool.point.setText("(0, 0)")
        self.tool.drill_dia.set_value(0.125)
        self.tool.pick_button.setChecked(True)
        a, b = self.holes[0], self.holes[-1]
        self.click(*a)
        self.click(*b)
        self.tool.on_create_alignment_holes()
        self.assertFalse(self.tool.pick_button.isChecked())  # Picking finished
        drills = self.wait_for("Alignment Drills").drills
        got = sorted((round(d["point"].x, 4), round(d["point"].y, 4)) for d in drills)
        want = sorted({(round(x, 4), round(y, 4)) for h in (a, b) for x, y in (h, (-h[0], h[1]))})
        self.assertEqual(got, want)

    def test_hole_and_its_mirror_both_picked_drilled_once(self):
        self.tool.auto_axis_cb.setChecked(False)
        self.tool.mirror_axis.set_value('Y')
        self.tool.axis_location.set_value('point')
        self.tool.point.setText("(1.0, 0)")
        self.tool.drill_dia.set_value(0.125)
        # Two holes mirror images of each other about X = 1.0
        self.tool.alignment_holes.setText("(0.5, 0.2), (1.5, 0.2)")
        self.tool.on_create_alignment_holes()
        drills = self.wait_for("Alignment Drills").drills
        self.assertEqual(len(drills), 2)

    def test_create_without_holes_warns(self):
        self.tool.alignment_holes.setText("")
        self.tool.drill_dia.set_value(0.125)
        self.tool.point.setText("(0, 0)")
        self.tool.on_create_alignment_holes()
        self.assertTrue(any("No alignment holes" in m for m in self.messages))
        for _ in range(10):
            self.app.processEvents()
        self.assertIsNone(self.fc.collection.get_by_name("Alignment Drills"))


class OriginAtFirstHoleTestCase(unittest.TestCase):

    wait_for = PickAlignmentHolesTestCase.wait_for

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.messages = []
        self.fc.inform.connect(self.messages.append)
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.drills = self.fc.collection.get_by_name('case1.drl')
        self.gerber = self.fc.collection.get_by_name('simple1.gbr')
        self.holes = [(d["point"].x, d["point"].y) for d in self.drills.drills]
        self.tool = self.fc.dblsidedtool
        self.tool.run()
        self.assertTrue(self.tool.origin_cb.isChecked())  # On by default

    def pick(self, *holes):
        self.tool.pick_button.setChecked(True)
        for x, y in holes:
            self.tool.on_pick_click(SimpleNamespace(button=1, xdata=x, ydata=y))
        self.tool.pick_button.setChecked(False)

    def test_finishing_picking_moves_first_hole_to_origin(self):
        first, second = self.holes[2], self.holes[-1]
        gerber_before = self.gerber.bounds()
        self.tool.auto_axis_cb.setChecked(False)  # Keep the typed point
        self.tool.point.setText("(1.0, 0.5)")
        self.pick(first, second)

        dx, dy = -first[0], -first[1]
        # The drill file's first picked hole is now at X0 Y0, the rest moved with it
        moved = [(d["point"].x, d["point"].y) for d in self.drills.drills]
        for (x, y), (mx, my) in zip(self.holes, moved):
            self.assertAlmostEqual(mx, x + dx)
            self.assertAlmostEqual(my, y + dy)
        self.assertIn((0.0, 0.0), [(round(x, 9) + 0.0, round(y, 9) + 0.0) for x, y in moved])
        # The copper moved by the same amount
        for a, b in zip(self.gerber.bounds(), (gerber_before[0] + dx, gerber_before[1] + dy,
                                               gerber_before[2] + dx, gerber_before[3] + dy)):
            self.assertAlmostEqual(a, b)
        # So did the form's holes and mirror point
        holes = self.tool.typed_holes()
        self.assertEqual(holes[0], (0.0, 0.0))
        self.assertAlmostEqual(holes[1][0], round(second[0] + dx, 4), places=4)
        px, py = eval(self.tool.point.text())
        self.assertAlmostEqual(px, 1.0 + dx, places=4)
        self.assertAlmostEqual(py, 0.5 + dy, places=4)
        self.assertTrue(any("Origin moved to the first alignment hole" in m for m in self.messages))

    def test_alignment_drill_starts_at_origin(self):
        self.tool.auto_axis_cb.setChecked(False)
        self.tool.mirror_axis.set_value('Y')
        self.tool.drill_dia.set_value(0.125)
        first, second = self.holes[0], self.holes[-1]
        centre = 0.5 * (first[0] + second[0])
        self.tool.point.setText("(%.4f, 0)" % (centre + 1.0))
        self.tool.alignment_holes.setText("(%.4f, %.4f), (%.4f, %.4f)" % (first + second))
        self.tool.on_create_alignment_holes()
        drills = self.wait_for("Alignment Drills").drills
        points = [(round(d["point"].x, 4), round(d["point"].y, 4)) for d in drills]
        self.assertEqual(points[0], (0.0, 0.0))
        # Mirrored about the moved axis
        axis = centre + 1.0 - first[0]
        self.assertAlmostEqual(points[1][0], round(2 * axis, 4), places=3)

    def test_only_moved_once(self):
        self.pick(self.holes[2], self.holes[-1])
        after_first = [(d["point"].x, d["point"].y) for d in self.drills.drills]
        self.tool.point.setText("(0, 0)")
        self.tool.drill_dia.set_value(0.125)
        self.tool.on_create_alignment_holes()  # First hole is already at the origin
        self.assertEqual([(d["point"].x, d["point"].y) for d in self.drills.drills], after_first)

    def test_unticked_leaves_coordinates_alone(self):
        self.tool.origin_cb.setChecked(False)
        self.pick(self.holes[2], self.holes[-1])
        self.assertEqual([(d["point"].x, d["point"].y) for d in self.drills.drills], self.holes)

    def test_cnc_jobs_are_listed_to_regenerate(self):
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active('case1.drl')
        self.app.processEvents()
        self.drills.ui.tools_table.selectAll()
        self.drills.on_create_cncjob_button_click()
        job = self.wait_for('case1.drl_cnc')
        gcode = job.gcode
        self.pick(self.holes[2], self.holes[-1])
        self.assertEqual(job.gcode, gcode)  # Not moved
        self.assertTrue(any("Generate these CNC jobs again: case1.drl_cnc" in m for m in self.messages))


class MirrorTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.messages = []
        self.fc.inform.connect(self.messages.append)
        self.tool = self.fc.dblsidedtool

    def chosen(self):
        index = self.tool.object_combo.currentIndex()
        return self.fc.collection.object_list[index] if index >= 0 else None

    def test_no_bottom_until_one_is_chosen(self):
        # The only copper may well be the top: it is not taken as the bottom
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.tool.run()
        self.assertIsNone(self.chosen())
        self.assertIn("Choose the bottom copper", self.tool.bottom_status.text())
        self.assertNotIn("side", self.fc.collection.get_by_name("simple1.gbr").options)

    def test_choosing_in_the_list_marks_the_bottom(self):
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname="Top")
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname="Bottom")
        self.tool.run()
        top, bottom = (self.fc.collection.get_by_name(n) for n in ("Top", "Bottom"))
        self.tool.on_bottom_chosen(0)  # As the list reports a choice
        self.assertEqual(top.options.get("side"), "bottom")
        self.tool.on_bottom_chosen(1)  # Changed mind: only one bottom
        self.assertNotIn("side", top.options)
        self.assertEqual(bottom.options["side"], "bottom")
        self.assertIs(self.chosen(), bottom)
        self.assertIn("mirrored when generated", self.tool.bottom_status.text())
        # Kept when more objects are opened
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.tool.run()
        self.assertIs(self.chosen(), bottom)

    def test_drill_file_is_not_a_bottom(self):
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.tool.run()
        self.tool.on_bottom_chosen(0)
        self.assertNotIn("side", self.fc.collection.get_by_name("case1.drl").options)
        self.assertIsNone(self.chosen())
        self.assertTrue(any("drilled from the top" in m for m in self.messages))

    def test_mirror_flips_the_copper_and_says_so(self):
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.tool.run()
        gerber = self.fc.collection.get_by_name("simple1.gbr")
        drills = self.fc.collection.get_by_name("case1.drl")
        self.tool.set_bottom(gerber)
        drill_bounds = drills.bounds()
        xmin, ymin, xmax, ymax = gerber.bounds()
        self.tool.mirror_axis.set_value("X")
        self.tool.axis_location.set_value("point")
        self.tool.point.setText("(0, 0)")
        self.tool.on_mirror()
        got = gerber.bounds()
        for a, b in zip(got, (xmin, -ymax, xmax, -ymin)):
            self.assertAlmostEqual(a, b, places=6)
        self.assertEqual(drills.bounds(), drill_bounds)  # Not the drill file
        # Mirrored on the plot: its G-code must not be mirrored again
        self.assertIn("Mirrored simple1.gbr top to bottom, about the line Y = 0.0000. "
                      "Its G-code is no longer mirrored when generated.", self.messages)
        self.assertNotIn("side", gerber.options)
        self.assertIn("not mirrored again", self.tool.bottom_status.text())

    def test_mirror_without_a_point_says_what_is_missing(self):
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.tool.run()
        gerber = self.fc.collection.get_by_name("simple1.gbr")
        self.tool.set_bottom(gerber)
        before = gerber.bounds()
        self.tool.axis_location.set_value("point")
        for text in ("", "(1, 2", "abc"):
            self.tool.point.setText(text)
            self.tool.on_mirror()
            self.assertEqual(gerber.bounds(), before)
        self.assertEqual(sum("Enter the point the mirror axis passes through" in m for m in self.messages), 3)

    def test_mirrored_paths_keep_the_cutting_direction(self):
        from shapely.geometry import LinearRing
        from camlib import Geometry
        from FlatCAMObj import mirrored_paths
        geo = Geometry()
        ring = LinearRing([(1, 1), (3, 1), (3, 2), (1, 2)])
        geo.solid_geometry = [ring]
        for axis, expected in (("Y", [(9, 1), (7, 1), (7, 2), (9, 2)]),
                               ("X", [(1, -1), (3, -1), (3, -2), (1, -2)])):
            path, = mirrored_paths(geo, axis, (5, 0)).solid_geometry
            self.assertEqual(sorted(path.coords[:-1]), sorted(expected))
            # Around the copper the same way as on the top: the mirror
            # turns a ring the other way, and reversing it turns it back
            self.assertEqual(path.is_ccw, ring.is_ccw)
        self.assertEqual(geo.solid_geometry, [ring])  # The original is unchanged


class DoubleSidedWorkflowTestCase(unittest.TestCase):
    """
    Top copper, then the drill file, then the tool: open the bottom copper
    from the tool, pick 2 to 4 holes, origin at hole 1, axis from hole 2,
    then generate G-code in the new coordinates, the bottom's mirrored.
    """

    wait_for = PickAlignmentHolesTestCase.wait_for
    pick = OriginAtFirstHoleTestCase.pick

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.messages = []
        self.fc.inform.connect(self.messages.append)
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname='Top')
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.drills = self.fc.collection.get_by_name('case1.drl')
        self.holes = [(d["point"].x, d["point"].y) for d in self.drills.drills]
        self.tool = self.fc.dblsidedtool
        self.tool.run()

    def hole(self, x, y):
        """The drill hole nearest (x, y)."""
        return min(self.holes, key=lambda h: (h[0] - x) ** 2 + (h[1] - y) ** 2)

    def chosen(self):
        return self.fc.collection.object_list[self.tool.object_combo.currentIndex()]

    def cut_bounds(self, job):
        bounds = [g["geom"].bounds for g in job.gcode_parsed
                  if g["kind"][0] == "C" and not g["geom"].is_empty]
        return (min(b[0] for b in bounds), min(b[1] for b in bounds),
                max(b[2] for b in bounds), max(b[3] for b in bounds))

    @staticmethod
    def drawn_bounds(job):
        """Extent of the cuts a CNC job draws on the plot, to 3 decimals."""
        xs, ys = [], []
        for patch in job.axes.patches:
            if patch.get_alpha() != 1.0:
                continue  # Travel
            v = patch.get_path().vertices
            xs += list(v[:, 0])
            ys += list(v[:, 1])
        return tuple(round(float(v), 3) for v in (min(xs), min(ys), max(xs), max(ys)))

    def mirror_message(self):
        """The last message saying how the bottom copper was mirrored."""
        return [m for m in self.messages if m.startswith("Bottom copper ")][-1]

    def isolation_job(self, gerber):
        gerber.isolate(dia=0.01, passes=1, overlap=0.1, combine=True)
        geo = self.fc.collection.get_by_name(gerber.options["name"] + "_iso")
        geo.generatecncjob(use_thread=False, segmentlength=None)
        return geo, self.fc.collection.get_by_name(gerber.options["name"] + "_iso_cnc")

    def test_whole_workflow_holes_side_by_side(self):
        # Bottom copper opened from the tool, and chosen as the Bottom Layer
        bottom = self.tool.open_bottom('tests/gerber_files/simple1.gbr')
        self.assertIs(self.chosen(), bottom)
        self.assertEqual(bottom.options["side"], "bottom")
        top = self.fc.collection.get_by_name('Top')
        top_before = top.bounds()

        # Holes 1 and 2 on a horizontal line: flip left to right about the
        # line halfway between them, so hole 2 lands where hole 1 was
        first, second = self.hole(1.311, 0.0), self.hole(1.832, 0.0)
        self.pick(first, second, self.hole(1.85, 2.657))
        dx, dy = -first[0], -first[1]
        half = 0.5 * (second[0] - first[0])
        self.assertEqual(self.tool.typed_holes()[0], (0.0, 0.0))
        self.assertEqual(self.tool.mirror_axis.get_value(), "Y")
        self.assertAlmostEqual(eval(self.tool.point.text())[0], half, places=9)
        self.assertTrue(any("halfway between alignment holes 1 and 2" in m for m in self.messages))
        moved = (top_before[0] + dx, top_before[1] + dy, top_before[2] + dx, top_before[3] + dy)
        for a, b in zip(top.bounds(), moved):
            self.assertAlmostEqual(a, b)
        # Not mirrored on the plot: the bottom lines up with the top (the
        # same file here), moved with it
        for a, b in zip(bottom.bounds(), moved):
            self.assertAlmostEqual(a, b)

        # The top's G-code is as it is; the bottom's is mirrored about the
        # axis, without anything else to click, and says how it was decided
        top_geo, top_job = self.isolation_job(top)
        bottom_geo, bottom_job = self.isolation_job(bottom)
        self.assertEqual(bottom_geo.options["side"], "bottom")
        self.assertNotIn("side", top_geo.options)
        m = half
        xmin, ymin, xmax, ymax = self.cut_bounds(top_job)
        for a, b in zip(self.cut_bounds(bottom_job), (2 * m - xmax, ymin, 2 * m - xmin, ymax)):
            self.assertAlmostEqual(a, b, places=4)
        self.assertEqual(self.mirror_message(),
                         "Bottom copper simple1.gbr_iso mirrored about the vertical line "
                         "X = %.4f (flip left to right), halfway between alignment holes 1 "
                         "(0.0000, 0.0000) and 2 (%.4f, 0.0000), which are in line. Turn "
                         "the board over and put hole 2 on the pin hole 1 was on. The plot "
                         "shows the job as seen from the top, on the copper."
                         % (m, second[0] + dx))
        # Drawn mirrored back: on its isolation geometry, as the top's job
        # is on the top's, not flipped about the axis
        self.assertEqual(self.drawn_bounds(bottom_job), self.drawn_bounds(top_job))
        self.assertAlmostEqual(self.cut_bounds(bottom_job)[0], 2 * m - xmax, places=4)  # G-code still mirrored
        self.assertIn("(Bottom side: mirrored left to right about X = %.4f)" % m,
                      bottom_job.header_comments())
        self.assertFalse(any("Bottom side" in l for l in top_job.header_comments()))
        # The objects themselves are not changed
        for a, b in zip(bottom.bounds(), moved):
            self.assertAlmostEqual(a, b)
        # Hole 2, flipped the same way, is at the origin: the same pin
        x2 = second[0] + dx
        self.assertAlmostEqual(2 * m - x2, 0.0, places=9)

        # Drill G-code made now is in the new coordinates and not mirrored:
        # hole 1 is drilled at X0 Y0
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active('case1.drl')
        self.app.processEvents()
        self.drills.ui.tools_table.selectAll()
        self.drills.on_create_cncjob_button_click()
        gcode = self.wait_for('case1.drl_cnc').gcode.replace(" ", "")
        self.assertRegex(gcode, r"X0?\.0000Y0?\.0000")
        self.assertIn("X%.4fY%.4f" % (x2, 0.0), gcode)
        self.assertNotIn("X1.3110Y0.0000", gcode)  # Old coordinates gone

    def test_bottom_job_from_holes_not_in_line(self):
        bottom = self.tool.open_bottom('tests/gerber_files/simple1.gbr')
        self.pick(self.hole(-5.65, -0.059), self.hole(-4.114, -0.063))
        geo, job = self.isolation_job(bottom)
        self.assertEqual(job.job_info["mirror"], ("X", (0.0, 0.0)))
        self.assertIn("mirrored about the horizontal line Y = 0.0000 (flip top to bottom), "
                      "through alignment hole 1 (0.0000, 0.0000), horizontal because hole 2",
                      self.mirror_message())

    def test_bottom_job_with_axis_set_by_hand(self):
        bottom = self.tool.open_bottom('tests/gerber_files/simple1.gbr')
        self.tool.auto_axis_cb.setChecked(False)
        self.tool.mirror_axis.set_value("X")
        self.tool.axis_location.set_value("point")
        self.tool.point.setText("(0, 1)")
        geo, job = self.isolation_job(bottom)
        self.assertEqual(job.job_info["mirror"], ("X", (0.0, 1.0)))
        self.assertEqual(self.mirror_message(),
                         "Bottom copper simple1.gbr_iso mirrored about the horizontal line "
                         "Y = 1.0000 (flip top to bottom), as set in the Double-Sided PCB Tool "
                         "(Mirror Axis X, through its Point). The plot shows the job as seen "
                         "from the top, on the copper.")

    def test_bottom_job_without_an_axis_is_not_generated(self):
        bottom = self.tool.open_bottom('tests/gerber_files/simple1.gbr')
        self.tool.point.setText("")
        bottom.isolate(dia=0.01, passes=1, overlap=0.1, combine=True)
        self.fc.collection.get_by_name("simple1.gbr_iso").generatecncjob(use_thread=False)
        self.assertIsNone(self.fc.collection.get_by_name("simple1.gbr_iso_cnc"))
        self.assertTrue(any("no mirror axis" in m and "Not generated" in m for m in self.messages))

    def test_bottom_mirrored_by_hand_is_not_mirrored_again(self):
        bottom = self.tool.open_bottom('tests/gerber_files/simple1.gbr')
        self.pick(self.hole(1.311, 0.0), self.hole(1.832, 0.0))
        self.tool.on_mirror()
        geo, job = self.isolation_job(bottom)
        self.assertNotIn("side", geo.options)
        self.assertNotIn("mirror", job.job_info)

    def test_double_sided_jobs_always_return_to_origin(self):
        library = self.fc.tool_library
        self.fc.defaults["cutting_job_end"]["return_to_origin"] = False
        library.refresh()
        # One-sided: as set
        self.assertTrue(library.return_cb.isEnabled())
        self.assertFalse(library.return_cb.isChecked())
        top = self.fc.collection.get_by_name('Top')
        geo, job = self.isolation_job(top)
        self.assertFalse(job.return_to_origin)

        # A bottom copper is chosen: ticked and greyed out, and every job,
        # the top's too, ends at X0 Y0. The setting is kept for other boards.
        bottom = self.tool.open_bottom('tests/gerber_files/simple1.gbr')
        self.pick(self.hole(1.311, 0.0), self.hole(1.832, 0.0))
        self.assertFalse(library.return_cb.isEnabled())
        self.assertTrue(library.return_cb.isChecked())
        self.assertIn("double-sided", library.return_cb.toolTip())
        bottom.isolate(dia=0.01, passes=1, overlap=0.1, combine=True)
        for name in ("Top_iso", "simple1.gbr_iso"):
            self.fc.collection.get_by_name(name).generatecncjob(use_thread=False, outname=name + "_end")
            job = self.fc.collection.get_by_name(name + "_end")
            self.assertTrue(job.return_to_origin)
            self.assertRegex(job.gcode.replace(" ", "").rstrip().splitlines()[-1],
                             r"^G00X0?\.0000Y0?\.0000")
            self.assertIn("(X,Y End: 0, 0)", job.header_comments())
        library.on_operations_changed()
        self.assertFalse(self.fc.defaults["cutting_job_end"]["return_to_origin"])

        # Mirrored by hand: still a double-sided board
        self.tool.on_mirror()
        self.assertFalse(library.return_cb.isEnabled())

        # While anything made from the bottom is left, it is still double-sided
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active('simple1.gbr')
        self.fc.collection.delete_active()
        self.app.processEvents()
        self.assertFalse(library.return_cb.isEnabled())
        # The bottom and everything made from it deleted: one-sided again, as set
        for name in ("simple1.gbr_iso", "simple1.gbr_iso_end"):
            self.fc.collection.set_all_inactive()
            self.fc.collection.set_active(name)
            self.fc.collection.delete_active()
        self.app.processEvents()
        self.assertTrue(library.return_cb.isEnabled())
        self.assertFalse(library.return_cb.isChecked())

    def test_holes_one_above_the_other_flip_top_to_bottom(self):
        first, second = self.hole(-5.65, -0.059), self.hole(-5.65, 1.299)
        self.pick(first, second)
        half = 0.5 * (second[1] - first[1])
        self.assertEqual(self.tool.mirror_axis.get_value(), "X")
        px, py = eval(self.tool.point.text())
        self.assertAlmostEqual(px, 0.5 * (second[0] - first[0]), places=5)
        self.assertAlmostEqual(py, half, places=5)
        self.assertTrue(any("horizontal line Y = %.4f" % half in m and "halfway" in m
                            for m in self.messages))

    def test_in_line_holes_make_one_pin_hole_pair(self):
        # Hole 1 and hole 2 are each other's mirror images: drilled once each
        self.tool.drill_dia.set_value(0.125)
        self.tool.alignment_holes.setText("(1.311, 0.0), (1.8317, 0.0)")
        self.tool.on_create_alignment_holes()
        drills = self.wait_for("Alignment Drills").drills
        got = sorted((round(d["point"].x, 4), round(d["point"].y, 4)) for d in drills)
        self.assertEqual(got, [(0.0, 0.0), (0.5207, 0.0)])

    def test_hole_2_diagonal_gives_axis_through_hole_1(self):
        first, second = self.hole(-5.65, -0.059), self.hole(-4.114, -0.063)
        self.pick(first, second)
        self.assertEqual(self.tool.mirror_axis.get_value(), "X")
        self.assertEqual(eval(self.tool.point.text()), (0.0, 0.0))
        self.assertTrue(any("horizontal line Y = 0.0000" in m and "Create Alignment Drill" in m
                            for m in self.messages))

    def test_vertical_preferred(self):
        self.tool.origin_cb.setChecked(False)
        # Not in line: through hole 1, vertical unless mostly sideways
        for holes, axis in (("(0, 0), (1, 1)", "Y"),      # Diagonal: vertical
                            ("(0, 0), (-2, -2)", "Y"),
                            ("(0, 0), (1, 3)", "Y"),
                            ("(0, 0), (3, 1)", "X"),
                            ("(2, 5), (-4, 4.5)", "X")):
            self.tool.mirror_axis.set_value("X" if axis == "Y" else "Y")
            self.tool.alignment_holes.setText(holes)
            self.assertEqual(self.tool.axis_from_holes(), axis, holes)
            self.assertEqual(self.tool.mirror_axis.get_value(), axis)
            self.assertEqual(eval(self.tool.point.text()), eval("[%s]" % holes)[0])

    def test_at_most_4_holes(self):
        self.tool.pick_button.setChecked(True)
        targets = [self.hole(*p) for p in ((-5.65, -0.059), (-5.65, 1.299), (1.832, 0.0),
                                           (1.85, 2.657), (-0.079, 3.583))]
        for x, y in targets:
            self.tool.on_pick_click(SimpleNamespace(button=1, xdata=x, ydata=y))
        self.assertEqual(self.tool.picked, targets[:4])
        self.assertTrue(any("4 alignment holes are already picked" in m for m in self.messages))
        self.assertIn("the most", self.tool.pick_status.text())
        # Dropping one makes room again
        self.tool.on_pick_click(SimpleNamespace(button=1, xdata=targets[3][0], ydata=targets[3][1]))
        self.tool.on_pick_click(SimpleNamespace(button=1, xdata=targets[4][0], ydata=targets[4][1]))
        self.assertEqual(self.tool.picked, targets[:3] + [targets[4]])

    def test_bottom_opened_after_the_origin_moved_is_moved_too(self):
        top = self.fc.collection.get_by_name('Top')
        first = self.hole(-5.65, -0.059)
        self.pick(first, self.hole(-5.65, 1.299))
        bottom = self.tool.open_bottom('tests/gerber_files/simple1.gbr')
        for a, b in zip(bottom.bounds(), top.bounds()):
            self.assertAlmostEqual(a, b)
        self.assertIs(self.chosen(), bottom)


class DeeperIndexHolesTestCase(unittest.TestCase):
    """Index holes drilled deeper, and peck drilled when deep for the bit."""

    wait_for = PickAlignmentHolesTestCase.wait_for
    pick = OriginAtFirstHoleTestCase.pick

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.messages = []
        self.fc.inform.connect(self.messages.append)
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.drills = self.fc.collection.get_by_name('case1.drl')
        self.holes = [(d["point"].x, d["point"].y) for d in self.drills.drills]
        self.tool = self.fc.dblsidedtool
        self.tool.run()
        # These are about the index holes' own depth: without the drill point
        self.fc.tool_library.point_cb.setChecked(False)

    def drill_job(self):
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active('case1.drl')
        self.app.processEvents()
        self.drills.ui.tools_table.selectAll()
        self.drills.on_create_cncjob_button_click()
        return self.wait_for('case1.drl_cnc')

    @staticmethod
    def bit_dia(job, hole):
        """Diameter of the bit the job drills ``hole`` with."""
        coords = "X%.4f Y%.4f" % hole
        return [t["dia"] for t in job.gcode_parts["tools"] if coords in t["gcode"]][0]

    @staticmethod
    def hole_blocks(gcode):
        """{(x, y): [Z moves made at that hole]}, in order."""
        blocks, current, key = {}, None, None
        for line in gcode.splitlines():
            line = line.replace(" ", "")
            if line.startswith("T"):
                if current == []:
                    del blocks[key]  # X0 Y0 for a tool change, not a hole
                current = None  # Nor the moves after it, if hole 1 was drilled at X0 Y0
            elif line.startswith("G00X"):
                x, y = (float(v) for v in line[4:].split("Y"))
                key = (round(x, 4), round(y, 4))
                current = blocks.setdefault(key, [])
            elif current is not None and line.startswith("G") and "Z" in line and "X" not in line:
                current.append(line)
                if line.startswith("G00Z") and float(line[4:]) > 10:
                    current = None  # Tool change or end of job
        return blocks

    def test_unticked_drills_index_holes_as_usual(self):
        self.assertFalse(self.tool.index_deeper_cb.isChecked())  # Off by default
        self.pick(self.holes[10], self.holes[13])
        job = self.drill_job()
        depths = {z for b in self.hole_blocks(job.gcode).values() for z in b if z.startswith("G01")}
        self.assertEqual(len(depths), 1)

    def test_index_holes_deeper_and_pecked(self):
        self.tool.index_deeper_cb.setChecked(True)
        self.tool.index_depth.set_value(0.25)  # Inches: positive taken as below Z0
        self.tool.on_index_depth_changed()
        self.pick(self.holes[10], self.holes[13])
        job = self.drill_job()
        blocks = self.hole_blocks(job.gcode)
        index = [(0.0, 0.0), (round(self.holes[13][0] - self.holes[10][0], 4),
                              round(self.holes[13][1] - self.holes[10][1], 4))]
        dia = self.bit_dia(job, index[1])
        drill_z = "G01Z%.4f" % job.z_cut
        for (x, y), moves in blocks.items():
            if (x, y) in index:
                cuts = [float(m[4:]) for m in moves if m.startswith("G01")]
                self.assertAlmostEqual(cuts[-1], -0.25)
                # 0.25 is more than 3 x the bit: pecks one diameter deep at a time
                self.assertGreater(0.25, 3 * dia)
                self.assertEqual(len(cuts), math.ceil(0.25 / dia - 1e-9))
                for a, b in zip([0.0] + cuts, cuts):
                    self.assertAlmostEqual(a - b, min(dia, 0.25 + a), places=3)
                # Out to travel height after every peck, back down to just above the bottom
                ups = [m for m in moves if m == "G00Z%.4f" % job.z_move]
                self.assertEqual(len(ups), len(cuts))
                downs = [float(m[4:]) for m in moves if m.startswith("G00Z-")]
                self.assertEqual([round(d, 4) for d in downs], [round(c + 0.008, 4) for c in cuts[:-1]])
            else:
                self.assertEqual(moves[0], drill_z)
        self.assertTrue(all(p in blocks for p in index))
        self.assertIn("2 index holes drilled to Z-0.2500, peck drilled.", self.messages)
        self.assertIn("Index holes: 2, to Z -0.25 in", "\n".join(job.header_comments()))
        # The comments explain the pecks
        annotated = job.annotate_gcode(job.gcode)
        self.assertIn("Peck: back down the hole", annotated)

    def test_shallow_enough_is_not_pecked(self):
        self.tool.index_deeper_cb.setChecked(True)
        dia = 0.0236  # The Tool tab's 0.6 mm bit, which drills these holes
        self.tool.index_depth.set_value(round(2.5 * dia, 4))
        self.pick(self.holes[10], self.holes[13])
        blocks = self.hole_blocks(self.drill_job().gcode)
        moves = blocks[(0.0, 0.0)]
        self.assertEqual(moves[0], "G01Z-%.4f" % round(2.5 * dia, 4))
        self.assertEqual(len([m for m in moves if m.startswith("G01")]), 1)

    def test_setting_is_remembered_in_mm(self):
        self.tool.index_deeper_cb.setChecked(True)
        self.tool.index_depth.set_value(0.25)
        self.tool.on_index_depth_changed()
        self.assertTrue(self.fc.defaults["dblsided_index_deeper"])
        self.assertAlmostEqual(self.fc.defaults["dblsided_index_depth_mm"], -6.35)
        self.tool.index_deeper_cb.setChecked(False)
        self.tool.show_index_depth()
        self.assertFalse(self.tool.index_depth.isEnabled())
        self.assertAlmostEqual(self.tool.index_depth.get_value(), -0.25)


if __name__ == '__main__':
    unittest.main()


class OriginStaysAtHole1TestCase(unittest.TestCase):
    """
    Every job of a double-sided board, drilling, top and bottom, has
    alignment hole 1 at X0 Y0: whether or not picking was finished, for
    files opened afterwards, and after the project is saved and opened again.
    """

    wait_for = PickAlignmentHolesTestCase.wait_for
    hole = DoubleSidedWorkflowTestCase.hole
    isolation_job = DoubleSidedWorkflowTestCase.isolation_job

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.messages = []
        self.fc.inform.connect(self.messages.append)
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname='Top')
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.drills = self.fc.collection.get_by_name('case1.drl')
        self.holes = [(d["point"].x, d["point"].y) for d in self.drills.drills]
        self.tool = self.fc.dblsidedtool
        self.tool.run()
        self.first, self.second = self.hole(1.311, 0.0), self.hole(1.832, 0.0)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def drill_job(self, drills=None, name='case1.drl'):
        drills = drills or self.drills
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active(name)
        self.app.processEvents()
        drills.ui.tools_table.selectAll()
        drills.on_create_cncjob_button_click()
        return self.wait_for(name + '_cnc')

    def drilled(self, job):
        """(x, y) of every hole a drilling job drills."""
        return [(float(m.group(1)), float(m.group(2))) for m in
                re.finditer(r"G00 X(-?[\d.]+) ?Y(-?[\d.]+)\n(?=G01 Z)", job.gcode)]

    def assert_hole_1_at_origin(self, job):
        holes = self.drilled(job)
        self.assertIn((0.0, 0.0), holes)
        self.assertNotIn((round(self.first[0], 4), round(self.first[1], 4)), holes)

    def test_holes_picked_but_picking_not_finished(self):
        self.tool.pick_button.setChecked(True)
        for x, y in (self.first, self.second):
            self.tool.on_pick_click(SimpleNamespace(button=1, xdata=x, ydata=y))
        # Generating the drill job finishes picking: the origin moves first
        job = self.drill_job()
        self.assertFalse(self.tool.pick_button.isChecked())
        self.assert_hole_1_at_origin(job)
        self.assertEqual(self.tool.origin_shift, (-self.first[0], -self.first[1]))

    def test_holes_typed_in(self):
        top = self.fc.collection.get_by_name('Top')
        before = top.bounds()
        self.tool.alignment_holes.setText("(%.4f, %.4f), (%.4f, %.4f)" % (self.first + self.second))
        geo, job = self.isolation_job(top)  # The top job is the first one made
        self.assertAlmostEqual(top.bounds()[0], before[0] - self.first[0])
        self.assertEqual(self.tool.typed_holes()[0], (0.0, 0.0))
        self.assert_hole_1_at_origin(self.drill_job())

    def test_file_opened_after_the_origin_moved_is_moved_too(self):
        self.tool.alignment_holes.setText("(%.4f, %.4f), (%.4f, %.4f)" % (self.first + self.second))
        self.tool.origin_at_first_hole()
        # The drill file exported again from the PCB program and opened again
        self.fc.open_excellon('tests/excellon_files/case1.drl', outname='again.drl')
        again = self.fc.collection.get_by_name('again.drl')
        self.assertTrue(any("Opened again.drl, moved by" in m for m in self.messages))
        self.assert_hole_1_at_origin(self.drill_job(again, 'again.drl'))
        # And a Gerber
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname='Top again')
        for a, b in zip(self.fc.collection.get_by_name('Top again').bounds(),
                        self.fc.collection.get_by_name('Top').bounds()):
            self.assertAlmostEqual(a, b)

    def test_kept_with_the_project(self):
        self.tool.alignment_holes.setText("(%.4f, %.4f), (%.4f, %.4f)" % (self.first + self.second))
        self.tool.origin_at_first_hole()
        holes = self.tool.alignment_holes.text()
        path = os.path.join(self.dir, "board.fc")
        self.fc.save_project(path)

        # A new project starts unmoved, with nothing to move files by
        self.fc.on_file_new()
        self.assertEqual(self.tool.origin_shift, (0.0, 0.0))
        self.fc.open_excellon('tests/excellon_files/case1.drl', outname='fresh.drl')
        self.assertEqual([(d["point"].x, d["point"].y) for d in
                          self.fc.collection.get_by_name('fresh.drl').drills], self.holes)

        # Opened again: moved as before, holes back in the form, and a file
        # opened now is moved like the rest
        self.fc.open_project(path)
        self.assertEqual(self.tool.origin_shift, (-self.first[0], -self.first[1]))
        self.assertEqual(self.tool.alignment_holes.text(), holes)
        self.fc.open_excellon('tests/excellon_files/case1.drl', outname='later.drl')
        later = self.fc.collection.get_by_name('later.drl')
        self.assert_hole_1_at_origin(self.drill_job(later, 'later.drl'))

    def test_bottom_isolation_made_before_the_bottom_was_chosen(self):
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname='Bottom')
        bottom = self.fc.collection.get_by_name('Bottom')
        self.tool.alignment_holes.setText("(%.4f, %.4f), (%.4f, %.4f)" % (self.first + self.second))
        bottom.isolate(dia=0.01, passes=1, overlap=0.1, combine=True)
        geo = self.fc.collection.get_by_name("Bottom_iso")
        geo.generatecncjob(use_thread=False, segmentlength=None)
        self.assertNotIn("mirror", self.fc.collection.get_by_name("Bottom_iso_cnc").job_info)

        # Chosen as the bottom now: its geometry is the bottom too, and the
        # job made before is to be generated again
        self.tool.set_bottom(bottom)
        self.assertEqual(geo.options["side"], "bottom")
        self.assertIn("generate them again: Bottom_iso_cnc", self.messages[-1])
        geo.generatecncjob(use_thread=False, segmentlength=None, outname="Bottom_iso_cnc2")
        self.assertIn("mirror", self.fc.collection.get_by_name("Bottom_iso_cnc2").job_info)

    def test_bottom_geometry_unmarked_in_a_saved_project_is_mirrored(self):
        # As in a project saved before: the Gerber marked, its geometry not
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname='Bottom')
        bottom = self.fc.collection.get_by_name('Bottom')
        self.tool.alignment_holes.setText("(%.4f, %.4f), (%.4f, %.4f)" % (self.first + self.second))
        bottom.isolate(dia=0.01, passes=1, overlap=0.1, combine=True)
        bottom.options["side"] = "bottom"
        geo = self.fc.collection.get_by_name("Bottom_iso")
        self.assertNotIn("side", geo.options)
        geo.generatecncjob(use_thread=False, segmentlength=None)
        self.assertIn("mirror", self.fc.collection.get_by_name("Bottom_iso_cnc").job_info)
        self.assertTrue(any("Bottom_iso was made from the bottom copper Bottom" in m
                            for m in self.messages))


class SpindleSpeedTestCase(unittest.TestCase):
    """Every spindle start has a speed, so GRBL turns the spindle on."""

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.library = self.fc.tool_library

    def job(self, name):
        gerber = self.fc.collection.get_by_name('simple1.gbr')
        gerber.isolate(dia=0.01, passes=1, overlap=0.1, combine=True)
        geo = self.fc.collection.get_by_name('simple1.gbr_iso')
        geo.options["spindlespeed"] = None
        geo.generatecncjob(use_thread=False, segmentlength=None, outname=name)
        return self.fc.collection.get_by_name(name)

    def test_tool_without_a_speed_gets_the_default(self):
        job = self.job("a")
        starts = [l for l in job.gcode.splitlines() if l.startswith("M03")]
        self.assertEqual(starts, ["M03 S10000"])
        self.assertIn("M03 S10000\nG4 P1\n", job.gcode)
        self.assertIn("(Spindle Speed: 10000 RPM [default])", job.header_comments())

    def test_default_speed_and_wait_set_in_the_tool_tab(self):
        self.library.spindle_entry.setValue(8000)
        self.library.dwell_entry.setValue(0.0)
        self.library.on_operations_changed()
        self.assertEqual(self.fc.defaults["cutting_job_end"]["spindle"], 8000)
        job = self.job("b")
        self.assertIn("M03 S8000\n", job.gcode)
        self.assertNotIn("G4", job.gcode)
