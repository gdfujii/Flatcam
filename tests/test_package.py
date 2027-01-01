"""
The installable package (pyproject.toml) has every module and icon.
"""

import glob
import os
import re
import tomllib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "pyproject.toml")), "not the source folder")
class PackageTestCase(unittest.TestCase):

    def setUp(self):
        with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
            self.setuptools = tomllib.load(f)["tool"]["setuptools"]
        self.modules = {os.path.splitext(os.path.basename(p))[0]
                        for p in glob.glob(os.path.join(ROOT, "*.py"))} - {"make_win32"}

    def test_every_module_is_listed(self):
        self.assertEqual(set(self.setuptools["py-modules"]), self.modules)

    def test_every_icon_is_in_the_folder_that_is_packaged(self):
        self.assertEqual(self.setuptools["package-dir"], {"flatcam_files.share": "share"})
        icons = os.listdir(os.path.join(ROOT, "share"))  # Exact case, as on Linux
        for module in self.modules:
            with open(os.path.join(ROOT, module + ".py"), encoding="utf-8") as f:
                for icon in re.findall(r"['\"]share/([\w.]+\.\w+)['\"]", f.read()):
                    self.assertIn(icon, icons, module)


if __name__ == "__main__":
    unittest.main()
