"""Two-stage launch: prepare first 48, then Play Now or launch after the 25s gate."""
from __future__ import annotations

import os
import subprocess
import threading
import time


def _record_session_error(session, error, phase, *, preserve_existing=False):
    if preserve_existing and getattr(session, "last_diagnostic", None) is not None:
        return
    recorder = getattr(session, "record_error", None)
    if callable(recorder):
        try:
            recorder(error, phase)
        except Exception:
            pass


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
        try:
            code = self.process.wait(timeout=timeout)
            if not self.session.close():
                raise RuntimeError("UNITY_E1_BACKGROUND_WORKER_DID_NOT_STOP")
            self._closed = True
            return code
        except Exception as exc:
            _record_session_error(self.session, exc, "shutdown")
            raise

    def terminate(self, timeout=10.0):
        try:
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
        except Exception as exc:
            _record_session_error(self.session, exc, "shutdown")
            raise

    def close(self):
        try:
            if self.process.poll() is None:
                raise RuntimeError("UNITY_E1_GAME_STILL_RUNNING")
            if not self._closed and not self.session.close():
                raise RuntimeError("UNITY_E1_BACKGROUND_WORKER_DID_NOT_STOP")
            self._closed = True
            return True
        except Exception as exc:
            _record_session_error(self.session, exc, "shutdown")
            raise


class PendingUnityLaunch:
    """A prepared game waiting for the startup gate or the user's Play Now action."""
    def __init__(self, session, endpoint, command, cwd, process_env, popen_factory):
        self.session = session
        self.endpoint = endpoint
        self.command = command
        self.cwd = cwd
        self.process_env = process_env
        self.popen_factory = popen_factory
        self.running = None
        self._cancelled = False
        self._lock = threading.RLock()

    def progress(self):
        try:
            progress = self.session.preparation.progress()
            inventory = getattr(self.session, "inventory_report", None)
            if inventory is not None:
                progress.update({
                    "inventory_complete": bool(inventory.get("complete")),
                    "binary_status": inventory.get("binary_status", "unknown"),
                    "inventory_counts": inventory.get("counts", {}),
                    "unsupported_extensions": inventory.get("unsupported_extensions", []),
                })
            return progress
        except Exception as exc:
            _record_session_error(self.session, exc, "preparation", preserve_existing=True)
            raise

    def play_now(self):
        with self._lock:
            if self._cancelled:
                error = RuntimeError("UNITY_E1_LAUNCH_CANCELLED")
                _record_session_error(self.session, error, "launch")
                raise error
            try:
                self.session.play_now()
            except Exception as exc:
                _record_session_error(self.session, exc, "runtime", preserve_existing=True)
                raise
            return self._launch()

    def launch_if_ready(self):
        with self._lock:
            if self._cancelled:
                error = RuntimeError("UNITY_E1_LAUNCH_CANCELLED")
                _record_session_error(self.session, error, "launch")
                raise error
            if self.progress().get("gate_active"):
                return None
            return self._launch()

    def wait_and_launch(self, poll_interval=0.1):
        while True:
            with self._lock:
                if self._cancelled:
                    error = RuntimeError("UNITY_E1_LAUNCH_CANCELLED")
                    _record_session_error(self.session, error, "launch")
                    raise error
                if not self.progress().get("gate_active"):
                    return self._launch()
            time.sleep(max(0.02, min(float(poll_interval), 1.0)))

    def _launch(self):
        with self._lock:
            if self._cancelled:
                error = RuntimeError("UNITY_E1_LAUNCH_CANCELLED")
                _record_session_error(self.session, error, "launch")
                raise error
            if self.running is not None:
                return self.running
            try:
                process = self.popen_factory(self.command, cwd=self.cwd, env=self.process_env)
            except Exception as exc:
                _record_session_error(self.session, exc, "launch")
                try:
                    self.session.close()
                    self.session.restore(game_closed=True)
                except Exception:
                    pass
                raise
            self.running = RunningUnityGame(process, self.session, self.endpoint)
            return self.running

    def cancel(self):
        with self._lock:
            if self.running is not None:
                error = RuntimeError("UNITY_E1_GAME_ALREADY_LAUNCHED")
                _record_session_error(self.session, error, "shutdown")
                raise error
            self._cancelled = True
        if not self.session.close():
            error = RuntimeError("UNITY_E1_WORKER_DID_NOT_STOP")
            _record_session_error(self.session, error, "shutdown")
            return {"restored": False, "removed": [], "conflicts": ["UNITY_E1_WORKER_DID_NOT_STOP"]}
        try:
            return self.session.restore(game_closed=True)
        except Exception as exc:
            _record_session_error(self.session, exc, "restoration", preserve_existing=True)
            raise


