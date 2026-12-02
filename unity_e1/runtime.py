"""Orchestrator joining detection, installation, preparation and prepared presentation."""
from pathlib import Path

from .acceptance import load_certified_profiles
from .inventory import scan_resources
from .preparation import PreparationSession
from .profiles import evaluate_profile
from .probe import inspect_game
from .presentation import PreparedPresenter
from .store import TranslationStore
from .prepared_service import PreparedService
from .server_adapter import SharedOpusAdapter
from .loader_installer import install_bepinex5, restore_bepinex5


class UnityE1Session:
    def __init__(self, executable, store_path, translator, model_id, certified_profiles=None, *, pilot_confirmed: bool = False):
        if not isinstance(translator, SharedOpusAdapter):
            raise ValueError("UNITY_E1_REQUIRES_SERVER_LOCAL_OPUS_ADAPTER")
        if model_id != translator.model_id:
            raise ValueError("UNITY_E1_OPUS_MODEL_ID_MISMATCH")
        self.report = inspect_game(executable)
        if certified_profiles is None:
            registry = Path(__file__).resolve().with_name("compatibility_profiles.json")
            certified_profiles = load_certified_profiles(registry)
        self.certified_profiles = set(certified_profiles)
        self.pilot_confirmed = pilot_confirmed is True
        self.profile = evaluate_profile(self.report, self.certified_profiles)
        self.store = TranslationStore(store_path)
        self.translator = translator
        self.model_id = model_id
        self.preparation = None
        self.presenter = None
        self.inventory_report = None
        self.service = None
        self.closed = False

    def install(self, plugin_dll: bytes, *, plugin_sha256: str, loader_archive: bytes | None = None):
        if self.closed:
            raise ValueError("UNITY_E1_SESSION_CLOSED")
        return install_bepinex5(
            self.report["game_root"],
            self.report["architecture"],
            plugin_dll,
            self.profile,
            expected_plugin_sha256=plugin_sha256,
            archive_bytes=loader_archive,
            allow_pilot=self.pilot_confirmed,
        )

    def prepare(self):
        if self.closed:
            raise ValueError("UNITY_E1_SESSION_CLOSED")
        if not self.profile.get("installable") and not (self.pilot_confirmed and self.profile.get("pilot_available")):
            raise ValueError("UNITY_E1_PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED")
        inventory = scan_resources(self.report["game_root"], self.report["executable_sha256"])
        self.inventory_report = inventory
        self.preparation = PreparationSession(
            self.store, self.translator, self.report["executable_sha256"], inventory, self.model_id
        )
        self.presenter = PreparedPresenter(
            self.store, self.preparation.game_id, self.preparation.plan_id, self.model_id
        )
        return {
            "profile": self.profile,
            "inventory": inventory["counts"],
            "inventory_complete": inventory["complete"],
            "binary_status": inventory["binary_status"],
            "progress": self.preparation.progress(),
        }

    def start_prepared_service(self, start_worker=True):
        if self.closed:
            raise ValueError("UNITY_E1_SESSION_CLOSED")
        if self.preparation is None:
            raise ValueError("UNITY_E1_PREPARATION_NOT_STARTED")
        if self.service is not None:
            raise ValueError("UNITY_E1_SERVICE_ALREADY_STARTED")
        self.service = PreparedService(self.preparation, start_worker=start_worker)
        port = self.service.start()
        return {"host": "127.0.0.1", "port": port, "token": self.service.token}

    def play_now(self):
        if self.preparation is None:
            raise ValueError("UNITY_E1_PREPARATION_NOT_STARTED")
        return self.preparation.play_now()

    def present(self, line: dict) -> str:
        if self.presenter is None:
            return line["text"]
        return self.presenter.present(line)

    def close(self, timeout: float = 10.0) -> bool:
        if self.closed:
            return True
        if self.service is not None:
            if not self.service.close(timeout):
                # Keep SQLite open while a background OPUS call may still use it.
                return False
            self.service = None
        self.store.close()
        self.closed = True
        return True

    def restore(self, *, game_closed: bool = False) -> dict:
        if not game_closed:
            return {"restored": False, "removed": [], "conflicts": ["UNITY_E1_GAME_MUST_BE_CLOSED"]}
        if not self.close():
            return {"restored": False, "removed": [], "conflicts": ["UNITY_E1_WORKER_STILL_RUNNING"]}
        return restore_bepinex5(self.report["game_root"], game_closed=True)
