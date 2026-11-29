"""
Reading and writing defaults.json: saving never leaves a damaged file, and
a file damaged by two copies of FlatCAM saving at once is recovered.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

from PyQt6 import QtWidgets

from FlatCAMApp import App


class DefaultsFileTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.tmpdir = tempfile.mkdtemp()
        self.fc.data_path = self.tmpdir
        self.path = os.path.join(self.tmpdir, "defaults.json")
        self.messages = []
        self.fc.inform.connect(self.messages.append)

    def tearDown(self):
        shutil.rmtree(self.tmpdir)

    def write(self, text):
        with open(self.path, "w") as f:
            f.write(text)

    def read(self):
        with open(self.path) as f:
            return f.read()

    def test_settings_followed_by_extra_text_are_recovered(self):
        # A shorter save over a longer one, as two copies saving at once left it
        good = json.dumps({"units": "MM", "cncjob_comments": False})
        damaged = good + 'cjob_split_drills": false}'
        self.write(damaged)
        self.fc.load_defaults()
        self.assertEqual(self.fc.defaults["units"], "MM")
        self.assertIs(self.fc.defaults["cncjob_comments"], False)
        self.assertEqual(json.loads(self.read()), json.loads(good))
        with open(self.path + ".bad") as f:
            self.assertEqual(f.read(), damaged)
        self.assertTrue(any("recovered" in m for m in self.messages))

    def test_unreadable_file_is_left_alone(self):
        self.write("not settings")
        units = self.fc.defaults["units"]
        self.fc.load_defaults()
        self.assertEqual(self.fc.defaults["units"], units)
        self.assertEqual(self.read(), "not settings")
        self.assertTrue(any("Failed to parse" in m for m in self.messages))

    def test_save_replaces_the_whole_file(self):
        # Settings only the file knows about are kept, and nothing of the
        # longer old file is left after the new settings.
        self.write(json.dumps({"other_setting": "x" * 5000}))
        self.fc.save_defaults(silent=True)
        saved = json.loads(self.read())
        self.assertEqual(saved["other_setting"], "x" * 5000)
        self.assertEqual(saved["units"], self.fc.defaults["units"])
        self.assertEqual(os.listdir(self.tmpdir), ["defaults.json"])

    def test_save_after_a_damaged_file_writes_a_whole_one(self):
        self.write(json.dumps({"units": "MM"}) + "}")
        self.fc.save_defaults(silent=True)
        self.assertEqual(json.loads(self.read())["units"], self.fc.defaults["units"])


if __name__ == "__main__":
    unittest.main()
