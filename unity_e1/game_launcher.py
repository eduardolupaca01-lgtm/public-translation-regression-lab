"""Launch a certified Windows Mono game with the authenticated prepared-only bridge."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


class RunningUnityGame:
    def __init__(self, process, session, endpoint):
        self.process = process
        self.session = session
        self.endpoint = endpoint
        self._closed = False

    @property
    def pid(self):
        return getattr(self.process, "pid", None)

    def poll(self):
        return self.process.poll()

    def wait(self, timeout=None):
        code = self.process.wait(timeout=timeout)
        if not self.session.close():
            raise RuntimeError("UNITY_E1_BACKGROUND_WORKER_DID_NOT_STOP")
        self._closed = True
        return code

    def terminate(self, timeout=10.0):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=timeout)
        if not self.session.close(timeout):
            raise RuntimeError("UNITY_E1_BACKGROUND_WORKER_DID_NOT_STOP")
        self._closed = True
        return self.process.returncode

    def close(self):
        if self.process.poll() is None:
            raise RuntimeError("UNITY_E1_GAME_STILL_RUNNING")
        if not self._closed and not self.session.close():
            raise RuntimeError("UNITY_E1_BACKGROUND_WORKER_DID_NOT_STOP")
        self._closed = True
        return True


def launch_game(session, plugin_dll: bytes, plugin_sha256: str, args=None, *, cwd=None, env=None,
                popen_factory=subprocess.Popen, start_worker=True) -> RunningUnityGame:
    """Install if necessary, prepare inventory, start loopback bridge, then launch.

    The plugin DLL is expected to be supplied by the Server's verified E1 package.
    This function refuses uncertified profiles and non-Windows/non-Mono runtimes.
    """
    if session.profile.get("state") != "certified" or not session.profile.get("installable"):
        raise ValueError("UNITY_E1_PROFILE_NOT_CERTIFIED")
    if session.report.get("platform") != "windows" or session.report.get("backend") != "mono":
        raise ValueError("UNITY_E1_LAUNCH_PROFILE_UNSUPPORTED")
    if session.report.get("architecture") not in {"x86", "x64"}:
        raise ValueError("UNITY_E1_LAUNCH_ARCHITECTURE_UNSUPPORTED")

    try:
        # Idempotent only when E1's install receipt and every owned file still match.
        session.install(plugin_dll, plugin_sha256=plugin_sha256)
        session.prepare()
        endpoint = session.start_prepared_service(start_worker=start_worker)
        process_env = os.environ.copy()
        if env:
            process_env.update(env)
        process_env["IA_UNITY_E1_PORT"] = str(endpoint["port"])
        process_env["IA_UNITY_E1_TOKEN"] = endpoint["token"]
        executable = session.report["executable"]
        command = [executable] + list(args or [])
        process = popen_factory(command, cwd=str(cwd or session.report["game_root"]), env=process_env)
        return RunningUnityGame(process, session, endpoint)
    except Exception:
        session.close()
        raise
