############################################################
# FlatCAM: 2D Post-processing for Manufacturing            #
# http://flatcam.org                                       #
# Author: Juan Pablo Caram (c)                             #
# Date: 2/5/2014                                           #
# MIT Licence                                              #
############################################################

from io import StringIO
import collections
import datetime
import os
from types import SimpleNamespace
from PyQt6 import QtCore, QtGui, QtWidgets
from copy import copy
from ObjectUI import *
import FlatCAMApp
import inspect  # TODO: For debugging only.
from camlib import *
from FlatCAMCommon import LoudDict
from FlatCAMDraw import FlatCAMDraw
import ToolLibrary
import shapely


########################################
##            FlatCAMObj              ##
########################################
class FlatCAMObj(QtCore.QObject):
    """
    Base type of objects handled in FlatCAM. These become interactive
    in the GUI, can be plotted, and their options can be modified
    by the user in their respective forms.
    """

    # Instance of the application to which these are related.
    # The app should set this value.
    app = None
    
    option_changed = QtCore.pyqtSignal(QtCore.QObject, str)

    def __init__(self, name):
        """
        Constructor.

        :param name: Name of the object given by the user.
        :return: FlatCAMObj
        """
        QtCore.QObject.__init__(self)

        # View
        self.ui = None

        self.options = LoudDict(name=name)
        self.options.set_change_callback(self.on_options_change)

        self.form_fields = {}

        self.axes = None  # Matplotlib axes
        self.kind = None  # Override with proper name

        self.muted_ui = False

        # assert isinstance(self.ui, ObjectUI)
        # self.ui.name_entry.returnPressed.connect(self.on_name_activate)
        # self.ui.offset_button.clicked.connect(self.on_offset_button_click)
        # self.ui.scale_button.clicked.connect(self.on_scale_button_click)

    def from_dict(self, d):
        """
        This supersedes ``from_dict`` in derived classes. Derived classes
        must inherit from FlatCAMObj first, then from derivatives of Geometry.

        ``self.options`` is only updated, not overwritten. This ensures that
        options set by the app do not vanish when reading the objects
        from a project file.

        :param d: Dictionary with attributes to set.
        :return: None
        """

        for attr in self.ser_attrs:

            # Projects saved by older versions may lack newer attributes
            if attr not in d:
                continue
            if attr == 'options':
                self.options.update(d[attr])
            else:
                setattr(self, attr, d[attr])

    def pass_side_to(self, new_obj):
        """
        Marks an object made from this one (isolation, cutout, painting...)
        as the bottom copper too, if this one is, so its G-code is mirrored
        when generated (see DblSidedTool.set_bottom()).
        """
        if self.options.get("side") == "bottom":
            new_obj.options["side"] = "bottom"

    def on_options_change(self, key):
        #self.emit(QtCore.SIGNAL("optionChanged()"), key)
        self.option_changed.emit(self, key)

    def set_ui(self, ui):
        self.ui = ui

        self.form_fields = {"name": self.ui.name_entry}

        assert isinstance(self.ui, ObjectUI)
        self.ui.name_entry.returnPressed.connect(self.on_name_activate)
        self.ui.offset_button.clicked.connect(self.on_offset_button_click)
        self.ui.auto_offset_button.clicked.connect(self.on_auto_offset_button_click)
        self.ui.scale_button.clicked.connect(self.on_scale_button_click)
        self.ui.mirror_button.clicked.connect(self.on_mirror_button_click)

    def __str__(self):
        return "<FlatCAMObj({:12s}): {:20s}>".format(self.kind, self.options["name"])

    def on_name_activate(self):
        old_name = copy(self.options["name"])
        new_name = self.ui.name_entry.get_value()
        self.options["name"] = self.ui.name_entry.get_value()
        self.app.inform.emit("Name changed from %s to %s" % (old_name, new_name))

    def on_offset_button_click(self):
        self.app.report_usage("obj_on_offset_button")

        self.read_form()
        vect = self.ui.offsetvector_entry.get_value()
        self.offset(vect)
        self.plot()
    
    def on_auto_offset_button_click(self):
        self.app.report_usage("obj_on_auto_offset_button")
        self.read_form()
        minx, miny, maxx, maxy = self.bounds()
        vect = (-minx, -miny)
        self.ui.offsetvector_entry.set_value(vect)
        self.offset(vect)
        self.plot()

    def on_scale_button_click(self):
        self.app.report_usage("obj_on_scale_button")
        self.read_form()
        factor = self.ui.scale_entry.get_value()
        self.scale(factor)
        self.plot()

    def on_mirror_button_click(self):
        self.app.report_usage("obj_on_mirror_button")
        self.read_form()
        minx, miny, maxx, maxy = self.bounds()
        
        axis = self.ui.mirror_axis_radio.get_value()
        
        if not self.ui.mirror_auto_center_cb.get_value():
          vect = (0, 0)
        elif axis == 'X':
          vect = (0, (maxy + miny)/2)
        else:
          vect = ((maxx + minx)/2, 0)
        
        self.mirror(axis, vect)
        self.plot()

    def setup_axes(self, figure):
        """
        1) Creates axes if they don't exist. 2) Clears axes. 3) Attaches
        them to figure if not part of the figure. 4) Sets transparent
        background. 5) Sets 1:1 scale aspect ratio.

        :param figure: A Matplotlib.Figure on which to add/configure axes.
        :type figure: matplotlib.figure.Figure
        :return: None
        :rtype: None
        """

        if self.axes is None:
            FlatCAMApp.App.log.debug("setup_axes(): New axes")
            self.axes = figure.add_axes([0.05, 0.05, 0.9, 0.9],
                                        label=self.options["name"])
        elif self.axes not in figure.axes:
            FlatCAMApp.App.log.debug("setup_axes(): Clearing and attaching axes")
            self.axes.cla()
            figure.add_axes(self.axes)
        else:
            FlatCAMApp.App.log.debug("setup_axes(): Clearing Axes")
            self.axes.cla()

        # Remove all decoration. The app's axes will have
        # the ticks and grid.
        self.axes.set_frame_on(False)  # No frame
        self.axes.set_xticks([])  # No tick
        self.axes.set_yticks([])  # No ticks
        self.axes.patch.set_visible(False)  # No background
        self.axes.set_aspect(1)

    def to_form(self):
        """
        Copies options to the UI form.

        :return: None
        """
        FlatCAMApp.App.log.debug(str(inspect.stack()[1][3]) + "--> FlatCAMObj.to_form()")
        for option in self.options:
            try:
                self.set_form_item(option)
            except:
                self.app.log.warning("Unexpected error:", sys.exc_info())

    def read_form(self):
        """
        Reads form into ``self.options``.

        :return: None
        :rtype: None
        """
        FlatCAMApp.App.log.debug(str(inspect.stack()[1][3]) + "--> FlatCAMObj.read_form()")
        for option in self.options:
            try:
                self.read_form_item(option)
            except:
                self.app.log.warning("Unexpected error:", sys.exc_info())

    def build_ui(self):
        """
        Sets up the UI/form for this object. Show the UI
        in the App.

        :return: None
        :rtype: None
        """

        self.muted_ui = True
        FlatCAMApp.App.log.debug(str(inspect.stack()[1][3]) + "--> FlatCAMObj.build_ui()")

        # Remove anything else in the box
        # box_children = self.app.ui.notebook.selected_contents.get_children()
        # for child in box_children:
        #     self.app.ui.notebook.selected_contents.remove(child)
        # while self.app.ui.selected_layout.count():
        #     self.app.ui.selected_layout.takeAt(0)

        # Put in the UI
        # box_selected.pack_start(sw, True, True, 0)
        # self.app.ui.notebook.selected_contents.add(self.ui)
        # self.app.ui.selected_layout.addWidget(self.ui)
        try:
            self.app.ui.selected_scroll_area.takeWidget()
        except:
            self.app.log.debug("Nothing to remove")
        self.app.ui.selected_scroll_area.setWidget(self.ui)
        self.to_form()

        self.muted_ui = False

    def set_form_item(self, option):
        """
        Copies the specified option to the UI form.

        :param option: Name of the option (Key in ``self.options``).
        :type option: str
        :return: None
        """

        try:
            self.form_fields[option].set_value(self.options[option])
        except KeyError:
            self.app.log.warning("Tried to set an option or field that does not exist: %s" % option)

    def read_form_item(self, option):
        """
        Reads the specified option from the UI form into ``self.options``.

        :param option: Name of the option.
        :type option: str
        :return: None
        """

        try:
            self.options[option] = self.form_fields[option].get_value()
        except KeyError:
            self.app.log.warning("Failed to read option from field: %s" % option)

        # #try read field only when option have equivalent in form_fields
        # if option in self.form_fields:
        #     option_type=type(self.options[option])
        #     try:
        #         value=self.form_fields[option].get_value()
        #     #catch per option as it was ignored anyway, also when syntax error (probably uninitialized field),don't read either.
        #     except (KeyError,SyntaxError):
        #         self.app.log.warning("Failed to read option from field: %s" % option)
        # else:
        #     self.app.log.warning("Form fied does not exists: %s" % option)

    def plot(self):
        """
        Plot this object (Extend this method to implement the actual plotting).
        Axes get created, appended to canvas and cleared before plotting.
        Call this in descendants before doing the plotting.

        :return: Whether to continue plotting or not depending on the "plot" option.
        :rtype: bool
        """
        FlatCAMApp.App.log.debug(str(inspect.stack()[1][3]) + " --> FlatCAMObj.plot()")

        # Axes must exist and be attached to canvas.
        if self.axes is None or self.axes not in self.app.plotcanvas.figure.axes:
            self.axes = self.app.plotcanvas.new_axes(self.options['name'])

        if not self.options["plot"]:
            self.axes.cla()
            self.app.plotcanvas.auto_adjust_axes()
            return False

        # Clear axes or we will plot on top of them.
        self.axes.cla()  # TODO: Thread safe?
        return True

    def serialize(self):
        """
        Returns a representation of the object as a dictionary so
        it can be later exported as JSON. Override this method.

        :return: Dictionary representing the object
        :rtype: dict
        """
        return

    def deserialize(self, obj_dict):
        """
        Re-builds an object from its serialized version.

        :param obj_dict: Dictionary representing a FlatCAMObj
        :type obj_dict: dict
        :return: None
        """
        return


def apply_tool_settings(geo_obj, tool):
    """
    Sets up a new Geometry object to be cut with a tool chosen in the Tool
    tab, as returned by ToolLibrary.isolation_settings() and the like.
    """
    geo_obj.options["cnctooldia"] = tool["dia"]
    geo_obj.options["toolname"] = tool["name"]
    # So its spindle speed is read from the Tool tab when the G-code is made
    geo_obj.options["tool_id"] = tool.get("id")
    for option in ("cutz", "feedrate", "feedrate_z", "spindlespeed", "multidepth", "depthperpass"):
        geo_obj.options[option] = tool[option]


def mirrored_paths(geo_obj, axis, point):
    """
    A Geometry with the cutting paths of ``geo_obj`` mirrored about an
    axis, for the G-code of the bottom copper. Each path is also reversed,
    so the tool still goes around the copper the same way (conventional
    milling) once the board is turned over. ``geo_obj`` is not changed.

    :param axis: "X" (flip top to bottom) or "Y" (flip left to right).
    :param point: (x, y) on the axis.
    """
    xscale, yscale = {"X": (1.0, -1.0), "Y": (-1.0, 1.0)}[axis]
    mirrored = Geometry()
    mirrored.units = geo_obj.units
    mirrored.solid_geometry = [
        shapely.reverse(affinity.scale(path, xscale, yscale, origin=tuple(point)))
        for path in Geometry.flatten(geo_obj, pathonly=True)]
    return mirrored


