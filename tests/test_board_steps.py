"""
File -> Generate and Export All G-Code: the numbered files of a board.
"""

import os
import re
import shutil
import sys
import tempfile
import unittest

from PyQt6 import QtWidgets
from shapely.geometry import Point

from FlatCAMApp import App  # First: the other modules import each other through it
import BoardSteps
from camlib import gcode_dry_run


class BoardStepsTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname='Axis - Top Copper.gbr')
        self.fc.open_gerber('tests/gerber_files/simple1.gbr', outname='Axis - Bottom Copper.gbr')
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.top, self.bottom, self.drills = self.fc.collection.get_list()
        self.tool = self.fc.dblsidedtool
        self.tool.run()
        self.steps = BoardSteps.BoardSteps(self.fc)
        # Index holes among the largest, on one vertical line; the size has others
        self.size = max(t["C"] for t in self.drills.tools.values())
        same = [(d["point"].x, d["point"].y) for d in self.drills.drills
                if self.drills.tools[d["tool"]]["C"] == self.size]
        self.first, self.second = next((a, b) for a in same for b in same
                                       if a[0] == b[0] and a[1] < b[1])
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def pick(self, *holes):
        self.tool.alignment_holes.setText(", ".join("(%.4f, %.4f)" % h for h in holes))

    def run_steps(self, **choices):
        top, bottom = self.steps.guess_copper()
        args = dict(folder=self.dir, name="Axis", top=top, bottom=bottom)
        args.update(choices)
        self.files, self.warnings = self.steps.run(**args)
        texts = {}
        for path in self.files:
            with open(path) as f:
                texts[os.path.basename(path)] = f.read()
        return texts

    @staticmethod
    def holes(text):
        return [(float(x), float(y)) for x, y in
                re.findall(r"G00 X(-?[\d.]+) Y(-?[\d.]+).*\n(?=G01 Z-)", text)]

    def test_numbered_files_of_a_double_sided_board(self):
        self.pick(self.first, self.second)
        texts = self.run_steps()
        self.assertEqual(list(texts), ["Axis - 0 Index Drill.nc", "Axis - 1 Drill.nc",
                                       "Axis - 2 Top.nc", "Axis - 3 Bottom.nc"])
        index, drill, top, bottom = texts.values()

        # The index holes are in step 0 only, and every hole is drilled once
        pins = [(0.0, 0.0), (0.0, round(self.second[1] - self.first[1], 4))]
        self.assertEqual(self.holes(index), pins)
        others = self.holes(drill)
        self.assertFalse(set(pins) & set(others))
        drilled = pins + others
        self.assertEqual(len(drilled), len(self.drills.drills))
        for drill_hole in self.drills.drills:
            x, y = drill_hole["point"].x, drill_hole["point"].y
            self.assertEqual(sum(abs(x - hx) < 1e-3 and abs(y - hy) < 1e-3 for hx, hy in drilled), 1)

        # Only step 0 sets X0 Y0; only the bottom is mirrored
        self.assertEqual([t.count("G10 L20 P1 X0 Y0") for t in texts.values()], [1, 0, 0, 0])
        self.assertEqual(["Bottom side: mirrored" in t for t in texts.values()], [False] * 3 + [True])

    def test_the_bit_still_fitted_is_used_first_without_a_pause(self):
        self.pick(self.first, self.second)
        index, drill = list(self.run_steps().values())[:2]
        self.assertEqual(index.count("\nM0 "), 1)
        bits = [t["name"] for t in self.fc.collection.get_by_name("Axis - 1 Drill").job_info["tools"]]
        self.assertIn("Fit T1 " + bits[0], index)
        self.assertIn("START WITH %s STILL FITTED" % bits[0], drill)
        self.assertEqual(drill.count("\nM0 "), len(bits) - 1)
        before = drill[:drill.index("G01 Z-")]  # Up to the first hole
        self.assertNotIn("M0 ", before)
        self.assertNotIn("M6", before)
        self.assertIn("M03 S", before)

    def test_no_other_holes_of_that_size(self):
        # Every size drilled with the 1.2 mm bit
        big = [d for d in self.drills.drills if self.drills.tools[d["tool"]]["C"] > 1.1 / 25.4]
        keep = [d for d in big if (d["point"].x, d["point"].y) in (self.first, self.second)]
        self.drills.drills = [d for d in self.drills.drills if d not in big] + keep
        self.pick(self.first, self.second)
        drill = self.run_steps()["Axis - 1 Drill.nc"]
        self.assertNotIn("STILL FITTED", drill)
        self.assertIn("M0 (Fit T1", drill[:drill.index("G01 Z-")])

    def test_without_the_tool_tabs_bits(self):
        self.fc.tool_library.drilling_cb.setChecked(False)
        self.pick(self.first, self.second)
        drill = self.run_steps()["Axis - 1 Drill.nc"]
        self.assertIn("STILL FITTED", drill)
        self.assertNotIn("M0 ", drill[:drill.index("G01 Z-")])
        self.assertEqual(drill.count("\nM0 "), len(self.drills.tools) - 1)  # Every other size

    def test_mirror_images_are_index_holes_too_and_as_deep(self):
        # Not in line: a pin also needs the mirror image of hole 2
        other = next((d["point"].x, d["point"].y) for d in self.drills.drills
                     if abs(d["point"].x - self.first[0]) > 0.1 and abs(d["point"].y - self.first[1]) > 0.1)
        self.pick(self.first, other)
        self.tool.index_deeper_cb.setChecked(True)
        self.tool.index_depth.set_value(0.2)
        self.fc.tool_library.point_cb.setChecked(False)
        index = self.run_steps()["Axis - 0 Index Drill.nc"]
        self.assertEqual(len(self.holes(index)), 3)
        self.assertEqual(index.count("G01 Z-0.2000"), 3)

    def test_alignment_drills_object_is_not_drilled_as_board_holes(self):
        self.tool.drill_dia.set_value(0.05)
        self.pick(self.first, self.second)
        self.tool.on_create_alignment_holes()
        self.assertEqual(self.steps.drill_files(), [self.drills])
        self.assertEqual(len(self.holes(self.run_steps()["Axis - 1 Drill.nc"])), len(self.drills.drills) - 2)

    def test_run_again_replaces_its_own_objects_only(self):
        self.pick(self.first, self.second)
        first = self.run_steps()
        names = self.fc.collection.get_names()
        second = self.run_steps()
        self.assertEqual(self.fc.collection.get_names(), names)

        def commands(texts):
            return [t[t.index("G20"):] for t in texts.values()]
        self.assertEqual(commands(first), commands(second))

    def test_single_sided_without_index_holes(self):
        self.assertEqual(list(self.run_steps(bottom=None)), ["Axis - 1 Drill.nc", "Axis - 2 Top.nc"])

    def test_nothing_is_saved_if_a_step_cannot_be_made(self):
        with self.assertRaises(BoardSteps.StepsError):  # Bottom, but no mirror axis
            self.run_steps()
        self.assertEqual(os.listdir(self.dir), [])
        # Index holes that are not holes of the board, of unknown size
        self.pick((-1.0, 0.0), (-1.0, 1.0))
        self.tool.drill_dia.setText("")
        with self.assertRaises(BoardSteps.StepsError):
            self.run_steps()
        self.assertEqual(os.listdir(self.dir), [])

    def test_dialog(self):
        self.pick(self.first, self.second)
        open(os.path.join(self.dir, "Axis - 2 Top.nc"), "w").close()
        dialog = BoardSteps.StepsDialog(self.steps, self.dir)
        self.assertEqual(dialog.choices(), (self.dir, "Axis", self.top, self.bottom, [self.drills], None, None))
        self.assertEqual(dialog.drill_boxes, [])  # One drill file: nothing to choose
        self.assertEqual(dialog.files_label.text().split("\n"), [
            "Axis - 0 Index Drill.nc", "Axis - 1 Drill.nc",
            "Axis - 2 Top.nc   (replaces the existing file)", "Axis - 3 Bottom.nc"])
        self.assertTrue(dialog.ok.isEnabled())
        dialog.top_combo.setCurrentIndex(dialog.bottom_combo.currentIndex())
        self.assertFalse(dialog.ok.isEnabled())

    def test_dry_run(self):
        self.pick(self.first, self.second)
        self.tool.index_deeper_cb.setChecked(True)  # Pecked, too
        self.fc.options["cncjob_prepend"] = "G53 G0 Z-1\nM3 S900"
        real = self.run_steps()
        dry = self.run_steps(dry_run=2.0)
        self.assertEqual(list(dry), [n.replace(".nc", " DRY RUN.nc") for n in real])
        self.assertEqual(len(os.listdir(self.dir)), 8)  # The real files are still there

        def code(text):
            return [re.sub(r"\(.*?\)", "", l).strip() for l in text.split("\n")]

        def moves(lines):
            """The path in X and Y, with feeds and pauses, but not Z."""
            return [l for l in lines if re.match(r"G0[0-3] X|F|G01 F|M0$|M6|T|G10|G54", l)]
        for a, b in zip(real.values(), dry.values()):
            a, b = code(a), code(b)
            self.assertTrue(any(re.match("M0?3", l) for l in a))
            self.assertFalse(any(re.search(r"M0?[34]\b|\bS\d", l) for l in b))
            self.assertFalse(any(l.startswith("G4") for l in b))
            self.assertEqual(moves(a), moves(b))
            self.assertFalse(any("G53" in l for l in b))  # Height above Z0 not known
            self.assertGreater(max(float(l.split("Z")[1]) for l in a if re.match("G00 Z", l)), 5 / 25.4)
            az, bz = ([float(l.split("Z")[1]) for l in t if re.match("G0[01] Z", l)] for t in (a, b))
            self.assertEqual(len(az), len(bz))
            self.assertAlmostEqual(min(bz), 2.0 / 25.4, places=3)
            self.assertLessEqual(max(bz), 5.0 / 25.4)
            for (z0, z1), (d0, d1) in zip(zip(az, az[1:]), zip(bz, bz[1:])):
                self.assertTrue(d1 >= d0 if z1 >= z0 else d1 <= d0)  # Up and down as before
        self.assertTrue(all(t.startswith("(DRY RUN: spindle off") for t in dry.values()))
        self.assertFalse(any("Z-" in l for t in dry.values() for l in t[t.index("G20"):].split("\n")))
        # The project's own jobs are the real ones
        self.assertIn("M03", self.fc.collection.get_by_name("Axis - 2 Top").gcode)

        dialog = BoardSteps.StepsDialog(self.steps, self.dir)
        self.assertFalse(dialog.dry_cb.isChecked())
        dialog.dry_cb.setChecked(True)
        self.assertEqual(dialog.choices()[5:], (2.0, 0.5))  # With the pen, unless changed
        self.assertIn("Axis - 2 Top PEN DRY RUN.nc", dialog.files_label.text())
        dialog.pen_press.setValue(5.0)
        self.assertEqual(dialog.choices()[6], 1.0)
        dialog.dry_how.setCurrentIndex(1)
        self.assertEqual(dialog.choices()[5:], (2.0, None))
        self.assertIn("Axis - 2 Top DRY RUN.nc", dialog.files_label.text())

    def test_dry_run_with_the_pen(self):
        self.pick(self.first, self.second)
        self.tool.index_deeper_cb.setChecked(True)  # Pecked
        self.fc.options["cncjob_prepend"] = "G53 G0 Z-1\nM3 S900"
        real = self.run_steps()
        self.assertIn("G00 Z-", real["Axis - 0 Index Drill.nc"])
        for comments in (True, False):
            self.fc.options["cncjob_comments"] = comments
            pen = self.run_steps(dry_run=2.0, pen=0.5)
            self.assertEqual(list(pen), [n.replace(".nc", " PEN DRY RUN.nc") for n in real])
            for a, b in zip(real.values(), pen.values()):
                (cuts, _, _), (lines, commands, heights) = self.drawn(a), self.drawn(b)
                self.assertTrue(cuts)
                self.assertEqual(cuts, lines)  # All that is cut is drawn, once, and nothing else
                self.assertFalse(re.search(r"^(T\d|M0?[0346]\b|G4\b)|\bS\d|\(MSG", commands, re.M))
                self.assertNotIn("G53", commands)  # Height above Z0 not known
                self.assertLessEqual(max(heights), 5.0 / 25.4)
                self.assertEqual(min(heights), -round(0.5 / 25.4, 4))
                self.assertEqual({z for z in heights if z >= 0}, {round(2.0 / 25.4, 4), 0.1968})  # Travel, end
                self.assertTrue(b.startswith("(PEN DRY RUN"))
                self.assertNotIn("STILL FITTED", b)
                # Not even the comments mention another depth
                self.assertEqual(set(re.findall(r"Z ?(-[\d.]+)", b)), {"-0.01969", "-0.0197"})
                self.assertFalse(re.search("Z_Cut|Depth|RPM", b))
            self.assertEqual([t.count("G10 L20 P1 X0 Y0") for t in pen.values()], [1, 0, 0, 0])
        for bad in (dict(dry_run=2.0, pen=1.1), dict(dry_run=2.0, pen=0.0), dict(pen=0.5),
                    dict(dry_run=5.1, pen=0.5), dict(dry_run=5.1)):
            with self.assertRaises(BoardSteps.StepsError):
                self.run_steps(**bad)

    def test_dry_run_height_limit(self):
        text = "\n".join(["G21", "G53 G0 Z-1", "G53 G0 X1 Z-1", "G28", "G28 X0 Y0", "G91 G28 Z0", "G0 Z10",
                          "G0 X3", "G90", "g0 z+20", "G10 L20 P1 X0 Y0", "G00 Z2.0000", "G01 Z-1.8000",
                          "G00 Z2.0000", "M3 S900 G0 Z30", "G00 Z15.0000"])
        for pen, z in ((None, [5, 5, 2, 5, 5, 5]), (0.5, [5, 2, -0.5, 2, 5, 5])):
            out = [re.sub(r"\(.*", "", l).strip() for l in gcode_dry_run(text, 2.0, 2.0, pen, 5.0).split("\n")]
            self.assertEqual([float(v) for l in out for v in re.findall(r"Z(\S+)", l)], z)
            self.assertEqual([l for l in out if l and "Z" not in l],
                             ["G21", "G53 G0 X1", "G28 X0 Y0", "G91", "G0 X3", "G90", "G10 L20 P1 X0 Y0"])
        dialog = BoardSteps.StepsDialog(self.steps, self.dir)
        dialog.dry_height.setValue(20.0)
        self.assertEqual(dialog.dry_height.value(), 5.0)

    @staticmethod
    def drawn(text):
        """(lines and points below Z0, the commands, their heights) of a job."""
        commands = "\n".join(l if l.startswith("(MSG") else re.sub(r"\(.*", "", l).strip()
                             for l in text.split("\n"))
        x = y = z = None
        marks, heights = [], []
        for line in commands.split("\n"):
            if not re.match(r"G0?[01] ", line):
                continue
            words = {k: float(v) for k, v in re.findall(r"([XYZ])(-?[\d.]+)", line)}
            before = (x, y)
            x, y, z = words.get("X", x), words.get("Y", y), words.get("Z", z)
            if "Z" in words:
                heights.append(z)
            if z is not None and z < 0:
                mark = (before, (x, y))
                if not marks or marks[-1] != mark:  # Pecks
                    marks.append(mark)
        return marks, commands, heights

    def second_drill_file(self):
        """Another drill file: one hole of its own, and one that case1.drl has too."""
        x, y = self.first

        def init(obj, app):
            obj.tools = {"1": {"C": self.size}}
            obj.drills = [{"point": Point(x + 0.5, y + 0.0123), "tool": "1"},
                          {"point": Point(x, y), "tool": "1"}]
            obj.create_geometry()
        return self.fc.new_object("excellon", "unplated.drl", init)

    def test_choice_of_drill_files(self):
        second = self.second_drill_file()
        self.tool.drill_dia.set_value(0.05)
        self.pick(self.first, self.second)
        self.tool.on_create_alignment_holes()  # "Alignment Drills" is not offered
        dialog = BoardSteps.StepsDialog(self.steps, self.dir)
        self.assertEqual([obj for _, obj in dialog.drill_boxes], [self.drills, second])
        self.assertEqual(dialog.choices()[4], [self.drills, second])  # All, to start with

        def drilled():
            self.steps.run(*dialog.choices())
            with open(os.path.join(self.dir, "Axis - 1 Drill.nc")) as f:
                text = f.read()
            return len(self.holes(text)), re.search(r"\(Source: (.*)\)", text).group(1)

        count = len(self.drills.drills)
        # The hole in both files, an index hole, is not drilled in step 1
        self.assertEqual(drilled(), (count - 2 + 1, "case1.drl, unplated.drl"))
        dialog.drill_boxes[1][0].setChecked(False)
        self.assertEqual(drilled(), (count - 2, "case1.drl"))
        dialog.drill_boxes[1][0].setChecked(True)
        dialog.drill_boxes[0][0].setChecked(False)
        self.assertEqual(drilled(), (1, "unplated.drl"))
        # None: no drill step, and the index holes still get their size
        dialog.drill_boxes[1][0].setChecked(False)
        self.assertNotIn("1 Drill", dialog.files_label.text())
        self.assertIn("0 Index Drill", dialog.files_label.text())
        files, _ = self.steps.run(*dialog.choices())
        self.assertEqual([os.path.basename(f) for f in files],
                         ["Axis - 0 Index Drill.nc", "Axis - 2 Top.nc", "Axis - 3 Bottom.nc"])
        self.assertAlmostEqual(self.fc.collection.get_by_name("Axis - 0 Index Drill")
                               .job_info["tools"][0]["dia"], 1.2 / 25.4)


if __name__ == "__main__":
    unittest.main()
