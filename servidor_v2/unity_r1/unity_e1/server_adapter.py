"""Strict bridge to the Server-owned local OPUS core; no remote provider fallback."""
from .preparation import TransientOpusError


class SharedOpusAdapter:
    """Accept only the Server's explicitly identified local OPUS worker.

    The host worker must expose:
      engine_id == "opus-local"
      is_local is True
      translate(source_language, source_text) -> str
    """
    engine_id = "opus-local"
    is_local = True

    def __init__(self, opus):
        if (opus is None or not callable(getattr(opus, "translate", None)) or
                not callable(getattr(opus, "validate_translation", None))):
            raise ValueError("UNITY_E1_SHARED_OPUS_CONTRACT_INVALID")
        if getattr(opus, "engine_id", None) != "opus-local" or getattr(opus, "is_local", False) is not True:
            raise ValueError("UNITY_E1_REMOTE_OR_UNVERIFIED_TRANSLATOR_REJECTED")
        model_id = getattr(opus, "model_id", None)
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError("UNITY_E1_OPUS_MODEL_ID_REQUIRED")
        self.model_id = model_id
        self._opus = opus

    @staticmethod
    def _raise_if_transient(exc):
        if isinstance(exc, (TimeoutError, ConnectionError, OSError)) or getattr(exc, "retryable", False) is True:
            raise TransientOpusError("OPUS_LOCAL_TEMPORARY_FAILURE") from exc

    def translate(self, source_language: str, source_text: str) -> str:
        if source_language not in {"en", "ja"} or not isinstance(source_text, str) or not source_text:
            raise ValueError("UNITY_E1_TRANSLATION_INPUT_INVALID")
        try:
            result = self._opus.translate(source_language, source_text)
        except Exception as exc:
            self._raise_if_transient(exc)
            raise
        if not isinstance(result, str) or not result.strip():
            raise ValueError("UNITY_E1_OPUS_EMPTY_RESULT")
        try:
            approved = self._opus.validate_translation(source_language, source_text, result)
        except Exception as exc:
            self._raise_if_transient(exc)
            raise
        if approved is not True:
            raise ValueError("UNITY_E1_OPUS_VALIDATION_REJECTED")
        return result
