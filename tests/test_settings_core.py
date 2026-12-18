"""Theme override, screensaver preferences and the MCP service control, with every process and socket stubbed."""
import json
import time
import unittest
from unittest import mock

from tests.support import bootstrap

import config
from bridge import runtime
from bridge.api import NeuevisorAPI
from core.apps import mcp
from core.ui import palette, prefs, screensaver, theme

SHARED = bootstrap.TMP / "shared-prefs.json"
OWN = bootstrap.TMP / "own-prefs.json"


def reset():
    for path in (SHARED, OWN):
        path.unlink(missing_ok=True)


class Prefs(unittest.TestCase):
    def setUp(self):
        reset()

    def test_a_block_write_keeps_the_other_blocks_and_leaves_no_temp_file(self):
        OWN.write_text(json.dumps({"views": {"roadmap": True}}), encoding="ascii")
        prefs.write_block("theme", {"mode": "custom"}, OWN)
        self.assertEqual(json.loads(OWN.read_text(encoding="ascii")), {"views": {"roadmap": True}, "theme": {"mode": "custom"}})
        prefs.write_block("theme", None, OWN)
        self.assertEqual(json.loads(OWN.read_text(encoding="ascii")), {"views": {"roadmap": True}})
        self.assertFalse(OWN.with_name(OWN.name + ".tmp").exists())

    def test_a_damaged_file_reads_as_empty(self):
        OWN.write_text("{not json", encoding="ascii")
        self.assertEqual(prefs.read_all(OWN), {})
        self.assertEqual(prefs.read_block("theme", OWN), {})

    def test_a_damaged_file_is_never_overwritten_by_a_save(self):
        OWN.write_text('{"views": {"roadmap": true},}', encoding="ascii")
        with self.assertRaises(ValueError):
            prefs.write_block("theme", {"mode": "custom"}, OWN)
        self.assertEqual(OWN.read_text(encoding="ascii"), '{"views": {"roadmap": true},}')
        self.assertFalse(theme.update({"lightMode": True}, SHARED, OWN)["ok"])
        self.assertFalse(screensaver.save({"mode": "grid"}, OWN)["ok"])
        self.assertFalse(theme.follow_shared(SHARED, OWN)["ok"])
        self.assertEqual(OWN.read_text(encoding="ascii"), '{"views": {"roadmap": true},}')


class Theme(unittest.TestCase):
    def setUp(self):
        reset()
        SHARED.write_text(json.dumps({"hypervisor-accent": "#d2ebfe", "hypervisor-theme-mode": "custom"}), encoding="utf-8")
        self.shared_before = SHARED.read_bytes()

    def state(self):
        return theme.state(SHARED, OWN)

    def test_it_follows_the_shared_theme_until_an_override_is_saved(self):
        state = self.state()
        self.assertEqual((state["source"], state["accent"]), ("shared", "#d2ebfe"))
        out = theme.update({"mode": "preset", "gradientMap": "tundra"}, SHARED, OWN)
        self.assertTrue(out["ok"])
        self.assertEqual((out["source"], out["gradientMap"]), ("own", "tundra"))
        self.assertEqual(out["palette"]["gradientMap"], "tundra")

    def test_the_first_edit_seeds_from_the_theme_in_force(self):
        out = theme.update({"lightMode": True}, SHARED, OWN)
        self.assertEqual((out["accent"], out["lightMode"], out["source"]), ("#d2ebfe", True, "own"))

    def test_custom_accent_and_palette_mode_are_saved_lowercase(self):
        out = theme.update({"mode": "custom", "accent": "#FF00AA", "paletteMode": "triadic"}, SHARED, OWN)
        self.assertEqual((out["accent"], out["paletteMode"]), ("#ff00aa", "triadic"))
        self.assertEqual(prefs.read_block("theme", OWN)["accent"], "#ff00aa")

    def test_invalid_input_is_rejected_and_writes_nothing(self):
        for bad in (None, [], {}, {"accent": "red"}, {"mode": "neon"}, {"gradientMap": "nope"}, {"lightMode": "yes"},
                    {"paletteMode": "x"}, {"unknown": 1}, {"accent": "#ff00aa", "extra": 2}):
            self.assertFalse(theme.update(bad, SHARED, OWN)["ok"], bad)
        self.assertFalse(OWN.exists())

    def test_preset_needs_a_gradient_map(self):
        self.assertFalse(theme.update({"mode": "preset"}, SHARED, OWN)["ok"])
        self.assertFalse(OWN.exists())

    def test_following_the_shared_theme_again_removes_only_the_theme_block(self):
        OWN.write_text(json.dumps({"views": {"logs": True}}), encoding="ascii")
        theme.update({"mode": "custom", "accent": "#ff00aa"}, SHARED, OWN)
        out = theme.follow_shared(SHARED, OWN)
        self.assertEqual((out["ok"], out["source"], out["accent"]), (True, "shared", "#d2ebfe"))
        self.assertEqual(json.loads(OWN.read_text(encoding="ascii")), {"views": {"logs": True}})

    def test_the_shared_preferences_file_is_never_written(self):
        theme.update({"mode": "custom", "accent": "#ff00aa"}, SHARED, OWN)
        theme.follow_shared(SHARED, OWN)
        self.assertEqual(SHARED.read_bytes(), self.shared_before)

    def test_an_override_with_junk_fields_falls_back_to_shared(self):
        OWN.write_text(json.dumps({"theme": {"mode": 7, "accent": "zzz"}}), encoding="ascii")
        self.assertEqual(palette.read_palette(SHARED, OWN)["source"], "shared")


