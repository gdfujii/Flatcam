"""
Checks the FlatCAM package installed for this Python, not the source folder:

    python .github/check_installed.py tests      All tests, on the installed copy
    python .github/check_installed.py start CMD  CMD starts FlatCAM and it keeps running
"""

import glob
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

# Without the version check, whose thread can still be running when the tests end,
# and without the debug messages
RUN_TEST = ("import logging, sys, unittest; from FlatCAMApp import App; "
            "App.version_check = lambda self: None; logging.disable(logging.CRITICAL); "
            "unittest.main(module=None, argv=['unittest'] + sys.argv[1:])")

SOURCE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def environment(**more):
    """With empty settings, and no network, so no version check at flatcam.org."""
    home = tempfile.mkdtemp()
    return dict(os.environ, APPDATA=home, HOME=home, http_proxy="http://127.0.0.1:9",
                https_proxy="http://127.0.0.1:9", **more)


def report(problem):
    """Shows ``problem`` on the page of the GitHub Actions run, outside the log."""
    if "GITHUB_ACTIONS" in os.environ:
        print("::error::" + problem.replace("%", "%25").replace("\r", "").replace("\n", "%0A"), flush=True)


def run_tests():
    sys.path = [p for p in sys.path if os.path.abspath(p or ".") != SOURCE]
    spec = importlib.util.find_spec("FlatCAMApp")
    if spec is None:
        sys.exit("FlatCAM is not installed for this Python.")
    # FlatCAM changes to the folder its icons are in, where tests look for their files
    folder = os.path.join(os.path.dirname(spec.origin), "flatcam_files")
    shutil.copytree(os.path.join(SOURCE, "tests"), os.path.join(folder, "tests"), dirs_exist_ok=True)
    print("Testing", spec.origin, flush=True)

    def run(path):
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            done = subprocess.run([sys.executable, "-X", "faulthandler", "-c", RUN_TEST, "tests." + name],
                                  cwd=folder, env=environment(QT_QPA_PLATFORM="offscreen"), timeout=600,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            return name, done.returncode, done.stdout.decode(errors="replace")
        except subprocess.TimeoutExpired:
            return name, "took too long", ""

    failed = []
    with ThreadPoolExecutor(3) as pool:
        for name, code, output in pool.map(run, sorted(glob.glob(os.path.join(SOURCE, "tests", "test_*.py")))):
            ran = [line for line in output.splitlines() if line.startswith("Ran ")]
            print("%-24s %s %s" % (name, "ok    " if code == 0 else "FAILED", "".join(ran)), flush=True)
            if code != 0:
                failed.append(name)
                print("exit code", code, "\n" + output[-6000:], flush=True)
                report("%s: exit code %s\n%s" % (name, code, output[-3000:]))
    sys.exit("Failed: " + ", ".join(failed) if failed else 0)


def start(command):
    with tempfile.TemporaryFile() as log:
        # With --debug, errors while it runs are printed
        program = subprocess.Popen(command + ["--debug"], cwd=tempfile.mkdtemp(), env=environment(),
                                   stdout=log, stderr=subprocess.STDOUT)
        time.sleep(25)
        code = program.poll()
        if code is None:
            program.terminate()
            program.wait(30)
        log.seek(0)
        output = log.read().decode(errors="replace")
    if code is not None or "Traceback" in output:
        for plugin in glob.glob(os.path.join(sys.prefix, "lib/python3*/site-packages/PyQt6/Qt6/plugins/platforms/libqxcb.so")):
            libraries = subprocess.run(["ldd", plugin], capture_output=True, text=True).stdout
            output += "\n".join(l for l in libraries.splitlines() if "not found" in l)
        problem = "FlatCAM did not start properly (exit code %s):\n%s" % (code, output[-3000:])
        report(problem)
        sys.exit(problem)
    print("FlatCAM started and kept running.")


if __name__ == "__main__":
    if sys.argv[1:] == ["tests"]:
        run_tests()
    elif sys.argv[1:2] == ["start"] and len(sys.argv) > 2:
        start(sys.argv[2:])
    else:
        sys.exit(__doc__)
