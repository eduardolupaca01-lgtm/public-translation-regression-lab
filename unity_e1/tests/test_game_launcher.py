import unittest
import hashlib

from unity_e1.game_launcher import launch_game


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


class FakeSession:
    def __init__(self, installable=True, platform="windows", backend="mono", arch="x64"):
        self.profile = {"state":"certified" if installable else "detected-not-certified","installable":installable}
        self.report = {"platform":platform,"backend":backend,"architecture":arch,
                       "executable":"C:/Games/Demo/Demo.exe","game_root":"C:/Games/Demo"}
        self.installed = False
        self.prepared = False
        self.started = False
        self.closed = False
    def install(self, plugin, plugin_sha256=None):
        self.installed = True
        self.plugin = plugin
        self.plugin_sha256 = plugin_sha256
    def prepare(self):
        self.prepared = True
    def start_prepared_service(self, start_worker=True):
        self.started = True
        return {"host":"127.0.0.1","port":32123,"token":"a"*64}
    def close(self, timeout=10.0):
        self.closed = True
        return True


class LauncherTests(unittest.TestCase):
    def test_launcher_installs_prepares_injects_only_session_environment(self):
        session = FakeSession()
        process_box = {}
        def popen(command, cwd, env):
            process = FakeProcess(command, cwd, env)
            process_box["process"] = process
            return process
        plugin = b"MZ" + b"\0"*510
        running = launch_game(session, plugin, hashlib.sha256(plugin).hexdigest(), args=["-windowed"], popen_factory=popen)
        process = process_box["process"]
        self.assertTrue(session.installed and session.prepared and session.started)
        self.assertEqual(process.command, ["C:/Games/Demo/Demo.exe", "-windowed"])
        self.assertEqual(process.env["IA_UNITY_E1_PORT"], "32123")
        self.assertEqual(process.env["IA_UNITY_E1_TOKEN"], "a"*64)
        self.assertEqual(running.wait(), 0)
        self.assertTrue(session.closed)

    def test_uncertified_or_il2cpp_profile_never_launches(self):
        for session in (FakeSession(installable=False), FakeSession(backend="il2cpp")):
            with self.assertRaises(ValueError):
                launch_game(session, b"MZ" + b"\0"*510, hashlib.sha256(b"MZ" + b"\0"*510).hexdigest(), popen_factory=lambda *_a, **_k: None)
            self.assertFalse(session.installed)
            self.assertFalse(session.started)

    def test_process_creation_failure_closes_session(self):
        session = FakeSession()
        def fail(*_args, **_kwargs):
            raise OSError("cannot-start")
        with self.assertRaisesRegex(OSError, "cannot-start"):
            launch_game(session, b"MZ" + b"\0"*510, hashlib.sha256(b"MZ" + b"\0"*510).hexdigest(), popen_factory=fail)
        self.assertTrue(session.closed)


if __name__ == "__main__":
    unittest.main()
