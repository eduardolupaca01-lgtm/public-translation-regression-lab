"""Server-facing Unity E1 engine adapter contract."""
from __future__ import annotations

from pathlib import Path

from .game_launcher import prepare_game
from .probe import inspect_game
from .runtime import UnityE1Session
from .server_adapter import SharedOpusAdapter


class UnityE1EngineAdapter:
    engine_id = "unity"
    engine_name = "Unity"
    adapter_generation = "E1"
    protocol_version = "1"

    def detect(self, executable: str | Path) -> dict:
        return inspect_game(executable)

    def create_session(self, executable: str | Path, sqlite_path: str | Path,
                       opus_adapter: SharedOpusAdapter, model_id: str, *,
                       pilot_confirmed: bool = False,
                       pilot_copy_confirmed: bool = False,
                       pilot_copy_of: str | Path | None = None) -> UnityE1Session:
        if not isinstance(opus_adapter, SharedOpusAdapter):
            raise ValueError("UNITY_E1_REQUIRES_SERVER_LOCAL_OPUS_ADAPTER")
        return UnityE1Session(executable, sqlite_path, opus_adapter, model_id,
                              pilot_confirmed=pilot_confirmed,
                              pilot_copy_confirmed=pilot_copy_confirmed,
                              pilot_copy_of=pilot_copy_of)

    def prepare(self, session: UnityE1Session, plugin_dll: bytes, plugin_sha256: str,
                args=None, *, cwd=None, env=None, loader_archive: bytes | None = None):
        return prepare_game(session, plugin_dll, plugin_sha256, args, cwd=cwd, env=env,
                            loader_archive=loader_archive)

    def restore(self, session: UnityE1Session, *, game_closed: bool = False) -> dict:
        return session.restore(game_closed=game_closed)

    def diagnostics(self, session: UnityE1Session) -> dict:
        return {
            "engine_id": self.engine_id,
            "adapter_generation": self.adapter_generation,
            "probe": session.report,
            "profile": session.profile,
            "inventory": None if session.inventory_report is None else {
                "complete": session.inventory_report.get("complete"),
                "binary_status": session.inventory_report.get("binary_status"),
                "counts": session.inventory_report.get("counts"),
                "unsupported_extensions": session.inventory_report.get("unsupported_extensions", []),
            },
        }
