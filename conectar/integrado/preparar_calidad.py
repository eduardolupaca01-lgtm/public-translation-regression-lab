"""Inyecta el módulo común en una copia temporal del worker legado de compilación."""
from pathlib import Path
import ast,shutil
HERE=Path(__file__).resolve().parent
def apply(root):
    worker=root/'worker'/'IATraductora.py'
    s=worker.read_text(encoding='utf8')
    def once(a,b):
        nonlocal s
        assert s.count(a)==1,('QUALITY_CONTRACT',a,s.count(a))
        s=s.replace(a,b,1)
    once('from collections import OrderedDict','from collections import OrderedDict\nfrom calidad_ja import literal as ja_literal, quality_reason as ja_quality_reason')
    once('    reason=quality_reason(lang,original,output)\n', '''    if lang=="ja" and isinstance(output,str):
        additional=ja_quality_reason(original,output,"legacy")
        if additional:return additional
    reason=quality_reason(lang,original,output)
''')
    once('    def translate_many(self, lang: str, texts: list[str]) -> list[str | None]:\n', '''    def translate_many(self, lang: str, texts: list[str]) -> list[str | None]:
        if lang!="ja" or not texts or len(texts)>6:
            return self._translate_many_original(lang,texts)
        answers=[ja_literal(t,"legacy") for t in texts]
        for i,value in enumerate(answers):
            if value is not None and native_quality_reason(lang,texts[i],value):
                answers[i]=None
        pending=[i for i,v in enumerate(answers) if v is None]
        if pending:
            generated=self._translate_many_original(lang,[texts[i] for i in pending])
            for i,value in zip(pending,generated):answers[i]=value
        return answers

    def _translate_many_original(self, lang: str, texts: list[str]) -> list[str | None]:
''')
    ast.parse(s)
    shutil.copyfile(HERE/'calidad_ja.py',worker.parent/'calidad_ja.py')
    worker.write_text(s,encoding='utf8')
    print('CALIDAD_JA_WORKER_COMUN_OK',flush=True)
if __name__=='__main__':
    apply(Path.cwd())
