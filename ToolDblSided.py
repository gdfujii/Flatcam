from PyQt6 import QtCore, QtGui, QtWidgets
from GUIElements import RadioSet, EvalEntry, LengthEntry, FloatEntry
from FlatCAMTool import FlatCAMTool
#from FlatCAMObj import FlatCAMGerber, FlatCAMExcellon
from FlatCAMObj import *
from shapely.geometry import Point
from shapely import affinity


class DblSidedTool(FlatCAMTool):

    toolName = "Double-Sided PCB Tool"

    def __init__(self, app):
        FlatCAMTool.__init__(self, app)

        ## Title
        title_label = QtWidgets.QLabel("<font size=4><b>%s</b></font>" % self.toolName)
        self.layout.addWidget(title_label)

        ## Form Layout
        form_layout = QtWidgets.QFormLayout()
        self.layout.addLayout(form_layout)

        ## Layer to mirror
        self.object_combo = QtWidgets.QComboBox()
        self.object_combo.setModel(self.app.collection.model)
        self.object_combo.setPlaceholderText("Choose the bottom copper")
        self.object_combo.setToolTip(
            "The bottom copper. It stays as it is on the plot, lined up with "
            "the top copper (Gerber files show the bottom as seen from the "
            "top). G-code made from it, or from geometry made from it, is "
            "mirrored when it is generated, so it cuts the board turned over."
        )
        self.botlay_label = QtWidgets.QLabel("Bottom Layer:")
        self.botlay_label.setToolTip(self.object_combo.toolTip())
        self.open_bottom_button = QtWidgets.QPushButton("Open...")
        self.open_bottom_button.setToolTip(
            "Open the bottom copper (Gerber) file and choose it as the "
            "Bottom Layer. If the origin was already moved to the first "
            "alignment hole, the file is moved the same way."
        )
        bottom_row = QtWidgets.QHBoxLayout()
        bottom_row.addWidget(self.object_combo, 1)
        bottom_row.addWidget(self.open_bottom_button)
        form_layout.addRow(self.botlay_label, bottom_row)
        self.bottom_status = QtWidgets.QLabel()
        self.bottom_status.setWordWrap(True)
        form_layout.addRow("", self.bottom_status)

        ## Axis
        self.mirror_axis = RadioSet([{'label': 'X', 'value': 'X'},
                                     {'label': 'Y', 'value': 'Y'}])
        self.mirax_label = QtWidgets.QLabel("Mirror Axis:")
        self.mirax_label.setToolTip(
            "X: flip top to bottom, about a horizontal line.\n"
            "Y: flip left to right, about a vertical line\n"
            "(for a board turned over side to side)."
        )
        # form_layout.addRow("Mirror Axis:", self.mirror_axis)
        form_layout.addRow(self.mirax_label, self.mirror_axis)

        ## Axis Location
        self.axis_location = RadioSet([{'label': 'Point', 'value': 'point'},
                                       {'label': 'Box', 'value': 'box'}])
        self.axloc_label = QtWidgets.QLabel("Axis Location:")
        self.axloc_label.setToolTip(
            "The axis should pass through a <b>point</b> or cut "
            "a specified <b>box</b> (in a Geometry object) in "
            "the middle."
        )
        # form_layout.addRow("Axis Location:", self.axis_location)
        form_layout.addRow(self.axloc_label, self.axis_location)

        ## Point/Box
        self.point_box_container = QtWidgets.QVBoxLayout()
        self.pb_label = QtWidgets.QLabel("Point/Box:")
        self.pb_label.setToolTip(
            "Specify the point (x, y) through which the mirror axis "
            "passes or the Geometry object containing a rectangle "
            "that the mirror axis cuts in half."
        )
        # form_layout.addRow("Point/Box:", self.point_box_container)
        form_layout.addRow(self.pb_label, self.point_box_container)

        self.point = EvalEntry()
        self.point_box_container.addWidget(self.point)
        self.box_combo = QtWidgets.QComboBox()
        self.box_combo.setModel(self.app.collection.model)
        self.point_box_container.addWidget(self.box_combo)
        self.box_combo.hide()

        ## Alignment holes
        self.alignment_holes = EvalEntry()
        self.ah_label = QtWidgets.QLabel("Alignment Holes:")
        self.ah_label.setToolTip(
            "Alignment holes (x1, y1), (x2, y2), ... "
            "on one side of the mirror axis. Type them, "
            "or click \"Pick on Plot\" and click drill "
            "holes on the plot."
        )
        form_layout.addRow(self.ah_label, self.alignment_holes)

        ## Picking alignment holes on the plot
        self.pick_button = QtWidgets.QPushButton("Pick on Plot")
        self.pick_button.setCheckable(True)
        self.pick_button.setToolTip(
            "While pressed, click drill holes on the plot to use them "
            "as alignment holes: each click takes the nearest hole of "
            "a shown Excellon object. Click a picked hole again to drop "
            "it. Pick at least 2, then click again to turn picking off: "
            "that sets X0 Y0 at the first hole picked (if \"Set origin at "
            "first hole\" is ticked) and the mirror axis from holes 1 and 2."
        )
        self.pick_status = QtWidgets.QLabel()
        self.pick_status.setWordWrap(True)
        pick_row = QtWidgets.QHBoxLayout()
        pick_row.addWidget(self.pick_button)
        pick_row.addWidget(self.pick_status, 1)
        form_layout.addRow("", pick_row)
        # Always shown, so the last step of picking is not forgotten
        self.pick_reminder = QtWidgets.QLabel(self.PICK_REMINDER)
        self.pick_reminder.setWordWrap(True)
        form_layout.addRow("", self.pick_reminder)

        ## Origin at the first alignment hole
        self.origin_cb = QtWidgets.QCheckBox("Set origin at first hole")
        self.origin_cb.setChecked(True)
        self.origin_cb.setToolTip(
            "When picking is turned off (click \"Pick on Plot\" again), or "
            "the alignment drill is created, move every Gerber, Excellon "
            "and Geometry object so that the "
            "first alignment hole is at X0 Y0. The drill file drills the "
            "alignment holes first and sets the machine's X0 Y0 itself: start "
            "it with the bit over the first alignment hole. CNC jobs can't be "
            "moved: generate them again afterwards."
        )
        form_layout.addRow("", self.origin_cb)

        ## Mirror axis from the alignment holes
        self.auto_axis_cb = QtWidgets.QCheckBox("Mirror axis from holes 1 and 2")
        self.auto_axis_cb.setChecked(True)
        self.auto_axis_cb.setToolTip(
            "Set Mirror Axis and Point from the alignment holes.\n"
            "Holes 1 and 2 on a horizontal or vertical line: the axis is "
            "halfway between them, so the flipped board's hole 2 lands where "
            "hole 1 was. The top is placed by hole 1 and the bottom by hole 2, "
            "on the same pin at the same origin. Holes side by side flip left "
            "to right (Y); holes one above the other flip top to bottom (X).\n"
            "Otherwise: the axis passes through hole 1, vertical unless hole 2 "
            "is more to the side than above or below.\n"
            "Untick to set Mirror Axis and Point yourself."
        )
        form_layout.addRow("", self.auto_axis_cb)

        ## Index holes drilled deeper
        self.index_deeper_cb = QtWidgets.QCheckBox("Drill index holes deeper")
        self.index_deeper_cb.setToolTip(
            "When a drill file's CNC job is generated, drill the alignment "
            "(index) holes to the depth given here instead of the usual "
            "drilling depth, so the pins sit deep in the spoilboard. A hole "
            "deeper than 3 times the drill diameter is peck drilled: one "
            "diameter at a time, lifting out to clear the chips. Generate "
            "the drill job after picking the holes."
        )
        self.index_depth = FloatEntry()
        self.index_depth.setToolTip("Depth of the index holes, below the copper (Z0).")
        self.index_depth_units = QtWidgets.QLabel()
        index_row = QtWidgets.QHBoxLayout()
        index_row.addWidget(self.index_deeper_cb)
        index_row.addWidget(self.index_depth, 1)
        index_row.addWidget(self.index_depth_units)
        form_layout.addRow("", index_row)

        ## Drill diameter for alignment holes
        self.drill_dia = LengthEntry()
        self.dd_label = QtWidgets.QLabel("Drill diam.:")
        self.dd_label.setToolTip(
            "Diameter of the drill for the "
            "alignment holes."
        )
        form_layout.addRow(self.dd_label, self.drill_dia)

        ## Buttons
        hlay = QtWidgets.QHBoxLayout()
        self.layout.addLayout(hlay)
        hlay.addStretch()
        self.create_alignment_hole_button = QtWidgets.QPushButton("Create Alignment Drill")
        self.create_alignment_hole_button.setToolTip(
            "Creates an Excellon Object containing the "
            "specified alignment holes and their mirror "
            "images."
        )
        self.mirror_object_button = QtWidgets.QPushButton("Mirror Object")
        self.mirror_object_button.setToolTip(
            "Mirrors (flips) the object in Bottom Layer on the plot "
            "around the specified axis. Not needed for the bottom "
            "copper: its G-code is mirrored when generated. A bottom "
            "copper mirrored here is not mirrored again."
        )
        hlay.addWidget(self.create_alignment_hole_button)
        hlay.addWidget(self.mirror_object_button)

        self.layout.addStretch()

        ## Signals
        self.create_alignment_hole_button.clicked.connect(self.on_create_alignment_holes)
        self.mirror_object_button.clicked.connect(self.on_mirror)
        self.pick_button.toggled.connect(self.on_pick_toggled)
        self.open_bottom_button.clicked.connect(self.on_open_bottom)
        # Only a choice made in the list (not one made by code) marks the bottom
        self.object_combo.activated.connect(self.on_bottom_chosen)
        self.index_deeper_cb.toggled.connect(self.on_index_depth_changed)
        self.index_depth.editingFinished.connect(self.on_index_depth_changed)

        self.axis_location.group_toggle_fn = self.on_toggle_pointbox

        # Picking holes on the plot
        self.click_subscription = None
        self.marker_axes = None
        self.picked = []  # (x, y) of the holes picked, in order

        # The alignment holes are kept with the project (see origin_shift)
        self.alignment_holes.textChanged.connect(self.remember_holes)

        # The object chosen as the bottom copper
        self.bottom_object = None

        # The layer to mirror is the copper, even if a drill file was opened first
        self.app.collection.model.rowsInserted.connect(lambda *args: self.choose_bottom_layer())
        # A new (empty) project starts unmoved
        self.app.collection.model.rowsRemoved.connect(lambda *args: self.forget_shift_if_empty())

        ## Initialize form
        self.mirror_axis.set_value('X')
        self.axis_location.set_value('point')
        self.show_index_depth()

    # Distance (screen pixels) from a click to a hole within which the hole is taken
    PICK_RADIUS_PX = 10

    # Most alignment holes that can be picked
    MAX_HOLES = 4

    def run(self):
        FlatCAMTool.run(self)
        self.choose_bottom_layer()
        self.show_index_depth()

    # Value of an object's options["side"] when its G-code is to be mirrored
    BOTTOM = "bottom"

    # Project options (saved with the project) holding how far move_origin()
    # moved the project, and the alignment holes
    SHIFT_OPTION = "dblsided_origin_shift"
    HOLES_OPTION = "dblsided_alignment_holes"

    @property
    def origin_shift(self):
        """
        How far the project was moved by move_origin(), in total, so that a
        Gerber or Excellon file opened afterwards is moved the same way (see
        move_opened()). Kept in the project's options, so it is saved with it.
        """
        shift = self.app.options.get(self.SHIFT_OPTION) or (0.0, 0.0)
        return float(shift[0]), float(shift[1])

    @origin_shift.setter
    def origin_shift(self, shift):
        self.app.options[self.SHIFT_OPTION] = [float(shift[0]), float(shift[1])]

    def remember_holes(self, text):
        self.app.options[self.HOLES_OPTION] = text

    def restore_from_project(self):
        """After a project is opened: its alignment holes back in the form."""
        text = self.app.options.get(self.HOLES_OPTION)
        if text is not None and text != self.alignment_holes.text():
            self.alignment_holes.setText(text)
        self.choose_bottom_layer()

    def move_opened(self, obj):
        """
        Moves a Gerber or Excellon object just opened from a file by as much
        as the project was moved to put alignment hole 1 at X0 Y0, so it
        lines up with the rest. Thread-safe.
        """
        sx, sy = self.origin_shift
        if not (sx or sy):
            return
        obj.offset((sx, sy))
        self.app.inform.emit("Opened %s, moved by (%.4f, %.4f) like the rest of the project, "
                             "so alignment hole 1 stays at X0 Y0." % (obj.options["name"], sx, sy))

    def prepare_job(self, obj):
        """
        Before a CNC job is generated from ``obj``: picking is finished, and
        the origin moved to alignment hole 1 if "Set origin at first hole" is
        ticked and it is not there yet, so every job, top, bottom and
        drilling, shares the same X0 Y0. Geometry made from the bottom copper
        is marked as the bottom.
        """
        if self.pick_button.isChecked():
            self.pick_button.setChecked(False)  # Applies the holes
        else:
            self.origin_at_first_hole()
        source = self.bottom_source(obj)
        if source is not None and obj.options.get("side") != self.BOTTOM:
            obj.options["side"] = self.BOTTOM
            self.app.inform.emit("%s was made from the bottom copper %s: its G-code is mirrored."
                                 % (obj.options["name"], source.options["name"]))

    def bottom_source(self, obj):
        """
        The bottom copper Gerber that Geometry ``obj`` was made from (its name
        starts with the Gerber's name and "_", as isolation, cutout and the
        like name it), or None.
        """
        if not isinstance(obj, FlatCAMGeometry):
            return None
        for gerber in self.app.collection.get_list():
            if isinstance(gerber, FlatCAMGerber) and gerber.options.get("side") == self.BOTTOM \
                    and obj.options["name"].startswith(gerber.options["name"] + "_"):
                return gerber
        return None

    def made_from(self, gerber):
        """Geometry and CNC job objects whose names show they were made from ``gerber``."""
        prefix = gerber.options["name"] + "_"
        return [obj for obj in self.app.collection.get_list()
                if isinstance(obj, (FlatCAMGeometry, FlatCAMCNCjob))
                and obj.options["name"].startswith(prefix)]

    def units(self):
        return str(self.app.options.get("units", "IN")).upper()

    def show_index_depth(self):
        """Shows the remembered index hole setting, in the project's units."""
        depth_mm = float(self.app.defaults.get("dblsided_index_depth_mm", -6.0))
        scale = 1 / 25.4 if self.units() == "IN" else 1.0
        self.index_deeper_cb.blockSignals(True)
        self.index_deeper_cb.setChecked(bool(self.app.defaults.get("dblsided_index_deeper", False)))
        self.index_deeper_cb.blockSignals(False)
        self.index_depth.set_value(round(depth_mm * scale, 4))
        self.index_depth_units.setText(self.units().lower())
        self.index_depth.setEnabled(self.index_deeper_cb.isChecked())

    def on_index_depth_changed(self, *args):
        """Remembers the index hole setting (in mm) for next time."""
        self.index_depth.setEnabled(self.index_deeper_cb.isChecked())
        self.app.defaults["dblsided_index_deeper"] = self.index_deeper_cb.isChecked()
        depth = self.index_depth.get_value()
        if depth is not None:
            scale = 25.4 if self.units() == "IN" else 1.0
            self.app.defaults["dblsided_index_depth_mm"] = -abs(float(depth)) * scale

    def index_hole_depths(self, drills, every=False):
        """
        For a drilling job: the depth of each index hole among ``drills``
        (Excellon drills, {"point": Point, ...}), if "Drill index holes
        deeper" is ticked, as {(x, y) rounded to 4 decimals: z}. The index
        holes are the alignment holes in the form; a drill within 0.001 of
        one counts. Empty if not ticked or none match. With ``every``, all
        the drills are index holes (mirror images included).
        """
        if not self.index_deeper_cb.isChecked():
            return {}
        depth = self.index_depth.get_value()
        if depth is None or float(depth) == 0:
            self.app.inform.emit("[warning] Enter the depth of the index holes in the "
                                 "Double-Sided PCB Tool. Drilled to the usual depth.")
            return {}
        depth = -abs(float(depth))
        if every:
            return {(round(d["point"].x, 4), round(d["point"].y, 4)): depth for d in drills}
        return {hole: depth for hole in self.index_holes(drills)}

    def index_holes(self, drills):
        """
        The index holes among ``drills`` (Excellon drills, {"point": Point,
        ...}), [(x, y) rounded to 4 decimals, ...], in the order of the
        alignment holes in the form. A drill within 0.001 of one counts.
        """
        result = []
        for hx, hy in self.typed_holes():
            for drill in drills:
                x, y = drill["point"].x, drill["point"].y
                key = (round(x, 4), round(y, 4))
                if abs(x - hx) < 1e-3 and abs(y - hy) < 1e-3 and key not in result:
                    result.append(key)
        return result

    def job_sets_origin(self, index_holes):
        """
        Whether a drilling job with ``index_holes`` (see index_holes()) is to
        start by setting the machine's X0 Y0: if it drills alignment hole 1,
        and that is X0 Y0 of the project. Says where to start it from.
        """
        holes = self.typed_holes()
        if not holes or not index_holes:
            return False
        x, y = holes[0]
        if not any(abs(x - ix) < 2e-3 and abs(y - iy) < 2e-3 for ix, iy in index_holes):
            return False  # Hole 1 is not in this job
        if abs(x) > 1e-3 or abs(y) > 1e-3:
            self.app.inform.emit("[warning] The drill file does not set X0 Y0: \"Set origin at first "
                                 "hole\" is not ticked in the Double-Sided PCB Tool. Set it on the "
                                 "machine yourself.")
            return False
        self.app.inform.emit("The index holes are drilled first. Start the drill file with the bit "
                             "over index hole 1: the file sets X0 Y0 there.")
        return True

    def choose_bottom_layer(self):
        """
        Shows the bottom copper in "Bottom Layer": the object chosen as the
        bottom, or the last Gerber marked as the bottom (as in a project
        opened again). Shows "Choose the bottom copper" if there is none.
        """
        objects = self.app.collection.object_list
        if self.bottom_object not in objects:
            marked = [obj for obj in objects if isinstance(obj, FlatCAMGerber)
                      and obj.options.get("side") == self.BOTTOM]
            self.bottom_object = marked[-1] if marked else None
        index = objects.index(self.bottom_object) if self.bottom_object is not None else -1
        if self.object_combo.currentIndex() != index:
            self.object_combo.setCurrentIndex(index)
        self.show_bottom_status()

    def show_bottom_status(self):
        obj = self.bottom_object
        if obj is None:
            text = ("Choose the bottom copper in the list, or click \"Open...\". "
                    "It is not mirrored on the plot.")
        elif obj.options.get("side") == self.BOTTOM:
            text = ("Lined up with the top on the plot. Its G-code is mirrored when "
                    "generated, about the axis from the alignment holes.")
        else:
            text = "Mirrored on the plot already, so its G-code is not mirrored again."
        self.bottom_status.setText(text)
        # Every job on a double-sided board must end at X0 Y0
        library = getattr(self.app, "tool_library", None)
        if library is not None:
            library.show_job_end()

    def is_double_sided(self):
        """
        Whether the project is a double-sided board: a bottom copper has been
        chosen (even if it was then mirrored by hand), or an object is marked
        as the bottom (as in a project opened again).
        """
        objects = self.app.collection.object_list
        return (self.bottom_object is not None and self.bottom_object in objects) or \
            any(obj.options.get("side") == self.BOTTOM for obj in objects)

    def on_bottom_chosen(self, index):
        objects = self.app.collection.object_list
        if 0 <= index < len(objects):
            self.set_bottom(objects[index])

    def set_bottom(self, obj):
        """
        Makes ``obj`` (a Gerber or Geometry object) the bottom copper. It is
        not mirrored: its G-code, and that of geometry made from it, is
        mirrored when generated (see bottom_mirror()). Another Gerber chosen
        before stops being the bottom.

        :return: Whether it was taken.
        """
        if not isinstance(obj, (FlatCAMGerber, FlatCAMGeometry)):
            self.app.inform.emit("[warning] The bottom copper is a Gerber (or Geometry) "
                                 "object. %s is drilled from the top." % obj.options["name"])
            self.bottom_object = None
            self.choose_bottom_layer()
            return False
        if obj is self.bottom_object and obj.options.get("side") == self.BOTTOM:
            return True
        for other in self.app.collection.get_list():
            if other is not obj and isinstance(other, FlatCAMGerber) \
                    and other.options.get("side") == self.BOTTOM:
                del other.options["side"]
                for made in self.made_from(other):
                    if isinstance(made, FlatCAMGeometry):
                        made.options.pop("side", None)
        obj.options["side"] = self.BOTTOM
        self.bottom_object = obj
        message = ("Bottom copper: %s. It stays lined up with the top on the plot; "
                   "its G-code is mirrored when generated." % obj.options["name"])
        stale = []
        if isinstance(obj, FlatCAMGerber):
            # Geometry already made from it is the bottom too
            for made in self.made_from(obj):
                if isinstance(made, FlatCAMGeometry):
                    made.options["side"] = self.BOTTOM
                elif made.options["name"] not in stale:
                    stale.append(made.options["name"])
        if stale:
            message = ("[warning] " + message + " These CNC jobs were made before, not "
                       "mirrored: generate them again: %s." % ", ".join(stale))
        self.choose_bottom_layer()
        self.app.inform.emit(message)
        return True

    def mirror_origin(self):
        """
        The point (x, y) the mirror axis passes through, from the Point or
        Box set in the form, or None (after saying what is missing).
        """
        if self.axis_location.get_value() == "point":
            try:
                px, py = eval(self.point.text())
                return float(px), float(py)
            except Exception:
                self.app.inform.emit("[warning] Enter the point the mirror axis passes "
                                     "through in Point/Box, for example (48.641, 0), "
                                     "or choose Axis Location: Box.")
                return None
        objects = self.app.collection.object_list
        index = self.box_combo.currentIndex()
        if not 0 <= index < len(objects):
            self.app.inform.emit("[warning] Choose the object whose box the mirror axis cuts in half.")
            return None
        xmin, ymin, xmax, ymax = objects[index].bounds()
        return 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)

    def on_pick_toggled(self, picking):
        """Starts or stops picking alignment holes on the plot."""
        canvas = self.app.plotcanvas
        if picking:
            # Start from the holes already in the entry
            self.picked = self.typed_holes()
            self.click_subscription = canvas.mpl_connect('button_press_event', self.on_pick_click)
            self.show_picked()
        else:
            if self.click_subscription is not None:
                canvas.mpl_disconnect(self.click_subscription)
                self.click_subscription = None
            self.clear_markers()
            if self.picked:
                self.apply_holes()
        self.update_pick_status()

    def apply_holes(self):
        """
        What the alignment holes set up: the origin at hole 1 (if "Set origin
        at first hole" is ticked), then the mirror axis through holes 1 and 2
        (if "Mirror axis through holes 1 and 2" is ticked).
        """
        self.origin_at_first_hole()
        self.axis_from_holes()

    # How far (mm) hole 2 may be off hole 1's horizontal or vertical line
    # and still count as on it
    IN_LINE_TOLERANCE_MM = 0.02

    def in_line_tolerance(self):
        """IN_LINE_TOLERANCE_MM in the project's units."""
        units = str(self.app.options.get("units", "IN")).upper()
        return self.IN_LINE_TOLERANCE_MM / (25.4 if units == "IN" else 1.0)

    def holes_axis(self, holes):
        """
        The mirror axis given by alignment holes 1 and 2 (at least 2 holes).

        Holes 1 and 2 on one horizontal or vertical line: the axis is halfway
        between them, at right angles to that line, so flipping the board
        puts hole 2 where hole 1 was. One pin at the origin serves both
        sides: hole 1 for the top, hole 2 for the bottom. On a horizontal
        line the axis is vertical ("Y"); on a vertical line it is horizontal
        ("X").

        Otherwise: the axis passes through hole 1 and is vertical, unless
        hole 2 is further to the side of hole 1 than above or below it, when
        it is horizontal.

        :return: (axis, (px, py), in_line, off): "X" or "Y", a point on the
            axis, whether the holes are in line, and how far hole 2 is off
            the line through hole 1 at right angles to the axis.
        """
        (x1, y1), (x2, y2) = holes[0], holes[1]
        dx, dy = abs(x2 - x1), abs(y2 - y1)
        tolerance = self.in_line_tolerance()
        in_line = (dy <= tolerance or dx <= tolerance) and max(dx, dy) > tolerance
        if in_line:
            # Hole 2 swaps with hole 1: axis through their midpoint
            axis = "Y" if dy <= tolerance else "X"
            px, py = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        else:
            # Vertical is preferred: horizontal only when clearly more sideways
            axis = "X" if dx > dy else "Y"
            px, py = x1, y1
        return axis, (px, py), in_line, (dx if axis == "Y" else dy)

    @staticmethod
    def describe_axis(axis, point):
        px, py = point
        if axis == "Y":
            return "vertical line X = %.4f (flip left to right)" % px
        return "horizontal line Y = %.4f (flip top to bottom)" % py

    def axis_from_holes(self):
        """
        Sets Mirror Axis and Point from the alignment holes (see
        holes_axis()), if "Mirror axis from holes 1 and 2" is ticked and
        there are at least 2.

        :return: "X" or "Y", or None if nothing was set.
        """
        holes = self.typed_holes()
        if not self.auto_axis_cb.isChecked() or len(holes) < 2:
            return None
        axis, (px, py), in_line, off = self.holes_axis(holes)
        # 5 decimals: the midpoint of holes given to 4 decimals stays exact,
        # so hole 2 lands exactly where hole 1 was
        point = "(%.5f, %.5f)" % (px, py)
        if (self.mirror_axis.get_value() == axis and self.axis_location.get_value() == "point"
                and self.point.text() == point):
            return axis  # Already set, and already said
        self.mirror_axis.set_value(axis)
        self.axis_location.set_value("point")
        self.point.setText(point)
        how = self.describe_axis(axis, (px, py))
        if in_line:
            message = ("Mirror axis: the %s, halfway between alignment holes 1 and 2. "
                       "The top is placed by hole 1 and the bottom by hole 2, on the "
                       "same pin." % how)
        else:
            # A pin in hole 2 would miss the board's hole 2 once flipped
            message = ("[warning] Mirror axis: the %s, through alignment hole 1. Hole 2 "
                       "is not on a horizontal or vertical line with hole 1 (%.4f off), so "
                       "after flipping the board it lands at its mirror image: use Create "
                       "Alignment Drill so a pin fits there too." % (how, off))
        self.app.inform.emit(message)
        return axis

    def bottom_mirror(self, name):
        """
        How to mirror the G-code of the bottom copper object ``name`` as it
        is generated: from alignment holes 1 and 2 if "Mirror axis from
        holes 1 and 2" is ticked and there are 2 (see holes_axis()),
        otherwise from Mirror Axis and Point/Box in this tool. Holes being
        picked are applied first.

        :return: (axis, (px, py), message saying how it was decided), or
            None, after saying what is missing.
        """
        if self.pick_button.isChecked():
            self.pick_button.setChecked(False)  # Applies the holes
        holes = self.typed_holes()
        if self.auto_axis_cb.isChecked() and len(holes) >= 2:
            axis, point, in_line, off = self.holes_axis(holes)
            (x1, y1), (x2, y2) = holes[0], holes[1]
            if in_line:
                why = ("halfway between alignment holes 1 (%.4f, %.4f) and 2 (%.4f, %.4f), "
                       "which are in line. Turn the board over and put hole 2 on the pin "
                       "hole 1 was on." % (x1, y1, x2, y2))
            else:
                why = ("through alignment hole 1 (%.4f, %.4f), %s because hole 2 "
                       "(%.4f, %.4f) is not in line with it%s. Turn the board over with "
                       "hole 1 on the same pin."
                       % (x1, y1, "horizontal" if axis == "X" else "vertical", x2, y2,
                          " and is more to the side" if axis == "X" else ""))
        else:
            if self.axis_location.get_value() == "point" and not self.point.text().strip():
                self.app.inform.emit(
                    "[warning] %s is the bottom copper, so its G-code is mirrored, but there "
                    "is no mirror axis. Pick alignment holes 1 and 2 in the Double-Sided PCB "
                    "Tool, or set Mirror Axis and Point there. Not generated." % name)
                return None
            point = self.mirror_origin()
            if point is None:
                self.app.inform.emit("[warning] %s is the bottom copper: set its mirror axis "
                                     "in the Double-Sided PCB Tool. Not generated." % name)
                return None
            axis = self.mirror_axis.get_value()
            source = ("its Point" if self.axis_location.get_value() == "point"
                      else "the middle of its Box")
            why = ("as set in the Double-Sided PCB Tool (Mirror Axis %s, through %s)."
                   % (axis, source))
        how = self.describe_axis(axis, point)
        message = ("Bottom copper %s mirrored about the %s, %s The plot shows the job as "
                   "seen from the top, on the copper." % (name, how, why))
        return axis, point, message

    def forget_shift_if_empty(self):
        if self.app.collection.model.rowCount() == 0:
            self.origin_shift = (0.0, 0.0)
        self.choose_bottom_layer()

    def on_open_bottom(self):
        """Opens the bottom copper Gerber and chooses it as the Bottom Layer."""
        try:
            filename, _ = QtWidgets.QFileDialog.getOpenFileName(
                caption="Open Bottom Copper (Gerber)", directory=self.app.get_last_folder(),
                filter=self.app.GERBER_FILTER)
        except TypeError:
            filename, _ = QtWidgets.QFileDialog.getOpenFileName(caption="Open Bottom Copper (Gerber)",
                                                                filter=self.app.GERBER_FILTER)
        filename = str(filename)
        if filename == "":
            self.app.inform.emit("Open cancelled.")
            return
        self.open_bottom(filename)

    def open_bottom(self, filename):
        """
        Opens a Gerber as the Bottom Layer, moved by the same amount as the
        rest of the project if its origin was moved to the first hole.

        :return: The new object, or None if it could not be opened.
        """
        before = set(id(obj) for obj in self.app.collection.get_list())
        try:
            self.app.open_gerber(filename)
        except Exception:
            return None  # open_gerber() said what went wrong
        new = [obj for obj in self.app.collection.get_list() if id(obj) not in before]
        if not new:
            return None
        obj = new[-1]  # Moved like the rest of the project by open_gerber()
        self.set_bottom(obj)
        return obj

    def origin_at_first_hole(self):
        """
        If "Set origin at first hole" is ticked, moves the project so that the
        first alignment hole is at X0 Y0 (see move_origin()).
        """
        holes = self.typed_holes()
        if not self.origin_cb.isChecked() or not holes:
            return
        x, y = holes[0]
        if abs(x) < 1e-6 and abs(y) < 1e-6:
            return  # Already there
        self.move_origin(x, y)

    def move_origin(self, x, y):
        """
        Moves every Gerber, Excellon and Geometry object by (-x, -y), so that
        the point (x, y) becomes X0 Y0, along with the alignment holes and
        the mirror point in the form. CNC jobs are left as they are: their
        G-code can't be moved, only generated again.
        """
        stale = []
        for obj in self.app.collection.get_list():
            if isinstance(obj, FlatCAMCNCjob):
                stale.append(obj.options["name"])
                continue
            obj.offset((-x, -y))
            obj.plot()
        self.origin_shift = (self.origin_shift[0] - x, self.origin_shift[1] - y)

        # The form's coordinates move with the objects
        self.picked = [(px - x, py - y) for px, py in self.typed_holes()]
        self.alignment_holes.setText(", ".join("(%.4f, %.4f)" % p for p in self.picked))
        try:
            px, py = eval(self.point.text())
            self.point.setText("(%.4f, %.4f)" % (float(px) - x, float(py) - y))
        except Exception:
            pass  # No point given (yet)

        self.app.on_zoom_fit(None)
        message = "Origin moved to the first alignment hole: everything moved by (%.4f, %.4f)." % (-x, -y)
        if stale:
            message += " Generate these CNC jobs again: %s." % ", ".join(stale)
        self.app.inform.emit(("[warning] " if stale else "") + message)

    def typed_holes(self):
        """The holes in the Alignment Holes entry, [(x, y), ...]. Empty if it can't be read."""
        text = self.alignment_holes.text().strip()
        if not text:
            return []
        try:
            holes = eval('[{}]'.format(text))
            return [(float(x), float(y)) for x, y in holes]
        except Exception:
            self.app.inform.emit("[warning] Could not read the alignment holes %r. "
                                 "Starting an empty list." % text)
            return []

    def drill_holes(self):
        """(x, y) of every hole of the Excellon objects shown on the plot."""
        holes = []
        for obj in self.app.collection.get_list():
            if isinstance(obj, FlatCAMExcellon) and obj.options.get("plot", True):
                holes += [(d["point"].x, d["point"].y) for d in obj.drills]
        return holes

    def pick_radius(self):
        """PICK_RADIUS_PX in plot units, at the current zoom."""
        axes = self.app.plotcanvas.axes
        xmin, xmax = axes.get_xlim()
        width_px = axes.get_window_extent().width or 1
        return self.PICK_RADIUS_PX * (xmax - xmin) / width_px

    def on_pick_click(self, event):
        # Left button only, while picking: the others pan and zoom
        if not self.pick_button.isChecked() or event.button != 1 or event.xdata is None:
            return
        self.pick_at(event.xdata, event.ydata, self.pick_radius())

    def pick_at(self, x, y, radius):
        """
        Adds the drill hole nearest (x, y), within ``radius``, to the
        alignment holes, or drops it if it is already one of them.

        :return: The hole (x, y), or None if there is none within ``radius``.
        """
        holes = self.drill_holes()
        if not holes:
            self.app.inform.emit("[warning] No drill holes shown. Open the drill file "
                                 "(Excellon) and make sure it is plotted.")
            return None
        hole = min(holes, key=lambda h: (h[0] - x) ** 2 + (h[1] - y) ** 2)
        if (hole[0] - x) ** 2 + (hole[1] - y) ** 2 > radius ** 2:
            self.app.inform.emit("No drill hole there. Click closer to a hole.")
            return None

        same = [p for p in self.picked if abs(p[0] - hole[0]) < 1e-6 and abs(p[1] - hole[1]) < 1e-6]
        if same:
            self.picked.remove(same[0])
            self.app.inform.emit("Alignment hole removed: (%.4f, %.4f)" % hole)
        elif len(self.picked) >= self.MAX_HOLES:
            self.app.inform.emit("[warning] %d alignment holes are already picked, the most "
                                 "allowed. Click a picked hole to drop it first." % self.MAX_HOLES)
            return None
        else:
            self.picked.append(hole)
            self.app.inform.emit("Alignment hole %d: (%.4f, %.4f)" % ((len(self.picked),) + hole))
        self.alignment_holes.setText(", ".join("(%.4f, %.4f)" % p for p in self.picked))
        self.show_picked()
        self.update_pick_status()
        return hole

    def update_pick_status(self):
        if not self.pick_button.isChecked():
            self.pick_status.setText("")
        elif len(self.picked) < 2:
            self.pick_status.setText("%d picked. Click at least %d more drill hole%s."
                                     % (len(self.picked), 2 - len(self.picked),
                                        "" if len(self.picked) == 1 else "s"))
        elif len(self.picked) < self.MAX_HOLES:
            self.pick_status.setText("%d picked (up to %d). Click \"Pick on Plot\" again to turn "
                                     "it off and set X0 Y0 at hole 1." % (len(self.picked), self.MAX_HOLES))
        else:
            self.pick_status.setText("%d picked, the most. Click \"Pick on Plot\" again to turn "
                                     "it off and set X0 Y0 at hole 1." % len(self.picked))
        # The reminder stands out while picking is still on
        picking = self.pick_button.isChecked()
        self.pick_reminder.setText(("<b>%s</b>" if picking else "%s") % self.PICK_REMINDER)

    PICK_REMINDER = ("Reminder: when the holes are picked, click \"Pick on Plot\" again to turn "
                     "picking off. That sets X0 Y0 at the first hole picked, so the drilling, "
                     "top and bottom jobs all share it. Start the drill file with the bit over "
                     "that hole: the file sets the machine's X0 Y0 there.")

    def show_picked(self):
        """Marks and numbers the picked holes on the plot."""
        canvas = self.app.plotcanvas
        if self.marker_axes is None or self.marker_axes not in canvas.figure.axes:
            self.marker_axes = canvas.new_axes("Alignment hole picks")
        ax = self.marker_axes
        ax.cla()
        # Like an object's axes: no decoration, transparent, 1:1
        ax.set_frame_on(False)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.patch.set_visible(False)
        ax.set_aspect(1)
        if self.picked:
            xs, ys = zip(*self.picked)
            ax.plot(xs, ys, linestyle="none", marker="o", markersize=14,
                    markerfacecolor="none", markeredgecolor="red", markeredgewidth=2)
            for n, (x, y) in enumerate(self.picked, 1):
                ax.annotate(str(n), (x, y), xytext=(9, 9), textcoords="offset points",
                            color="red", fontweight="bold")
        canvas.auto_adjust_axes()

    def clear_markers(self):
        canvas = self.app.plotcanvas
        if self.marker_axes is not None and self.marker_axes in canvas.figure.axes:
            self.marker_axes.remove()
            canvas.auto_adjust_axes()
        self.marker_axes = None

    # Option of an Excellon object made here, of pin holes only
    PINS_OPTION = "alignment_drills"

    def is_alignment_drill(self, obj):
        """Whether Excellon ``obj`` was made by "Create Alignment Drill" (by its name in older projects)."""
        return bool(obj.options.get(self.PINS_OPTION)) or \
            obj.options["name"].startswith("Alignment Drills")

    def pin_holes(self, mirrored=True):
        """
        Where pins go: each alignment hole, then (if ``mirrored``) its mirror
        image about the axis set in the form. A mirror image that is
        another of the holes (as when holes 1 and 2 are in line) counts once.

        :return: [((x, y), n)], n being the alignment hole (0, 1, ...) it is
            or mirrors, or None (after saying so) if the axis is not set.
        """
        holes = self.typed_holes()
        origin = self.mirror_origin() if mirrored else None
        if mirrored and origin is None:
            return None
        result = []

        def add(place, n, others):
            if not any(self.same_place(place, other) for other in others):
                result.append((place, n))

        for n, (x, y) in enumerate(holes):
            add((x, y), n, [p for p, _ in result])
            if mirrored:
                px, py = origin
                image = (x, 2 * py - y) if self.mirror_axis.get_value() == "X" else (2 * px - x, y)
                add(image, n, holes + [p for p, _ in result])
        return result

    def same_place(self, a, b):
        """Whether two holes are the same one, within the in-line tolerance."""
        tolerance = 1.5 * self.in_line_tolerance()
        return abs(a[0] - b[0]) <= tolerance and abs(a[1] - b[1]) <= tolerance

    def on_create_alignment_holes(self):
        # Done picking, if picking (which applies the holes)
        was_picking = self.pick_button.isChecked()
        self.pick_button.setChecked(False)
        holes = self.typed_holes()
        if not holes:
            self.app.inform.emit("[warning] No alignment holes. Type them, or click "
                                 "\"Pick on Plot\" and click at least 2 drill holes.")
            return
        if not self.auto_axis_cb.isChecked() or len(holes) < 2:
            if self.mirror_origin() is None:
                return
        # Move the origin and set the axis first, so the holes and mirror
        # point read below are in the new coordinates
        if not was_picking:
            self.apply_holes()
        points = self.pin_holes()
        if points is None:
            return

        dia = self.drill_dia.get_value()
        tools = {"1": {"C": dia}}
        drills = [{"point": Point(p), "tool": "1"} for p, _ in points]

        def obj_init(obj_inst, app_inst):
            obj_inst.tools = tools
            obj_inst.drills = drills
            obj_inst.options[self.PINS_OPTION] = True
            obj_inst.create_geometry()

        self.app.new_object("excellon", "Alignment Drills", obj_init)

    def on_mirror(self):
        objects = self.app.collection.object_list
        selection_index = self.object_combo.currentIndex()
        if not 0 <= selection_index < len(objects):
            self.app.inform.emit("[warning] Choose the object to mirror in Bottom Layer.")
            return
        fcobj = objects[selection_index]

        # For now, lets limit to Gerbers and Excellons.
        # assert isinstance(gerb, FlatCAMGerber)
        if not isinstance(fcobj, FlatCAMGerber) and \
                not isinstance(fcobj, FlatCAMExcellon) and \
                not isinstance(fcobj, FlatCAMGeometry):
            self.app.inform.emit("ERROR: Only Gerber, Excellon and Geometry objects can be mirrored.")
            return

        # Holes picked or typed set the origin and the axis first
        if self.pick_button.isChecked():
            self.pick_button.setChecked(False)  # Applies them
        elif self.typed_holes():
            self.apply_holes()

        axis = self.mirror_axis.get_value()
        origin = self.mirror_origin()
        if origin is None:
            return
        px, py = origin

        # Ensure that the selected object will display when it is mirrored.
        # If an object's plot setting is False it will still be available in
        # the combo box. If the plot is not enforced to True then the user
        # gets no feedback of the operation.
        fcobj.options["plot"] = True

        fcobj.mirror(axis, [px, py])
        fcobj.plot()
        # Say what was flipped, so flipping the wrong object is noticed
        if axis == "X":
            how = "top to bottom, about the line Y = %.4f" % py
        else:
            how = "left to right, about the line X = %.4f" % px
        message = "Mirrored %s %s." % (fcobj.options["name"], how)
        if fcobj.options.get("side") == self.BOTTOM:
            # Mirrored on the plot now: its G-code must not be mirrored again
            del fcobj.options["side"]
            message += " Its G-code is no longer mirrored when generated."
            self.show_bottom_status()
        self.app.inform.emit(message)

    def on_toggle_pointbox(self):
        if self.axis_location.get_value() == "point":
            self.point.show()
            self.box_combo.hide()
        else:
            self.point.hide()
            self.box_combo.show()