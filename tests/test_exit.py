import os
import subprocess
import sys
import tempfile
import time
import unittest

# Ends with the App and its QApplication still there, as the tests do. Counts
# the Qt objects left for PyQt to delete, which can crash: see clean_up_at_exit()
LEFT = """
import atexit, gc, sys
from PyQt6 import QtCore, QtWidgets, sip

@atexit.register  # Before FlatCAM's, so it runs after it
def count():
    left = [type(o).__name__ for o in gc.get_objects() if isinstance(o, QtCore.QObject)
            and not isinstance(o, QtCore.QCoreApplication) and not sip.isdeleted(o) and sip.ispyowned(o)
            and o.thread() == QtCore.QThread.currentThread()]
    print("LEFT", left, flush=True)

from FlatCAMApp import App
app = QtWidgets.QApplication(sys.argv)
fcs = [App(user_defaults=False), App(user_defaults=False)]
fcs[0].open_gerber("tests/gerber_files/simple1.gbr")
fcs[0].open_excellon("tests/excellon_files/case1.drl")
app.processEvents()
"""

# The program itself, its window closed while a long task runs
BUSY = """
import time
from PyQt6 import QtCore
import FlatCAM

def start():
    app = App()
    app.worker_task.emit({"fcn": time.sleep, "params": [60]})
    QtCore.QTimer.singleShot(500, app.ui.close)
    return app

App = FlatCAM.App
FlatCAM.App = start
FlatCAM.main()
"""


class ExitTestCase(unittest.TestCase):

    def run_python(self, code):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, APPDATA=home, HOME=home, QT_QPA_PLATFORM="offscreen",
                       PYTHONPATH=os.pathsep.join(p or os.getcwd() for p in sys.path))
            done = subprocess.run([sys.executable, "-c", code], env=env, timeout=50,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = done.stdout.decode(errors="replace")
        self.assertEqual(done.returncode, 0, output)
        return output

    def test_no_qt_objects_are_left(self):
        self.assertEqual(self.run_python(LEFT).strip(), "LEFT []")

    def test_closing_during_a_long_task(self):
        start = time.time()
        self.assertEqual(self.run_python(BUSY), "")
        self.assertLess(time.time() - start, 20)  # Does not wait for it


if __name__ == '__main__':
    unittest.main()
