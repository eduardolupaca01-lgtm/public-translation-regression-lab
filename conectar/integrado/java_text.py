"""Presentation-only text with libGDX markup and complete paragraph validation."""
import re
from memoria import Bank
from calidad_ja import JP,truncated_ja
MARKUP=re.compile(r'(\[(?:#[0-9a-fA-F]{3,8}|[A-Za-z][A-Za-z0-9_]{0,39})?\]|\[\[)')
def blocks(text):
    for i,part in enumerate(MARKUP.split(text)):
        if not part:continue
        if i%2:yield False,part;continue
        # Break long prose on sentence boundaries; no character truncation.
        while len(part)>360:
            cut=max((m.end() for m in re.finditer(r'[。！？.!?；;]\s*|\r?\n+',part[:360]) if m.end()>80),default=0)
            if not cut:
                cut=max((m.end() for m in re.finditer(r'\s+',part[:360]) if m.end()>80),default=0)
            if not cut:yield True,part;part='';break
            yield True,part[:cut];part=part[cut:]
        if part:yield True,part
class JavaBank(Bank):
    def segments(self,role,text):
        return list(dict.fromkeys(k for active,part in blocks(text) if active for k in super(JavaBank,self).segments(role,part)))
    def lookup(self,role,text):
        result=[]
        for active,part in blocks(text):
            if not active:result.append(part);continue
            keys=super().segments(role,part)
            dst=super().lookup(role,part)
            # Don't replace just one translated sentence in a larger block.
            if keys and dst==part:return text
            if keys and JP.search(part) and JP.search(dst):return text
            result.append(dst)
        dst=''.join(result)
        if truncated_ja(text,dst,role) or MARKUP.findall(text)!=MARKUP.findall(dst):return text
        return dst
