"""Bridge to the Server-owned local OPUS core; no second translator is bundled."""

class SharedOpusAdapter:
    """Adapt the Server-owned local OPUS object to Unity E1's worker contract."""
    def __init__(self, opus):
        if opus is None or not callable(getattr(opus, "translate", None)):
            raise ValueError("UNITY_E1_SHARED_OPUS_CONTRACT_INVALID")
        self._opus = opus

    def translate(self, source_language: str, source_text: str) -> str:
        if source_language not in {"en", "ja"} or not isinstance(source_text, str) or not source_text:
            raise ValueError("UNITY_E1_TRANSLATION_INPUT_INVALID")
        result = self._opus.translate(source_language, source_text)
        if not isinstance(result, str) or not result.strip():
            raise ValueError("UNITY_E1_OPUS_EMPTY_RESULT")
        return result
