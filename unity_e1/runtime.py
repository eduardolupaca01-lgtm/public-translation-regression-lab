"""Orchestrator joining detection, installation, preparation and prepared presentation."""
from .inventory import scan_resources
from .preparation import PreparationSession
from .profiles import evaluate_profile
from .probe import inspect_game
from .presentation import PreparedPresenter
from .store import TranslationStore
from .installer import install_sidecar, restore_sidecar
from .prepared_service import PreparedService


class UnityE1Session:
    def __init__(self, executable, store_path, translator, model_id, certified_profiles=None):
        self.report = inspect_game(executable)
        self.profile = evaluate_profile(self.report, certified_profiles)
        self.store = TranslationStore(store_path)
        self.translator = translator
        self.model_id = model_id
        self.preparation = None
        self.presenter = None
        self.service = None

    def install(self, package: dict[str, bytes]):
        return install_sidecar(self.report["game_root"], package, self.profile)

    def prepare(self):
        if not self.profile["installable"]:
            raise ValueError("UNITY_E1_PROFILE_NOT_CERTIFIED")
        inventory = scan_resources(self.report["game_root"], self.report["executable_sha256"])
        self.preparation = PreparationSession(self.store, self.translator, self.report["executable_sha256"], inventory, self.model_id)
        self.presenter = PreparedPresenter(self.store, self.preparation.game_id, self.preparation.plan_id, self.model_id)
        return {"profile": self.profile, "inventory": inventory["counts"], "progress": self.preparation.progress()}

    def start_prepared_service(self, start_worker=True):
        if self.preparation is None:
            raise ValueError("UNITY_E1_PREPARATION_NOT_STARTED")
        if self.service is not None:
            raise ValueError("UNITY_E1_SERVICE_ALREADY_STARTED")
        self.service = PreparedService(self.preparation, start_worker=start_worker)
        port = self.service.start()
        return {"host": "127.0.0.1", "port": port, "token": self.service.token}

    def present(self, line: dict) -> str:
        if self.presenter is None:
            return line["text"]
        return self.presenter.present(line)

    def restore(self):
        if self.service is not None:
            self.service.close()
            self.service = None
        return restore_sidecar(self.report["game_root"])

    def close(self):
        if self.service is not None:
            self.service.close()
            self.service = None
        self.store.close()
