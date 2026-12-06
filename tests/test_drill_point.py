"""
Drilling deep enough for the drill bit's point, and each cutter's spindle
speed from the Tool tab (with a warning when it has none).
"""

import math
import re
import sys
import time
import unittest

from PyQt6 import QtWidgets

from FlatCAMApp import App
import ToolLibrary

INCH = 25.4


class ToolTabTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.library = self.fc.tool_library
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

    def drill_job(self):
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        drills = self.fc.collection.get_by_name('case1.drl')
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active('case1.drl')
        self.app.processEvents()
        drills.ui.tools_table.selectAll()
        drills.on_create_cncjob_button_click()
        job = self.wait_for('case1.drl_cnc')
        for _ in range(10):
            self.app.processEvents()
        return job

    @staticmethod
    def depths(gcode):
        return sorted({float(z) for z in re.findall(r"G01 Z(-[\d.]+)", gcode)})


class DrillPointTestCase(ToolTabTestCase):

    def test_point_length(self):
        # (dia / 2) / tan(59 degrees): about 0.3 x the diameter
        self.assertAlmostEqual(ToolLibrary.drill_point_length(1.0, 118.0), 0.30043, places=5)
        self.assertAlmostEqual(ToolLibrary.drill_point_length(3.175, 118.0), 0.9539, places=4)
        self.assertAlmostEqual(ToolLibrary.drill_point_length(2.0, 90.0), 1.0)

    def test_drill_bits_have_a_point_angle(self):
        bit = self.library.get_tool(4)
        self.assertEqual(bit["angle"], 118.0)
        bit["angle"] = 0.0  # As saved before the angle was used for drills
        self.assertEqual(self.library.get_tool(4)["angle"], 118.0)
        self.assertNotIn(ToolLibrary.DRILL, self.library.NOT_FOR["angle"])

    def added_tool(self):
        return self.library.tools()[-1]

    def test_added_drill_bit_gets_118(self):
        # Added as an end mill, then made a drill bit
        self.library.table.clearSelection()
        self.library.on_add_tool()
        row = self.library.table.rowCount() - 1
        self.assertEqual(self.added_tool()["type"], ToolLibrary.ENDMILL)
        combo = self.library.table.cellWidget(row, 1)
        combo.setCurrentIndex(combo.findData(ToolLibrary.DRILL))
        self.assertEqual(self.added_tool()["angle"], 118.0)

        # Added with a drill bit selected: a drill bit straight away
        self.library.table.selectRow(3)
        self.library.on_add_tool()
        self.assertEqual(self.added_tool()["type"], ToolLibrary.DRILL)
        self.assertEqual(self.added_tool()["angle"], 118.0)
        self.app.processEvents()
        self.assertEqual(self.library.table.item(self.library.table.rowCount() - 1, 3).text(), "118.0")

        # Angle cleared or 0: back to 118
        for text in ("", "0"):
            self.added_tool()["angle"] = 90.0
            item = self.library.table.item(self.library.table.rowCount() - 1, 3)
            item.setText(text)
            self.assertEqual(self.added_tool()["angle"], 118.0, repr(text))

    def test_each_bit_drills_deeper_by_its_point(self):
        self.assertTrue(self.library.point_cb.isChecked())  # On by default
        job = self.drill_job()
        cutz = -1.8 / INCH
        for part in job.gcode_parts["tools"]:
            point = ToolLibrary.drill_point_length(part["dia"] * INCH, 118.0) / INCH
            self.assertEqual(self.depths(part["gcode"]), [round(cutz - point, 4)], part["name"])
        header = job.header_comments()
        dia = job.job_info["tools"][0]["dia"]
        point = ToolLibrary.drill_point_length(dia * INCH, 118.0) / INCH
        self.assertIn("(  Depth: Z %.4g in [Z_Cut %.4g in plus the drill point, %.4g in])"
                      % (cutz - point, cutz, point), header)

    def test_point_angle_of_the_bit_is_used(self):
        for bit in self.library.drill_bits():
            bit["angle"] = 90.0
        job = self.drill_job()
        part = job.gcode_parts["tools"][0]
        self.assertEqual(self.depths(part["gcode"]), [round(-1.8 / INCH - part["dia"] / 2, 4)])

    def test_unticked_drills_to_cut_z(self):
        self.library.point_cb.setChecked(False)
        self.assertFalse(self.fc.defaults["cutting_operations"]["drilling"]["point"])
        job = self.drill_job()
        self.assertEqual(self.depths(job.gcode), [round(-1.8 / INCH, 4)])
        self.assertFalse(any("Depth:" in l for l in job.header_comments()))

    def test_without_the_tool_tabs_bits_each_holes_size_is_allowed_for(self):
        # "Drill bits above" unticked: the object's own Cut Z, with a 118
        # degree point the size of each hole
        self.library.drilling_cb.setChecked(False)
        job = self.drill_job()
        drills = self.fc.collection.get_by_name('case1.drl')
        cutz = drills.options["drillz"]
        expected = sorted({round(cutz - ToolLibrary.drill_point_length(t["C"], 118.0), 4)
                           for t in drills.tools.values()})
        self.assertEqual(self.depths(job.gcode), expected)
        self.assertIn("M03 S10000", job.gcode)  # The object has no speed: the default

    def test_index_holes_deeper_by_the_point_too(self):
        self.fc.open_excellon('tests/excellon_files/case1.drl', outname='holes')
        hole = self.fc.collection.get_by_name('holes').drills[0]["point"]
        tool = self.fc.dblsidedtool
        tool.run()
        tool.origin_cb.setChecked(False)
        tool.alignment_holes.setText("(%.4f, %.4f)" % (hole.x, hole.y))
        tool.index_deeper_cb.setChecked(True)
        tool.index_depth.set_value(0.1)
        job = self.drill_job()
        coords = "X%.4f Y%.4f" % (hole.x, hole.y)
        part = [p for p in job.gcode_parts["tools"] if coords in p["gcode"]][0]
        point = ToolLibrary.drill_point_length(part["dia"] * INCH, 118.0) / INCH
        after = part["gcode"].split(coords, 1)[1]
        self.assertEqual(min(self.depths(after.split("G00 X", 1)[0])), round(-0.1 - point, 4))