class Screensaver(unittest.TestCase):
    def setUp(self):
        reset()

    def test_defaults_then_saved_values(self):
        self.assertEqual(screensaver.get(OWN)["mode"], "glyph-chase")
        self.assertEqual(screensaver.get(OWN)["idle"], 300_000)
        out = screensaver.save({"mode": "grid", "idle": "60000"}, OWN)
        self.assertEqual((out["ok"], out["mode"], out["idle"]), (True, "grid", 60000))
        self.assertEqual(screensaver.get(OWN)["mode"], "grid")

    def test_only_the_six_kept_modes_are_accepted(self):
        self.assertEqual(set(screensaver.MODES), {"glyph-chase", "grid", "glyph-dither", "rorschach", "gl-particles", "gl-dither"})
        self.assertFalse(screensaver.save({"mode": "starfield"}, OWN)["ok"])

    def test_bad_values_are_rejected(self):
        for bad in (None, {}, {"other": 1}, {"idle": -1}, {"idle": "abc"}, {"idle": True}, {"idle": 10 ** 12}, {"mode": 3}):
            self.assertFalse(screensaver.save(bad, OWN)["ok"], bad)
        self.assertFalse(OWN.exists())

    def test_zero_turns_the_idle_start_off(self):
        self.assertEqual(screensaver.save({"idle": 0}, OWN)["idle"], 0)

    def test_the_looks_default_then_round_trip(self):
        got = screensaver.get(OWN)
        self.assertEqual((got["clockFace"], got["ditherPattern"], got["chaseHue"], got["chaseBase"]), ("digital-24", "trig", "morph", "color"))
        self.assertEqual((got["palette"], got["chaseMirror"], got["gridMouse"]), (False, False, True))
        looks = {"clockFace": "none", "ditherPattern": "worley", "chaseHue": "blue", "chaseBase": "grey",
                 "palette": True, "chaseMirror": True, "gridMouse": False}
        self.assertTrue(screensaver.save(looks, OWN)["ok"])
        got = screensaver.get(OWN)
        self.assertEqual({k: got[k] for k in looks}, looks)
        self.assertEqual(got["mode"], "glyph-chase")

    def test_bad_looks_are_rejected_whole(self):
        for bad in ({"clockFace": "analog"}, {"ditherPattern": "noise"}, {"chaseHue": "green"}, {"chaseBase": 1},
                    {"palette": "1"}, {"gridMouse": 0}, {"chaseMirror": True, "chaseBase": "white"}):
            self.assertFalse(screensaver.save(bad, OWN)["ok"], bad)
        self.assertFalse(OWN.exists())

    def test_a_hand_edited_bad_value_reads_as_the_default(self):
        OWN.write_text(json.dumps({"screensaver": {"palette": "yes", "clockFace": "sundial", "ditherPattern": "flow"}}), encoding="ascii")
        got = screensaver.get(OWN)
        self.assertEqual((got["palette"], got["clockFace"], got["ditherPattern"]), (False, "digital-24", "flow"))