def set_job_end(job_obj, end):
    """
    Sets how a CNC job finishes, from ToolLibrary.end_settings().
    """
    job_obj.z_end = end["z_end"]
    job_obj.return_to_origin = end["return_to_origin"]
    job_obj.default_spindlespeed = end.get("spindle")
    job_obj.spindle_dwell = end.get("spindle_dwell") or 0.0


class FlatCAMGerber(FlatCAMObj, Gerber):
    """
    Represents Gerber code.
    """

    ui_type = GerberObjectUI

    def __init__(self, name):
        Gerber.__init__(self)
        FlatCAMObj.__init__(self, name)

        self.kind = "gerber"

        # The 'name' is already in self.options from FlatCAMObj
        # Automatically updates the UI
        self.options.update({
            "plot": True,
            "multicolored": False,
            "solid": False,
            "isotooldia": 0.016,
            "isopasses": 1,
            "isooverlap": 0.15,
            "combine_passes": True,
            "cutouttooldia": 0.07,
            "cutoutmargin": 0.2,
            "cutoutgapsize": 0.15,
            "gaps": "tb",
            "noncoppermargin": 0.0,
            "noncopperrounded": False,
            "bboxmargin": 0.0,
            "bboxrounded": False
        })

        # Attributes to be included in serialization
        # Always append to it because it carries contents
        # from predecessors.
        self.ser_attrs += ['options', 'kind']

        # assert isinstance(self.ui, GerberObjectUI)
        # self.ui.plot_cb.stateChanged.connect(self.on_plot_cb_click)
        # self.ui.solid_cb.stateChanged.connect(self.on_solid_cb_click)
        # self.ui.multicolored_cb.stateChanged.connect(self.on_multicolored_cb_click)
        # self.ui.generate_iso_button.clicked.connect(self.on_iso_button_click)
        # self.ui.generate_cutout_button.clicked.connect(self.on_generatecutout_button_click)
        # self.ui.generate_bb_button.clicked.connect(self.on_generatebb_button_click)
        # self.ui.generate_noncopper_button.clicked.connect(self.on_generatenoncopper_button_click)

    def set_ui(self, ui):
        """
        Maps options with GUI inputs.
        Connects GUI events to methods.

        :param ui: GUI object.
        :type ui: GerberObjectUI
        :return: None
        """
        FlatCAMObj.set_ui(self, ui)

        FlatCAMApp.App.log.debug("FlatCAMGerber.set_ui()")

        self.form_fields.update({
            "plot": self.ui.plot_cb,
            "multicolored": self.ui.multicolored_cb,
            "solid": self.ui.solid_cb,
            "isotooldia": self.ui.iso_tool_dia_entry,
            "isopasses": self.ui.iso_width_entry,
            "isooverlap": self.ui.iso_overlap_entry,
            "combine_passes": self.ui.combine_passes_cb,
            "cutouttooldia": self.ui.cutout_tooldia_entry,
            "cutoutmargin": self.ui.cutout_margin_entry,
            "cutoutgapsize": self.ui.cutout_gap_entry,
            "gaps": self.ui.gaps_radio,
            "noncoppermargin": self.ui.noncopper_margin_entry,
            "noncopperrounded": self.ui.noncopper_rounded_cb,
            "bboxmargin": self.ui.bbmargin_entry,
            "bboxrounded": self.ui.bbrounded_cb
        })

        assert isinstance(self.ui, GerberObjectUI)
        self.ui.plot_cb.stateChanged.connect(self.on_plot_cb_click)
        self.ui.solid_cb.stateChanged.connect(self.on_solid_cb_click)
        self.ui.multicolored_cb.stateChanged.connect(self.on_multicolored_cb_click)
        self.ui.generate_iso_button.clicked.connect(self.on_iso_button_click)
        self.ui.generate_cutout_button.clicked.connect(self.on_generatecutout_button_click)
        self.ui.generate_bb_button.clicked.connect(self.on_generatebb_button_click)
        self.ui.generate_noncopper_button.clicked.connect(self.on_generatenoncopper_button_click)

    def build_ui(self):
        FlatCAMObj.build_ui(self)
        self.show_tool_library()

    def show_tool_library(self):
        """
        Shows the isolation and board outline tools chosen in the Tool tab
        on the form, and locks their diameters.
        """
        if self.ui is None:
            return
        library = self.app.tool_library
        used = []
        for option, label, tool in (
                ("isotooldia", "Isolation", library.isolation_settings(self.units)),
                ("cutouttooldia", "Board cutout", library.outline_settings(self.units))):
            field = self.form_fields[option]
            if tool is None:
                field.setEnabled(True)
                field.setToolTip("Diameter of the cutting tool.")
            else:
                self.options[option] = tool["dia"]
                self.set_form_item(option)
                field.setEnabled(False)
                field.setToolTip("Cut width of %s, chosen in the Tool tab." % tool["name"])
                used.append("%s: %s" % (label, tool["name"]))
        self.ui.tool_library_label.setText(
            "Tools from the Tool tab — " + "; ".join(used) if used else "")
        self.ui.tool_library_label.setVisible(bool(used))

    def on_generatenoncopper_button_click(self, *args):
        self.app.report_usage("gerber_on_generatenoncopper_button")

        self.read_form()
        name = self.options["name"] + "_noncopper"

        def geo_init(geo_obj, app_obj):
            assert isinstance(geo_obj, FlatCAMGeometry)
            self.pass_side_to(geo_obj)
            bounding_box = self.solid_geometry.envelope.buffer(self.options["noncoppermargin"])
            if not self.options["noncopperrounded"]:
                bounding_box = bounding_box.envelope
            non_copper = bounding_box.difference(self.solid_geometry)
            geo_obj.solid_geometry = non_copper

        # TODO: Check for None
        self.app.new_object("geometry", name, geo_init)

    def on_generatebb_button_click(self, *args):
        self.app.report_usage("gerber_on_generatebb_button")
        self.read_form()
        name = self.options["name"] + "_bbox"

        def geo_init(geo_obj, app_obj):
            assert isinstance(geo_obj, FlatCAMGeometry)
            self.pass_side_to(geo_obj)
            # Bounding box with rounded corners
            bounding_box = self.solid_geometry.envelope.buffer(self.options["bboxmargin"])
            if not self.options["bboxrounded"]:  # Remove rounded corners
                bounding_box = bounding_box.envelope
            geo_obj.solid_geometry = bounding_box

        self.app.new_object("geometry", name, geo_init)

    def on_generatecutout_button_click(self, *args):
        self.app.report_usage("gerber_on_generatecutout_button")
        self.read_form()
        name = self.options["name"] + "_cutout"

        tool = self.app.tool_library.outline_settings(self.units)
        if tool is not None:
            self.options["cutouttooldia"] = tool["dia"]
            self.set_form_item("cutouttooldia")

        def geo_init(geo_obj, app_obj):
            geo_obj.options["cnctooldia"] = self.options["cutouttooldia"]
            self.pass_side_to(geo_obj)
            if tool is not None:
                apply_tool_settings(geo_obj, tool)
            margin = self.options["cutoutmargin"] + self.options["cutouttooldia"]/2
            gap_size = self.options["cutoutgapsize"] + self.options["cutouttooldia"]
            minx, miny, maxx, maxy = self.bounds()
            minx -= margin
            maxx += margin
            miny -= margin
            maxy += margin
            midx = 0.5 * (minx + maxx)
            midy = 0.5 * (miny + maxy)
            hgap = 0.5 * gap_size
            pts = [[midx - hgap, maxy],
                   [minx, maxy],
                   [minx, midy + hgap],
                   [minx, midy - hgap],
                   [minx, miny],
                   [midx - hgap, miny],
                   [midx + hgap, miny],
                   [maxx, miny],
                   [maxx, midy - hgap],
                   [maxx, midy + hgap],
                   [maxx, maxy],
                   [midx + hgap, maxy]]
            cases = {"tb": [[pts[0], pts[1], pts[4], pts[5]],
                            [pts[6], pts[7], pts[10], pts[11]]],
                     "lr": [[pts[9], pts[10], pts[1], pts[2]],
                            [pts[3], pts[4], pts[7], pts[8]]],
                     "4": [[pts[0], pts[1], pts[2]],
                           [pts[3], pts[4], pts[5]],
                           [pts[6], pts[7], pts[8]],
                           [pts[9], pts[10], pts[11]]]}
            cuts = cases[self.options['gaps']]
            geo_obj.solid_geometry = unary_union([LineString(segment) for segment in cuts])

        # TODO: Check for None
        self.app.new_object("geometry", name, geo_init)

    def on_iso_button_click(self, *args):
        self.app.report_usage("gerber_on_iso_button")
        self.read_form()
        self.isolate()

    def follow(self, outname=None):
        """
        Creates a geometry object "following" the gerber paths.

        :return: None
        """

        default_name = self.options["name"] + "_follow"
        follow_name = outname or default_name

        def follow_init(follow_obj, app_obj):
            # Propagate options
            follow_obj.options["cnctooldia"] = self.options["isotooldia"]
            self.pass_side_to(follow_obj)
            follow_obj.solid_geometry = self.solid_geometry
            app_obj.inform.emit("Follow geometry created: %s" % follow_obj.options["name"])

        # TODO: Do something if this is None. Offer changing name?
        self.app.new_object("geometry", follow_name, follow_init)

    def isolate(self, dia=None, passes=None, overlap=None, outname=None, combine=None):
        """
        Creates an isolation routing geometry object in the project.

        :param dia: Tool diameter
        :param passes: Number of tool widths to cut
        :param overlap: Overlap between passes in fraction of tool diameter
        :param outname: Base name of the output object
        :return: None
        """
        # Use the tool chosen in the Tool tab, unless given a diameter
        tool = self.app.tool_library.isolation_settings(self.units) if dia is None else None
        if tool is not None:
            self.options["isotooldia"] = tool["dia"]
            self.set_form_item("isotooldia")
        if dia is None:
            dia = self.options["isotooldia"]
        if passes is None:
            passes = int(self.options["isopasses"])
        if overlap is None:
            overlap = self.options["isooverlap"]
        if combine is None:
            combine = self.options["combine_passes"]
        else:
            combine = bool(combine)

        base_name = self.options["name"] + "_iso"
        base_name = outname or base_name

        def generate_envelope(offset, invert):
            # isolation_geometry produces an envelope that is going on the left of the geometry
            # (the copper features). To leave the least amount of burrs on the features
            # the tool needs to travel on the right side of the features (this is called conventional milling)
            # the first pass is the one cutting all of the features, so it needs to be reversed
            # the other passes overlap preceding ones and cut the left over copper. It is better for them
            # to cut on the right side of the left over copper i.e on the left side of the features. 
            geom = self.isolation_geometry(offset)
            if invert:
                if type(geom) is MultiPolygon:
                    pl = []
                    for p in geom.geoms:
                        pl.append(Polygon(p.exterior.coords[::-1], p.interiors))
                    geom = MultiPolygon(pl)
                elif type(geom) is Polygon:
                    geom = Polygon(geom.exterior.coords[::-1], geom.interiors)
                else:
                    raise TypeError("Unexpected Geometry")
            return geom

        if combine:
            iso_name = base_name

            # TODO: This is ugly. Create way to pass data into init function.
            def iso_init(geo_obj, app_obj):
                # Propagate options
                geo_obj.options["cnctooldia"] = self.options["isotooldia"]
                self.pass_side_to(geo_obj)
                if tool is not None:
                    apply_tool_settings(geo_obj, tool)
                geo_obj.solid_geometry = []
                for i in range(passes):
                    offset = (2 * i + 1) / 2.0 * dia - i * overlap * dia
                    geom = generate_envelope (offset, i == 0)
                    geo_obj.solid_geometry.append(geom)
                app_obj.inform.emit("Isolation geometry created: %s" % geo_obj.options["name"])

            # TODO: Do something if this is None. Offer changing name?
            self.app.new_object("geometry", iso_name, iso_init)

        else:
            for i in range(passes):

                offset = (2 * i + 1) / 2.0 * dia - i * overlap  * dia
                if passes > 1:
                    iso_name = base_name + str(i + 1)
                else:
                    iso_name = base_name

                # TODO: This is ugly. Create way to pass data into init function.
                def iso_init(geo_obj, app_obj):
                    # Propagate options
                    geo_obj.options["cnctooldia"] = self.options["isotooldia"]
                    self.pass_side_to(geo_obj)
                    if tool is not None:
                        apply_tool_settings(geo_obj, tool)
                    geo_obj.solid_geometry = generate_envelope (offset, i == 0)
                    app_obj.inform.emit("Isolation geometry created: %s" % geo_obj.options["name"])

                # TODO: Do something if this is None. Offer changing name?
                self.app.new_object("geometry", iso_name, iso_init)

    def on_plot_cb_click(self, *args):
        if self.muted_ui:
            return
        self.read_form_item('plot')
        self.plot()

    def on_solid_cb_click(self, *args):
        if self.muted_ui:
            return
        self.read_form_item('solid')
        self.plot()

    def on_multicolored_cb_click(self, *args):
        if self.muted_ui:
            return
        self.read_form_item('multicolored')
        self.plot()

    def convert_units(self, units):
        """
        Converts the units of the object by scaling dimensions in all geometry
        and options.

        :param units: Units to which to convert the object: "IN" or "MM".
        :type units: str
        :return: None
        :rtype: None
        """

        factor = Gerber.convert_units(self, units)

        self.options['isotooldia'] *= factor
        self.options['cutoutmargin'] *= factor
        self.options['cutoutgapsize'] *= factor
        self.options['noncoppermargin'] *= factor
        self.options['bboxmargin'] *= factor

    def plot(self):

        FlatCAMApp.App.log.debug(str(inspect.stack()[1][3]) + " --> FlatCAMGerber.plot()")

        # Does all the required setup and returns False
        # if the 'ptint' option is set to False.
        if not FlatCAMObj.plot(self):
            return

        geometry = autolist(self.solid_geometry)

        if self.options["multicolored"]:
            linespec = '-'
        else:
            linespec = 'k-'

        if self.options["solid"]:
            for poly in geometry:
                # TODO: Too many things hardcoded.
                try:
                    patch = PolygonPatch(poly,
                                         facecolor="#BBF268",
                                         edgecolor="#006E20",
                                         alpha=0.75,
                                         zorder=2)
                    self.axes.add_patch(patch)
                except AssertionError:
                    FlatCAMApp.App.log.warning("A geometry component was not a polygon:")
                    FlatCAMApp.App.log.warning(str(poly))
        else:
            for poly in geometry:
                x, y = poly.exterior.xy
                self.axes.plot(x, y, linespec)
                for ints in poly.interiors:
                    x, y = ints.coords.xy
                    self.axes.plot(x, y, linespec)

        self.app.plotcanvas.auto_adjust_axes()

    def serialize(self):
        return {
            "options": self.options,
            "kind": self.kind
        }


