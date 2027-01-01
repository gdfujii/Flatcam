import os
import subprocess
import sys
import tempfile
import unittest

# Starts FlatCAM as usual, opens a file, has an error happen in a Qt callback,
# and shows on the last line what FlatCAM said about it
RUN = """
import os, sys, logging, warnings
from PyQt6 import QtCore
import FlatCAM

def start():
    app = App()
    said = []
    app.inform.connect(said.append)

    def fail():
        raise ValueError("went wrong")

    def finish():
        sys.stdout.flush()
        sys.stderr.flush()
        with open(os.environ["SAID"], "w") as f:
            f.write("\\n".join(said))
        os._exit(0)

    def use():
        app.open_gerber("tests/gerber_files/simple1.gbr")
        logging.getLogger("matplotlib").warning("library warning")
        warnings.warn("python warning")
        QtCore.qWarning("qt warning")

    QtCore.QTimer.singleShot(0, use)
    QtCore.QTimer.singleShot(100, fail)
    QtCore.QTimer.singleShot(1000, finish)
    return app

App = FlatCAM.App
App.version_check = lambda self: None
FlatCAM.App = start
FlatCAM.main()
"""


class ConsoleTestCase(unittest.TestCase):

    def run_flatcam(self, *args):
        with tempfile.TemporaryDirectory() as home:
            said = os.path.join(home, "said.txt")
            env = dict(os.environ, APPDATA=home, HOME=home, SAID=said, QT_QPA_PLATFORM="offscreen",
                       PYTHONPATH=os.pathsep.join(p or os.getcwd() for p in sys.path))
            done = subprocess.run([sys.executable, "-c", RUN] + list(args), env=env, timeout=120,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            output = done.stdout.decode(errors="replace")
            self.assertEqual(done.returncode, 0, output)
            with open(said) as f:
                return output, f.read()

    def test_nothing_is_printed(self):
        output, said = self.run_flatcam()
        self.assertEqual(output, "")
        self.assertIn("[error] Unexpected error: ValueError: went wrong", said)

    def test_debug_prints(self):
        output, said = self.run_flatcam("--debug")
        for text in ("[DEBUG][MainThread]", "[DEBUG] ", "Traceback", "ValueError: went wrong",
                     "library warning", "python warning"):  # Qt's may go to the debugger on Windows
            self.assertIn(text, output)
        self.assertNotIn("Unexpected error", said)


if __name__ == '__main__':
    unittest.main()