class McpService(unittest.TestCase):
    """The process, socket and clock functions are all replaced; nothing here can reach a real service."""

    def setUp(self):
        mcp.config.MCP_SERVER_SCRIPT.parent.mkdir(parents=True, exist_ok=True)
        mcp.config.MCP_SERVER_SCRIPT.write_text("# stub\n", encoding="ascii")
        mcp.config.MCP_LOCK_FILE.unlink(missing_ok=True)
        mcp._proc = None
        self.alive = set()
        self.open = False
        self.killed = []
        patches = [mock.patch.object(mcp, "_pid_alive", lambda pid: pid in self.alive),
                   mock.patch.object(mcp, "_terminate_pid", self.terminate),
                   mock.patch.object(mcp, "port_open", lambda timeout=0.3: self.open),
                   mock.patch.object(mcp.time, "sleep", lambda s: None),
                   mock.patch.object(mcp.subprocess, "Popen")]
        self.popen = [p.start() for p in patches][-1]
        self.addCleanup(mock.patch.stopall)

    def terminate(self, pid):
        self.killed.append(pid)
        self.alive.discard(pid)
        self.open = False
        return True

    def lock(self, pid):
        mcp.config.MCP_LOCK_FILE.write_text(f"{pid}\n", encoding="ascii")

    def test_config_points_at_temp_files_and_a_nondefault_port(self):
        self.assertNotEqual(config.MCP_PORT, 8321)
        self.assertIn("nv-test-", str(config.MCP_LOCK_FILE))

    def test_status_reads_the_lock_and_removes_a_stale_one(self):
        self.assertFalse(mcp.status()["running"])
        self.lock(4321)
        self.assertFalse(mcp.status()["running"])
        self.assertFalse(mcp.config.MCP_LOCK_FILE.exists())
        self.lock(4321)
        self.alive.add(4321)
        self.open = True
        self.assertEqual({k: mcp.status()[k] for k in ("running", "pid", "port_open", "owned")}, {"running": True, "pid": 4321, "port_open": True, "owned": False})

    def test_start_attaches_to_a_running_service_without_launching(self):
        self.lock(77)
        self.alive.add(77)
        self.assertEqual(mcp.start(), {"ok": True, "pid": 77, "action": "attached"})
        self.popen.assert_not_called()

    def test_start_launches_with_the_server_script_and_waits_for_the_port(self):
        proc = self.popen.return_value
        proc.pid, proc.poll.return_value = 900, None
        ports = iter([False, False, True])
        with mock.patch.object(mcp, "port_open", lambda timeout=0.3: next(ports)):
            out = mcp.start()
        self.assertEqual(out, {"ok": True, "pid": 900, "action": "launched"})
        argv = self.popen.call_args.args[0]
        self.assertEqual(argv[1:], [str(config.MCP_SERVER_SCRIPT), "--http"])

    def test_start_refuses_when_an_unknown_process_holds_the_port(self):
        self.open = True
        self.assertFalse(mcp.start()["ok"])
        self.popen.assert_not_called()

    def test_start_reports_an_early_exit(self):
        proc = self.popen.return_value
        proc.pid, proc.poll.return_value, proc.returncode = 5, 1, 1
        out = mcp.start()
        self.assertFalse(out["ok"])
        self.assertIn("exited", out["error"])

    def test_start_warns_when_the_port_never_opens(self):
        proc = self.popen.return_value
        proc.pid, proc.poll.return_value = 6, None
        self.assertEqual(mcp.start()["warning"], "not ready within 10s")

    def test_start_without_the_script_fails_cleanly(self):
        mcp.config.MCP_SERVER_SCRIPT.unlink()
        self.assertFalse(mcp.start()["ok"])
        self.popen.assert_not_called()

    def test_restart_terminates_the_running_instance_first(self):
        self.lock(50)
        self.alive.add(50)
        self.open = True
        proc = self.popen.return_value
        proc.pid, proc.poll.return_value = 51, None
        ports = iter([False, False, True])
        with mock.patch.object(mcp, "port_open", lambda timeout=0.3: self.open if not self.killed else next(ports)):
            out = mcp.restart()
        self.assertEqual(self.killed, [50])
        self.assertEqual((out["ok"], out["pid"]), (True, 51))

    def test_restart_fails_when_the_port_never_frees(self):
        self.lock(50)
        self.alive.add(50)
        with mock.patch.object(mcp, "_terminate_pid", lambda pid: True), mock.patch.object(mcp, "port_open", lambda timeout=0.3: True):
            out = mcp.restart()
        self.assertFalse(out["ok"])
        self.popen.assert_not_called()

    def test_stop_uses_the_lock_pid_and_clears_the_lock(self):
        self.lock(60)
        self.alive.add(60)
        self.assertEqual(mcp.stop(), {"ok": True, "pid": 60, "action": "stopped"})
        self.assertEqual(self.killed, [60])
        self.assertFalse(mcp.config.MCP_LOCK_FILE.exists())

    def test_stop_with_nothing_running_is_not_an_error(self):
        self.assertEqual(mcp.stop(), {"ok": True, "action": "not running"})

    def test_stop_reports_a_pid_that_will_not_terminate(self):
        self.lock(61)
        self.alive.add(61)
        with mock.patch.object(mcp, "_terminate_pid", lambda pid: False):
            self.assertFalse(mcp.stop()["ok"])

    def test_nothing_in_the_module_runs_at_import_or_status_time(self):
        mcp.status()
        self.popen.assert_not_called()
        self.assertEqual(self.killed, [])


