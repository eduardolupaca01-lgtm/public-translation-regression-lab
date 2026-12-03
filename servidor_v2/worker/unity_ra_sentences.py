"""Keep every sentence of a complete source, including short multi-clause text."""
import re
from unity_ra_chunks import split_plain

_END = re.compile(r'(?:[。！？]+|[.!?]+(?:[ \t]+|$))')
_ABBREVIATION = re.compile(r'(?i)(?:\b(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc)|\b[A-Z])\.$')


def bounded_groups(pieces):
    # Only dense inputs need coalescing. Adjacent complete sentences may
    # share a request, but no words, whitespace or controls are discarded.
    # Keep the existing maximum of 64 segments / 360 characters each.
    if len(pieces)<=64:return pieces
    for limit in (120,180,240,360):
        packed=[]
        current=''
        for value in pieces:
            if current and len(current)+len(value)>limit:
                packed.append(current)
                current=''
            current+=value
        if current:packed.append(current)
        if len(packed)<=64:return packed
    raise ValueError('IA_UNITY_RA_SENTENCE_LIMIT')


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
    pieces=bounded_groups(pieces)
    if len(pieces)>64 or any(len(p)>360 for p in pieces) or ''.join(pieces)!=text:
        raise ValueError('IA_UNITY_RA_SENTENCE_LIMIT')
    return pieces
