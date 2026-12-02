import hashlib
import re
import unittest

from unity_r1.game_launcher import launch_game, prepare_game


class FakeProcess:
    def __init__(self, command, cwd, env):
        self.command, self.cwd, self.env = command, cwd, env
        self.pid = 1234
        self.returncode = None
    def poll(self): return self.returncode
    def wait(self, timeout=None):
        self.returncode = 0
        return 0
    def terminate(self): self.returncode = 0
    def kill(self): self.returncode = -9


class FakePreparation:
    def __init__(self, active=True): self.active = active
    def progress(self): return {"gate_active": self.active}
    def play_now(self): self.active = False; return self.progress()


class FakeSession:
    def __init__(self, installable=True, platform="windows", backend="mono", arch="x64", gate_active=True, pilot_confirmed=False, pilot_copy_confirmed=False):
        self.profile = {"state":"certified" if installable else "detected-not-certified","installable":installable}
        self.pilot_confirmed = pilot_confirmed
        self.pilot_copy_confirmed = pilot_copy_confirmed
        if not installable:
            self.profile.update({"state":"pilot-eligible","installable":False,"pilot_available":True})
        self.report = {"platform":platform,"backend":backend,"architecture":arch,
                       "executable":"C:/Games/Demo/Demo.exe","game_root":"C:/Games/Demo"}
        self.installed = False
        self.prepared = False
        self.started = False
        self.closed = False
        self.restore_called = False
        self.gate_active = gate_active
        self.preparation = None
        self.play_now_calls = 0
        self.last_diagnostic = None
    def record_error(self, error, phase):
        match = re.search(r"(UNITY_R1_[A-Z0-9_]+)", str(error))
        self.last_diagnostic = {
            "code": match.group(1) if match else "UNITY_R1_UNCLASSIFIED_ERROR",
            "phase": phase,
        }
    def install(self, plugin, plugin_sha256=None, loader_archive=None):
        self.installed = True
        self.plugin = plugin
        self.plugin_sha256 = plugin_sha256
    def prepare(self):
        self.prepared = True
        self.preparation = FakePreparation(self.gate_active)
    def start_prepared_service(self, start_worker=True):
        self.started = True
        return {"host":"127.0.0.1","port":32123,"token":"a"*64}
    def play_now(self):
        self.play_now_calls += 1
        return self.preparation.play_now()
    def close(self, timeout=10.0):
        self.closed = True
        return True
    def restore(self, game_closed=False):
        if not game_closed:
            return {"restored":False,"removed":[],"conflicts":["UNITY_R1_GAME_STILL_RUNNING"]}
        self.restore_called = True
        return {"restored":True,"removed":["UnityR1.Mono.dll"],"conflicts":[]}


