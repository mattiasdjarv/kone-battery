#!/usr/bin/env python3
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_script(name, filename):
    if "hid" not in sys.modules:
        try:
            import hid  # noqa: F401
        except ImportError:
            sys.modules["hid"] = types.SimpleNamespace(
                enumerate=lambda *a, **k: [], device=lambda: None
            )
    path = os.path.join(ROOT, filename)
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


daemon = load_script("kone_daemon", "kone-daemon")
notify = load_script("kone_notify", "kone-notify")
status = load_script("kone_status", "kone-status")


def report(hex_bytes):
    data = list(bytes.fromhex(hex_bytes))
    return data + [0] * (64 - len(data))


class DaemonTests(unittest.TestCase):
    def test_parse_battery_prefers_exact_percent(self):
        self.assertEqual(
            daemon.parse_battery(report("90 0a 04 00 00 32 00 00 e4 0a 36")),
            (54, False),
        )

    def test_parse_battery_coarse_fallback(self):
        self.assertEqual(
            daemon.parse_battery(report("90 0a 04 00 00 32 00 00 00 00 65")),
            (50, False),
        )

    def test_parse_battery_charging(self):
        self.assertEqual(
            daemon.parse_battery(report("90 0a 04 00 01 5a 01 00 fb 0b 5a")),
            (90, True),
        )

    def test_parse_battery_ignores_error_reply(self):
        self.assertEqual(
            daemon.parse_battery(report("90 0a 03 00 ec fa 0d")),
            (None, None),
        )

    def test_format_status(self):
        self.assertIsNone(daemon.format_status(None, False))
        self.assertEqual(daemon.format_status(54, False), "54%")
        self.assertEqual(daemon.format_status(54, True), "54% (charging)")
        self.assertEqual(daemon.format_status(None, True), "Charging")

    def test_is_permission_error_fallback(self):
        fd, path = tempfile.mkstemp()
        os.close(fd)
        try:
            os.chmod(path, 0)
            if os.geteuid() != 0:
                self.assertTrue(
                    daemon.is_permission_error(OSError("open failed"), path)
                )
            self.assertFalse(
                daemon.is_permission_error(OSError("open failed"), path + ".missing")
            )
        finally:
            os.chmod(path, 0o600)
            os.unlink(path)

    def test_write_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = daemon.CACHE_FILE
            daemon.CACHE_FILE = os.path.join(tmp, "cache")
            try:
                daemon.write_cache("54% (charging)")
                with open(daemon.CACHE_FILE) as f:
                    self.assertEqual(f.read(), "54% (charging)\n")
            finally:
                daemon.CACHE_FILE = old


class NotifierTests(unittest.TestCase):
    def test_parse_status(self):
        self.assertEqual(notify.parse_status("54%"), (54, False))
        self.assertEqual(notify.parse_status("54% (charging)"), (54, True))
        self.assertEqual(notify.parse_status("Charging"), (None, True))
        self.assertEqual(notify.parse_status("No data"), (None, False))

    def test_low_battery_notifies_once_per_episode(self):
        n = notify.Notifier(20)
        self.assertIsNone(n.update(None))
        self.assertIsNone(n.update("54%"))
        self.assertEqual(n.update("15%"), ("Battery low: 15%", True))
        self.assertIsNone(n.update("10%"))
        self.assertIsNone(n.update("25%"))
        self.assertEqual(n.update("15%"), ("Battery low: 15%", True))

    def test_charging_and_low_transitions(self):
        n = notify.Notifier(20)
        self.assertEqual(n.update("15%"), ("Battery low: 15%", True))
        self.assertEqual(n.update("15% (charging)"), ("Charging", False))
        self.assertIsNone(n.update("20% (charging)"))
        self.assertIsNone(n.update("15% (charging)"))
        self.assertEqual(n.update("15%"), ("Battery low: 15%", True))
        self.assertIsNone(n.update("15%"))


class StatusTests(unittest.TestCase):
    def test_waybar_classes_by_level(self):
        cases = {
            "": ("No data", "nodata"),
            "100%": (
                '<span foreground="#16a34a">100%</span>',
                "green",
            ),
            "54%": (
                '<span foreground="#9ccd77">54%</span>',
                "green",
            ),
            "49%": (
                '<span foreground="#abd27c">49%</span>',
                "orange",
            ),
            "30%": (
                '<span foreground="#e2e38e">30%</span>',
                "orange",
            ),
            "20%": (
                '<span foreground="#f2c389">20%</span>',
                "orange",
            ),
            "15%": (
                '<span foreground="#fab387">15%</span>',
                "red",
            ),
            "0%": (
                '<span foreground="#f38ba8">0%</span>',
                "red",
            ),
            "40% (charging)": (
                '<span foreground="#c5da84">40%</span> (charging)',
                "orange",
            ),
            "Charging": ("Charging", "charging"),
        }
        for raw, (text, css_class) in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(
                    json.loads(status.format_waybar(raw)),
                    {"text": text, "class": css_class},
                )

    def test_gradient_is_smooth_across_range(self):
        colors = [status.level_color(p) for p in range(101)]
        self.assertGreaterEqual(len(set(colors)), 90)
        for previous, current in zip(colors, colors[1:]):
            diff = sum(
                abs(int(previous[i : i + 2], 16) - int(current[i : i + 2], 16))
                for i in (1, 3, 5)
            )
            self.assertGreater(diff, 0)
            self.assertLessEqual(diff, 8)

    def test_gradient_stops(self):
        self.assertEqual(status.level_color(0), "#f38ba8")
        self.assertEqual(status.level_color(15), "#fab387")
        self.assertEqual(status.level_color(30), "#e2e38e")
        self.assertEqual(status.level_color(100), "#16a34a")


if __name__ == "__main__":
    unittest.main()
