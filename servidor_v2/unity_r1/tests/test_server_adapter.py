import unittest
from unity_r1.server_adapter import SharedOpusAdapter
from unity_r1.preparation import TransientOpusError


class ServerOwnedOpus:
    engine_id = "opus-local"
    is_local = True
    model_id = "opus-model-2026"
    def __init__(self): self.calls=[]
    def translate(self, language, text):
        self.calls.append((language,text))
        return text.replace("PLAY","JUGAR")
    def validate_translation(self, language, source, translated):
        return bool(translated and translated != source)


class SharedServerAdapterTests(unittest.TestCase):
    def test_uses_injected_server_opus_instance(self):
        shared=ServerOwnedOpus()
        adapter=SharedOpusAdapter(shared)
        self.assertEqual(adapter.translate("en","PLAY"),"JUGAR")
        self.assertEqual(shared.calls,[("en","PLAY")])

    def test_rejects_missing_shared_core(self):
        with self.assertRaisesRegex(ValueError,"SHARED_OPUS_CONTRACT_INVALID"):
            SharedOpusAdapter(object())

    def test_rejects_remote_or_unverified_translation_provider(self):
        class RemoteProvider:
            engine_id = "remote-api"
            is_local = False
            def translate(self, language, text): return text
            def validate_translation(self, language, source, translated): return True
        with self.assertRaisesRegex(ValueError, "REMOTE_OR_UNVERIFIED"):
            SharedOpusAdapter(RemoteProvider())

    def test_requires_stable_model_identity(self):
        class NoModelId:
            engine_id = "opus-local"
            is_local = True
            def translate(self, language, text): return text
            def validate_translation(self, language, source, translated): return True
        with self.assertRaisesRegex(ValueError, "MODEL_ID_REQUIRED"):
            SharedOpusAdapter(NoModelId())

    def test_rejects_opus_output_without_semantic_approval(self):
        class RejectingLocalOpus(ServerOwnedOpus):
            def validate_translation(self, language, source, translated):
                return False
        adapter = SharedOpusAdapter(RejectingLocalOpus())
        with self.assertRaisesRegex(ValueError, "OPUS_VALIDATION_REJECTED"):
            adapter.translate("en", "PLAY")

    def test_rejects_unknown_language(self):
        adapter=SharedOpusAdapter(ServerOwnedOpus())
        with self.assertRaisesRegex(ValueError,"TRANSLATION_INPUT_INVALID"):
            adapter.translate("fr","bonjour")

    def test_transient_local_opus_failure_is_retryable(self):
        class BusyLocalOpus(ServerOwnedOpus):
            def translate(self, language, text):
                raise TimeoutError("worker busy")
        adapter=SharedOpusAdapter(BusyLocalOpus())
        with self.assertRaisesRegex(TransientOpusError,"OPUS_LOCAL_TEMPORARY_FAILURE"):
            adapter.translate("en","PLAY")

    def test_retryable_worker_exception_is_classified_without_remote_fallback(self):
        class RetryableError(RuntimeError):
            retryable = True
        class BusyLocalOpus(ServerOwnedOpus):
            def translate(self, language, text):
                raise RetryableError("local queue busy")
        adapter=SharedOpusAdapter(BusyLocalOpus())
        with self.assertRaises(TransientOpusError):
            adapter.translate("en","PLAY")


if __name__ == "__main__": unittest.main()
