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
    once('from collections import OrderedDict','from collections import OrderedDict\nfrom calidad_ja import literal as ja_literal, quality_reason as ja_quality_reason, context_input as ja_context_input, fragment_input as ja_fragment_input, fragment_output as ja_fragment_output, reflow_context as ja_reflow_context, repair_anchors as ja_repair_anchors, model_input as ja_model_input, retry_input as ja_retry_input, repair_candidate as ja_repair_candidate, recovery_inputs as ja_recovery_inputs, fallback_clauses as ja_fallback_clauses')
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
            keys=[ja_context_input(texts[i],"legacy") for i in pending]
            inputs=[ja_model_input(key,"legacy") for key in keys]
            generated=self._translate_many_original(lang,inputs)
            # N-best con parámetros alternativos probados para omisiones de
            # términos y rechazos. Solo las entradas que fallaron.
            def restore(j,value,alias=False):
                if value is None:return None
                value=ja_repair_candidate(keys[j],value,"legacy",alias)
                value=ja_reflow_context(texts[pending[j]],keys[j],value)
                return value if value is not None and native_quality_reason(lang,texts[pending[j]],value) is None else None
            generated=[restore(j,x) for j,x in enumerate(generated)]
            retry=[j for j,x in enumerate(generated) if x is None and len(inputs[j])<=800]
            if retry:
                with self.lock:
                    model,source,target=self._ready(lang)
                    eos=self.source_end_tokens[lang]
                    # La ruta original comprueba comillas ANTES de recuperar el
                    # nombre marcado. Probar primero la entrada completa y validar
                    # DESPUÉS de restaurarlo; solo entonces usar el alias de apellido.
                    for alias in (False,True):
                        retry=[j for j in retry if generated[j] is None]
                        if not retry:break
                        try:
                            results=model.translate_batch([encode_source(source,ja_retry_input(keys[j],"legacy") if alias else inputs[j],eos) for j in retry],
                                beam_size=4,num_hypotheses=4,repetition_penalty=1.10,
                                no_repeat_ngram_size=3,max_decoding_length=480)
                            for j,result in zip(retry,results):
                                for h in result.hypotheses:
                                    value=unicodedata.normalize("NFC",target.decode(h)).strip()
                                    value=restore(j,recover_numeric_surface(lang,keys[j],value),alias)
                                    if value is not None:
                                        generated[j]=value;break
                        except (RuntimeError,ValueError,TypeError):
                            pass
            # Última recuperación: variantes sin puntuación añadida y
            # cláusulas naturales. Solo aceptar un bloque completo que
            # conserve los delimitadores, cifras y el contenido comprobable.
            for j,value in enumerate(generated):
                if value is not None or len(keys[j])>600:continue
                variants=ja_recovery_inputs(keys[j],"legacy")
                for variant in variants:
                    candidate=self._translate_many_original(lang,[variant])[0]
                    value=restore(j,candidate)
                    if value is not None:generated[j]=value;break
                if generated[j] is not None:continue
                units=ja_fallback_clauses(keys[j])
                if not units:continue
                translated=self._translate_many_original(lang,[ja_model_input(t,"legacy") for t in units])
                values=[ja_repair_candidate(t,v,"legacy") if v is not None else None for t,v in zip(units,translated)]
                if all(v is not None and native_quality_reason(lang,t,v) is None for t,v in zip(units,values)):
                    generated[j]=restore(j,' '.join(values))
            for i,key,value in zip(pending,keys,generated):
                if value is not None:answers[i]=value
        return answers

    def _translate_many_original(self, lang: str, texts: list[str]) -> list[str | None]:
''')
    once('                    output=recover_numeric_surface(lang,original,output)', '                    output=recover_numeric_surface(lang,original,output)\n                    if lang=="ja":output=ja_repair_anchors(original,output)')
    # El caché legado almacena la fuente: elimina de la ruta rápida las versiones
    # antiguas de fragmentos y bloques contextuales, sin borrar filas.
    once('        with self.lock:\n            row=self.db.execute(', '        if lang=="ja" and (ja_context_input(text,"legacy")!=text or ja_model_input(text,"legacy")!=text):\n            key=hashlib.sha256(("ja-context-v44:"+key).encode()).hexdigest()\n        with self.lock:\n            row=self.db.execute(')
    once('        with self.lock:\n            self.db.execute("INSERT OR REPLACE INTO translations "', '        if lang=="ja" and (ja_context_input(text,"legacy")!=text or ja_model_input(text,"legacy")!=text):\n            key=hashlib.sha256(("ja-context-v44:"+key).encode()).hexdigest()\n        with self.lock:\n            self.db.execute("INSERT OR REPLACE INTO translations "')
    ast.parse(s)
    shutil.copyfile(HERE/'calidad_ja.py',worker.parent/'calidad_ja.py')
    worker.write_text(s,encoding='utf8')
    print('CALIDAD_JA_WORKER_COMUN_OK',flush=True)
if __name__=='__main__':
    apply(Path.cwd())
