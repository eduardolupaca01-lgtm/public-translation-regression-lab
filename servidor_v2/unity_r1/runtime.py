"""Orchestrator joining detection, installation, preparation and prepared presentation."""
from pathlib import Path
import hashlib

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
from .il2cpp_installer import install_bepinex6_il2cpp_plugin, restore_bepinex6_il2cpp_plugin
from .diagnostics import build_session_diagnostics, build_compatibility_report, diagnose_error


class UnityR1Session:
    def __init__(self, executable, store_path, translator, model_id, certified_profiles=None, *,
                 pilot_confirmed: bool = False, pilot_copy_confirmed: bool = False,
                 pilot_copy_of: str | Path | None = None):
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
        self.pilot_copy_confirmed = self._verify_pilot_copy(pilot_copy_of) if pilot_copy_confirmed is True else False
        self.profile = evaluate_profile(self.report, self.certified_profiles)
        self.store = TranslationStore(store_path)
        self.translator = translator
        self.model_id = model_id
        self.preparation = None
        self.presenter = None
        self.inventory_report = None
        self.service = None
        self.closed = False
        self.installation_report = None
        self.last_restore_report = None
        self.last_diagnostic = None

    def record_error(self, error: object, phase: str | None = None) -> dict:
        self.last_diagnostic = diagnose_error(error, report=self.report, profile=self.profile, phase=phase)
        return self.last_diagnostic

    def compatibility_report(self) -> dict:
        return build_compatibility_report(self.report, self.profile, self.inventory_report)

    def diagnostics(self) -> dict:
        return build_session_diagnostics(self)

    def _verify_pilot_copy(self, original_path: str | Path | None) -> bool:
        if original_path is None:
            return False
        try:
            supplied = Path(original_path).expanduser().absolute()
            if supplied.is_symlink():
                return False
            if supplied.is_file():
                original_executable = supplied.resolve(strict=True)
            elif supplied.is_dir():
                original_executable = supplied.resolve(strict=True) / Path(self.report["executable"]).name
            else:
                return False
            if original_executable.is_symlink() or not original_executable.is_file():
                return False
            original_root = original_executable.parent.resolve(strict=True)
            selected_root = Path(self.report["game_root"]).resolve(strict=True)
            selected_data = Path(self.report["data_directory"]).resolve(strict=True)
            original_data = original_root / selected_data.name
            if selected_data.is_symlink() or not selected_data.is_dir():
                return False
            if original_data.is_symlink() or not original_data.is_dir():
                return False
            if original_root == selected_root:
                return False
            try:
                selected_root.relative_to(original_root)
                return False
            except ValueError:
                pass
            try:
                original_root.relative_to(selected_root)
                return False
            except ValueError:
                pass
            digest = hashlib.sha256()
            with original_executable.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != self.report.get("executable_sha256"):
                return False

            # Require at least one matching Unity data marker in the separate copy,
            # not merely a duplicate executable placed in an otherwise empty folder.
            markers = (
                "globalgamemanagers",
                "boot.config",
                "Managed/UnityEngine.CoreModule.dll",
                "Managed/UnityEngine.dll",
                "il2cpp_data/Metadata/global-metadata.dat",
            )
            def safe_marker(base: Path, relative: str) -> Path | None:
                candidate = base / relative
                current = base
                for part in Path(relative).parts[:-1]:
                    current = current / part
                    if current.is_symlink() or not current.is_dir():
                        return None
                if candidate.is_symlink() or not candidate.is_file():
                    return None
                return candidate

            for relative in markers:
                selected_marker = safe_marker(selected_data, relative)
                original_marker = safe_marker(original_data, relative)
                if selected_marker is None or original_marker is None:
                    continue
                if selected_marker.stat().st_size != original_marker.stat().st_size:
                    continue
                left = hashlib.sha256()
                with selected_marker.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        left.update(chunk)
                right = hashlib.sha256()
                with original_marker.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        right.update(chunk)
                if left.digest() == right.digest():
                    return True
            return False
        except (OSError, ValueError):
            return False

    def install(self, plugin_dll: bytes, *, plugin_sha256: str, loader_archive: bytes | None = None):
        if self.closed:
            error = ValueError("UNITY_E1_SESSION_CLOSED")
            self.record_error(error, "installation")
            raise error
        try:
            if self.report.get("backend") == "mono":
                result = install_bepinex5(
                    self.report["game_root"], self.report["architecture"], plugin_dll, self.profile,
                    expected_plugin_sha256=plugin_sha256, archive_bytes=loader_archive,
                    allow_pilot=self.pilot_confirmed and self.pilot_copy_confirmed,
                    pilot_copy_verified=self.pilot_copy_confirmed,
                )
            elif self.report.get("backend") == "il2cpp":
                if loader_archive is not None:
                    raise ValueError("UNITY_E1_IL2CPP_LOADER_ARCHIVE_NOT_SUPPORTED")
                result = install_bepinex6_il2cpp_plugin(
                    self.report["game_root"], self.report["platform"], self.report["architecture"],
                    plugin_dll, self.profile, expected_plugin_sha256=plugin_sha256,
                    allow_pilot=self.pilot_confirmed and self.pilot_copy_confirmed,
                    pilot_copy_verified=self.pilot_copy_confirmed,
                )
            else:
                raise ValueError("UNITY_E1_BACKEND_UNSUPPORTED")
        except Exception as exc:
            self.record_error(exc, "installation")
            raise
        self.installation_report = result
        self.last_diagnostic = None
        return result

    def prepare(self):
        if self.closed:
            error = ValueError("UNITY_E1_SESSION_CLOSED")
            self.record_error(error, "preparation")
            raise error
        try:
            if not self.profile.get("installable") and not (
                self.pilot_confirmed and self.pilot_copy_confirmed and self.profile.get("pilot_available")
            ):
                raise ValueError("UNITY_E1_PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED")
            inventory = scan_resources(self.report["game_root"], self.report["executable_sha256"])
            self.inventory_report = inventory
            self.preparation = PreparationSession(
                self.store, self.translator, self.report["executable_sha256"], inventory, self.model_id
            )
            self.presenter = PreparedPresenter(
                self.store, self.preparation.game_id, self.preparation.plan_id, self.model_id
            )
        except Exception as exc:
            self.record_error(exc, "preparation")
            raise
        self.last_diagnostic = None
        return {
            "profile": self.profile,
            "inventory": inventory["counts"],
            "inventory_complete": inventory["complete"],
            "binary_status": inventory["binary_status"],
            "progress": self.preparation.progress(),
        }

    def start_prepared_service(self, start_worker=True):
        if self.closed:
            error = ValueError("UNITY_E1_SESSION_CLOSED")
            self.record_error(error, "service")
            raise error
        try:
            if self.preparation is None:
                raise ValueError("UNITY_E1_PREPARATION_NOT_STARTED")
            if self.service is not None:
                raise ValueError("UNITY_E1_SERVICE_ALREADY_STARTED")
            self.service = PreparedService(
                self.preparation, start_worker=start_worker, diagnostics_provider=self.diagnostics
            )
            port = self.service.start()
        except Exception as exc:
            self.record_error(exc, "service")
            raise
        self.last_diagnostic = None
        return {"host": "127.0.0.1", "port": port, "token": self.service.token}

    def play_now(self):
        try:
            if self.preparation is None:
                raise ValueError("UNITY_E1_PREPARATION_NOT_STARTED")
            return self.preparation.play_now()
        except Exception as exc:
            self.record_error(exc, "preparation")
            raise

    def present(self, line: dict) -> str:
        if self.presenter is None:
            return line["text"]
        return self.presenter.present(line)

    def close(self, timeout: float = 10.0) -> bool:
        if self.closed:
            return True
        try:
            if self.service is not None:
                if not self.service.close(timeout):
                    self.record_error(ValueError("UNITY_E1_WORKER_STILL_RUNNING"), "shutdown")
                    return False
                self.service = None
            self.store.close()
            self.closed = True
            return True
        except Exception as exc:
            self.record_error(exc, "shutdown")
            return False

    def restore(self, *, game_closed: bool = False) -> dict:
        if not game_closed:
            result = {"restored": False, "removed": [], "conflicts": ["UNITY_E1_GAME_MUST_BE_CLOSED"]}
            self.last_restore_report = result
            if self.last_diagnostic is None:
                self.record_error(ValueError("UNITY_E1_GAME_MUST_BE_CLOSED"), "restoration")
            return result
        if not self.close():
            result = {"restored": False, "removed": [], "conflicts": ["UNITY_E1_WORKER_STILL_RUNNING"]}
            self.last_restore_report = result
            if self.last_diagnostic is None:
                self.record_error(ValueError("UNITY_E1_WORKER_STILL_RUNNING"), "restoration")
            return result
        if self.report.get("backend") == "il2cpp":
            result = restore_bepinex6_il2cpp_plugin(self.report["game_root"], game_closed=True)
        else:
            result = restore_bepinex5(self.report["game_root"], game_closed=True)
        self.last_restore_report = result
        if not result.get("restored") and result.get("conflicts") and self.last_diagnostic is None:
            self.record_error(ValueError(str(result["conflicts"][0])), "restoration")
        return result


# Compatibility alias for existing Server integrations and saved test imports.
UnityE1Session = UnityR1Session