class WatcherOwnFile(unittest.TestCase):
    def test_a_change_to_the_own_file_pushes_a_palette(self):
        reset()
        SHARED.write_text("{}", encoding="utf-8")
        pushed = []

        class Window:
            def evaluate_js(self, script):
                pushed.append(script)

        with mock.patch.object(runtime, "POLL_SECONDS", 0.05):
            runtime.start_theme_watcher(Window(), SHARED, OWN)
            time.sleep(0.2)
            theme.update({"mode": "custom", "accent": "#ff00aa"}, SHARED, OWN)
            deadline = time.time() + 3
            while not pushed and time.time() < deadline:
                time.sleep(0.05)
        self.assertTrue(pushed and "#ff00aa" in pushed[0])


class BridgeContract(unittest.TestCase):
    """The bridge forwards to the core and returns JSON-ready dicts."""

    def setUp(self):
        self.api = NeuevisorAPI()
        self.addCleanup(lambda: prefs.write_block("theme", None))
        self.addCleanup(lambda: prefs.write_block("screensaver", None))

    def test_theme_round_trip(self):
        out = self.api.theme_set({"mode": "custom", "accent": "#ff00aa"})
        self.assertTrue(out["ok"])
        self.assertEqual(self.api.theme_state()["accent"], "#ff00aa")
        self.assertEqual(self.api.get_accent()["accent"].lower(), "#ff00aa")
        self.assertEqual(self.api.theme_follow_shared()["source"], "shared")
        json.dumps(out)

    def test_theme_set_rejects_junk(self):
        self.assertFalse(self.api.theme_set({"accent": "nope"})["ok"])
        self.assertFalse(self.api.theme_set("x")["ok"])

    def test_screensaver_round_trip(self):
        self.assertEqual(self.api.screensaver_set({"mode": "rorschach"})["mode"], "rorschach")
        self.assertEqual(self.api.screensaver_get()["mode"], "rorschach")
        self.assertFalse(self.api.screensaver_set({"mode": "bad"})["ok"])

    def test_mcp_methods_delegate_to_the_core_module(self):
        for name in ("status", "start", "stop", "restart"):
            with mock.patch.object(mcp, name, return_value={"ok": True, "tag": name}) as call:
                self.assertEqual(getattr(self.api, "mcp_" + name)()["tag"], name)
                call.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
