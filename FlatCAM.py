############################################################
# FlatCAM: 2D Post-processing for Manufacturing            #
# http://flatcam.org                                       #
# Author: Juan Pablo Caram (c)                             #
# Date: 2/5/2014                                           #
# MIT Licence                                              #
############################################################

import logging
import os
import shutil
import subprocess
import sys
import traceback
import warnings

# The Python FlatCAM is installed for. Others on the same computer (such as
# MSYS2's python3, which Git Bash may find first) lack its libraries.
PYTHON_VERSION = "3.14"


def run_with_installed_python(error):
    """
    Called when a library FlatCAM needs can't be imported. On Windows,
    starts FlatCAM again with the Python it is installed for, through the
    "py" launcher, and exits with its exit code. Otherwise, or if that Python
    was already tried, exits with a message saying how to start FlatCAM.
    """
    py = shutil.which("py") if sys.platform == "win32" else None
    if py and not os.environ.get("FLATCAM_RELAUNCHED"):
        env = dict(os.environ, FLATCAM_RELAUNCHED="1")
        command = [py, "-" + PYTHON_VERSION, os.path.abspath(sys.argv[0])] + sys.argv[1:]
        sys.exit(subprocess.call(command, env=env))
    sys.exit("FlatCAM can't start: %s.\n"
             "This Python (%s, %s) doesn't have FlatCAM's libraries.\n"
             "Start FlatCAM with Python %s, for example:\n"
             "    py -%s FlatCAM.py\n"
             "or install them for this Python:\n"
             "    \"%s\" -m pip install -r requirements.txt"
             % (error, sys.executable, sys.version.split()[0], PYTHON_VERSION,
                PYTHON_VERSION, sys.executable))


try:
    from PyQt6 import QtCore, QtWidgets
    from FlatCAMApp import App
    from FlatCAMCommon import DEBUG
except ModuleNotFoundError as e:
    run_with_installed_python(e)


def debug_trace():
    """
    Set a tracepoint in the Python debugger that works with Qt
    :return: None
    """
    from PyQt6.QtCore import pyqtRemoveInputHook
    #from pdb import set_trace
    pyqtRemoveInputHook()
    #set_trace()


def excepthook(exc_type, exc_value, exc_tb):
    """
    PyQt6 aborts the application on any exception that escapes a Qt
    callback unless sys.excepthook is overridden. Keep running instead, as
    PyQt4 did, and print it with --debug. Without, it is shown in FlatCAM.
    Errors before the window is open are always printed.
    """
    if DEBUG or running is None:
        traceback.print_exception(exc_type, exc_value, exc_tb)
        return
    problem = " ".join(("%s: %s" % (exc_type.__name__, exc_value)).split())
    running.inform.emit("[error] Unexpected error: %s (start FlatCAM with --debug for details)" % problem)


running = None  # The App, once it is open


def quiet():
    """Keeps the libraries FlatCAM uses from printing warnings to the console."""
    if not sys.warnoptions:
        warnings.simplefilter("ignore")
    logging.getLogger().addHandler(logging.NullHandler())
    # Only now that Qt has started: it prints why if it can't
    QtCore.qInstallMessageHandler(lambda kind, context, message: None)


def main():
    global running
    debug_trace()
    sys.excepthook = excepthook

    # All X11 calling should be thread safe otherwise we have strange issues
    # QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_X11InitThreads)
    # NOTE: Never talk to the GUI from threads! This is why I commented the above.

    app = QtWidgets.QApplication(sys.argv)
    if not DEBUG:
        quiet()
    QtCore.QDir.setSearchPaths("share", ["share", "share/flatcam", "/usr/share/flatcam"])

    running = App()  # Kept, or it would be deleted
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
