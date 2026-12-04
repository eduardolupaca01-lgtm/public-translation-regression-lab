"""Literal angle-bracket narration, not an executable or formatting tag."""
import re

def literal_close(text, start):
    end = text.find('>', start + 1, min(len(text), start + 4802))
    if end < 0:
        return -1
    inner = text[start + 1:end]
    if not inner or inner.startswith('/') or any(c in inner for c in '<=\r\n'):
        return -1
    # Require prose rather than guessing an unknown one-word command is text.
    words = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", inner, re.UNICODE)
    if len(words) < 2 or not any(c.isspace() for c in inner):
        return -1
    return end
