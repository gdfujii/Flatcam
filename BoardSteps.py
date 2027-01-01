"""
File -> Generate and Export All G-Code: every job of a board, made with the
default settings and saved as files numbered in the order they are run:

    Board - 0 Index Drill.nc    The alignment pin holes only. Sets X0 Y0.
    Board - 1 Drill.nc          All other holes, first those that take the
                                bit still fitted from step 0.
    Board - 2 Top.nc            Isolation of the top copper
    Board - 3 Bottom.nc         Isolation of the bottom copper, mirrored

or, for a dry run with the spindle off, "Board - 0 Index Drill PEN DRY RUN.nc"
and so on, which draw the job with a pen in the holder (pen_holder/), or
"... DRY RUN.nc", the same moves in the air above the board.
"""

import logging
import os
import re

from PyQt6 import QtCore, QtWidgets
from shapely.geometry import Point

from FlatCAMObj import FlatCAMExcellon, FlatCAMGerber
from camlib import DRY_RUN_TOP

log = logging.getLogger('base')

INDEX, DRILL, TOP, BOTTOM = "0 Index Drill", "1 Drill", "2 Top", "3 Bottom"

# How far (mm) the pen is pushed up in its holder while it draws. More lets
# its tapered barrel wobble.
PEN_PRESS, PEN_PRESS_MAX = 0.5, 1.0

# Option marking the objects made here, which the next run replaces
MADE_HERE = "board_step"

# Names of the copper layers. Other layers of the same side are not copper.
TOP_NAME = re.compile(r"top|\bf[._ ]?cu|\.gtl$", re.IGNORECASE)
BOTTOM_NAME = re.compile(r"bot(tom)?|\bb[._ ]?cu|\.gbl$", re.IGNORECASE)
NOT_COPPER = re.compile(r"mask|resist|silk|legend|paste|stencil|outline|profile|assembly|courtyard|fab",
                        re.IGNORECASE)


class StepsError(Exception):
    """The steps can't be made; the message says why."""