def prepare_game(session, plugin_dll: bytes, plugin_sha256: str, args=None, *,
                 cwd=None, env=None, popen_factory=subprocess.Popen,
                 start_worker=True, loader_archive: bytes | None = None) -> PendingUnityLaunch:
    """Install/verify, scan, start OPUS preparation and return without launching."""
    certified = session.profile.get("state") == "certified" and session.profile.get("installable") is True
    pilot = (getattr(session, "pilot_confirmed", False) is True
             and getattr(session, "pilot_copy_confirmed", False) is True
             and session.profile.get("state") == "pilot-eligible"
             and session.profile.get("pilot_available") is True)
    if not (certified or pilot):
        error = ValueError("UNITY_E1_PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED")
        _record_session_error(session, error, "launch")
        raise error
    platform = session.report.get("platform")
    backend = session.report.get("backend")
    architecture = session.report.get("architecture")
    if backend == "mono":
        if platform != "windows":
            error = ValueError("UNITY_E1_LAUNCH_PROFILE_UNSUPPORTED")
            _record_session_error(session, error, "launch")
            raise error
        if architecture not in {"x86", "x64"}:
            error = ValueError("UNITY_E1_LAUNCH_ARCHITECTURE_UNSUPPORTED")
            _record_session_error(session, error, "launch")
            raise error
    elif backend == "il2cpp":
        if platform not in {"windows", "linux"} or architecture != "x64":
            error = ValueError("UNITY_E1_LAUNCH_PROFILE_UNSUPPORTED")
            _record_session_error(session, error, "launch")
            raise error
    else:
        error = ValueError("UNITY_E1_LAUNCH_PROFILE_UNSUPPORTED")
        _record_session_error(session, error, "launch")
        raise error

    try:
        # Idempotent only when E1's install receipt and every owned file still match.
        session.install(plugin_dll, plugin_sha256=plugin_sha256, loader_archive=loader_archive)
        session.prepare()
        endpoint = session.start_prepared_service(start_worker=start_worker)
        process_env = os.environ.copy()
        if env:
            process_env.update(env)
        process_env["IA_UNITY_E1_PORT"] = str(endpoint["port"])
        process_env["IA_UNITY_E1_TOKEN"] = endpoint["token"]
        executable = session.report["executable"]
        command = [executable] + list(args or [])
        return PendingUnityLaunch(
            session, endpoint, command,
            str(cwd or session.report["game_root"]),
            process_env, popen_factory,
        )
    except Exception as exc:
        _record_session_error(session, exc, "preparation", preserve_existing=True)
        try:
            session.close()
            session.restore(game_closed=True)
        except Exception:
            pass
        raise


def launch_game(session, plugin_dll: bytes, plugin_sha256: str, args=None, *,
                cwd=None, env=None, popen_factory=subprocess.Popen,
                start_worker=True, loader_archive: bytes | None = None) -> RunningUnityGame:
    """Convenience path: wait for initial preparation or 25s timeout, then launch.

    Server UI should call prepare_game() instead and expose pending.play_now().
    """
    pending = prepare_game(
        session, plugin_dll, plugin_sha256, args, cwd=cwd, env=env,
        popen_factory=popen_factory, start_worker=start_worker, loader_archive=loader_archive
    )
    return pending.wait_and_launch()
