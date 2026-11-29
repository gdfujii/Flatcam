"""
The Double-Sided PCB Tool: picking alignment holes on the plot.
"""

import sys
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


class MirrorTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.messages = []
        self.fc.inform.connect(self.messages.append)
        self.tool = self.fc.dblsidedtool

    def chosen(self):
        return self.fc.collection.object_list[self.tool.object_combo.currentIndex()]

    def test_bottom_layer_is_the_copper_when_drills_opened_first(self):
        self.tool.run()
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.assertEqual(self.chosen().options["name"], "simple1.gbr")

    def test_bottom_layer_chosen_when_tool_opens(self):
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.tool.object_combo.setCurrentIndex(0)  # The drill file
        self.tool.run()
        self.assertEqual(self.chosen().options["name"], "simple1.gbr")

    def test_a_chosen_gerber_is_kept(self):
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')  # A second copy
        self.tool.object_combo.setCurrentIndex(0)
        self.tool.run()
        self.assertEqual(self.tool.object_combo.currentIndex(), 0)

    def test_mirror_flips_the_copper_and_says_so(self):
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.tool.run()
        gerber = self.fc.collection.get_by_name("simple1.gbr")
        drills = self.fc.collection.get_by_name("case1.drl")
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
        self.assertIn("Mirrored simple1.gbr top to bottom, about the line Y = 0.0000.", self.messages)

    def test_mirror_without_a_point_says_what_is_missing(self):
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.tool.run()
        gerber = self.fc.collection.get_by_name("simple1.gbr")
        before = gerber.bounds()
        self.tool.axis_location.set_value("point")
        for text in ("", "(1, 2", "abc"):
            self.tool.point.setText(text)
            self.tool.on_mirror()
            self.assertEqual(gerber.bounds(), before)
        self.assertEqual(sum("Enter the point the mirror axis passes through" in m for m in self.messages), 3)


if __name__ == '__main__':
    unittest.main()
