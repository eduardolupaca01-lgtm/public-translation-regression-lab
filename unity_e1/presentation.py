"""Prepared-only presentation policy; this module never creates translation work."""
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
    """Read-only lookup: a miss returns the original and cannot enqueue work."""
    def __init__(self, store, game_id: str, plan_id: str, model_id: str):
        self.store = store
        self.game_id, self.plan_id, self.model_id = game_id, plan_id, model_id

    def present(self, line: dict) -> str:
        translated = self.store.lookup_prepared(self.game_id, self.plan_id, self.model_id, line["id"], line["context"], line["language"], line["text"])
        if translated is None or not valid_translation(line["text"], translated):
            return line["text"]
        return translated
