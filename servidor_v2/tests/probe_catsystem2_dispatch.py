"""Exercise the real composed CLI; no proprietary game or OPUS model needed."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, sentinel
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
import IATraductora as worker
import catsystem2_runtime


def fixture(root, namespace):
    engine = root / "IA Traductora" / ".local" / namespace / "engine"
    for lang in ("opus_ja_es", "opus_en_es"):
        for name in ("model.bin", "source.spm", "target.spm", "config.json",
                     "shared_vocabulary.json", "source_vocabulary.json",
                     "target_vocabulary.json", "OPUS_LICENSE.txt"):
            path = engine / "models" / lang / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic fixture")
    for name in ("IATraductora.exe", "bgi_live.dll"):
        (engine / name).write_bytes(b"synthetic fixture")
    return engine


def main():
    # Override only the module's os reference, not pathlib or the host OS.
    windows = SimpleNamespace(**vars(worker.os))
    windows.name = "nt"
    with tempfile.TemporaryDirectory(prefix="ia-catsystem2-dispatch-") as temp:
        root = Path(temp).resolve()
        diagnostic = root / "status.json"
        for namespace, flag, mode, code in (
            ("VisualNovel", "--visual-novel-root", "visual_novel_mode",
             "IA_VISUAL_NOVEL_WORKER_VALIDADO"),
            ("BGI", "--bgi-root", "bgi_mode", "IA_BGI_WORKER_VALIDADO"),
        ):
            engine = fixture(root, namespace)
            with patch.object(worker, "os", windows), \
                 patch.object(worker, "_bgi_worker_root", return_value=root), \
                 patch.object(worker, "Service", return_value=sentinel.service) as service, \
                 patch.object(worker, "run") as shared_run, \
                 patch.object(worker, "write_startup_code") as status, \
                 patch.object(sys, "argv", ["IATraductora", flag, str(root),
                            "--parent-pid", "123", "--diagnostic-file", str(diagnostic)]):
                worker.main()
                service.assert_called_once_with(root, engine, **{mode: True})
                shared_run.assert_called_once_with(sentinel.service, 123, diagnostic)
                status.assert_called_once_with(diagnostic, code)
            print("IA_CATSYSTEM2_SHARED_DISPATCH_PASS", namespace)

        with patch.object(worker, "os", windows), \
             patch.object(catsystem2_runtime, "run") as native_run, \
             patch.object(worker, "run") as shared_run, \
             patch.object(worker, "write_startup_code") as status, \
             patch.object(sys, "argv", ["IATraductora", "--catsystem2-root", str(root),
                          "--catsystem2-action", "prepare", "--diagnostic-file", str(diagnostic)]):
            worker.main()
            native_run.assert_called_once()
            args = native_run.call_args.args
            assert args[:3] == (root, Path(worker.__file__).resolve().parent, "prepare")
            assert args[4:] == (worker.TranslationMemory, worker.native_quality_reason)
            assert native_run.call_args.kwargs == {"session": None}
            shared_run.assert_not_called()
            assert [c.args[1] for c in status.call_args_list] == [
                "IA_CATSYSTEM2_INICIADO", "IA_CATSYSTEM2_FINALIZADO"]
        print("IA_CATSYSTEM2_NATIVE_DISPATCH_PASS")
        with patch.object(worker, "os", windows), \
             patch.object(catsystem2_runtime, "run") as native_run, \
             patch.object(worker, "run") as shared_run, \
             patch.object(worker, "write_startup_code"), \
             patch.object(sys, "argv", ["IATraductora", "--catsystem2-root", str(root),
                          "--catsystem2-action", "live", "--catsystem2-live-session", "live-"+"a"*32,
                          "--diagnostic-file", str(diagnostic)]):
            worker.main()
            assert native_run.call_args.args[:3] == (root, Path(worker.__file__).resolve().parent, "live")
            assert native_run.call_args.kwargs == {"session":"live-"+"a"*32}
            shared_run.assert_not_called()
        print("IA_CATSYSTEM2_LIVE_DISPATCH_PASS")
        with patch.object(worker, "os", windows), \
             patch.object(catsystem2_runtime, "run") as native_run, \
             patch.object(worker, "run") as shared_run, \
             patch.object(worker, "write_startup_code"), \
             patch.object(sys, "argv", ["IATraductora", "--catsystem2-root", str(root),
                          "--catsystem2-action", "auto", "--catsystem2-live-session", "live-"+"b"*32,
                          "--diagnostic-file", str(diagnostic)]):
            worker.main()
            assert native_run.call_args.args[:3] == (root, Path(worker.__file__).resolve().parent, "auto")
            assert native_run.call_args.kwargs == {"session":"live-"+"b"*32}
            shared_run.assert_not_called()
        print("IA_CATSYSTEM2_AUTO_DISPATCH_PASS")



if __name__ == "__main__":
    main()