class FlatCAMExcellon(FlatCAMObj, Excellon):
    """
    Represents Excellon/Drill code.
    """

    ui_type = ExcellonObjectUI

    def __init__(self, name):
        Excellon.__init__(self)
        FlatCAMObj.__init__(self, name)

        self.kind = "excellon"

        self.options.update({
            "plot": True,
            "solid": False,
            "drillz": -0.1,
            "travelz": 0.1,
            "feedrate": 5.0,
            # "toolselection": ""
            "tooldia": 0.1,
            "toolchange": False,
            "toolchangez": 1.0,
            "spindlespeed": None
        })

        # TODO: Document this.
        self.tool_cbs = {}

        # Attributes to be included in serialization
        # Always append to it because it carries contents
        # from predecessors.
        self.ser_attrs += ['options', 'kind']

    @staticmethod
    def merge(exc_list, exc_final):
        """
        Merges the Excellon objects in exc_list (and any holes already in
        exc_final) into exc_final, grouping the holes by diameter: holes of
        the same size from any source share one tool, and tools are numbered
        1, 2, ... in order of size. Exact duplicate holes are dropped.
        Options are copied from the sources.

        If only one object is given, this makes a copy of it.

        :param exc_list: List or one object of FlatCAMExcellon Objects to join.
        :param exc_final: Destination FlatCAMExcellon object.
        :return: None
        """

        def flatten(items):
            for item in (items if type(items) is list else [items]):
                if type(item) is list:
                    yield from flatten(item)
                else:
                    yield item

        sources = list(flatten(exc_list))

        # (diameter, point) of every hole, in exc_final's units
        holes = [(exc_final.tools[d["tool"]]["C"], d["point"]) for d in exc_final.drills]
        for exc in sources:
            #    TODO: I realize forms does not save values into options , when  object is deselected
            #    leave this  here for future use
            #    this  reinitialize options based on forms, all steps may not be necessary
            #    exc.app.collection.set_active(exc.options['name'])
            #    exc.to_form()
            #    exc.read_form()
            for option in exc.options:
                if option != 'name':
                    try:
                        exc_final.options[option] = exc.options[option]
                    except:
                        exc.app.log.warning("Failed to copy option: %s" % option)

            factor = 1.0
            if exc.units.upper() != exc_final.units.upper():
                factor = 25.4 if exc_final.units.upper() == "MM" else 1 / 25.4
            for drill in exc.drills:
                point = Point(drill['point'].x * factor, drill['point'].y * factor)
                holes.append((exc.tools[drill['tool']]['C'] * factor, point))
            exc_final.zeros = exc.zeros

        # One tool per diameter. Sizes are compared rounded, so the same drill
        # size read from different files or units still matches.
        def size_key(dia):
            return round(dia, 6)

        sizes = sorted({size_key(dia): dia for dia, _ in holes}.items())
        tool_for = {key: str(n) for n, (key, _) in enumerate(sizes, 1)}
        exc_final.tools = {tool_for[key]: {"C": dia} for key, dia in sizes}

        exc_final.drills = []
        seen = set()
        for dia, point in holes:
            tool = tool_for[size_key(dia)]
            where = (tool, round(point.x, 6), round(point.y, 6))
            if where in seen:
                continue  # The same hole in two files
            seen.add(where)
            exc_final.drills.append({"point": point, "tool": tool})

        exc_final.create_geometry()

    def build_ui(self):
        FlatCAMObj.build_ui(self)

        # Populate tool list
        n = len(self.tools)
        self.ui.tools_table.setColumnCount(3)
        self.ui.tools_table.setHorizontalHeaderLabels(['#', 'Diameter', 'Count'])
        self.ui.tools_table.setRowCount(n)
        self.ui.tools_table.setSortingEnabled(False)

        i = 0
        for tool in self.tools:

            drill_cnt = 0   # variable to store the nr of drills per tool
            # Find no of drills for the current tool
            for drill in self.drills:
                if drill.get('tool') == tool:
                    drill_cnt += 1

            id = QtWidgets.QTableWidgetItem(tool)
            id.setFlags(QtCore.Qt.ItemFlag.ItemIsSelectable | QtCore.Qt.ItemFlag.ItemIsEnabled)
            self.ui.tools_table.setItem(i, 0, id)  # Tool name/id
            dia = QtWidgets.QTableWidgetItem(str(self.tools[tool]['C']))
            dia.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            drill_count = QtWidgets.QTableWidgetItem('%d' % drill_cnt)
            drill_count.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            self.ui.tools_table.setItem(i, 1, dia)  # Diameter
            self.ui.tools_table.setItem(i, 2, drill_count)  # Number of drills per tool
            i += 1
        
        # sort the tool diameter column
        self.ui.tools_table.sortItems(1)
        # all the tools are selected by default
        self.ui.tools_table.selectColumn(0)
        
        self.ui.tools_table.resizeColumnsToContents()
        self.ui.tools_table.resizeRowsToContents()
        horizontal_header = self.ui.tools_table.horizontalHeader()
        horizontal_header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        horizontal_header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        horizontal_header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        # horizontal_header.setStretchLastSection(True)
        self.ui.tools_table.verticalHeader().hide()
        self.ui.tools_table.setSortingEnabled(True)

        self.show_tool_library()

    def drill_bit_plan(self, drilling, tools=None):
        """
        Picks a drill bit for each Excellon tool (hole size).

        :param drilling: As returned by ToolLibrary.drilling_settings().
        :param tools: Excellon tool names. All by default.
        :return: ({tool name: bit}, [warnings for holes far from their bit's size])
        """
        if tools is None:
            tools = list(self.tools)
        tolerance = ToolLibrary.from_mm(ToolLibrary.DRILL_TOLERANCE, self.units)
        plan = {}
        warnings = []
        for tool in tools:
            hole = self.tools[tool]["C"]
            bit = ToolLibrary.ToolLibrary.match_drill_bit(hole, drilling["bits"])
            plan[tool] = bit
            if abs(bit["dia"] - hole) > tolerance:
                warnings.append("%.4f holes (T%s) with %s" % (hole, tool, bit["name"]))
        return plan, warnings

    def show_tool_library(self):
        """
        Shows the drill bits chosen in the Tool tab: one per hole size in the
        tools table. Cut Z, feed rate and spindle speed then come from the
        Tool tab.
        """
        if self.ui is None:
            return
        drilling = self.app.tool_library.drilling_settings(self.units)
        table = self.ui.tools_table
        sorting = table.isSortingEnabled()
        table.setSortingEnabled(False)

        if drilling is None:
            table.setColumnCount(3)
        else:
            table.setColumnCount(4)
            table.setHorizontalHeaderItem(3, QtWidgets.QTableWidgetItem("Drill bit"))
            plan, _ = self.drill_bit_plan(drilling)
            tolerance = ToolLibrary.from_mm(ToolLibrary.DRILL_TOLERANCE, self.units)
            for row in range(table.rowCount()):
                tool = table.item(row, 0).text()
                bit = plan[tool]
                item = QtWidgets.QTableWidgetItem(bit["name"])
                item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
                if abs(bit["dia"] - self.tools[tool]["C"]) > tolerance:
                    item.setForeground(QtGui.QColor("red"))
                    item.setToolTip("No drill bit within %.4f of this hole size." % tolerance)
                table.setItem(row, 3, item)
            table.horizontalHeader().setSectionResizeMode(
                3, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        table.setSortingEnabled(sorting)

        for field in (self.ui.cutz_entry, self.ui.feedrate_entry, self.ui.spindlespeed_entry):
            field.setEnabled(drilling is None)
        if drilling is None:
            self.ui.tool_library_label.setVisible(False)
        else:
            self.ui.tool_library_label.setText(
                "Drilling with the drill bits from the Tool tab, which set\n"
                "Cut Z (%.4f%s), feed rate and spindle speed."
                % (drilling["cutz"], ", plus each bit's point length" if drilling["point"] else ""))
            self.ui.tool_library_label.setVisible(True)

    def set_ui(self, ui):
        """
        Configures the user interface for this object.
        Connects options to form fields.

        :param ui: User interface object.
        :type ui: ExcellonObjectUI
        :return: None
        """
        FlatCAMObj.set_ui(self, ui)

        FlatCAMApp.App.log.debug("FlatCAMExcellon.set_ui()")

        self.form_fields.update({
            "plot": self.ui.plot_cb,
            "solid": self.ui.solid_cb,
            "drillz": self.ui.cutz_entry,
            "travelz": self.ui.travelz_entry,
            "feedrate": self.ui.feedrate_entry,
            "tooldia": self.ui.tooldia_entry,
            "toolchange": self.ui.toolchange_cb,
            "toolchangez": self.ui.toolchangez_entry,
            "spindlespeed": self.ui.spindlespeed_entry
        })

        assert isinstance(self.ui, ExcellonObjectUI), \
            "Expected a ExcellonObjectUI, got %s" % type(self.ui)
        self.ui.plot_cb.stateChanged.connect(self.on_plot_cb_click)
        self.ui.solid_cb.stateChanged.connect(self.on_solid_cb_click)
        self.ui.generate_cnc_button.clicked.connect(self.on_create_cncjob_button_click)
        self.ui.generate_milling_button.clicked.connect(self.on_generate_milling_button_click)

    def get_selected_tools_list(self):
        """
        Returns the keys to the self.tools dictionary corresponding
        to the selections on the tool list in the GUI.

        :return: List of tools.
        :rtype: list
        """
        # By row, as any of a row's cells can be the selected one
        table = self.ui.tools_table
        rows = sorted({index.row() for index in table.selectedIndexes()})
        return [table.item(row, 0).text() for row in rows]

    def generate_milling(self, tools=None, outname=None, tooldia=None):
        """
        Note: This method is a good template for generic operations as
        it takes it's options from parameters or otherwise from the
        object's options and returns a (success, msg) tuple as feedback
        for shell operations.

        :return: Success/failure condition tuple (bool, str).
        :rtype: tuple
        """

        # Get the tools from the list. These are keys
        # to self.tools
        if tools is None:
            tools = self.get_selected_tools_list()

        if outname is None:
            outname = self.options["name"] + "_mill"

        if tooldia is None:
            tooldia = self.options["tooldia"]

        # Sort tools by diameter. items() -> [('name', diameter), ...]
        # sorted_tools = sorted(list(self.tools.items()), key=lambda tl: tl[1])

        # Python3 no longer allows direct comparison between dicts so we need to sort tools differently
        sort = []
        for k, v in self.tools.items():
            sort.append((k, v.get('C')))
        sorted_tools = sorted(sort, key=lambda t1: t1[1])
        log.debug("Tools are sorted: %s" % str(sorted_tools))

        if tools == "all":
            tools = [i[0] for i in sorted_tools]  # List if ordered tool names.
            log.debug("Tools 'all' and sorted are: %s" % str(tools))

        if len(tools) == 0:
            self.app.inform.emit("Please select one or more tools from the list and try again.")
            return False, "Error: No tools."

        for tool in tools:
            if self.tools[tool]["C"] < tooldia:
                self.app.inform.emit("[warning] Milling tool is larger than hole size. Cancelled.")
                return False, "Error: Milling tool is larger than hole."

        def geo_init(geo_obj, app_obj):
            assert isinstance(geo_obj, FlatCAMGeometry), \
                "Initializer expected a FlatCAMGeometry, got %s" % type(geo_obj)
            self.pass_side_to(geo_obj)
            app_obj.progress.emit(20)

            geo_obj.solid_geometry = []

            for hole in self.drills:
                if hole['tool'] in tools:
                    geo_obj.solid_geometry.append(
                        Point(hole['point']).buffer(self.tools[hole['tool']]["C"] / 2 -
                                                    tooldia / 2).exterior
                    )

        def geo_thread(app_obj):
            app_obj.new_object("geometry", outname, geo_init)
            app_obj.progress.emit(100)

        # Create a promise with the new name
        self.app.collection.promise(outname)

        # Send to worker
        self.app.worker_task.emit({'fcn': geo_thread, 'params': [self.app]})

        return True, ""

    def on_generate_milling_button_click(self, *args):
        self.app.report_usage("excellon_on_create_milling_button")
        self.read_form()

        self.generate_milling()

    def on_create_cncjob_button_click(self, *args):
        self.app.report_usage("excellon_on_create_cncjob_button")
        self.read_form()

        # Get the tools from the list
        tools = self.get_selected_tools_list()

        if len(tools) == 0:
            self.app.inform.emit("Please select one or more tools from the list and try again.")
            return

        self.generate_cncjob(tools, self.options["name"] + "_cnc")

    def generate_cncjob(self, tools, job_name, use_thread=True, index_step=False,
                        fitted_dia=None, toolchange=None):
        """
        Creates a CNC job drilling the holes of ``tools``.

        :param tools: Excellon tool names.
        :param job_name: Name of the new object.
        :param use_thread: Work in the background.
        :param index_step: These are all index holes (alignment holes and
            their mirror images): the index hole depth is for all of them.
        :param fitted_dia: Diameter of the drill bit still fitted from the
            file run before: used first, without a bit change, if any of
            the holes take it.
        :param toolchange: Pause for each bit (default: the object's option;
            always with the Tool tab's bits).
        :return: The CNC job, or None if made in the background.
        """
        # On a double-sided board: the origin at alignment hole 1 first
        dblsided = getattr(self.app, "dblsidedtool", None)
        if dblsided is not None:
            dblsided.prepare_job(self)

        source = self
        if toolchange is None:
            toolchange = self.options["toolchange"]
        tool_params = None
        fitted = None
        drilling = self.app.tool_library.drilling_settings(self.units)
        if drilling is not None:
            # Regroup the holes by the drill bit from the Tool tab that will make them,
            # numbering the bits from 1 by size.
            plan, warnings = self.drill_bit_plan(drilling, tools)
            bits = sorted({b["id"]: b for b in plan.values()}.values(), key=lambda b: b["dia"])
            if dblsided is not None:
                # The bits for the index holes first, in the holes' order
                planned = [d for d in self.drills if d["tool"] in plan]
                first_bits = []
                for hole in dblsided.index_holes(planned):
                    first_bits += [plan[d["tool"]]["id"] for d in planned
                                   if (round(d["point"].x, 4), round(d["point"].y, 4)) == hole]
                bits.sort(key=lambda b: first_bits.index(b["id"]) if b["id"] in first_bits
                          else len(first_bits))
            if fitted_dia is not None:
                in_spindle = ToolLibrary.ToolLibrary.match_drill_bit(fitted_dia, drilling["bits"])["id"]
                bits.sort(key=lambda b: b["id"] != in_spindle)
                if bits[0]["id"] == in_spindle:
                    fitted = "1"
            slot = {b["id"]: str(n) for n, b in enumerate(bits, 1)}
            source = SimpleNamespace(
                tools={slot[b["id"]]: {"C": b["dia"]} for b in bits},
                drills=[{"point": d["point"], "tool": slot[plan[d["tool"]]["id"]]}
                        for d in self.drills if d["tool"] in plan])
            tool_params = {slot[b["id"]]: b for b in bits}
            tools = [slot[b["id"]] for b in bits]
            # Each drill bit is fitted at a tool change, the first one included
            toolchange = True
            if warnings:
                self.app.inform.emit("[warning] No drill bit close in size for: " + "; ".join(warnings))
            no_speed = [b["name"] for b in bits if b["spindlespeed"] is None]
        else:
            no_speed = [] if self.options["spindlespeed"] is not None else [self.options["name"]]
            if fitted_dia is not None:
                fitted = next((t for t in tools if abs(self.tools[t]["C"] - fitted_dia) < 1e-4), None)
            if self.app.tool_library.point_compensation():
                # Not drilling with the Tool tab's bits: deeper by the point
                # of a usual (118 degree) bit the size of each hole
                tool_params = {t: {"point": ToolLibrary.drill_point_length(
                    self.tools[t]["C"], ToolLibrary.DRILL_POINT_ANGLE)} for t in tools}
        speed_warning = self.app.tool_library.no_speed_warning(no_speed)

        # Index holes of the Double-Sided PCB Tool: drilled first, with X0 Y0
        # set at the first one, and deeper if asked
        hole_depths = None
        index_holes = []
        set_origin = False
        if dblsided is not None:
            selected = [d for d in source.drills if d["tool"] in tools]
            hole_depths = dblsided.index_hole_depths(selected, every=index_step)
            index_holes = dblsided.index_holes(selected)
            set_origin = dblsided.job_sets_origin(index_holes)
        if hole_depths:
            depth = next(iter(hole_depths.values()))
            index_dias = sorted({source.tools[d["tool"]]["C"] for d in source.drills
                                 if (round(d["point"].x, 4), round(d["point"].y, 4)) in hole_depths})
            pecked = [dia for dia in index_dias if abs(depth) > CNCjob.PECK_RATIO * dia]
            self.app.inform.emit("%d index hole%s drilled to Z%.4f%s." % (
                len(hole_depths), "" if len(hole_depths) == 1 else "s", depth,
                ", peck drilled" if pecked else ""))

        # Object initialization function for app.new_object()
        def job_init(job_obj, app_obj):
            assert isinstance(job_obj, FlatCAMCNCjob), \
                "Initializer expected a FlatCAMCNCjob, got %s" % type(job_obj)

            app_obj.progress.emit(20)
            job_obj.z_cut = self.options["drillz"]
            job_obj.z_move = self.options["travelz"]
            job_obj.feedrate = self.options["feedrate"]
            job_obj.spindlespeed = self.options["spindlespeed"]
            set_job_end(job_obj, self.app.tool_library.end_settings(self.units))
            if set_origin:
                # Ends where it must be started from, so it can be run again
                job_obj.return_to_origin = True
            if drilling is not None:
                first = tool_params[tools[0]]
                job_obj.z_cut = drilling["cutz"]
                job_obj.feedrate = first["feedrate"]
                # Each bit's own speed, from the Tool tab (the default if it has none)
                job_obj.spindlespeed = first["spindlespeed"]
            if index_step and hole_depths:
                job_obj.z_cut = next(iter(hole_depths.values()))  # Of every hole
            # There could be more than one drill size...
            # job_obj.tooldia =   # TODO: duplicate variable!
            # job_obj.options["tooldia"] =
            holes = collections.Counter(d["tool"] for d in source.drills)
            job_obj.job_info = {
                "type": "Excellon", "source": self.options["name"],
                "toolchangez": self.options["toolchangez"] if toolchange else None,
                "tools": [{"tool": t, "dia": source.tools[t]["C"], "holes": holes[t],
                           "name": (tool_params or {}).get(t, {}).get("name", ""),
                           "feedrate": (tool_params or {}).get(t, {}).get("feedrate", job_obj.feedrate),
                           "spindlespeed": (tool_params or {}).get(t, {}).get("spindlespeed",
                                                                            job_obj.spindlespeed),
                           "point": (tool_params or {}).get(t, {}).get("point") or 0.0}
                          for t in sorted(tools, key=lambda t: source.tools[t]["C"]) if holes[t]]}
            if hole_depths:
                job_obj.job_info["index"] = {"holes": len(hole_depths),
                                             "depth": next(iter(hole_depths.values()))}

            tools_csv = ','.join(tools)
            job_obj.generate_from_excellon_by_tool(source, tools_csv,
                                                   toolchange=toolchange,
                                                   toolchangez=self.options["toolchangez"],
                                                   tool_params=tool_params,
                                                   hole_depths=hole_depths,
                                                   index_holes=index_holes,
                                                   set_origin=set_origin,
                                                   fitted=fitted)
            # Listed in the order they are used
            used = [section["tool"] for section in job_obj.gcode_parts["tools"]]
            job_obj.job_info["tools"].sort(key=lambda tl: used.index(tl["tool"]))
            job_obj.job_info["sets_origin"] = set_origin
            if fitted is not None:
                first = job_obj.job_info["tools"][0]
                job_obj.job_info["fitted"] = first["name"] or "drill dia %.4g" % first["dia"]

            app_obj.progress.emit(50)
            job_obj.gcode_parse()

            app_obj.progress.emit(60)
            job_obj.create_geometry()

            app_obj.progress.emit(80)

        # To be run in separate thread
        def job_thread(app_obj):
            job = app_obj.new_object("cncjob", job_name, job_init)
            if speed_warning:
                app_obj.inform.emit(speed_warning)  # Last, so it stays in the status bar
            app_obj.progress.emit(100)
            return job

        if not use_thread:
            return job_thread(self.app)

        # Create promise for the new name.
        self.app.collection.promise(job_name)

        # Send to worker
        # self.app.worker.add_task(job_thread, [self.app])
        self.app.worker_task.emit({'fcn': job_thread, 'params': [self.app]})

    def on_plot_cb_click(self, *args):
        if self.muted_ui:
            return
        self.read_form_item('plot')
        self.plot()

    def on_solid_cb_click(self, *args):
        if self.muted_ui:
            return
        self.read_form_item('solid')
        self.plot()

    def convert_units(self, units):
        factor = Excellon.convert_units(self, units)

        self.options['drillz'] *= factor
        self.options['travelz'] *= factor
        self.options['feedrate'] *= factor

    def plot(self):

        # Does all the required setup and returns False
        # if the 'ptint' option is set to False.
        if not FlatCAMObj.plot(self):
            return

        self.solid_geometry = autolist(self.solid_geometry)

        # Plot excellon (All polygons?)
        if self.options["solid"]:
            for geo in self.solid_geometry:
                patch = PolygonPatch(geo,
                                     facecolor="#C40000",
                                     edgecolor="#750000",
                                     alpha=0.75,
                                     zorder=3)
                self.axes.add_patch(patch)
        else:
            for geo in self.solid_geometry:
                x, y = geo.exterior.coords.xy
                self.axes.plot(x, y, 'r-')
                for ints in geo.interiors:
                    x, y = ints.coords.xy
                    self.axes.plot(x, y, 'g-')

        self.app.plotcanvas.auto_adjust_axes()


class FlatCAMCNCjob(FlatCAMObj, CNCjob):
    """
    Represents G-Code.
    """

    ui_type = CNCObjectUI

    def __init__(self, name, units="in", kind="generic", z_move=0.1,
                 feedrate=3.0, z_cut=-0.002, tooldia=0.0,
                 spindlespeed=None):

        FlatCAMApp.App.log.debug("Creating CNCJob object...")

        CNCjob.__init__(self, units=units, kind=kind, z_move=z_move,
                        feedrate=feedrate, z_cut=z_cut, tooldia=tooldia,
                        spindlespeed=spindlespeed)

        FlatCAMObj.__init__(self, name)

        self.kind = "cncjob"

        self.options.update({
            "plot": True,
            "tooldia": 0.4 / 25.4,  # 0.4mm in inches
            "append": "",
            "prepend": "",
            "dwell": False,
            "dwelltime": 1,
            "comments": True,  # FlatCAM's comments in exported files
            "split_drills": False  # A drilling job saved as one file per drill bit
        })

        # What the job was made from and with, for the comments at the top
        # of an exported file. Set by the objects that make jobs.
        self.job_info = None

        # Attributes to be included in serialization
        # Always append to it because it carries contents
        # from predecessors.
        self.ser_attrs += ['options', 'kind', 'job_info']

    def set_ui(self, ui):
        FlatCAMObj.set_ui(self, ui)

        FlatCAMApp.App.log.debug("FlatCAMCNCJob.set_ui()")

        assert isinstance(self.ui, CNCObjectUI), \
            "Expected a CNCObjectUI, got %s" % type(self.ui)

        self.form_fields.update({
            "plot": self.ui.plot_cb,
            "tooldia": self.ui.tooldia_entry,
            "append": self.ui.append_text,
            "prepend": self.ui.prepend_text,
            "postprocess": self.ui.process_script,
            "dwell": self.ui.dwell_cb,
            "dwelltime": self.ui.dwelltime_entry,
            "comments": self.ui.comments_cb,
            "split_drills": self.ui.split_drills_cb
        })

        self.ui.plot_cb.stateChanged.connect(self.on_plot_cb_click)
        self.ui.updateplot_button.clicked.connect(self.on_updateplot_button_click)
        self.ui.export_gcode_button.clicked.connect(self.on_exportgcode_button_click)
        self.ui.comments_cb.stateChanged.connect(lambda *args: self.on_remembered_cb_click("comments"))
        self.ui.split_drills_cb.stateChanged.connect(
            lambda *args: self.on_remembered_cb_click("split_drills"))
        # Only drilling with more than one bit can be split
        self.ui.split_drills_cb.setEnabled(self.can_split())

    def on_remembered_cb_click(self, option):
        """A checkbox whose setting is also remembered for new jobs was clicked."""
        if self.muted_ui:
            return
        self.read_form_item(option)
        self.app.defaults["cncjob_" + option] = self.options[option]
        self.app.options["cncjob_" + option] = self.options[option]

    def on_updateplot_button_click(self, *args):
        """
        Callback for the "Updata Plot" button. Reads the form for updates
        and plots the object.
        """
        self.read_form()
        self.plot()

    def on_exportgcode_button_click(self, *args):
        self.app.report_usage("cncjob_on_exportgcode_button")

        self.read_form()

        filename, selected = QtWidgets.QFileDialog.getSaveFileName(
            None, "Export G-Code ...", self.app.defaults["last_folder"] or "",
            ";;".join(self.EXPORT_FILTERS), self.EXPORT_FILTERS[0])
        filename = str(filename)
        if not filename:
            self.app.inform.emit("Export G-Code cancelled.")
            return

        if selected == self.NC_FILTER and not os.path.splitext(filename)[1]:
            filename += ".nc"

        preamble = str(self.ui.prepend_text.get_value())
        postamble = str(self.ui.append_text.get_value())
        processor = str(self.ui.process_script.get_value())

        # Comments as set by the "Add comments" box, whatever the file type
        self.export_gcode(filename, preamble=preamble, postamble=postamble, processor=processor)

    NC_FILTER = "NC file (*.nc)"
    EXPORT_FILTERS = [NC_FILTER, "G-Code (*.gcode *.ngc *.tap *.txt)", "All files (*)"]

    def header_comments(self, part=None):
        """
        Comments describing the job, one per line, for the top of a G-code
        file: what it was made from, tool, feeds, heights, extents and spindle.

        :param part: For one file of a drilling job saved as one file per
            tool: (file number, number of files, that tool's entry of
            self.gcode_parts["tools"]). The comments then describe that tool's
            holes only.
        """
        units = self.units.upper()
        u = units.lower()
        rate = "%s/min" % u
        info = self.job_info or {}
        lines = ["G-CODE GENERATED BY FLATCAM %s" % FlatCAMApp.App.version, "",
                 "Name: %s" % self.options["name"]]
        if part is not None:
            number, count, section = part
            lines.append("File %d of %d: %s" % (number, count, self.part_label(section)))
        if "type" in info:
            lines.append("Type: G-code from %s" % info["type"])
            lines.append("Source: %s" % info["source"])
        if info.get("mirror"):
            axis, (px, py) = info["mirror"]
            lines.append("Bottom side: mirrored %s" % (
                "left to right about X = %.4f" % px if axis == "Y"
                else "top to bottom about Y = %.4f" % py))
        if info.get("sets_origin") and (part is None or part[0] == 1):
            lines.append("START WITH THE BIT OVER INDEX HOLE 1: this file sets X0 Y0 there")
        if info.get("fitted") and (part is None or part[0] == 1):
            lines.append("START WITH %s STILL FITTED: no pause to change it, X0 Y0 and Z0 unchanged"
                         % info["fitted"])
        lines.append("Units: %s" % units)
        now = datetime.datetime.now()
        lines.append("Created on %s, %d %s" % (now.strftime("%A"), now.day,
                                               now.strftime("%B %Y at %H:%M")))
        lines.append("")

        def length(value):
            return "%.4g %s" % (value, u)

        if info.get("type") == "Excellon":
            for tool in info["tools"]:
                if part is not None and tool["tool"] != part[2]["tool"]:
                    continue
                name = " %s," % tool["name"] if tool["name"] else ""
                lines.append("TOOL T%s:%s dia %s, %d holes"
                             % (tool["tool"], name, length(tool["dia"]), tool["holes"]))
                lines.append("  Feedrate_Z: %.4g %s, Spindle Speed: %s"
                             % (tool["feedrate"], rate, self._rpm(tool["spindlespeed"])))
                if tool.get("point"):
                    lines.append("  Depth: Z %s (Z_Cut %s plus the drill point, %s)"
                                 % (length(self.z_cut - tool["point"]), length(self.z_cut),
                                    length(tool["point"])))
            if info["toolchangez"] is not None:
                lines.append("Tool change Z: %s" % length(info["toolchangez"]))
            if info.get("index"):
                lines.append("Index holes: %d, to Z %s%s, pecked if deeper than %g x the drill"
                             % (info["index"]["holes"], length(info["index"]["depth"]),
                                " plus the drill point" if any(t.get("point") for t in info["tools"])
                                else "", CNCjob.PECK_RATIO))
        else:
            if info.get("tool"):
                lines.append("TOOL: %s" % info["tool"])
            lines.append("TOOL DIAMETER: %s" % length(info.get("tooldia", self.options["tooldia"])))
            lines.append("Feedrate_XY: %.4g %s" % (self.feedrate, rate))
            plunge = self.feedrate if self.zdownrate is None else self.zdownrate
            lines.append("Feedrate_Z: %.4g %s" % (plunge, rate))
        lines.append("")

        lines.append("Z_Cut: %s" % length(self.z_cut))
        if info.get("multidepth"):
            lines.append("Depth per pass: %s" % length(info["depthperpass"]))
        lines.append("Z_Move: %s" % length(self.z_move))
        z_end = self.z_move if self.z_end is None else max(self.z_end, self.z_move)
        lines.append("Z End: %s" % length(z_end))
        lines.append("X,Y End: %s" % ("0, 0" if self.return_to_origin else "None"))
        if info.get("type") != "Excellon":
            lines.append("Max cut length: %s" % (length(self.segment_length)
                                                 if self.segment_length else "not split"))
        lines.append("")

        # Extents of the cutting moves (travel goes back to X0 Y0)
        if part is not None:
            extents = gcode_cut_extents(part[2]["gcode"])
            bounds = [extents] if extents else []
        else:
            bounds = [geo["geom"].bounds for geo in self.gcode_parsed or []
                      if geo["kind"][0] == "C" and not geo["geom"].is_empty]
        if bounds:
            lines.append("X range: %10.4f ... %10.4f  %s"
                         % (min(b[0] for b in bounds), max(b[2] for b in bounds), u))
            lines.append("Y range: %10.4f ... %10.4f  %s"
                         % (min(b[1] for b in bounds), max(b[3] for b in bounds), u))
            lines.append("")

        if info.get("type") != "Excellon":
            lines.append("Spindle Speed: %s" % self._rpm(self.spindlespeed))
        return ["(%s)" % gcode_comment_text(l) if l else "" for l in lines]

    def _rpm(self, speed):
        """A spindle speed for the header: the tool's, or the default one used instead."""
        if speed is not None:
            return "%d RPM" % int(speed)
        default = getattr(self, "default_spindlespeed", None)
        return "not set" if default is None else "%d RPM (default)" % int(default)

    @staticmethod
    def part_label(section):
        """
        "T2 Drill 0.6mm" for one tool of a drilling job (see
        CNCjob.gcode_parts), or "T2 dia 0.6000" if its bit has no name.
        """
        name = gcode_comment_text(section["name"]) if section.get("name") else None
        return "T%d %s" % (int(section["tool"]), name or "dia %.4f" % section["dia"])

    def can_split(self):
        """Whether this job is drilling with more than one tool, so it can be saved as one file per tool."""
        return bool(self.gcode_parts) and len(self.gcode_parts["tools"]) > 1

    def dwell_generator(self, lines):
        """
        Inserts "G4 P..." instructions after spindle-start
        instructions (M03 or M04).

        """

        log.debug("dwell_generator()...")

        m3m4re = re.compile(r'^\s*[mM]0[34]')
        # A G4 already there ("G4 P1", "G04 P1" or the old "G4 1") is replaced
        g4re = re.compile(r'^\s*[gG]0?4(?![\d.])')
        bufline = None

        for line in lines:
            # If the buffer contains a G4, yield that.
            # If current line is a G4, discard it.
            if bufline is not None:
                yield bufline
                bufline = None

                if not g4re.search(line):
                    yield line

                continue

            # If start spindle, buffer a G4.
            if m3m4re.search(line):
                log.debug("Found M03/4")
                bufline = "G4 P{}\n".format(self.options['dwelltime'])

            yield line

    def annotate_gcode(self, gcode):
        """
        ``gcode`` with a comment after each command that sets up the job,
        changes the tool, runs the spindle, changes height, starts a cut
        or hole, or ends the job, saying what it does. Cutting moves along a
        path are left as they are.
        """
        u = self.units.lower()
        drilling = (self.job_info or {}).get("type") == "Excellon"

        lines = gcode.split("\n")
        code = [re.sub(r'\(.*?\)', '', l).strip() for l in lines]
        words = [dict((k, float(v)) for k, v in re.findall(r'([A-Z])\s*(-?[\d.]+)', c)) for c in code]

        def neighbour(i, step):
            """Words of the nearest command before (step -1) or after (step 1) line i."""
            j = i + step
            while 0 <= j < len(code):
                if code[j]:
                    return words[j]
                j += step
            return {}

        result = []
        z = None  # Height so far
        for i, (line, c, w) in enumerate(zip(lines, code, words)):
            prev, nxt = neighbour(i, -1), neighbour(i, 1)
            g, m = w.get("G"), w.get("M")
            xy = "X" in w or "Y" in w
            note = None

            if "(" in line:
                pass  # Already explained: a second comment would make it unreadable
            elif c in ("G20", "G21"):
                note = "Units: %s" % ("inches" if c == "G20" else "millimetres")
            elif c == "G90":
                note = "Absolute coordinates"
            elif c == "G94":
                note = "Feed rates in %s per minute" % u
            elif c == "G54":
                note = "Work coordinates G54"
            elif g == 10:
                note = "Set X0 Y0 here, over index hole 1"
            elif m == 5:
                note = "Spindle off"
            elif m == 3:
                note = "Spindle on, clockwise" + (", %d RPM" % w["S"] if "S" in w else "")
            elif m == 6:
                note = "Tool change"
            elif m == 0:
                note = "Pause: fit the new bit, re-zero Z, then resume"
            elif "T" in w and g is None and m is None:
                note = "Select tool %d" % w["T"]
            elif g == 4 and "P" in w:
                note = "Wait %g s for the spindle to reach speed" % w["P"]
            elif "F" in w and set(w) <= {"G", "F"}:
                plunge = nxt.get("G") == 1 and nxt.get("Z", 0) < 0 and "X" not in nxt
                kind = ("Drilling" if drilling else "Plunge") if plunge else                     ("Feed" if drilling else "Cutting feed")
                note = "%s rate %g %s/min" % (kind, w["F"], u)
            elif g == 0 and "Z" in w and not xy and w["Z"] < 0:
                note = "Peck: back down the hole, just above its bottom"
            elif g == 0 and "Z" in w and not xy:
                if prev.get("M") == 0:
                    note = "Lift again: Z may have been re-zeroed"
                elif nxt.get("X") == 0 and nxt.get("Y") == 0 and prev.get("M") == 5:
                    note = "Lift to tool change height"
                elif nxt.get("M") == 5 and not any(v.get("M") == 6 for v in words[i:]):
                    note = "Lift clear: end of job"
                elif z is not None and w["Z"] < z:
                    note = "Down to travel height"
                elif z is not None and z < 0:
                    note = "Lift to travel height"
            elif g == 0 and xy and "Z" not in w:
                if w.get("X") == 0 and w.get("Y") == 0:
                    if "T" in nxt:
                        note = "Go to X0 Y0 for the tool change"
                    elif not nxt:
                        note = "Return to X0 Y0: end of job"
                else:
                    note = "Rapid to next hole" if drilling else "Rapid to start of next cut"
            elif g == 1 and "Z" in w and not xy and w["Z"] < 0:
                note = ("Drill to Z%g" if drilling else "Plunge to cut depth Z%g") % w["Z"]

            if "Z" in w:
                z = w["Z"]
            result.append("%s (%s)" % (line.rstrip(), gcode_comment_text(note)) if note else line)
        return "\n".join(result)

    def export_gcode(self, filename, preamble='', postamble='', processor='', comments=None,
                     split=None, dry_run=None, pen=None):
        """
        Saves the G-code to ``filename``.

        With ``comments`` (default: the "Add comments" option), the job is
        described in comments at the top (see header_comments()) and its
        commands are explained (see annotate_gcode()). Without, the G-code
        has none of FlatCAM's comments except the "(MSG, ...)" message at each
        tool change. ``preamble`` and ``postamble`` are written as given
        either way.

        With ``split`` (default: the "Separate file per drill bit" option),
        a drilling job with more than one tool is saved as one file per tool
        instead, named after ``filename`` and the tool (see split_filenames()),
        each complete with the job's start and end. They need no messages, so
        without comments they have none.

        With ``dry_run`` (a height), the file only rehearses the job, with the
        spindle off and the tool no lower than that (see gcode_dry_run()).
        With ``pen`` too, a pen draws the job, pressed down to Z -``pen`` and
        lifted to ``dry_run``, without stopping for tool changes. Neither
        goes higher than DRY_RUN_TOP, clear of the upper limit switch.

        :return: The names of the files written.
        """
        if comments is None:
            comments = self.options.get("comments", True)
        if split is None:
            split = self.options.get("split_drills", False)

        if split and self.can_split():
            parts = self.gcode_parts["tools"]
            names = self.split_filenames(filename)
            for number, (section, name) in enumerate(zip(parts, names), 1):
                gcode = self.gcode_parts["start"] + section["gcode"] + self.gcode_parts["end"]
                header = self.header_comments(part=(number, len(parts), section)) if comments else None
                self._write_gcode(name, gcode, preamble, postamble, header, comments, keep_msg=False,
                                  dry_run=dry_run, pen=pen)
        else:
            if split:
                self.app.inform.emit("[warning] Only a drilling job with more than one drill bit "
                                     "can be split. Saved as one file.")
            names = [filename]
            header = self.header_comments() if comments else None
            self._write_gcode(filename, self.gcode, preamble, postamble, header, comments, keep_msg=True,
                              dry_run=dry_run, pen=pen)

        # Just for adding it to the recent files list.
        for name in names:
            self.app.file_opened.emit("cncjob", name)

        self.app.inform.emit("Saved to: " + ", ".join(names))
        return names

    def split_filenames(self, filename):
        """
        The files a drilling job is saved as, one per tool: ``filename`` with
        the tool added, for example "board - T2 Drill 0.6mm.nc".
        """
        base, ext = os.path.splitext(filename)
        names = []
        for section in self.gcode_parts["tools"]:
            # Only characters that can be in a file name
            label = re.sub(r'[\\/:*?"<>|]', '-', self.part_label(section))
            names.append("%s - %s%s" % (base, label, ext))
        return names

    def _write_gcode(self, filename, gcode, preamble, postamble, header, comments, keep_msg,
                     dry_run=None, pen=None):
        """
        Writes ``gcode`` to ``filename``, after the ``header`` comment lines
        (if any) and ``preamble``, and before ``postamble``: dwell added,
        words spaced, commands explained if ``comments``, or else comments
        taken out (but for messages, if ``keep_msg``), all in plain ASCII.
        """
        lines = StringIO(gcode)

        ## Post processing
        # Dwell?
        if self.options['dwell']:
            log.debug("Will add G04!")
            lines = self.dwell_generator(lines)

        ## Write
        text = ""
        top = DRY_RUN_TOP / (25.4 if self.units.upper() == "IN" else 1.0)
        if pen is not None:
            text += "(PEN DRY RUN: for a pen in the pen holder, NOT for a cutting bit)\n" \
                    "(Z0: the pen just touches the paper, its collar resting on the holder)\n" \
                    "(Pen down Z-%.4g, up Z%.4g %s, holes too, spindle off)\n" % (
                        pen, dry_run, self.units.lower())
            header = [line.replace("START WITH THE BIT OVER", "START WITH THE PEN OVER")
                      for line in header or [] if "STILL FITTED" not in line]
            # The real job's depths, heights and speeds would look like the pen's
            header = [re.sub(r", Spindle Speed: [^)]*(\([^)]*\))?", "", line) for line in header
                      if not re.match(r"\(\s*(Depth|Tool change Z|Index holes|Z_Cut|Z_Move|Z End"
                                      r"|Spindle Speed)\b", line)]
            header = [line for i, line in enumerate(header) if line or (i and header[i - 1])]
        elif dry_run is not None:
            text += "(DRY RUN: spindle off, tool stays %.4g %s or more above Z0)\n" % (
                dry_run, self.units.lower())
        if dry_run is not None:
            text += "(Never higher than Z%.4g %s, to stay off the upper limit switch)\n" % (
                top, self.units.lower())
        if header:
            text += "\n".join(header) + "\n"
        # Jobs generated (or saved in projects) before coordinates were
        # spaced are spaced now
        body = gcode_spaced("".join(lines))
        if comments:
            body = self.annotate_gcode(body)
        else:
            body = gcode_without_comments(body, keep_msg=keep_msg)
        if pen is not None:
            body = gcode_without_tool_changes(body)
        body = preamble + "\n" + body + postamble
        if dry_run is not None:
            body = gcode_dry_run(body, dry_run, self.z_move, pen, top)
        text += body

        # Plain ASCII only, typed-in text included: machine controllers can
        # hang on anything else
        ascii_text = gcode_ascii(text)
        if ascii_text != text:
            self.app.inform.emit("[warning] Characters other than plain ASCII were changed "
                                 "or left out of %s (check the prepended and appended G-code)."
                                 % os.path.basename(filename))
        with open(filename, 'w', encoding='ascii') as f:
            f.write(ascii_text)

    def get_gcode(self, preamble='', postamble=''):
        #we need this to beable get_gcode separatelly for shell command export_code
        return gcode_ascii(preamble + '\n' + gcode_spaced(self.gcode) + "\n" + postamble)

    def on_plot_cb_click(self, *args):
        if self.muted_ui:
            return
        self.read_form_item('plot')
        self.plot()

    def plot(self):

        # Does all the required setup and returns False
        # if the 'ptint' option is set to False.
        if not FlatCAMObj.plot(self):
            return

        # The bottom copper's G-code is mirrored, for the board turned over.
        # It is drawn mirrored back, as the board is seen from the top, so
        # it lies on the copper and on the geometry it was made from.
        parsed = self.gcode_parsed
        mirror = (self.job_info or {}).get("mirror")
        if mirror and parsed:
            axis, point = mirror
            xscale, yscale = {"X": (1.0, -1.0), "Y": (-1.0, 1.0)}[axis]
            self.gcode_parsed = [dict(geo, geom=affinity.scale(geo["geom"], xscale, yscale,
                                                               origin=tuple(point)))
                                 for geo in parsed]
        try:
            self.plot2(self.axes, tooldia=self.options["tooldia"])
        finally:
            self.gcode_parsed = parsed

        self.app.plotcanvas.auto_adjust_axes()

    def convert_units(self, units):
        factor = CNCjob.convert_units(self, units)
        FlatCAMApp.App.log.debug("FlatCAMCNCjob.convert_units()")
        self.options["tooldia"] *= factor


class FlatCAMGeometry(FlatCAMObj, Geometry):
    """
    Geometric object not associated with a specific
    format.
    """

    ui_type = GeometryObjectUI

    @staticmethod
    def merge(geo_list, geo_final):
        """
        Merges the geometry of objects in geo_list into
        the geometry of geo_final.

        :param geo_list: List of FlatCAMGeometry Objects to join.
        :param geo_final: Destination FlatCAMGeometry object.
        :return: None
        """

        if geo_final.solid_geometry is None:
            geo_final.solid_geometry = []
        if type(geo_final.solid_geometry) is not list:
            geo_final.solid_geometry = [geo_final.solid_geometry]

        for geo in geo_list:

            # Expand lists
            if type(geo) is list:
                FlatCAMGeometry.merge(geo, geo_final)

            # If not list, just append
            else:
                geo_final.solid_geometry.append(geo.solid_geometry)

            # try:  # Iterable
            #     for shape in geo.solid_geometry:
            #         geo_final.solid_geometry.append(shape)
            #
            # except TypeError:  # Non-iterable
            #     geo_final.solid_geometry.append(geo.solid_geometry)

    def __init__(self, name):
        FlatCAMObj.__init__(self, name)
        Geometry.__init__(self)

        self.kind = "geometry"

        self.options.update({
            "plot": True,
            "cutz": -0.002,
            "travelz": 0.1,
            "feedrate": 5.0,
            "feedrate_z": None,  # Plunge rate. None: the feed rate
            "spindlespeed": None,
            "cnctooldia": 0.4 / 25.4,
            "painttooldia": 0.0625,
            "paintoverlap": 0.15,
            "paintmargin": 0.01,
            "paintmethod": "standard",
            "pathconnect": True,
            "paintcontour": True,
            "multidepth": False,
            "depthperpass": 0.002,
            # Split cutting moves into pieces no longer than segmentlength,
            # for controllers applying a height map
            "segmented": False,
            "segmentlength": 2.0 / 25.4,
            "toolname": "",  # Tool tab tool it is cut with, if any
            "selectmethod": "single"
        })

        # Attributes to be included in serialization
        # Always append to it because it carries contents
        # from predecessors.
        self.ser_attrs += ['options', 'kind']

    def build_ui(self):
        FlatCAMObj.build_ui(self)

    def set_ui(self, ui):
        FlatCAMObj.set_ui(self, ui)

        FlatCAMApp.App.log.debug("FlatCAMGeometry.set_ui()")

        assert isinstance(self.ui, GeometryObjectUI), \
            "Expected a GeometryObjectUI, got %s" % type(self.ui)

        self.form_fields.update({
            "plot": self.ui.plot_cb,
            "cutz": self.ui.cutz_entry,
            "travelz": self.ui.travelz_entry,
            "feedrate": self.ui.cncfeedrate_entry,
            "feedrate_z": self.ui.cncplunge_entry,
            "spindlespeed": self.ui.cncspindlespeed_entry,
            "cnctooldia": self.ui.cnctooldia_entry,
            "painttooldia": self.ui.painttooldia_entry,
            "paintoverlap": self.ui.paintoverlap_entry,
            "paintmargin": self.ui.paintmargin_entry,
            "paintmethod": self.ui.paintmethod_combo,
            "pathconnect": self.ui.pathconnect_cb,
            "paintcontour": self.ui.paintcontour_cb,
            "multidepth": self.ui.mpass_cb,
            "depthperpass": self.ui.maxdepth_entry,
            "segmented": self.ui.segmented_cb,
            "segmentlength": self.ui.segmentlength_entry,
            "selectmethod": self.ui.selectmethod_combo
        })

        self.ui.plot_cb.stateChanged.connect(self.on_plot_cb_click)
        self.ui.generate_cnc_button.clicked.connect(self.on_generatecnc_button_click)
        self.ui.generate_paint_button.clicked.connect(self.on_paint_button_click)

    def on_paint_button_click(self, *args):
        self.app.report_usage("geometry_on_paint_button")

        self.read_form()
        tooldia = self.options["painttooldia"]
        overlap = self.options["paintoverlap"]

        if self.options["selectmethod"] == "all":
            self.paint_poly_all(tooldia, overlap,
                                connect=self.options["pathconnect"],
                                contour=self.options["paintcontour"])
            return

        if self.options["selectmethod"] == "single":
            self.app.inform.emit("Click inside the desired polygon.")

            # To be called after clicking on the plot.
            def doit(event):
                self.app.inform.emit("Painting polygon...")
                self.app.plotcanvas.mpl_disconnect(subscription)
                point = [event.xdata, event.ydata]
                self.paint_poly_single_click(point, tooldia, overlap,
                                             connect=self.options["pathconnect"],
                                             contour=self.options["paintcontour"])

            subscription = self.app.plotcanvas.mpl_connect('button_press_event', doit)

    def paint_poly_single_click(self, inside_pt, tooldia, overlap,
                                outname=None, connect=True, contour=True):
        """
        Paints a polygon selected by clicking on its interior.

        Note:
            * The margin is taken directly from the form.

        :param inside_pt: [x, y]
        :param tooldia: Diameter of the painting tool
        :param overlap: Overlap of the tool between passes.
        :param outname: Name of the resulting Geometry Object.
        :param connect: Connect lines to avoid tool lifts.
        :param contour: Paint around the edges.
        :return: None
        """

        # Which polygon.
        poly = self.find_polygon(inside_pt)

        # No polygon?
        if poly is None:
            self.app.log.warning('No polygon found.')
            self.app.inform.emit('[warning] No polygon found.')
            return

        proc = self.app.proc_container.new("Painting polygon.")

        name = outname or self.options["name"] + "_paint"

        # Initializes the new geometry object
        def gen_paintarea(geo_obj, app_obj):
            assert isinstance(geo_obj, FlatCAMGeometry), \
                "Initializer expected a FlatCAMGeometry, got %s" % type(geo_obj)
            self.pass_side_to(geo_obj)
            #assert isinstance(app_obj, App)

            if self.options["paintmethod"] == "seed":
                # Type(cp) == FlatCAMRTreeStorage | None
                cp = self.clear_polygon2(poly.buffer(-self.options["paintmargin"]),
                                         tooldia, overlap=overlap, connect=connect,
                                         contour=contour)

            elif self.options["paintmethod"] == "lines":
                # Type(cp) == FlatCAMRTreeStorage | None
                cp = self.clear_polygon3(poly.buffer(-self.options["paintmargin"]),
                                         tooldia, overlap=overlap, connect=connect,
                                         contour=contour)
            else:
                # Type(cp) == FlatCAMRTreeStorage | None
                cp = self.clear_polygon(poly.buffer(-self.options["paintmargin"]),
                                        tooldia, overlap=overlap, connect=connect,
                                        contour=contour)

            if cp is not None:
                geo_obj.solid_geometry = list(cp.get_objects())

            geo_obj.options["cnctooldia"] = tooldia

            # Experimental...
            log.debug("Indexing...")
            geo_obj.make_index()
            log.debug("Done")

            self.app.inform.emit("Done.")

        def job_thread(app_obj):
            try:
                app_obj.new_object("geometry", name, gen_paintarea)
            except Exception as e:
                proc.done()
                raise e
            proc.done()

        self.app.inform.emit("Polygon Paint started ...")

        # Promise object with the new name
        self.app.collection.promise(name)

        # Background
        self.app.worker_task.emit({'fcn': job_thread, 'params': [self.app]})

    def paint_poly_all(self, tooldia, overlap, outname=None,
                       connect=True, contour=True):
        """
        Paints all polygons in this object.

        :param tooldia:
        :param overlap:
        :param outname:
        :param connect: Connect lines to avoid tool lifts.
        :param contour: Paint around the edges.
        :return:
        """

        proc = self.app.proc_container.new("Painting polygon.")

        name = outname or self.options["name"] + "_paint"

        # This is a recursive generator of individual Polygons.
        # Note: Double check correct implementation. Might exit
        #       early if it finds something that is not a Polygon?
        def recurse(geo):
            try:
                for subg in iter_geometry(geo):
                    yield from recurse(subg)
            except TypeError:
                if isinstance(geo, Polygon):
                    yield geo

        # Initializes the new geometry object
        def gen_paintarea(geo_obj, app_obj):
            assert isinstance(geo_obj, FlatCAMGeometry), \
                "Initializer expected a FlatCAMGeometry, got %s" % type(geo_obj)
            self.pass_side_to(geo_obj)

            geo_obj.solid_geometry = []

            for poly in recurse(self.solid_geometry):

                if self.options["paintmethod"] == "seed":
                    # Type(cp) == FlatCAMRTreeStorage | None
                    cp = self.clear_polygon2(poly.buffer(-self.options["paintmargin"]),
                                             tooldia, overlap=overlap, contour=contour,
                                             connect=connect)

                elif self.options["paintmethod"] == "lines":
                    # Type(cp) == FlatCAMRTreeStorage | None
                    cp = self.clear_polygon3(poly.buffer(-self.options["paintmargin"]),
                                             tooldia, overlap=overlap, contour=contour,
                                             connect=connect)

                else:
                    # Type(cp) == FlatCAMRTreeStorage | None
                    cp = self.clear_polygon(poly.buffer(-self.options["paintmargin"]),
                                            tooldia, overlap=overlap, contour=contour,
                                            connect=connect)

                if cp is not None:
                    geo_obj.solid_geometry += list(cp.get_objects())

            geo_obj.options["cnctooldia"] = tooldia

            # Experimental...
            log.debug("Indexing...")
            geo_obj.make_index()
            log.debug("Done")

            self.app.inform.emit("Done.")

        def job_thread(app_obj):
            try:
                app_obj.new_object("geometry", name, gen_paintarea)
            except Exception as e:
                proc.done()
                log.error(traceback.format_exc())
                raise e
            proc.done()

        self.app.inform.emit("Polygon Paint started ...")

        # Promise object with the new name
        self.app.collection.promise(name)

        # Background
        self.app.worker_task.emit({'fcn': job_thread, 'params': [self.app]})

    def on_generatecnc_button_click(self, *args):
        self.app.report_usage("geometry_on_generatecnc_button")
        self.read_form()
        self.generatecncjob()

    def generatecncjob(self,
                       z_cut=None,
                       z_move=None,
                       feedrate=None,
                       tooldia=None,
                       outname=None,
                       feedrate_z=None,
                       spindlespeed=None,
                       multidepth=None,
                       depthperpass=None,
                       segmentlength=None,
                       use_thread=True):
        """
        Creates a CNCJob out of this Geometry object. The actual
        work is done by the target FlatCAMCNCjob object's
        `generate_from_geometry_2()` method.

        :param z_cut: Cut depth (negative)
        :param z_move: Hight of the tool when travelling (not cutting)
        :param feedrate: Feed rate while cutting
        :param feedrate_z: Feed rate moving down into the material (None: feedrate)
        :param tooldia: Tool diameter
        :param outname: Name of the new object
        :param spindlespeed: Spindle speed (RPM)
        :param segmentlength: Longest cutting move (default: the object's
            setting; None there when it is not split)
        :return: None
        """

        outname = outname if outname is not None else self.options["name"] + "_cnc"
        if segmentlength is None and self.options["segmented"]:
            segmentlength = self.options["segmentlength"]
        if segmentlength is not None and not segmentlength > 0:
            self.app.inform.emit("[warning] Max cut length must be greater than zero. "
                                 "Cuts were not split.")
            segmentlength = None
        z_cut = z_cut if z_cut is not None else self.options["cutz"]
        z_move = z_move if z_move is not None else self.options["travelz"]
        feedrate = feedrate if feedrate is not None else self.options["feedrate"]
        feedrate_z = feedrate_z if feedrate_z is not None else self.options["feedrate_z"]
        tooldia = tooldia if tooldia is not None else self.options["cnctooldia"]
        multidepth = multidepth if multidepth is not None else self.options["multidepth"]
        depthperpass = depthperpass if depthperpass is not None else self.options["depthperpass"]

        # To allow default value to be "" (optional in gui) and translate to None
        # if not isinstance(spindlespeed, int):
        #     if isinstance(self.options["spindlespeed"], int) or \
        #             isinstance(self.options["spindlespeed"], float):
        #         spindlespeed = int(self.options["spindlespeed"])
        #     else:
        #         spindlespeed = None

        speed_warning = None
        if spindlespeed is None:
            # The cutter's speed in the Tool tab now, if it was cut with one
            # from there, else the object's own; the default if neither
            library = self.app.tool_library
            tool = library.tool_for(self.options.get("tool_id"), self.options.get("toolname"))
            if tool is not None:
                spindlespeed = tool["spindle"]
                missing = tool["name"]
            else:
                spindlespeed = self.options['spindlespeed']
                missing = self.options["toolname"] or self.options["name"]
            if spindlespeed is None:
                speed_warning = library.no_speed_warning([missing])

        # The bottom copper is shown as seen from the top: its G-code is
        # mirrored now, as the Double-Sided PCB Tool says
        # On a double-sided board: the origin at alignment hole 1 first, and
        # geometry made from the bottom copper marked as the bottom
        mirror = None
        dblsided = getattr(self.app, "dblsidedtool", None)
        if dblsided is not None:
            dblsided.prepare_job(self)
        if self.options.get("side") == "bottom":
            mirror = self.app.dblsidedtool.bottom_mirror(self.options["name"])
            if mirror is None:
                return

        # Object initialization function for app.new_object()
        # RUNNING ON SEPARATE THREAD!
        def job_init(job_obj, app_obj):
            assert isinstance(job_obj, FlatCAMCNCjob), \
                "Initializer expected a FlatCAMCNCjob, got %s" % type(job_obj)

            # Propagate options
            job_obj.options["tooldia"] = tooldia

            app_obj.progress.emit(20)
            job_obj.z_cut = z_cut
            job_obj.z_move = z_move
            job_obj.feedrate = feedrate
            if feedrate_z is not None:
                job_obj.zdownrate = feedrate_z
            job_obj.spindlespeed = spindlespeed
            set_job_end(job_obj, self.app.tool_library.end_settings(self.units))
            job_obj.segment_length = segmentlength
            # Start with a tool change at the job's end height, so the bit
            # can be fitted and Z zeroed for it
            toolchangez = max(job_obj.z_end or z_move, z_move)
            job_obj.job_info = {"type": "Geometry", "source": self.options["name"],
                                "tool": self.options["toolname"], "tooldia": tooldia,
                                "multidepth": bool(multidepth), "depthperpass": depthperpass,
                                "toolchangez": toolchangez}
            source = self
            if mirror is not None:
                axis, point, _ = mirror
                source = mirrored_paths(self, axis, point)
                job_obj.job_info["mirror"] = (axis, tuple(point))
            app_obj.progress.emit(40)
            # TODO: The tolerance should not be hard coded. Just for testing.
            job_obj.generate_from_geometry_2(source,
                                             tooldia=tooldia,
                                             multidepth=multidepth,
                                             depthpercut=depthperpass,
                                             tolerance=0.0005,
                                             toolchange=True,
                                             toolchangez=toolchangez,
                                             toolname=self.options["toolname"] or None)

            app_obj.progress.emit(50)
            job_obj.gcode_parse()

            app_obj.progress.emit(80)

        if use_thread:
            # To be run in separate thread
            def job_thread(app_obj):
                with self.app.proc_container.new("Generating CNC Job."):
                    app_obj.new_object("cncjob", outname, job_init)
                    app_obj.inform.emit("CNCjob created: %s" % outname)
                    if mirror is not None:
                        # Last, so it stays in the status bar
                        app_obj.inform.emit(mirror[2])
                    if speed_warning:
                        app_obj.inform.emit(speed_warning)
                    app_obj.progress.emit(100)

            # Create a promise with the name
            self.app.collection.promise(outname)

            # Send to worker
            self.app.worker_task.emit({'fcn': job_thread, 'params': [self.app]})
        else:
            job = self.app.new_object("cncjob", outname, job_init)
            if mirror is not None:
                self.app.inform.emit(mirror[2])
            if speed_warning:
                self.app.inform.emit(speed_warning)
            return job

    def on_plot_cb_click(self, *args):  # TODO: args not needed
        if self.muted_ui:
            return
        self.read_form_item('plot')
        self.plot()

    def scale(self, factor):
        """
        Scales all geometry by a given factor.

        :param factor: Factor by which to scale the object's geometry/
        :type factor: float
        :return: None
        :rtype: None
        """

        if type(self.solid_geometry) == list:
            self.solid_geometry = [affinity.scale(g, factor, factor, origin=(0, 0))
                                   for g in self.solid_geometry]
        else:
            self.solid_geometry = affinity.scale(self.solid_geometry, factor, factor,
                                                 origin=(0, 0))

    def offset(self, vect):
        """
        Offsets all geometry by a given vector/

        :param vect: (x, y) vector by which to offset the object's geometry.
        :type vect: tuple
        :return: None
        :rtype: None
        """

        dx, dy = vect

        def translate_recursion(geom):
            if type(geom) == list:
                geoms=list()
                for local_geom in geom:
                    geoms.append(translate_recursion(local_geom))
                return geoms
            else:
                return  affinity.translate(geom, xoff=dx, yoff=dy)

        self.solid_geometry=translate_recursion(self.solid_geometry)

    def convert_units(self, units):
        factor = Geometry.convert_units(self, units)

        self.options['cutz'] *= factor
        self.options['travelz'] *= factor
        self.options['feedrate'] *= factor
        if self.options['feedrate_z'] is not None:
            self.options['feedrate_z'] *= factor
        self.options['cnctooldia'] *= factor
        self.options['segmentlength'] *= factor
        self.options['painttooldia'] *= factor
        self.options['paintmargin'] *= factor

        return factor

    def plot_element(self, element):
        try:
            for sub_el in iter_geometry(element):
                self.plot_element(sub_el)

        except TypeError:  # Element is not iterable...

            if type(element) == Polygon:
                x, y = element.exterior.coords.xy
                self.axes.plot(x, y, 'r-')
                for ints in element.interiors:
                    x, y = ints.coords.xy
                    self.axes.plot(x, y, 'r-')
                return

            if type(element) == LineString or type(element) == LinearRing:
                x, y = element.coords.xy
                self.axes.plot(x, y, 'r-')
                return

            FlatCAMApp.App.log.warning("Did not plot:" + str(type(element)))

    def plot(self):
        """
        Plots the object into its axes. If None, of if the axes
        are not part of the app's figure, it fetches new ones.

        :return: None
        """

        # Does all the required setup and returns False
        # if the 'ptint' option is set to False.
        if not FlatCAMObj.plot(self):
            return

        # Make sure solid_geometry is iterable.
        # TODO: This method should not modify the object !!!
        # try:
        #     _ = iter(self.solid_geometry)
        # except TypeError:
        #     if self.solid_geometry is None:
        #         self.solid_geometry = []
        #     else:
        #         self.solid_geometry = [self.solid_geometry]
        #
        # for geo in self.solid_geometry:
        #
        #     if type(geo) == Polygon:
        #         x, y = geo.exterior.coords.xy
        #         self.axes.plot(x, y, 'r-')
        #         for ints in geo.interiors:
        #             x, y = ints.coords.xy
        #             self.axes.plot(x, y, 'r-')
        #         continue
        #
        #     if type(geo) == LineString or type(geo) == LinearRing:
        #         x, y = geo.coords.xy
        #         self.axes.plot(x, y, 'r-')
        #         continue
        #
        #     if type(geo) == MultiPolygon:
        #         for poly in geo:
        #             x, y = poly.exterior.coords.xy
        #             self.axes.plot(x, y, 'r-')
        #             for ints in poly.interiors:
        #                 x, y = ints.coords.xy
        #                 self.axes.plot(x, y, 'r-')
        #         continue
        #
        #     FlatCAMApp.App.log.warning("Did not plot:", str(type(geo)))

        self.plot_element(self.solid_geometry)

        self.app.plotcanvas.auto_adjust_axes()