class BoardSteps:

    def __init__(self, app):
        self.app = app
        self.dblsided = app.dblsidedtool

    ### What there is to work with

    def gerbers(self):
        return [o for o in self.app.collection.get_list() if isinstance(o, FlatCAMGerber)]

    def drill_files(self):
        """The board's own drill files: not the alignment drills made by the Double-Sided PCB Tool."""
        return [o for o in self.app.collection.get_list()
                if isinstance(o, FlatCAMExcellon) and not self.dblsided.is_alignment_drill(o)]

    def guess_copper(self):
        """
        (top, bottom) copper Gerbers, None where not known: the bottom is
        the one chosen in the Double-Sided PCB Tool, or else told by its
        name; the top is told by its name, or is the only one left.
        """
        gerbers = self.gerbers()

        def named(pattern, objects):
            found = [g for g in objects if pattern.search(g.options["name"])
                     and not NOT_COPPER.search(g.options["name"])]
            return found[0] if len(found) == 1 else None

        self.dblsided.choose_bottom_layer()
        bottom = self.dblsided.bottom_object
        if bottom not in gerbers:
            bottom = named(BOTTOM_NAME, gerbers)
        rest = [g for g in gerbers if g is not bottom]
        top = named(TOP_NAME, rest) or (rest[0] if len(rest) == 1 else None)
        return top, bottom

    def guess_name(self, top, bottom):
        """The board's name, "Axis" from "Axis - Top Copper.gbr", or else the project's."""
        for obj, pattern in ((top, TOP_NAME), (bottom, BOTTOM_NAME)):
            if obj is not None:
                name = obj.options["name"]
                match = pattern.search(name)
                stem = name[:match.start()].strip(" -_.") if match else ""
                if stem:
                    return stem
        if self.app.project_filename:
            return os.path.splitext(os.path.basename(self.app.project_filename))[0]
        return "Board"

    def steps(self, top, bottom, drills=None):
        """The steps there is something to do in (see run())."""
        steps = []
        if self.dblsided.alignment_holes.text().strip():
            steps.append(INDEX)
        if self.drill_files() if drills is None else drills:
            steps.append(DRILL)
        if top is not None:
            steps.append(TOP)
        if bottom is not None:
            steps.append(BOTTOM)
        return steps

    @staticmethod
    def filename(folder, name, step, dry_run=None, pen=None):
        kind = "" if dry_run is None else " DRY RUN" if pen is None else " PEN DRY RUN"
        return os.path.join(folder, "%s - %s%s.nc" % (name, step, kind))

    ### Making the steps

    def run(self, folder, name, top, bottom, drills=None, dry_run=None, pen=None):
        """
        Generates every step, then saves them: nothing is saved unless all
        could be generated.

        :param folder: Where to save the files.
        :param name: Start of the file names.
        :param top: Top copper Gerber, or None.
        :param bottom: Bottom copper Gerber, or None.
        :param drills: The drill files to use (default: all, see drill_files()).
        :param dry_run: For a dry run, how far (mm) above the board the tool
            stays. The jobs in the project are the real ones either way.
        :param pen: To draw the dry run with a pen, how far (mm) below Z0 it
            is pressed. It is lifted to ``dry_run`` in between.
            Either way, nothing goes higher than DRY_RUN_TOP above Z0.
        :return: (names of the files, warnings given along the way)
        """
        if pen is not None and (dry_run is None or not 0 < pen <= PEN_PRESS_MAX):
            raise StepsError("The pen can be pressed down by up to %g mm, in a dry run." % PEN_PRESS_MAX)
        if dry_run is not None and not 0 < dry_run <= DRY_RUN_TOP:
            raise StepsError("A dry run can go up to %g mm above Z0." % DRY_RUN_TOP)
        said = []
        self.app.inform.connect(said.append)
        try:
            jobs = self.generate(name, top, bottom, drills)
            files = []
            unit = 25.4 if self.app.options["units"].upper() == "IN" else 1.0
            height, press = (None if v is None else v / unit for v in (dry_run, pen))
            for step, job in jobs:
                # The project's text before and after, as in a job exported by hand
                files += job.export_gcode(self.filename(folder, name, step, dry_run, pen),
                                          preamble=str(job.options["prepend"]),
                                          postamble=str(job.options["append"]), split=False,
                                          dry_run=height, pen=press)
        finally:
            self.app.inform.disconnect(said.append)
        warnings = []
        for message in said:
            text = re.sub(r"^\[\w+\]\s*", "", message)
            if message.startswith("[warning]") and text not in warnings:
                warnings.append(text)
        self.app.inform.emit("Saved %d G-code files to %s" % (len(files), folder))
        return files, warnings

    def generate(self, name, top, bottom, drills=None):
        """:return: [(step, CNC job)]"""
        tool = self.dblsided
        if drills is None:
            drills = self.drill_files()
        if top is not None and top is bottom:
            raise StepsError("The top and bottom copper are the same object.")

        # Leaves a bottom mirrored on the plot by hand as it is
        if bottom is not None and bottom is not tool.bottom_object:
            tool.set_bottom(bottom)

        # X0 Y0 at alignment hole 1, and the mirror axis, before anything is made
        if tool.pick_button.isChecked():
            tool.pick_button.setChecked(False)
        tool.apply_holes()
        if bottom is not None and bottom.options.get("side") == tool.BOTTOM \
                and tool.bottom_mirror(bottom.options["name"]) is None:
            raise StepsError("The bottom copper needs a mirror axis: pick alignment holes 1 and 2 "
                             "in the Double-Sided PCB Tool.")

        index, others = self.sort_holes(bottom is not None, drills)
        if not (index or others or top or bottom):
            raise StepsError("There is nothing to make G-code from: open the board's Gerber and "
                             "drill files first.")
        if bottom is not None and not index:
            self.app.inform.emit("[warning] There are no alignment holes, so there is no index drill "
                                 "step and no file sets X0 Y0.")

        for obj in [o for o in self.app.collection.get_list() if o.options.get(MADE_HERE)]:
            self.app.delete_object(obj)

        jobs = []
        fitted = None
        if index:
            job = self.drill_job("Alignment holes", index, "%s - %s" % (name, INDEX), index_step=True)
            jobs.append((INDEX, job))
            fitted = job.gcode_parts["tools"][-1]["dia"]
        if others:
            source = ", ".join(o.options["name"] for o in drills)
            jobs.append((DRILL, self.drill_job(source, others, "%s - %s" % (name, DRILL),
                                               fitted_dia=fitted)))
        for step, gerber in ((TOP, top), (BOTTOM, bottom)):
            if gerber is not None:
                jobs.append((step, self.isolation_job(gerber, "%s - %s" % (name, step))))
        return jobs

    def sort_holes(self, double_sided, drills):
        """
        The holes to drill, [(x, y, diameter)]: (index holes, all others in
        the ``drills`` files). An index hole that is a hole of the board, in
        those files or else in any other drill file, is that hole's size;
        otherwise it is the Double-Sided PCB Tool's "Drill diam.". No hole is
        in both lists, or twice in one.
        """
        tool = self.dblsided

        def holes_of(files):
            holes = {}
            for obj in files:
                for drill in obj.drills:
                    hole = (drill["point"].x, drill["point"].y, obj.tools[drill["tool"]]["C"])
                    # Joined drill files hold the same holes again
                    holes.setdefault(tuple(round(v, 4) for v in hole), hole)
            return list(holes.values())

        board = holes_of(drills)
        unused = holes_of([f for f in self.drill_files() if f not in drills])

        if not tool.typed_holes():
            return [], board
        pins = tool.pin_holes(mirrored=double_sided)
        if pins is None:
            raise StepsError("Set the mirror axis in the Double-Sided PCB Tool.")

        def board_size(place):
            for holes in (board, unused):
                sizes = [h[2] for h in holes if tool.same_place(h, place)]
                if sizes:
                    return max(sizes)
            return None

        index = []
        for place, n in pins:
            dia = board_size(place) or board_size(tool.typed_holes()[n]) or self.pin_size()
            if not dia:
                raise StepsError("Enter the size of the alignment holes in the Double-Sided PCB Tool "
                                 "(Drill diam.): they are not holes of the board's drill files.")
            index.append(place + (dia,))
        others = [h for h in board if not any(tool.same_place(h, place) for place, _ in pins)]
        return index, others

    def pin_size(self):
        try:
            return self.dblsided.drill_dia.get_value()
        except Exception:
            return None

    def drill_job(self, source, holes, job_name, **how):
        """A CNC job drilling ``holes`` with the default drilling settings."""
        exc = FlatCAMExcellon(source)
        exc.units = self.app.options["units"]
        for option, value in self.app.options.items():
            if option.startswith("excellon_"):
                exc.options[option[len("excellon_"):]] = value
        sizes = sorted({round(h[2], 4) for h in holes})
        exc.tools = {str(n): {"C": dia} for n, dia in enumerate(sizes, 1)}
        exc.drills = [{"point": Point(x, y), "tool": str(sizes.index(round(dia, 4)) + 1)}
                      for x, y, dia in holes]
        job = exc.generate_cncjob(list(exc.tools), job_name, use_thread=False, toolchange=True, **how)
        job.options[MADE_HERE] = True
        return job

    def isolation_job(self, gerber, job_name):
        """Isolation geometry of ``gerber`` with the default settings, and its CNC job."""
        options = self.app.options
        geo_name = gerber.options["name"] + "_auto_iso"
        gerber.isolate(passes=int(options["gerber_isopasses"]), overlap=options["gerber_isooverlap"],
                       outname=geo_name, combine=True)
        geo = self.app.collection.get_by_name(geo_name)
        if geo is None:
            raise StepsError("Could not make the isolation geometry of %s." % gerber.options["name"])
        geo.options[MADE_HERE] = True
        job = geo.generatecncjob(outname=job_name, use_thread=False)
        if job is None:
            raise StepsError("Could not make the G-code of %s." % gerber.options["name"])
        job.options[MADE_HERE] = True
        return job


