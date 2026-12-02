"""Cache-first presentation with asynchronous local runtime queueing."""
import re

MARKS = re.compile(r"<[^<>\r\n]+>|\{[A-Za-z_][A-Za-z0-9_]*\}|%(?:\d+\$)?[sdif]|\[[A-Za-z0-9 _+.-]{1,32}\]")
NUMBERS = re.compile(r"\d+(?:[.,:/]\d+)*%?")


def valid_translation(source: str, translated: str) -> bool:
    if not isinstance(source, str) or not isinstance(translated, str) or not source.strip() or not translated.strip() or source == translated:
        return False
    if "\0" in translated or MARKS.findall(source) != MARKS.findall(translated):
        return False
    a = MARKS.sub("", source)
    b = MARKS.sub("", translated)
    if any(ch in a or ch in b for ch in "<>{}"):
        return False
    if source.count("\n") != translated.count("\n"):
        return False
    if sorted(NUMBERS.findall(a)) != sorted(NUMBERS.findall(b)):
        return False
    return any(ch.isalpha() for ch in b)


class PreparedPresenter:
    """Return cached text; on a miss, queue local OPUS work and keep the original."""
    def __init__(self, store, game_id: str, plan_id: str, model_id: str):
        self.store = store
        self.game_id, self.plan_id, self.model_id = game_id, plan_id, model_id

    def present(self, line: dict) -> str:
        source = line["text"]
        language = line["language"]
        translated = self.store.lookup_prepared_text(
            self.game_id, self.plan_id, self.model_id, language, source
        )
        if translated is not None and valid_translation(source, translated):
            return translated
        try:
            self.store.enqueue_runtime(
                self.game_id, self.plan_id, self.model_id, language, source
            )
        except Exception:
            # A queue failure must never damage or blank the game's original text.
            pass
        return source
