"""Keep every sentence of a complete source, including short multi-clause text."""
import re
from unity_ra_chunks import split_plain

_END = re.compile(r'(?:[。！？]+|[.!?]+(?:[ \t]+|$))')
_ABBREVIATION = re.compile(r'(?i)(?:\b(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc)|\b[A-Z])\.$')

def split_sentences(text):
    if not isinstance(text,str):
        raise ValueError('IA_UNITY_RA_SENTENCE_ARGUMENT')
    pieces=[]
    start=0
    for match in _END.finditer(text):
        value=text[start:match.end()]
        if not value.strip() or _ABBREVIATION.search(value.strip()):
            continue
        # Keep rhetorical ellipses together with the following clause; they
        # are often animation punctuation, not a completed sentence.
        if match.group().rstrip().endswith('...'):
            continue
        pieces.extend(split_plain(value))
        start=match.end()
    if start<len(text):pieces.extend(split_plain(text[start:]))
    if len(pieces)>64 or ''.join(pieces)!=text:
        raise ValueError('IA_UNITY_RA_SENTENCE_LIMIT')
    return pieces