class LauncherTests(unittest.TestCase):
    def test_prepare_does_not_launch_until_play_now(self):
        session = FakeSession(gate_active=True)
        process_box = {}
        def popen(command, cwd, env):
            process = FakeProcess(command, cwd, env)
            process_box["process"] = process
            return process
        plugin = b"MZ" + b"\0"*510
        pending = prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                               args=["-windowed"], popen_factory=popen)
        self.assertTrue(session.installed and session.prepared and session.started)
        self.assertIsNone(pending.running)
        self.assertTrue(pending.progress()["gate_active"])
        running = pending.play_now()
        process = process_box["process"]
        self.assertEqual(process.command, ["C:/Games/Demo/Demo.exe", "-windowed"])
        self.assertEqual(process.env["IA_UNITY_R1_PORT"], "32123")
        self.assertEqual(process.env["IA_UNITY_R1_TOKEN"], "a"*64)
        self.assertEqual(running.wait(), 0)
        self.assertTrue(session.closed)

    def test_launch_game_waits_for_gate_to_close(self):
        session = FakeSession(gate_active=False)
        plugin = b"MZ" + b"\0"*510
        running = launch_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                              popen_factory=lambda command, cwd, env: FakeProcess(command, cwd, env))
        self.assertIsNotNone(running)
        self.assertTrue(session.started)

    def test_pilot_launch_requires_explicit_confirmation(self):
        plugin = b"MZ" + b"\0"*510
        blocked = FakeSession(installable=False, pilot_confirmed=False)
        with self.assertRaisesRegex(ValueError, "PILOT_CONFIRMED"):
            prepare_game(blocked, plugin, hashlib.sha256(plugin).hexdigest(),
                         popen_factory=lambda *_a, **_k: None)
        self.assertFalse(blocked.installed)

        missing_copy = FakeSession(installable=False, pilot_confirmed=True, pilot_copy_confirmed=False)
        with self.assertRaisesRegex(ValueError, "PILOT_CONFIRMED"):
            prepare_game(missing_copy, plugin, hashlib.sha256(plugin).hexdigest(),
                         popen_factory=lambda *_a, **_k: None)
        self.assertFalse(missing_copy.installed)

        confirmed = FakeSession(installable=False, pilot_confirmed=True, pilot_copy_confirmed=True)
        pending = prepare_game(confirmed, plugin, hashlib.sha256(plugin).hexdigest(),
                               popen_factory=lambda *_a, **_k: None)
        self.assertTrue(confirmed.installed and confirmed.prepared and confirmed.started)
        self.assertIsNone(pending.running)

    def test_uncertified_profile_never_launches(self):
        session = FakeSession(installable=False)
        plugin = b"MZ" + b"\0" * 510
        with self.assertRaises(ValueError):
            prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                         popen_factory=lambda *_a, **_k: None)
        self.assertFalse(session.installed)
        self.assertFalse(session.started)

    def test_il2cpp_windows_and_linux_x64_profiles_can_prepare(self):
        plugin = b"MZ" + b"\0" * 510
        for platform in ("windows", "linux"):
            session = FakeSession(installable=True, platform=platform, backend="il2cpp", arch="x64")
            pending = prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                                   popen_factory=lambda *_a, **_k: None)
            self.assertTrue(session.installed and session.prepared and session.started)
            self.assertIsNone(pending.running)

    def test_il2cpp_arm_and_windows_x86_remain_blocked(self):
        plugin = b"MZ" + b"\0" * 510
        for platform, arch in (("windows", "x86"), ("linux", "arm64"), ("macos", "x64")):
            session = FakeSession(installable=True, platform=platform, backend="il2cpp", arch=arch)
            with self.assertRaises(ValueError):
                prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                             popen_factory=lambda *_a, **_k: None)
            self.assertFalse(session.installed)

    def test_cancel_before_launch_restores_plugin(self):
        session = FakeSession(gate_active=True)
        plugin = b"MZ" + b"\\0"*510
        pending = prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                               popen_factory=lambda *_a, **_k: None)
        result = pending.cancel()
        self.assertTrue(result["restored"])
        self.assertTrue(session.closed)
        self.assertTrue(session.restore_called)
        with self.assertRaisesRegex(RuntimeError, "LAUNCH_CANCELLED"):
            pending.play_now()
        self.assertEqual(session.last_diagnostic["code"], "UNITY_R1_LAUNCH_CANCELLED")
        self.assertEqual(session.last_diagnostic["phase"], "launch")
        self.assertEqual(session.play_now_calls, 0)


    def test_unsupported_launch_profile_is_recorded_before_installation(self):
        session = FakeSession(platform="macos", backend="mono", arch="x64")
        plugin = b"MZ" + b"\0" * 510
        with self.assertRaisesRegex(ValueError, "LAUNCH_PROFILE_UNSUPPORTED"):
            prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                         popen_factory=lambda *_a, **_k: None)
        self.assertFalse(session.installed)
        self.assertEqual(session.last_diagnostic["code"], "UNITY_R1_LAUNCH_PROFILE_UNSUPPORTED")
        self.assertEqual(session.last_diagnostic["phase"], "launch")

    def test_running_game_close_reports_that_process_is_still_active(self):
        session = FakeSession(gate_active=False)
        plugin = b"MZ" + b"\0" * 510
        pending = prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(),
                               popen_factory=lambda command, cwd, env: FakeProcess(command, cwd, env))
        running = pending.launch_if_ready()
        with self.assertRaisesRegex(RuntimeError, "GAME_STILL_RUNNING"):
            running.close()
        self.assertEqual(session.last_diagnostic["code"], "UNITY_R1_GAME_STILL_RUNNING")
        self.assertEqual(session.last_diagnostic["phase"], "shutdown")

    def test_process_creation_failure_closes_session(self):
        session = FakeSession(gate_active=True)
        def fail(*_args, **_kwargs):
            raise OSError("cannot-start")
        plugin = b"MZ" + b"\0"*510
        pending = prepare_game(session, plugin, hashlib.sha256(plugin).hexdigest(), popen_factory=fail)
        with self.assertRaisesRegex(OSError, "cannot-start"):
            pending.play_now()
        self.assertTrue(session.closed)
        self.assertTrue(session.restore_called)


if __name__ == "__main__":
    unittest.main()