class SpindleSpeedTestCase(ToolTabTestCase):

    def test_drill_bits_use_their_speed_and_warn_without_one(self):
        for bit in self.library.drill_bits():
            bit["spindle"] = 12000 if bit["dia"] < 1.0 else None
        job = self.drill_job()
        speeds = {p["name"]: re.findall(r"M03 S(\d+)", p["gcode"]) for p in job.gcode_parts["tools"]}
        self.assertEqual(speeds["Drill 0.6mm"], ["12000"])
        self.assertEqual(speeds["Drill 1.2mm"], ["10000"])
        self.assertEqual(self.messages[-1],
                         "[warning] No spindle speed set for Drill 1.0mm, Drill 1.2mm: they run at "
                         "the default 10000 RPM. Set their Spindle (RPM) in the Tool tab.")

    def test_all_bits_with_a_speed_no_warning(self):
        for bit in self.library.drill_bits():
            bit["spindle"] = 9000
        self.drill_job()
        self.assertFalse(any("No spindle speed" in m for m in self.messages))

    def test_isolation_uses_the_cutters_speed_set_after_the_geometry_was_made(self):
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.fc.collection.get_by_name('simple1.gbr').isolate(passes=1, combine=True)
        geo = self.wait_for('simple1.gbr_iso')
        self.assertEqual(geo.options["tool_id"], 1)  # The V-bit, which has no speed yet
        geo.generatecncjob(use_thread=False, outname="no_speed")
        job = self.fc.collection.get_by_name("no_speed")
        self.assertIn("M03 S10000", job.gcode)
        self.assertEqual(self.messages[-1],
                         "[warning] No spindle speed set for V-bit 30° 0.1mm: it runs at the "
                         "default 10000 RPM. Set its Spindle (RPM) in the Tool tab.")

        # Speed set in the Tool tab afterwards: used, without a warning
        self.library.get_tool(1)["spindle"] = 15000
        self.messages.clear()
        geo.generatecncjob(use_thread=False, outname="with_speed")
        job = self.fc.collection.get_by_name("with_speed")
        self.assertIn("M03 S15000", job.gcode)
        self.assertIn("(Spindle Speed: 15000 RPM)", job.header_comments())
        self.assertFalse(any("No spindle speed" in m for m in self.messages))

    def test_default_speed_from_the_tool_tab(self):
        self.fc.defaults["cutting_job_end"]["spindle"] = 8000
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.fc.collection.get_by_name('simple1.gbr').isolate(passes=1, combine=True)
        geo = self.wait_for('simple1.gbr_iso')
        geo.generatecncjob(use_thread=False)
        self.assertIn("M03 S8000", self.fc.collection.get_by_name("simple1.gbr_iso_cnc").gcode)
        self.assertIn("the default 8000 RPM", self.messages[-1])


if __name__ == "__main__":
    unittest.main()
