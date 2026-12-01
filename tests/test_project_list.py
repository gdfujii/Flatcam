"""
The Project tab's list of objects, and saving the project as a .fc file.
"""
import os
import sys
import shutil
import tempfile
import unittest
from unittest import mock

from PyQt6 import QtCore, QtGui, QtWidgets

from FlatCAMApp import App


class ProjectListTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.fc.ui.show()
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.fc.open_excellon('tests/excellon_files/case1.drl')
        self.view = self.fc.collection.view
        self.fc.collection.set_all_inactive()
        self.fc.collection.set_active('simple1.gbr')
        self.fc.ui.notebook.setCurrentIndex(0)  # Project
        self.app.processEvents()

    def tab(self):
        return self.fc.ui.notebook.tabText(self.fc.ui.notebook.currentIndex())

    def selected_names(self):
        return [o.options["name"] for o in self.fc.collection.get_selected()]

    def double_click(self, row):
        rect = self.view.visualRect(self.fc.collection.model.index(row, 0))
        pos = QtCore.QPointF(rect.center())
        gpos = QtCore.QPointF(self.view.viewport().mapToGlobal(rect.center()))
        left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
        E = QtCore.QEvent.Type
        for kind, button in ((E.MouseButtonPress, left), (E.MouseButtonRelease, none),
                             (E.MouseButtonDblClick, left), (E.MouseButtonRelease, none)):
            event = QtGui.QMouseEvent(kind, pos, gpos, left, button,
                                      QtCore.Qt.KeyboardModifier.NoModifier)
            QtWidgets.QApplication.sendEvent(self.view.viewport(), event)
        self.app.processEvents()

    def test_double_click_selects_the_object_and_shows_the_selected_tab(self):
        self.assertEqual(self.tab(), "Project")
        self.double_click(1)
        self.assertEqual(self.tab(), "Selected")
        self.assertEqual(self.selected_names(), ["case1.drl"])
        drills = self.fc.collection.get_by_name("case1.drl")
        self.assertIs(self.fc.ui.selected_scroll_area.widget(), drills.ui)

    def test_double_click_on_one_of_several_selected_keeps_just_that_one(self):
        self.fc.collection.set_active('case1.drl')
        self.assertEqual(len(self.selected_names()), 2)
        self.double_click(0)
        self.assertEqual(self.selected_names(), ["simple1.gbr"])
        self.assertEqual(self.tab(), "Selected")

    def test_single_click_stays_on_the_project_tab(self):
        rect = self.view.visualRect(self.fc.collection.model.index(1, 0))
        from PyQt6 import QtTest
        QtTest.QTest.mouseClick(self.view.viewport(), QtCore.Qt.MouseButton.LeftButton,
                                pos=rect.center())
        self.app.processEvents()
        self.assertEqual(self.tab(), "Project")

    def test_enter_shows_the_selected_tab(self):
        self.view.setCurrentIndex(self.fc.collection.model.index(1, 0))
        self.view.keyPressed.emit(QtCore.Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(self.tab(), "Selected")
        self.assertEqual(self.selected_names(), ["case1.drl"])


class SaveProjectTestCase(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.fc = App(user_defaults=False)
        self.fc.open_gerber('tests/gerber_files/simple1.gbr')
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def save_as(self, answer):
        with mock.patch.object(QtWidgets.QFileDialog, "getSaveFileName",
                               return_value=(answer, "")) as dialog:
            self.fc.on_file_saveprojectas()
        return dialog

    def test_project_file_name(self):
        self.assertEqual(App.project_file_name("C:/boards/axis"), ("C:/boards/axis.fc", True))
        self.assertEqual(App.project_file_name("C:/boards/axis.fc"), ("C:/boards/axis.fc", False))
        self.assertEqual(App.project_file_name("C:/my.boards/axis"), ("C:/my.boards/axis.fc", True))
        self.assertEqual(App.project_file_name("axis.json"), ("axis.json", False))

    def test_dialog_offers_fc_files(self):
        dialog = self.save_as("")
        self.assertTrue(dialog.call_args.kwargs["filter"].startswith("FlatCAM Project (*.fc)"))

    def test_name_without_extension_saved_as_fc(self):
        self.save_as(os.path.join(self.dir, "axis"))
        path = os.path.join(self.dir, "axis.fc")
        self.assertTrue(os.path.exists(path))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "axis")))
        self.assertEqual(self.fc.project_filename, path)

    def test_cancel_saves_nothing(self):
        self.save_as("")
        self.assertEqual(os.listdir(self.dir), [])
        self.assertIsNone(self.fc.project_filename)

    def test_added_extension_asks_before_replacing(self):
        path = os.path.join(self.dir, "axis.fc")
        with open(path, "w") as f:
            f.write("old")
        with mock.patch.object(QtWidgets.QMessageBox, "exec",
                               return_value=QtWidgets.QMessageBox.StandardButton.Cancel) as ask:
            self.save_as(os.path.join(self.dir, "axis"))
        ask.assert_called_once()
        with open(path) as f:
            self.assertEqual(f.read(), "old")


if __name__ == "__main__":
    unittest.main()
