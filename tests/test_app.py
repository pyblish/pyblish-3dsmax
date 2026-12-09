"""Real Pyblish GUI dispatch; Qt and pymxs are host-boundary test doubles."""

import importlib
import sys
import types
import unittest
from unittest.mock import patch

import pyblish.api


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.guis = list(pyblish.api.registered_guis())
        self.hosts = list(pyblish.api.registered_hosts())
        self.paths = list(pyblish.api.registered_paths())
        for gui in self.guis:
            pyblish.api.deregister_gui(gui)
        self.parent = object()
        self.window = object()
        self.calls = []
        qt = types.ModuleType("Qt")
        qt.QtWidgets = types.SimpleNamespace(
            QWidget=types.SimpleNamespace(find=lambda hwnd: self.parent)
        )
        pymxs = types.ModuleType("pymxs")
        pymxs.runtime = types.SimpleNamespace(
            windows=types.SimpleNamespace(getMAXHWND=lambda: 123)
        )
        self.modules = patch.dict(sys.modules, {"Qt": qt, "pymxs": pymxs})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        sys.modules.pop("pyblish_3dsmax.app", None)
        self.app = importlib.import_module("pyblish_3dsmax.app")

    def tearDown(self):
        for gui in list(pyblish.api.registered_guis()):
            pyblish.api.deregister_gui(gui)
        for gui in self.guis:
            pyblish.api.register_gui(gui)
        for host in list(pyblish.api.registered_hosts()):
            if host not in self.hosts:
                pyblish.api.deregister_host(host)
        for path in list(pyblish.api.registered_paths()):
            if path not in self.paths:
                pyblish.api.deregister_plugin_path(path)

    def gui(self, name, settings=False):
        module = types.ModuleType(name)
        if settings:
            module.settings = types.SimpleNamespace(WindowTitle="Publisher")

        def show(parent):
            self.calls.append((name, parent))
            return self.window

        module.show = show
        sys.modules[name] = module
        self.addCleanup(sys.modules.pop, name, None)
        return module

    def test_setup_preserves_registered_gui_and_host_plugins(self):
        self.gui("test_publisher")
        pyblish.api.register_gui("test_publisher")
        self.assertIs(self.app.setup(), self.window)
        self.assertEqual(pyblish.api.registered_guis(), ["test_publisher"])
        self.assertEqual(self.calls, [("test_publisher", self.parent)])
        self.assertIn("3dsmax", pyblish.api.registered_hosts())
        self.assertTrue(any(p.endswith("pyblish_3dsmax/plugins") or
                            p.endswith("pyblish_3dsmax\\plugins")
                            for p in pyblish.api.registered_paths()))

    def test_unconfigured_setup_keeps_lite_default_and_title(self):
        lite = self.gui("pyblish_lite", settings=True)
        self.assertIs(self.app.setup(), self.window)
        self.assertEqual(pyblish.api.registered_guis(), ["pyblish_lite"])
        self.assertEqual(lite.settings.WindowTitle, "Pyblish (3dsmax)")
        self.assertEqual(self.calls, [("pyblish_lite", self.parent)])

    def test_last_registered_gui_wins_without_lite_settings_requirement(self):
        for name in ("test_lite", "test_qml", "test_auroraview"):
            self.gui(name)
            pyblish.api.register_gui(name)
        self.assertIs(self.app.setup(), self.window)
        self.assertEqual(self.calls[-1], ("test_auroraview", self.parent))
        pyblish.api.deregister_gui("test_auroraview")
        self.assertIs(self.app.setup(), self.window)
        self.assertEqual(self.calls[-1], ("test_qml", self.parent))

    def test_missing_or_non_gui_module_falls_back(self):
        self.gui("test_publisher")
        pyblish.api.register_gui("test_publisher")
        sys.modules["test_no_show"] = types.ModuleType("test_no_show")
        self.addCleanup(sys.modules.pop, "test_no_show", None)
        pyblish.api.register_gui("test_no_show")
        pyblish.api.register_gui("test_missing_publisher")
        self.assertIs(self.app.show(self.parent), self.window)
        self.assertEqual(self.calls, [("test_publisher", self.parent)])

    def test_no_importable_gui_reports_failure(self):
        pyblish.api.register_gui("test_missing_publisher")
        with self.assertRaisesRegex(RuntimeError, "No registered Pyblish GUI"):
            self.app.show(self.parent)


if __name__ == "__main__":
    unittest.main()