class StepsDialog(QtWidgets.QDialog):
    """Which copper is which, which drill files to use, and where the files go."""

    def __init__(self, steps, folder, parent=None):
        QtWidgets.QDialog.__init__(self, parent)
        self.steps = steps
        self.setWindowTitle("Generate and Export All G-Code")
        self.setMinimumWidth(560)
        form = QtWidgets.QFormLayout(self)

        top, bottom = steps.guess_copper()
        self.top_combo = self._copper_combo(top)
        self.bottom_combo = self._copper_combo(bottom)
        form.addRow("Top copper:", self.top_combo)
        form.addRow("Bottom copper:", self.bottom_combo)

        # A choice of drill files only if there is one to make
        self.drill_boxes = []
        files = steps.drill_files()
        if len(files) > 1:
            boxes = QtWidgets.QVBoxLayout()
            for obj in files:
                box = QtWidgets.QCheckBox("%s (%d holes)" % (obj.options["name"].replace("&", "&&"),
                                                             len(obj.drills)))
                box.setChecked(True)
                box.setToolTip("Drill this file's holes. A hole that is in more than one of the "
                               "ticked files is drilled once.")
                box.toggled.connect(self.show_files)
                boxes.addWidget(box)
                self.drill_boxes.append((box, obj))
            form.addRow("Drill files:", boxes)

        self.name_entry = QtWidgets.QLineEdit(steps.guess_name(top, bottom))
        self.name_entry.setToolTip("Start of the file names.")
        form.addRow("Board name:", self.name_entry)

        self.folder_entry = QtWidgets.QLineEdit(folder)
        browse = QtWidgets.QPushButton("Browse...")
        browse.clicked.connect(self.on_browse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.folder_entry, 1)
        row.addWidget(browse)
        form.addRow("Folder:", row)

        # Off each time the window opens
        self.dry_cb = QtWidgets.QCheckBox("Motor off,")
        self.dry_cb.setToolTip(
            "Files to try the job out: the same moves, but the spindle is "
            "never started. They are saved next to the real files.")
        self.dry_how = QtWidgets.QComboBox()
        self.dry_how.addItems(["draw with the pen", "stay above the board"])
        self.dry_how.setToolTip(
            "Draw with the pen: for a pen in the pen holder, and no bit in the "
            "spindle. Saved as \"... PEN DRY RUN.nc\". Set X0 Y0 and Z0 with the "
            "pen: Z0 is where it just touches the paper.\n\n"
            "Stay above the board: moves in the air, raised so that the lowest "
            "is this far above the board. Saved as \"... DRY RUN.nc\". Set Z0 "
            "on the copper as usual.")
        self.press_label = QtWidgets.QLabel("Press")
        self.pen_press = QtWidgets.QDoubleSpinBox()
        self.pen_press.setRange(0.1, PEN_PRESS_MAX)
        self.pen_press.setSingleStep(0.1)
        self.pen_press.setDecimals(1)
        self.pen_press.setSuffix(" mm")
        self.pen_press.setValue(PEN_PRESS)
        self.pen_press.setToolTip(
            "How far below Z0 the machine goes to draw. The pen slides up in "
            "its holder by this much, and takes up as much unevenness. At most "
            "%g mm, so that its tapered barrel does not wobble." % PEN_PRESS_MAX)
        self.height_label = QtWidgets.QLabel()
        self.dry_height = QtWidgets.QDoubleSpinBox()
        self.dry_height.setRange(0.5, DRY_RUN_TOP)
        self.dry_height.setSingleStep(0.5)
        self.dry_height.setDecimals(1)
        self.dry_height.setSuffix(" mm")
        self.dry_height.setValue(2.0)
        self.dry_height.setToolTip(
            "A dry run never goes higher than %g mm above Z0, to stay off the "
            "upper limit switch." % DRY_RUN_TOP)
        dry_row = QtWidgets.QHBoxLayout()
        dry_row.addWidget(self.dry_cb)
        dry_row.addWidget(self.dry_how)
        dry_row.addStretch()
        form.addRow("Dry run:", dry_row)
        size_row = QtWidgets.QHBoxLayout()
        for widget in (self.press_label, self.pen_press, self.height_label, self.dry_height):
            size_row.addWidget(widget)
        size_row.addStretch()
        form.addRow("", size_row)

        self.files_label = QtWidgets.QLabel()
        self.files_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        form.addRow("Files:", self.files_label)

        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.ok = self.buttons.addButton("Generate and Export",
                                         QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.ok.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)

        for combo in (self.top_combo, self.bottom_combo):
            combo.currentIndexChanged.connect(self.show_files)
        for entry in (self.name_entry, self.folder_entry):
            entry.textChanged.connect(self.show_files)
        self.dry_cb.toggled.connect(self.on_dry_run)
        self.dry_how.currentIndexChanged.connect(self.on_dry_run)
        self.on_dry_run()

    def on_dry_run(self, *args):
        dry, pen = self.dry_cb.isChecked(), self.dry_how.currentIndex() == 0
        for widget in (self.dry_how, self.pen_press, self.dry_height):
            widget.setEnabled(dry)
        for widget in (self.press_label, self.pen_press):
            widget.setVisible(pen)
        self.height_label.setText("Lift" if pen else "Height")
        self.show_files()

    def _copper_combo(self, selected):
        combo = QtWidgets.QComboBox()
        combo.addItem("(none)", None)
        for gerber in self.steps.gerbers():
            combo.addItem(gerber.options["name"], gerber)
            if gerber is selected:
                combo.setCurrentIndex(combo.count() - 1)
        return combo

    def choices(self):
        """(folder, name, top, bottom, drills, dry_run, pen), as for BoardSteps.run()."""
        drills = [obj for box, obj in self.drill_boxes if box.isChecked()] if self.drill_boxes \
            else self.steps.drill_files()
        return (self.folder_entry.text().strip(), self.name_entry.text().strip(),
                self.top_combo.currentData(), self.bottom_combo.currentData(), drills,
                self.dry_height.value() if self.dry_cb.isChecked() else None,
                self.pen_press.value() if self.dry_cb.isChecked() and self.dry_how.currentIndex() == 0
                else None)

    def on_browse(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Folder for the G-code files",
                                                            self.folder_entry.text())
        if folder:
            self.folder_entry.setText(folder)

    def show_files(self, *args):
        folder, name, top, bottom, drills, dry_run, pen = self.choices()
        lines = []
        for step in self.steps.steps(top, bottom, drills):
            path = self.steps.filename(folder, name, step, dry_run, pen)
            lines.append(os.path.basename(path) + ("   (replaces the existing file)"
                                                   if os.path.exists(path) else ""))
        problem = None
        if not lines:
            problem = "Nothing to make: open the board's Gerber and drill files first."
        elif not os.path.isdir(folder):
            problem = "The folder does not exist."
        elif not name or re.search(r'[\\/:*?"<>|]', name):
            problem = 'Enter a board name, without \\ / : * ? " < > |'
        elif top is not None and top is bottom:
            problem = "The top and bottom copper are the same."
        self.files_label.setText(problem or "\n".join(lines))
        self.ok.setEnabled(problem is None)


def show(app):
    """Asks for what is needed, then makes and saves the files and says how it went."""
    steps = BoardSteps(app)
    folder = os.path.dirname(app.project_filename) if app.project_filename else app.get_last_folder()
    dialog = StepsDialog(steps, folder or "", app.ui)
    if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        app.inform.emit("Generate and export cancelled.")
        return
    title = dialog.windowTitle()
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
    try:
        files, warnings = steps.run(*dialog.choices())
    except StepsError as e:
        problem = str(e)
    except Exception as e:
        log.exception("Generate and export all G-code")
        problem = "It failed: %s" % e
    else:
        problem = None
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()
    if problem:
        app.inform.emit("[error] " + problem)
        QtWidgets.QMessageBox.warning(app.ui, title, problem)
        return
    text = "Saved to %s:\n\n%s" % (dialog.choices()[0], "\n".join(os.path.basename(f) for f in files))
    if warnings:
        QtWidgets.QMessageBox.warning(app.ui, title, text + "\n\nWarnings:\n\n" + "\n\n".join(warnings))
    else:
        QtWidgets.QMessageBox.information(app.ui, title, text)
