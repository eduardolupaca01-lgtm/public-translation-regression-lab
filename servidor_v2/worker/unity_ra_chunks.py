"""Split complete plain-text runs without dropping characters or cutting words."""
import re


def split_plain(text, limit=360):
    if not isinstance(text, str) or not 32 <= limit <= 900:
        raise ValueError('IA_UNITY_RA_CHUNK_ARGUMENT')
    pieces = []
    while len(text) > limit:
        part = text[:limit+1]
        ends = [m.end() for m in re.finditer(r'(?:[.!?。！？](?:[ \t]+|$)|[。！？])', part)]
        ends = [n for n in ends if limit//3 <= n <= limit]
        if not ends:
            ends = [m.end() for m in re.finditer(r'\s+', part) if m.end() <= limit]
        if not ends:
            raise ValueError('IA_UNITY_RA_CHUNK_NO_WORD_BOUNDARY')
        end = ends[-1]
        if not text[:end].strip():
            raise ValueError('IA_UNITY_RA_CHUNK_NO_TEXT')
        pieces.append(text[:end])
        text = text[end:]
        if len(pieces) >= 64:
            raise ValueError('IA_UNITY_RA_CHUNK_LIMIT')
    if text:
        pieces.append(text)
    return pieces
