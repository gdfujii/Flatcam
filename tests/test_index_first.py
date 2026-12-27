"""
The drill file drills the index holes first and sets X0 Y0 at the first one.
"""

import os
import re
import shutil
import sys
import tempfile
import time
import unittest

from PyQt6 import QtWidgets

from FlatCAMApp import App

ORIGIN = "G54\nG10 L20 P1 X0 Y0\n"


class IndexHolesFirstTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.messages = []
        self.fc.inform.connect(self.messages.append)
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.drills = self.fc.collection.get_by_name('case1.drl')
        self.tool = self.fc.dblsidedtool
        self.tool.run()
        # Two holes of the largest size, which would be drilled last, neither
        # of them the first of that size
        size = max(self.drills.tools, key=lambda t: self.drills.tools[t]["C"])
        same = [(d["point"].x, d["point"].y) for d in self.drills.drills if d["tool"] == size]
        self.assertGreater(len(same), 2)
        self.first, self.second = same[-1], same[-2]
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def pick(self):
        self.tool.alignment_holes.setText("(%.4f, %.4f), (%.4f, %.4f)" % (self.first + self.second))

    def job(self):
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active('case1.drl')
        self.app.processEvents()
        self.drills.ui.tools_table.selectAll()
        self.drills.on_create_cncjob_button_click()
        end = time.time() + 20
        while time.time() < end:
            self.app.processEvents()
            job = self.fc.collection.get_by_name('case1.drl_cnc')
            if job is not None:
                return job
            time.sleep(0.05)
        self.fail("No job")

    @staticmethod
    def drilled(job):
        return [(float(x), float(y)) for x, y in
                re.findall(r"G00 X(-?[\d.]+) ?Y(-?[\d.]+)\n(?=G01 Z)", job.gcode)]

    def check(self, job):
        holes = self.drilled(job)
        self.assertEqual(len(holes), len(self.drills.drills))  # None lost or repeated
        self.assertEqual(holes[0], (0.0, 0.0))
        self.assertAlmostEqual(holes[1][0], self.second[0] - self.first[0], places=3)
        self.assertAlmostEqual(holes[1][1], self.second[1] - self.first[1], places=3)
        # X0 Y0 is set once, before anything moves in X or Y
        self.assertEqual(job.gcode.count("G10"), 1)
        before = job.gcode.split(ORIGIN)[0]
        self.assertNotRegex(before, "[XY]")
        self.assertTrue(job.gcode.rstrip().endswith("G00 X0.0000 Y0.0000"))

    def test_with_the_tool_tabs_bits(self):
        self.pick()
        self.fc.defaults["cutting_job_end"]["return_to_origin"] = False
        job = self.job()  # Always ends where it has to be started from
        self.check(job)
        tools = job.job_info["tools"]
        self.assertEqual(tools[0]["tool"], "1")
        self.assertEqual(tools[0]["dia"], max(t["dia"] for t in tools))
        self.assertEqual([t["tool"] for t in tools], [s["tool"] for s in job.gcode_parts["tools"]])
        self.assertTrue(any("bit over index hole 1" in m for m in self.messages))
        self.assertTrue(any("START WITH THE BIT OVER INDEX HOLE 1" in l for l in job.header_comments()))

    def test_with_the_files_own_tools(self):
        self.fc.tool_library.drilling_cb.setChecked(False)
        self.pick()
        self.check(self.job())

    def test_setting_the_origin_is_not_drawn_as_a_move(self):
        self.pick()
        job = self.job()
        parsed = [(g["geom"].wkt, g["kind"]) for g in job.gcode_parsed]
        job.gcode = job.gcode.replace(ORIGIN, "")
        self.assertEqual([(g["geom"].wkt, g["kind"]) for g in job.gcode_parse()], parsed)

    def test_exported(self):
        self.pick()
        job = self.job()
        path = os.path.join(self.dir, "board.nc")
        job.export_gcode(path, comments=True, split=False)
        with open(path) as f:
            self.assertIn("G10 L20 P1 X0 Y0 (Set X0 Y0 here, over index hole 1)", f.read())
        # One file per bit: only the first sets X0 Y0
        texts = []
        for name in job.export_gcode(path, comments=False, split=True):
            with open(name) as f:
                texts.append(f.read())
        self.assertGreater(len(texts), 1)
        self.assertEqual([t.count("G10 L20 P1 X0 Y0") for t in texts], [1] + [0] * (len(texts) - 1))

    def test_origin_not_at_hole_1(self):
        self.tool.origin_cb.setChecked(False)
        self.pick()
        job = self.job()
        self.assertNotIn("G10", job.gcode)
        self.assertEqual(self.drilled(job)[0], (round(self.first[0], 4), round(self.first[1], 4)))
        self.assertTrue(any("does not set X0 Y0" in m for m in self.messages))

    def test_without_index_holes(self):
        job = self.job()
        self.assertNotIn("G10", job.gcode)
        dias = [s["dia"] for s in job.gcode_parts["tools"]]
        self.assertEqual(dias, sorted(dias))


if __name__ == "__main__":
    unittest.main()
