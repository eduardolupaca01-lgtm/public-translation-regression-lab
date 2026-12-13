#!/usr/bin/env python3
"""IA Traductora, motor neuronal independiente. Sólo 127.0.0.1, sin nube."""
from __future__ import annotations
import argparse, hashlib, json, os, secrets, sys, threading, time
import configparser
import re, sqlite3, unicodedata, stat
from pathlib import Path
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCHEMA="ia-traductora-bridge-v1"
MAX_TEXT=1800
# Conservative signed 32-bit seek boundary, shared with Go and Rust.
VXACE_MAX_ARCHIVE_BYTES=2*1024*1024*1024-1
MODELS={"ja":"opus_ja_es","en":"opus_en_es"}
CACHE_SCHEMA=2

_ES_CARDINALS = {
    "cero":0, "uno":1, "una":1, "un":1, "dos":2, "tres":3,
    "cuatro":4, "cinco":5, "seis":6, "siete":7, "ocho":8,
    "nueve":9, "diez":10, "once":11, "doce":12, "trece":13,
    "catorce":14, "quince":15, "dieciséis":16, "diecisiete":17,
    "dieciocho":18, "diecinueve":19, "veinte":20,
    "veintiuno":21, "veintiuna":21, "veintiún":21, "veintidós":22,
    "veintitrés":23, "veinticuatro":24, "veinticinco":25,
    "veintiséis":26, "veintisiete":27, "veintiocho":28, "veintinueve":29,
    "treinta":30
}
_ES_COUNTER = {
    "年":r"años?", "時間":r"horas?", "分":r"minutos?",
    "秒":r"segundos?", "日":r"días?", "週間":r"semanas?",
    "回":r"veces|vez", "歳":r"años?", "円":r"yen(?:es)?",
    "人":r"personas?", "ヶ月":r"mes(?:es)?", "か月":r"mes(?:es)?",
    "キロ":r"kilómetros?|kilos?"
}
_ES_NUMBER_WORD = "|".join(sorted(_ES_CARDINALS,key=len,reverse=True))

def recover_numeric_surface(lang, original, output):
    """Only normalize an explicitly equal, unit-bound number written in words.
    Do not invent a number that the model omitted or change a wrong value.
    Ambiguous or multi-number cases go through the unchanged strict gate."""
    if lang!="ja" or not isinstance(output,str):
        return output
    if re.search(r"[0-9０-９]",output):
        return output
    numbers=re.findall(r"[0-9０-９]+",original)
    if len(numbers)!=1:
        return output
    m=re.search(r"([0-9０-９]+)\s*(時間|週間|ヶ月|か月|キロ|年|時|分|秒|日|回|歳|円|人)",original)
    if not m:
        return output
    number=int(unicodedata.normalize("NFKC",m[1]))
    unit=m[2]
    if unit=="時":
        pattern=r"\b(?:la|las)\s+(?P<number>"+_ES_NUMBER_WORD+r")\b(?!\s+y\s+(?:media|cuarto|"+_ES_NUMBER_WORD+r"))"
    else:
        pattern=r"\b(?P<number>"+_ES_NUMBER_WORD+r")\s+(?:"+_ES_COUNTER[unit]+r")\b"
    hits=list(re.finditer(pattern,output,re.I))
    if len(hits)!=1 or _ES_CARDINALS[hits[0]["number"].lower()]!=number:
        return output
    start,end=hits[0].span("number")
    # Reject multiword numerals (treinta y cinco, ciento cinco) and
    # additional explicit quantities. A suffix match must not change 35
    # into "treinta y 5", nor hide a second invented quantity.
    extended=r"(?:treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|doscient[oa]s|trescient[oa]s|cuatrocient[oa]s|quinient[oa]s|seiscient[oa]s|setecient[oa]s|ochocient[oa]s|novecient[oa]s|mil|mill[oó]n(?:es)?)"
    if re.search(r"\b(?:"+_ES_NUMBER_WORD+"|"+extended+r")\s+(?:y\s+)?$",output[:start],re.I):
        return output
    units="|".join(_ES_COUNTER.values())
    extras=list(re.finditer(r"\b(?:"+_ES_NUMBER_WORD+r")\s+(?:"+units+r")\b",output,re.I))
    if any(hit.start()!=start for hit in extras):
        return output
    if unit!="時" and re.search(r"\b(?:a\s+)?las\s+(?:"+_ES_NUMBER_WORD+r")\b",output,re.I):
        return output
    return output[:start]+str(number)+output[end:]

def normalize_ja_digits(text):
    return text.translate(str.maketrans("０１２３４５６７８９","0123456789"))

def quality_reason(lang, original, output):
    """Conservative structural checks; semantic adequacy still needs bilingual QA."""
    if not isinstance(output,str) or not output.strip() or output.strip()==original.strip():
        return "IA_QUALITY_UNCHANGED"
    if "\ufffd" in output or "<unk>" in output or "▁" in output or "\x00" in output:
        return "IA_QUALITY_CORRUPT"
    if len(output)>max(120,min(5400,len(original)*5+80)):
        return "IA_QUALITY_LENGTH_EXCESS"
    digits=lambda text:sorted(str(int(unicodedata.normalize("NFKC",x))) for x in
         re.findall(r"[0-9０-９]+",text))
    if digits(original)!=digits(output):
        return "IA_QUALITY_NUMBER_MISSING"
    if lang=="ja" and re.search(r"[\u3041-\u3096\u30a1-\u30fa\u3400-\u9fff\uff66-\uff9d]",output):
        return "IA_QUALITY_JAPANESE_RESIDUAL"
    # A compact Japanese label cannot plausibly become a chain of
    # glued sentence fragments. Mirror the JS cache validator; do not
    # invalidate the database schema or remove otherwise valid entries.
    if lang=="ja" and len(original.strip())<=32 and len(output.strip())>=12:
        stops=len(re.findall(r"[。！？.!?]",original))
        glued=len(re.findall(r"[a-záéíóúüñ][.!?]+(?=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ])",output))
        if stops<=1 and glued>=2:
            return "IA_QUALITY_JA_FRAGMENT_NOISE"
    if lang=="en":
        # The bridge is responsible for native controls, not the model.
        # Reject stale model responses with invented tags and runaway output.
        if re.search(r"[<>]",output) and not re.search(r"[<>]",original):
            return "IA_QUALITY_EN_MARKUP"
        if re.search(r"word\s*wrap|wordwordwrap",output,re.I) and not re.search(r"word\s*wrap",original,re.I):
            return "IA_QUALITY_EN_MARKUP"
        if re.search(r"</?wordwrap>",original,re.I):
            return "IA_QUALITY_EN_CONTROL_INPUT"
        source_words=re.findall(r"[a-zA-Z']+",original)
        words=re.findall(r"[a-záéíóúüñ]+",output.lower())
        if len(output)>max(48,len(original)*2.8+24) or len(words)>max(12,len(source_words)*2.5+6):
            return "IA_QUALITY_EN_LENGTH"
        if any(words[i]==words[i-1]==words[i-2] for i in range(2,len(words))):
            return "IA_QUALITY_REPEATED_GENERATION"
    # A stage direction is not a substitute for dialogue. Use a conservative
    # exact output match, only when the source has no laughter indication.
    if lang=="ja" and re.fullmatch(r"[\s(\[（【「『]*?(?:risas?|jajaja|ja ja ja)[.!…\s]*[)\]）】」』]*",
                                  output.strip(),re.IGNORECASE):
        if not re.search(r"笑|わら|[wｗ]{2,}|(?:あ|は|ふ|へ|え|ひ)[はふへひハフヘヒ]{2,}|ハハ|フフ|へへ|ハッ|フッ",
                         original,re.IGNORECASE):
            return "IA_QUALITY_LAUGHTER_INVENTED"
    # A false stage direction was observed in persisted SQLite results.
    # Do not invalidate genuine applause described by the Japanese source.
    if lang=="ja" and re.fullmatch(r"[\s(\[（【「『]*(?:aplausos?|ovaci[oó]n)[.!…\s]*[)\]）】」』]*",
                                  output.strip(),re.IGNORECASE):
        if not re.search(r"拍手|喝采|パチパチ|ぱちぱち|万雷",original):
            return "IA_QUALITY_APPLAUSE_INVENTED"
    # TX716's bilingual holdout found 早過ぎ -> "too young" rather
    # than "too early". Reject this time-vs-age confusion, not the game.
    if lang=="ja" and re.search(r"(早過ぎ|早すぎ|遅過ぎ|遅すぎ)",original) and re.search(
            r"\b(joven|viejo|edad|niño|niña)\b",output.lower()):
        return "IA_QUALITY_TIME_AGE_CONFUSION"
    if len(original)>30 and original.count("。")+original.count("！")+original.count("？")>=2 and len(output)<12:
        return "IA_QUALITY_MULTICLAUSE_COMPRESSED"
    words=re.findall(r"[a-záéíóúñ]{2,}",output.lower())
    for index in range(5,len(words)):
        if words[index-2:index+1]==words[index-5:index-2]:
            return "IA_QUALITY_REPEATED_GENERATION"
    return None

# The MV bridge separates literal outer delimiters from the neural segment.
# Validate both sides of its cache contract, not the entire rendered message.
def native_quality_reason(lang,original,output):
    reason=quality_reason(lang,original,output)
    if reason:
        return reason
    opening="(（[［【「『《〈〔"
    closing=")）]］】」』》〉〕"
    def edges(value):
        value=value.strip(" \t\u3000")
        left=len(value)-len(value.lstrip(opening))
        right=len(value.rstrip(closing))
        return value[:left],value[right:]
    if lang=="ja" and edges(original)!=edges(output):
        return "IA_QUALITY_NATIVE_DELIMITERS"
    # Quotation marks are native formatting tokens in Siglus. Keep their
    # exact sequence outside OPUS so a model cannot drop a closing quote.
    if _SIGLUS_QUOTE_RE.findall(original)!=_SIGLUS_QUOTE_RE.findall(output):
        return "IA_QUALITY_NATIVE_QUOTES"
    return None

class TranslationMemory:
    """Game-local, crash-durable SQLite; never touches original game data."""
    def __init__(self,game,namespace="Rpg"):
        if namespace not in ("Rpg","SiglusBeta"):
            raise ValueError("IA_CACHE_NAMESPACE_INVALIDO")
        root=game/"IA Traductora"/".local"/namespace
        directory=root/"cache"
        if root.is_symlink() or directory.is_symlink():
            raise RuntimeError("IA_CACHE_RUTA_NO_SEGURA")
        try:
            directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        except OSError as exc:
            raise RuntimeError("IA_SIGLUS_CACHE_DIR_CREATE_FAIL") from exc
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError("IA_CACHE_RUTA_NO_SEGURA")
        filename=directory/"translation-memory-v2.sqlite3"
        if filename.is_symlink() or (filename.exists() and not filename.is_file()):
            raise RuntimeError("IA_CACHE_ARCHIVO_AJENO")
        try:
            self.db=sqlite3.connect(str(filename),timeout=7,check_same_thread=False)
        except (OSError,sqlite3.Error) as exc:
            raise RuntimeError("IA_SIGLUS_CACHE_SQLITE_OPEN_FAIL") from exc
        self.lock=threading.RLock()
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("CREATE TABLE IF NOT EXISTS translations ("
                "key_sha256 TEXT PRIMARY KEY, schema_version INTEGER NOT NULL,"
                "source TEXT NOT NULL, original TEXT NOT NULL,"
                "translated TEXT NOT NULL, created_unix INTEGER NOT NULL)")
            self.db.commit()
        except (OSError,sqlite3.Error) as exc:
            self.db.close()
            raise RuntimeError("IA_SIGLUS_CACHE_SQLITE_SCHEMA_FAIL") from exc
    def get(self,key,lang,text):
        with self.lock:
            row=self.db.execute(
                "SELECT translated FROM translations WHERE key_sha256=? "
                "AND schema_version=? AND source=? AND original=?",
                (key,CACHE_SCHEMA,lang,text)).fetchone()
        return row[0] if row and not native_quality_reason(lang,text,row[0]) else None
    def put(self,key,lang,text,output):
        if native_quality_reason(lang,text,output):
            return False
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO translations "
                "(key_sha256,schema_version,source,original,translated,created_unix) "
                "VALUES (?,?,?,?,?,?)",
                (key,CACHE_SCHEMA,lang,text,output,int(time.time())))
            self.db.commit()
        return True
    def close(self):
        with self.lock:self.db.close()


# Siglus is a whole-game workflow: the 100,000-character guard is per extracted
# DAT string, never for the game. Each string is split at sentence/word
# boundaries into small independent OPUS inputs and cached individually.
SIGLUS_MAX_TEXT=100000
SIGLUS_CHUNK_CHARS=160
SIGLUS_CACHE_SCHEMA='siglus-v1'
# Exact Spanish choices confirmed by the user's in-game screenshot. Keep these
# deterministic so the first rendered selection never depends on model drift.
_SIGLUS_FIXED_EN_UI_TRANSLATIONS = {
    "Use something she likes": "Usa algo que le guste",
    "Use something she dislikes": "Usa algo que no le guste",
    "Volume": "Volumen",
    "Character-specific voices": "Voces específicas por personaje",
    "Only a specific portion of Kotarou voiced lines will be played back.": "Solo se reproducirá una parte específica de las líneas de voz de Kotarou.",
    "BGM volume is lowered during voice playback": "El volumen de la música se reduce durante la reproducción de voces.",
    "Voice speed": "Velocidad de voz",
    "Enable voice speed adjustment": "Activar el ajuste de velocidad de voz",
    "Voice playback speed can be increased from 1x to 3x.": "La velocidad de reproducción de voz puede aumentarse de 1x a 3x.",
    "Playback settings": "Ajustes de reproducción",
    "The voice continues playing when advancing to the next line.": "La voz continúa reproduciéndose al avanzar a la siguiente línea.",
    "I could hold a conversation with anyone.": "Podía conversar con cualquiera.",
    "Absolutely anyone.": "Absolutamente con cualquiera.",
    "I could hold a conversation with anyone.\\nAbsolutely anyone.": "Podía conversar con cualquiera.\\nAbsolutamente con cualquiera.",
    "Config": "Ajustes",
    "Reset settings": "Restablecer ajustes",
    "Sample text display": "Vista previa del texto",
    "Text speed": "Velocidad del texto",
    "Window background": "Fondo de la ventana",
    "Auto mode settings": "Ajustes del modo automático",
    "Use auto mode": "Usar modo automático",
    "No wait": "Sin espera",
    "Font settings": "Ajustes de fuente",
    "System": "Sistema",
    "Text": "Texto",
    "Sound": "Sonido",
    "Invert movement direction": "Invertir la dirección del movimiento",
    "Enable/disable scroll inertia": "Activar/desactivar la inercia del desplazamiento",
    "Enable/disable scroll inertia.": "Activar/desactivar la inercia del desplazamiento.",
    "Controls": "Controles",
    "Move map": "Mover el mapa",
    "Location": "Ubicación",
    "Events": "Eventos",
    "SCALE": "ESCALA",
    "Scale": "Escala",
    "Change map display size": "Cambiar el tamaño de visualización del mapa",
    "FLICK": "INERCIA",
    "Flick": "Inercia",
    "Toggle scroll inertia when dragging the map": "Activar o desactivar la inercia al arrastrar el mapa",
    "ARROW": "FLECHAS",
    "Arrow": "Flechas",
    "Toggle the onscreen movement arrows on and off": "Mostrar u ocultar las flechas de movimiento en pantalla",
    "KEY": "TECLAS",
    "Key": "Teclas",
    "Invert the directional buttons' movement direction": "Invertir la dirección de movimiento de los botones direccionales",
    "AUTOSKIP": "AVANCE AUTOMÁTICO",
    "Autoskip": "Avance automático",
    "Automatically advance to the next important destination in the story": "Avanzar automáticamente al siguiente destino importante de la historia",
    "HELP": "AYUDA",
    "Help": "Ayuda",
    "Enables skipping while the message skip feature is turned on": "Permite saltar mientras la función de omitir mensajes está activada",
    "Dragging the map on the phone screen will move it around.": "Arrastrar el mapa por la pantalla del teléfono lo moverá.",
    "Click on the icon in the destination.": "Pulsa el icono del destino.",
    "(more detailed instructions can be found by pressing the HELP button on the phone's screen)": "(puedes consultar instrucciones más detalladas pulsando el botón AYUDA en la pantalla del teléfono)",
    "Dragging the map on the phone screen will move it around.\nClick on the icon in the destination.\n(more detailed instructions can be found by pressing the HELP button on the phone's screen)": "Arrastrar el mapa por la pantalla del teléfono lo moverá.\nPulsa el icono del destino.\n(puedes consultar instrucciones más detalladas pulsando el botón AYUDA en la pantalla del teléfono)",
    "Drag the map on the screen, click the onscreen arrows, or use the directional buttons to move the map around": "Arrastra el mapa por la pantalla, pulsa las flechas en pantalla o usa los botones direccionales para moverlo",
    "Icons might appear whenever you pass over certain areas; clicking on the icon will trigger an event": "Pueden aparecer iconos al pasar por ciertas zonas; al pulsar uno se activará un evento",
    "Click on the icons to choose your destination": "Pulsa los iconos para elegir tu destino",
    "Back": "Volver",
    "Log": "Registro",
    "Voice": "Voz",
    "V.Spd": "Velocidad",
    "Auto": "Automático",
    "Skip": "Saltar",
    "A.Skip": "Salto auto.",
    "Close": "Cerrar",
    "Q.Save": "Guard. ráp.",
    "Q.Load": "Carg. ráp.",
    "Save": "Guardar",
    "Load": "Cargar",
    "Title": "Título",
    "Quit": "Salir",
    "Memories": "Recuerdos",
    "Config": "Configuración",
    "I thought my pockets were full of happiness,": "Pensé que mis bolsillos estaban llenos de felicidad,",
    "but it turned out they were empty.": "pero resultó que estaban vacíos.",
    "I thought my pockets were full of happiness, but it turned out they were empty.": "Pensé que mis bolsillos estaban llenos de felicidad, pero resultó que estaban vacíos.",
    "I thought my pockets were full of happiness,\nbut it turned out they were empty.": "Pensé que mis bolsillos estaban llenos de felicidad,\npero resultó que estaban vacíos.",
    "That only made sense; I made no effort": "Eso tenía sentido; no hice ningún esfuerzo",
    "to fill them with anything.": "por llenarlos con nada.",
    "That only made sense; I made no effort to fill them with anything.": "Eso tenía sentido; no hice ningún esfuerzo por llenarlos con nada.",
    "That only made sense; I made no effort\nto fill them with anything.": "Eso tenía sentido; no hice ningún esfuerzo\npor llenarlos con nada.",
}
_SIGLUS_PLACEHOLDER_RE=re.compile(
    r"\r\n|\r|\n|\t|\\\\[A-Za-z]+(?:\[[^\]\r\n]*\])?|\\[A-Za-z]+(?:\[[^\]\r\n]*\])?|"
    r"\\.|%[0-9]*\$?[+#0\- ]*(?:[0-9]+)?(?:\.[0-9]+)?[hlLzjt]*[diuoxXfFeEgGaAcspn%]|"
    r"[\"“”«»「」『』]|\{[^{}\r\n]{1,80}\}|<[^<>\r\n]{1,80}>"
)
_SIGLUS_QUOTE_RE=re.compile(r"[\"“”«»「」『』]")
_SIGLUS_KANA_RE=re.compile(r"[\u3040-\u30ff\uff66-\uff9f]")
_SIGLUS_HAN_RE=re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_SIGLUS_LATIN_RE=re.compile(r"[A-Za-z]")
_SIGLUS_SENTENCE_BOUNDARY_RE=re.compile(r"[。！？.!?]+[」』】）\]\)]*")
_SIGLUS_WHITESPACE_RE=re.compile(r"[ \t\r\n]+")


def _protect_siglus_placeholders(text):
    if "ZXQPH" in text:
        raise ValueError("IA_SIGLUS_PLACEHOLDER_COLLISION")
    placeholders=[]
    def replace(match):
        token=f"ZXQPH{len(placeholders):04d}XQZ"
        placeholders.append((token,match.group(0)))
        return token
    return _SIGLUS_PLACEHOLDER_RE.sub(replace,text),placeholders


def _restore_siglus_placeholders(text,placeholders):
    for token,_ in placeholders:
        if text.count(token)!=1:
            raise ValueError("IA_SIGLUS_PLACEHOLDER_MISMATCH")
    for token,value in placeholders:
        text=text.replace(token,value)
    return text


def _siglus_language(text):
    visible=_SIGLUS_PLACEHOLDER_RE.sub("",text)
    if _SIGLUS_KANA_RE.search(visible):
        return "ja"
    han=len(_SIGLUS_HAN_RE.findall(visible))
    latin=len(_SIGLUS_LATIN_RE.findall(visible))
    if han and (not latin or han>=latin):
        return "ja"
    if latin:
        return "en"
    return None


def _split_siglus_placeholders(text):
    """Keep engine control tokens out of OPUS input and reinsert them verbatim."""
    parts=[]
    start=0
    for match in _SIGLUS_PLACEHOLDER_RE.finditer(text):
        if match.start()>start:
            parts.append((False,text[start:match.start()]))
        parts.append((True,match.group(0)))
        start=match.end()
    if start<len(text):
        parts.append((False,text[start:]))
    return parts or [(False,text)]


def _split_siglus_long_piece(text,limit):
    chunks=[]
    start=0
    while start<len(text):
        if len(text)-start<=limit:
            chunks.append((text[start:],""))
            break
        ceiling=start+limit
        floor=start+max(1,limit//2)
        whitespace=None
        for match in _SIGLUS_WHITESPACE_RE.finditer(text,floor,ceiling):
            whitespace=match
        if whitespace is not None:
            cut=whitespace.start()
            glue=whitespace.group(0)
        else:
            cut=ceiling
            glue=""
        for match in _SIGLUS_PLACEHOLDER_RE.finditer(
            text,start,min(len(text),ceiling+128)
        ):
            if match.start()<cut<match.end():
                if match.start()>start:
                    cut=match.start()
                    glue=""
                else:
                    cut=match.end()
                    glue=""
                break
        if cut<=start:
            cut=ceiling
            glue=""
        chunks.append((text[start:cut],glue))
        start=cut+len(glue)
    return chunks


def _split_siglus_language_runs(text):
    """Separate Japanese and English runs at whitespace without losing it."""
    pieces=[]
    current=""
    current_lang=None
    pending=""
    for token in re.split(r"([ \t\r\n]+)",text):
        if not token:
            continue
        if token.isspace():
            pending=token
            continue
        lang=_siglus_language(token)
        if current and current_lang is not None and lang is not None and lang!=current_lang:
            pieces.append((current,pending))
            current=token
            current_lang=lang
        else:
            if current:
                current+=pending
            current+=token
            if current_lang is None and lang is not None:
                current_lang=lang
            elif lang is not None and current_lang is not None and lang!=current_lang:
                current_lang=_siglus_language(current)
        pending=""
    if current:
        pieces.append((current,pending))
    elif pieces and pending:
        previous,glue=pieces[-1]
        pieces[-1]=(previous,glue+pending)
    return pieces


def _split_siglus_text(text,limit=SIGLUS_CHUNK_CHARS):
    if not text:
        return []
    units=[]
    start=0
    atomic_spans=list(_SIGLUS_PLACEHOLDER_RE.finditer(text))
    for match in _SIGLUS_SENTENCE_BOUNDARY_RE.finditer(text):
        if any(span.start() <= match.start() < span.end() for span in atomic_spans):
            continue
        end=match.end()
        whitespace=_SIGLUS_WHITESPACE_RE.match(text,end)
        glue=whitespace.group(0) if whitespace else ""
        units.append((text[start:end],glue))
        start=end+len(glue)
    if start<len(text):
        units.append((text[start:],""))
    if not units:
        return [(text,"")]
    expanded=[]
    for unit,glue in units:
        pieces=_split_siglus_language_runs(unit)
        if pieces:
            last,last_glue=pieces[-1]
            pieces[-1]=(last,last_glue+glue)
            expanded.extend(pieces)
        else:
            expanded.append((unit,glue))
    units=expanded

    chunks=[]
    group=""
    group_lang=None
    group_glue=""
    for unit,glue in units:
        if len(unit)>limit:
            if group:
                chunks.append((group,group_glue))
                group=""
                group_glue=""
                group_lang=None
            long_chunks=_split_siglus_long_piece(unit,limit)
            for index,(piece,piece_glue) in enumerate(long_chunks):
                if index==len(long_chunks)-1:
                    piece_glue+=glue
                chunks.append((piece,piece_glue))
            continue
        lang=_siglus_language(unit)
        if not group:
            group=unit
            group_lang=lang
            group_glue=glue
        elif lang==group_lang and len(group)+len(group_glue)+len(unit)<=limit:
            group=group+group_glue+unit
            group_glue=glue
        else:
            chunks.append((group,group_glue))
            group=unit
            group_lang=lang
            group_glue=glue
    if group:
        chunks.append((group,group_glue))
    return chunks

def _siglus_safe_trace(error):
    """Expose only exception class, function names and line numbers."""
    exception_name=type(error).__name__.upper()
    if not re.fullmatch(r"[A-Z0-9_]{1,32}",exception_name):
        exception_name="UNKNOWN"
    frames=[]
    current=error.__traceback__
    while current is not None:
        name=current.tb_frame.f_code.co_name.upper()
        if re.fullmatch(r"[A-Z0-9_]{1,48}",name):
            frames.append(f"{name}_L{current.tb_lineno}")
        current=current.tb_next
    if not frames:
        frames=["NO_FRAME"]
    return "IA_SIGLUS_TRACE_"+exception_name+"_"+"_".join(frames[-6:])


def _siglus_exception_code(stage,error):
    """Return a safe diagnostic category without logging paths or dialogue."""
    name=type(error).__name__.upper()
    if not re.fullmatch(r"[A-Z0-9_]{1,32}",name):
        name="UNKNOWN"
    raw=str(error).lower()
    if any(term in raw for term in ("out of memory","bad_alloc","allocation","alloc")):
        detail="MEMORY"
    elif any(term in raw for term in ("vocabulary","vocab")):
        detail="VOCABULARY"
    elif any(term in raw for term in ("sentencepiece","tokenizer","token")):
        detail="TOKENIZER"
    elif any(term in raw for term in ("dll","shared library","library")):
        detail="NATIVE_LIBRARY"
    elif any(term in raw for term in ("compute type","device","cpu feature")):
        detail="DEVICE"
    elif any(term in raw for term in ("openmp","thread","parallel")):
        detail="THREADING"
    elif any(term in raw for term in ("model","archive","binary")):
        detail="MODEL"
    elif any(term in raw for term in ("file","path","directory","open")):
        detail="FILE_IO"
    else:
        detail="UNCLASSIFIED"
    return f"IA_SIGLUS_{stage}_{detail}_{name}"


def _siglus_decode_protocol_line(raw_line):
    """Decode worker IPC as UTF-8 bytes, independent of Windows console code pages."""
    if isinstance(raw_line,bytes):
        try:
            return raw_line.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("IA_SIGLUS_PROTOCOLO_UTF8_INVALIDO") from None
    return raw_line


def _siglus_encode_protocol_response(results):
    """Serialize one response as UTF-8 bytes for the parent process."""
    return (json.dumps({"results":results},ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8")


def translate_siglus_batch(neural,memory,items):
    if not isinstance(items,list) or not 1<=len(items)<=6:
        raise ValueError("IA_SIGLUS_BATCH_INVALIDO")
    normalized=[]
    seen_ids=set()
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get("id"),int):
            raise ValueError("IA_SIGLUS_ITEM_INVALIDO")
        ident=item["id"]
        text=item.get("text")
        if ident in seen_ids or not isinstance(text,str) or not 0<len(text)<=SIGLUS_MAX_TEXT:
            raise ValueError("IA_SIGLUS_TEXTO_INVALIDO")
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("IA_SIGLUS_TEXTO_UNICODE_INVALIDO") from None
        seen_ids.add(ident)
        normalized.append((ident,text))

    segments_by_id={}
    pending_by_lang={"ja":[],"en":[]}
    pending_lookup={}

    for ident,source in normalized:
        # UI labels can arrive padded by the native renderer. Match the
        # screenshot-confirmed base string while preserving exact outer
        # whitespace in the cached replacement.
        left = len(source) - len(source.lstrip())
        right = len(source.rstrip())
        fixed_core = source[left:right]
        fixed_translation = _SIGLUS_FIXED_EN_UI_TRANSLATIONS.get(fixed_core)
        if fixed_translation is not None:
            fixed_translation = source[:left] + fixed_translation + source[right:]
            fixed_key = hashlib.sha256(
                (SIGLUS_CACHE_SCHEMA + "\0" + "en" + "\0" + source).encode("utf-8")
            ).hexdigest()
            if memory.put(fixed_key, "en", source, fixed_translation):
                segments_by_id[ident] = [{"translated": fixed_translation, "glue": ""}]
            else:
                segments_by_id[ident] = [{"piece": {"error": "IA_SIGLUS_CACHE_RECHAZADA"}}]
            continue
        segments=[]
        for chunk,glue in _split_siglus_text(source):
            for is_placeholder,run in _split_siglus_placeholders(chunk):
                if is_placeholder:
                    segments.append({"translated":run,"glue":""})
                    continue
                lang=_siglus_language(run)
                if lang is None:
                    segments.append({"translated":run,"glue":""})
                    continue
                key=hashlib.sha256((SIGLUS_CACHE_SCHEMA+"\0"+lang+"\0"+run).encode("utf-8")).hexdigest()
                cached=memory.get(key,lang,run)
                if cached is not None:
                    segments.append({"translated":cached,"glue":""})
                    continue
                lookup=(lang,key)
                piece=pending_lookup.get(lookup)
                if piece is None:
                    piece={
                        "key":key,
                        "lang":lang,
                        "source":run,
                        "translated":None,
                        "error":None,
                    }
                    pending_lookup[lookup]=piece
                    pending_by_lang[lang].append(piece)
                segments.append({"piece":piece,"glue":""})
            if segments:
                segments[-1]["glue"]+=glue
        segments_by_id[ident]=segments

    # CT2's native batch contract is six items. A long DAT string may create
    # many chunks; stream them in bounded batches without a game-wide cap.
    # Format variables, escape sequences and markup never enter the neural model.
    for lang,pieces in pending_by_lang.items():
        for offset in range(0,len(pieces),6):
            batch=pieces[offset:offset+6]
            try:
                generated=neural.translate_many(lang,[piece["source"] for piece in batch])
            except Exception as exc:
                if getattr(neural,"siglus_diagnostics",False) and not str(exc).startswith("IA_SIGLUS_"):
                    raise RuntimeError(_siglus_exception_code("PIPELINE",exc)) from None
                raise
            if len(generated)!=len(batch):
                raise RuntimeError("IA_SIGLUS_BATCH_RESPUESTA_INVALIDA")
            for piece,candidate in zip(batch,generated):
                if candidate is None:
                    piece["error"]="IA_QUALITY_ALL_CANDIDATES_REJECTED"
                    continue
                translated=candidate
                reason=native_quality_reason(lang,piece["source"],translated)
                if reason:
                    piece["error"]=reason
                    continue
                if not memory.put(piece["key"],lang,piece["source"],translated):
                    piece["error"]="IA_SIGLUS_CACHE_RECHAZADA"
                    continue
                piece["translated"]=translated

    output=[]
    for ident,_ in normalized:
        segments=segments_by_id.get(ident,[])
        failed=next((segment["piece"]["error"] for segment in segments
                     if "piece" in segment and segment["piece"]["error"]),None)
        if failed:
            output.append({"id":ident,"error":failed})
            continue
        translated="".join(
            (segment["piece"]["translated"] if "piece" in segment else segment["translated"])
            +segment["glue"]
            for segment in segments
        )
        if not translated:
            output.append({"id":ident,"error":"IA_SIGLUS_SIN_RESULTADO"})
        else:
            original = next(source for item_id, source in normalized if item_id == ident)
            language = _siglus_language(original)
            if language and native_quality_reason(language, original, translated) is None:
                live_key = hashlib.sha256(
                    (SIGLUS_CACHE_SCHEMA + "\\0live-full\\0" + language + "\\0" + original).encode("utf-8")
                ).hexdigest()
                memory.put(live_key, language, original, translated)
            output.append({"id":ident,"translated":translated})
    return output

def _run_siglus_batch(cache_root,engine):
    if cache_root.is_symlink() or not cache_root.is_dir():
        raise ValueError("IA_SIGLUS_CACHE_ROOT_INVALIDO")
    os.environ.setdefault("OMP_WAIT_POLICY","PASSIVE")
    threads=min(2,max(1,(os.cpu_count() or 2)//2))
    try:
        neural=NeuralOPUS(engine,pilot_threads=threads)
        neural.siglus_diagnostics=True
    except Exception as exc:
        sys.stderr.write("IA_SIGLUS_NEURAL_INIT_"+safe_startup_code(exc)+"\n")
        sys.stderr.flush()
        raise
    try:
        memory=TranslationMemory(cache_root,"SiglusBeta")
    except Exception as exc:
        errno=getattr(exc,"errno",None)
        winerror=getattr(exc,"winerror",None)
        detail=f"IA_SIGLUS_CACHE_INIT_{safe_startup_code(exc)}_TYPE_{type(exc).__name__}"
        if errno is not None:
            detail+=f"_ERRNO_{errno}"
        if winerror is not None:
            detail+=f"_WINERROR_{winerror}"
        sys.stderr.write(detail+"\n")
        sys.stderr.flush()
        raise
    try:
        # A frozen Windows executable may inherit an ANSI console encoding.
        # Read and write the protocol through binary streams so Japanese text
        # always crosses the process boundary as strict UTF-8.
        input_stream=getattr(sys.stdin,"buffer",sys.stdin)
        output_stream=getattr(sys.stdout,"buffer",None)
        for raw_line in input_stream:
            line=_siglus_decode_protocol_line(raw_line)
            if not line.strip():
                continue
            request=json.loads(line)
            if not isinstance(request,dict) or set(request)!={"items"}:
                raise ValueError("IA_SIGLUS_PROTOCOLO_INVALIDO")
            try:
                result=translate_siglus_batch(neural,memory,request["items"])
            except Exception as exc:
                # Only safe codes and frame locations leave this worker.
                detail="IA_SIGLUS_BATCH_"+safe_startup_code(exc)+"_"+_siglus_safe_trace(exc)
                sys.stderr.write(detail+"\n")
                sys.stderr.flush()
                raise
            payload=_siglus_encode_protocol_response(result)
            if output_stream is None:
                sys.stdout.write(payload.decode("utf-8"))
                sys.stdout.flush()
            else:
                output_stream.write(payload)
                output_stream.flush()
    finally:
        memory.close()


def _run_siglus_live(pipe_name, cache_root, live_root, nonce, engine,
                     game_engine, cli):
    if (os.name != "nt" or not isinstance(pipe_name, str) or
        not pipe_name.startswith("\\\\.\\pipe\\") or
        not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce)):
        raise ValueError("IA_SIGLUS_LIVE_ARGUMENTOS_INVALIDOS")
    if (cache_root.is_symlink() or not cache_root.is_dir() or
        live_root.is_symlink() or not live_root.is_dir()):
        raise ValueError("IA_SIGLUS_LIVE_ROOT_INVALIDO")
    if (not isinstance(game_engine, Path) or game_engine.is_symlink() or
        not game_engine.is_file() or
        not game_engine.name.lower().startswith("siglusengine") or
        game_engine.suffix.lower() != ".exe" or
        not isinstance(cli, Path) or cli.is_symlink() or
        not cli.is_file() or cli.name.lower() != "siglus-ssu.exe"):
        raise ValueError("IA_SIGLUS_LIVE_PREWARM_ARGUMENTOS_INVALIDOS")
    threads = min(2, max(1, (os.cpu_count() or 2) // 2))
    from siglus_live_runtime import run_siglus_live
    run_siglus_live(
        pipe_name=pipe_name,
        cache_root=cache_root,
        live_root=live_root,
        nonce=nonce,
        engine=engine,
        game_engine=game_engine,
        cli=cli,
        ui_seed_texts=tuple(_SIGLUS_FIXED_EN_UI_TRANSLATIONS),
        neural_factory=lambda folder: NeuralOPUS(folder, pilot_threads=threads),
        memory_factory=lambda root: TranslationMemory(root, "SiglusBeta"),
        translate_batch=translate_siglus_batch,
        quality=native_quality_reason,
    )


def decoding_budget(language: str, source_tokens: int) -> int:
    if language == "en":
        return min(144, max(32, source_tokens*3+16))
    return min(300, max(48, source_tokens*3+24))

def manual_source_eos(config, tokenizer):
    """Respect CT2's source boundary contract, independently for each model.

    Converted HF Marian models expect the caller to add the source EOS.
    Native Marian conversions may already add it within CT2. The packaged
    EN model has add_source_eos=false, while JA has true. Never add twice.
    """
    automatic=config.get("add_source_eos")
    if automatic is True:
        return None
    if automatic is not False:
        raise RuntimeError("IA_MODELO_CONFIG_EOS_INVALIDA")
    token=config.get("eos_token")
    if (not isinstance(token,str) or not token or tokenizer.eos_id()<0
            or tokenizer.id_to_piece(tokenizer.eos_id())!=token):
        raise RuntimeError("IA_MODELO_TOKEN_EOS_INVALIDO")
    return token

def encode_source(tokenizer, text, eos=None):
    tokens=list(tokenizer.encode(text,out_type=str))
    if tokens and eos is not None and tokens[-1]!=eos:
        tokens.append(eos)
    return tokens

class NeuralOPUS:
    def __init__(self, engine: Path, *, pilot_threads=None):
        try:
            import ctranslate2
            import sentencepiece as spm
        except ImportError as exc:
            raise RuntimeError("IA_DEPENDENCIAS_MODELO_FALTANTES") from exc
        self.ct2 = ctranslate2
        # The offline copy runs on its own worker. Keep its native memory
        # and CPU budget conservative; live RPG/WEB behavior is unchanged.
        self.pilot_threads = pilot_threads
        self.models = {}
        self.roots = {}
        self.source_end_tokens = {}
        self.lock = threading.RLock()
        for lang, name in MODELS.items():
            root = engine / "models" / name
            for filename in ("model.bin", "config.json", "source.spm", "target.spm"):
                if not (root / filename).is_file():
                    raise RuntimeError("IA_MODELO_INCOMPLETO")
            # Reading with Python's Windows Unicode path handling avoids
            # passing Japanese game directories to SentencePiece's C++ loader.
            source = spm.SentencePieceProcessor(model_proto=(root / "source.spm").read_bytes())
            target = spm.SentencePieceProcessor(model_proto=(root / "target.spm").read_bytes())
            config=json.loads((root / "config.json").read_text(encoding="utf-8"))
            self.source_end_tokens[lang]=manual_source_eos(config,source)
            self.roots[lang] = root
            self.models[lang] = (None, source, target)

    def _ready(self, lang):
        model, source, target = self.models[lang]
        if model is None:
            root = self.roots[lang]
            content = {}
            for name in (
                "model.bin", "config.json", "shared_vocabulary.json",
                "source_vocabulary.json", "target_vocabulary.json",
                "vocabulary.json",
            ):
                file = root / name
                if file.is_file():
                    # Python reads Unicode paths; CT2 v4.6 loads only bytes
                    # using its documented files= API and ASCII identifier.
                    content[name] = file.read_bytes()
            if "model.bin" not in content or "config.json" not in content:
                raise RuntimeError("IA_MODELO_INCOMPLETO")
            options = {"device":"cpu","compute_type":"int8","inter_threads":1,"files":content}
            threads=getattr(self,"pilot_threads",None)
            if threads is not None:options["intra_threads"]=threads
            try:
                model = self.ct2.Translator("IA_OPUS_" + lang, **options)
            except Exception as exc:
                if getattr(self,"siglus_diagnostics",False):
                    raise RuntimeError(_siglus_exception_code("MODEL_LOAD",exc)) from None
                raise
            self.models[lang] = (model, source, target)
        return self.models[lang]

    def release_pilot_language(self,lang):
        """Release an offline-only native translator between languages."""
        if getattr(self,"pilot_threads",None) is None:return
        with self.lock:
            _,source,target=self.models[lang]
            self.models[lang]=(None,source,target)
        # Drop the final local reference before loading another model.
        del _
        import gc
        gc.collect()

    def check_all(self):
        with self.lock:
            for lang in MODELS:
                self._ready(lang)

    def check_inference(self):
        # This is a genuine neural preflight on neutral test phrases.
        # It runs in --check-models, before the installer is packaged,
        # without reading or seeding any user translation memory.
        samples={"ja":("おはようございます。",r"\b(buenos|buen|días|día|hola)\b"),
                 "en":("Thank you for your help.",r"\b(gracias|agradezco|agradecemos|ayuda|asistencia)\b")}
        for lang,(text,expected) in samples.items():
            result=self.translate(lang,text)
            if native_quality_reason(lang,text,result) or not re.search(expected,result,re.I):
                raise RuntimeError("IA_QUALITY_PREFLIGHT_"+lang.upper())


    def translate_many(self, lang: str, texts: list[str]) -> list[str | None]:
        if not texts or len(texts)>6:
            raise ValueError("IA_LOTE_INVALIDO")
        with self.lock:
            model, source, target = self._ready(lang)
            eos=self.source_end_tokens[lang]
            try:
                encoded=[encode_source(source,text,eos) for text in texts]
            except Exception as exc:
                if getattr(self,"siglus_diagnostics",False):
                    raise RuntimeError(_siglus_exception_code("TOKENIZE",exc)) from None
                raise
            if any(not tokens for tokens in encoded):
                raise ValueError("IA_TEXTO_VACIO")
            # Use genuine CT2 batching, preserving the N-best quality
            # checks for each individual source. Never concatenate unrelated
            # dialogue into one model input or one cache key.
            kwargs={"beam_size":4,"num_hypotheses":3,
                    "repetition_penalty":1.12,"no_repeat_ngram_size":3,
                    "max_decoding_length":max(decoding_budget(lang,len(t)) for t in encoded),
                    "batch_type":"tokens","max_batch_size":512}
            try:
                results=model.translate_batch(encoded,**kwargs)
            except Exception as exc:
                if getattr(self,"siglus_diagnostics",False):
                    raise RuntimeError(_siglus_exception_code("INFERENCE",exc)) from None
                raise
            if len(results)!=len(texts):
                raise RuntimeError("IA_LOTE_RESPUESTA_INVALIDA")
            def choose(original,result):
                for hypothesis in result.hypotheses:
                    try:
                        output=unicodedata.normalize("NFC",target.decode(hypothesis)).strip()
                    except Exception as exc:
                        if getattr(self,"siglus_diagnostics",False):
                            raise RuntimeError(_siglus_exception_code("DECODE",exc)) from None
                        raise
                    output=recover_numeric_surface(lang,original,output)
                    if native_quality_reason(lang,original,output) is None:
                        return output
                return None
            answers=[choose(original,result) for original,result in zip(texts,results)]
            # Only failed segments receive a second pass. Accepted
            # results, model files and the usual fast path stay unchanged.
            rejected=[i for i,answer in enumerate(answers) if answer is None]
            if rejected:
                retry_tokens=[encoded[i] for i in rejected]
                retry=dict(kwargs,beam_size=6,num_hypotheses=5,disable_unk=True,
                           repetition_penalty=1.05,
                           max_decoding_length=max(decoding_budget(lang,len(t)) for t in retry_tokens))
                try:
                    alternative=model.translate_batch(retry_tokens,**retry)
                    if len(alternative)==len(rejected):
                        for i,result in zip(rejected,alternative):
                            answers[i]=choose(texts[i],result)
                except (RuntimeError,ValueError):
                    # Keep the first-pass successes even if recovery fails.
                    pass
            # On rejected Japanese text only, retry with ASCII digits and
            # then independent, complete sentences. No new marker is sent
            # to OPUS. Every segment and the reconstructed text must pass QA.
            if lang=="ja":
                for i,answer in enumerate(answers):
                    if answer is not None:
                        continue
                    original=texts[i]
                    normalized=normalize_ja_digits(original)
                    if normalized!=original:
                        tokens=encode_source(source,normalized,eos)
                        if tokens:
                            try:
                                retry=dict(kwargs,beam_size=5,num_hypotheses=5,disable_unk=True,
                                           max_decoding_length=decoding_budget(lang,len(tokens)))
                                candidates=model.translate_batch([tokens],**retry)
                                if len(candidates)==1:
                                    answers[i]=choose(original,candidates[0])
                            except (RuntimeError,ValueError,TypeError):
                                pass
                    if answers[i] is not None:
                        continue
                    if len(original)>240 or re.search(r"[\r\n\\\x1b<>{}\[\]]",original):
                        continue
                    pieces=[p.strip() for p in re.findall(r"[^。！？!?]+[。！？!?]*",original) if p.strip()]
                    if not 2<=len(pieces)<=4 or not all(re.search(r"[ぁ-ゖァ-ヶ\u3400-\u9fff]",p) for p in pieces):
                        continue
                    if "".join(pieces).replace(" ","")!=original.replace(" ",""):
                        continue
                    tokens=[encode_source(source,normalize_ja_digits(p),eos) for p in pieces]
                    if any(not t for t in tokens):
                        continue
                    try:
                        retry=dict(kwargs,beam_size=4,num_hypotheses=4,disable_unk=True,
                                   max_decoding_length=max(decoding_budget(lang,len(t)) for t in tokens))
                        candidates=model.translate_batch(tokens,**retry)
                        if len(candidates)!=len(pieces):
                            continue
                        parts=[choose(p,c) for p,c in zip(pieces,candidates)]
                        if all(p is not None for p in parts):
                            combined=" ".join(parts)
                            if native_quality_reason(lang,original,combined) is None:
                                answers[i]=combined
                    except (RuntimeError,ValueError,TypeError):
                        pass
            # A beam can repeat despite the ordinary N-best search. For
            # rejected English only, try short per-sentence decoding with
            # independent budgets. A fallback must pass the same QA; never
            # accept corrupted or excessively long output just to pass CI.
            if lang=="en":
                for i,answer in enumerate(answers):
                    if answer is not None:
                        continue
                    limit=max(12,min(96,len(encoded[i])*2+8))
                    for beam in (1,3):
                        options=dict(kwargs,beam_size=beam,num_hypotheses=beam,
                                     repetition_penalty=1.2,no_repeat_ngram_size=2,
                                     disable_unk=True,max_decoding_length=limit)
                        try:
                            candidates=model.translate_batch([encoded[i]],**options)
                            if len(candidates)==1:
                                answers[i]=choose(texts[i],candidates[0])
                        except (RuntimeError,ValueError,TypeError):
                            continue
                        if answers[i] is not None:
                            break
            return answers

    def translate(self,lang:str,text:str)->str:
        result=self.translate_many(lang,[text])[0]
        if result is None:
            raise RuntimeError("IA_QUALITY_ALL_CANDIDATES_REJECTED")
        return result

def por_compressed_database(content: Path) -> bool:
    """Same bounded native POR profile as the installer. No code execution.
    LZString's padded Base64 is a format marker, not standard decoded JSON;
    the native game loader owns decompression and the plugin reads text."""
    js=content/"js"
    data=content/"data"
    def ordinary(file):
        return file.is_file() and not file.is_symlink()
    try:
        for folder in (content,js,js/"plugins",data):
            if folder.is_symlink() or not folder.is_dir():
                return False
        for name in ("POR_DatabaseEncoder.js","lz-string.min.js"):
            if not ordinary(js/"plugins"/name):
                return False
        for name in ("System.jsono","Actors.jsono","CommonEvents.jsono","MapInfos.jsono"):
            file=data/name
            if not ordinary(file) or not 4<=file.stat().st_size<=2*1024*1024:
                return False
        registry=js/"plugins.js"
        if not ordinary(registry) or registry.stat().st_size>2*1024*1024:
            return False
        raw=registry.read_text(encoding="utf-8-sig")
        match=re.search(r"\bvar\s+\$plugins\s*=\s*(?=\[)",raw)
        if not match:
            return False
        entries,_=json.JSONDecoder().raw_decode(raw[match.end():])
        if not isinstance(entries,list) or len(entries)>500:
            return False
        names={entry.get("name") for entry in entries if isinstance(entry,dict)
               and isinstance(entry.get("name"),str) and entry.get("status") is True}
        if not {"POR_DatabaseEncoder","lz-string.min"}.issubset(names):
            return False
        marker=(data/"System.jsono").read_bytes()
        return len(marker)%4==0 and re.fullmatch(rb"[A-Za-z0-9+/]+={0,3}",marker) is not None
    except (OSError,ValueError,UnicodeError,TypeError,RecursionError):
        return False

def soldata_database(content:Path)->bool:
    """Recognize the observed MV layout; never interpret the opaque bytes."""
    js=content/"js"
    data=content/"data"
    try:
        for folder in (content,js,js/"plugins",data):
            if folder.is_symlink() or not folder.is_dir():
                return False
        for name in ("rpg_core.js","rpg_managers.js","rpg_objects.js","rpg_scenes.js","rpg_windows.js","plugins.js"):
            file=js/name
            if file.is_symlink() or not file.is_file() or not 0<file.stat().st_size<=8*1024*1024:
                return False
        for name in ("System","Actors","CommonEvents","MapInfos"):
            file=data/(name+".soldata")
            if file.is_symlink() or not file.is_file():
                return False
            size=file.stat().st_size
            if not 16<=size<=32*1024*1024 or size%16:
                return False
        return True
    except OSError:
        return False

def game_root(exe_root:Path)->tuple[Path,Path]:
    if exe_root.is_symlink():raise ValueError("IA_JUEGO_NO_VALIDO")
    root=exe_root.resolve(strict=True)
    if not root.is_dir():raise ValueError("IA_JUEGO_NO_VALIDO")
    def ordinary(f):
        return f.is_file() and not f.is_symlink()
    layouts=[]
    invalid_compressed=False
    for folder in (root/"www",root):
        js=folder/"js"
        mv=ordinary(js/"rpg_core.js")
        mz=ordinary(js/"rmmz_core.js")
        if mv and mz:raise ValueError("IA_RPG_RUTAS_AMBIGUAS")
        if not ordinary(js/"plugins.js"):continue
        plain=ordinary(folder/"data"/"System.json")
        if not plain:
            if mv:
                if not soldata_database(folder):continue
            elif mz:
                if not por_compressed_database(folder):
                    if (folder/"data"/"System.jsono").exists():invalid_compressed=True
                    continue
            else:continue
        if mz:
            if any(not ordinary(js/n) for n in ("rmmz_managers.js","rmmz_objects.js","rmmz_scenes.js","rmmz_windows.js")):
                raise ValueError("IA_RPG_RUTAS_AMBIGUAS")
            if any(d.is_symlink() for d in (folder,js,folder/"data")):
                raise ValueError("IA_RPG_RUTAS_AMBIGUAS")
        if mv or mz:layouts.append(folder)
    if len(layouts)!=1:
        if len(layouts)>1:raise ValueError("IA_RPG_RUTAS_AMBIGUAS")
        if invalid_compressed:raise ValueError("IA_RPG_MZ_COMPRIMIDO_NO_VALIDO")
        raise ValueError("IA_SOLAMENTE_RPG_MV_MZ")
    return root,layouts[0]

def vxace_game_root(exe_root:Path)->tuple[Path,Path]:
    """Validate a VX Ace root without executing the game or extracting its archive."""
    candidate=Path(exe_root)
    if candidate.is_symlink():
        raise ValueError("IA_VXACE_JUEGO_NO_VALIDO")
    root=candidate.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("IA_VXACE_JUEGO_NO_VALIDO")

    def ordinary(file,limit):
        if file.is_symlink() or not file.is_file():
            return False
        try:
            size=file.stat().st_size
        except OSError:
            return False
        return 0<size<=limit

    ini=root/"Game.ini"
    game_exe=root/"Game.exe"
    if not ordinary(ini,64*1024) or not ordinary(game_exe,64*1024*1024):
        raise ValueError("IA_VXACE_RUNTIME_NO_VERIFICADO")
    try:
        parser=configparser.ConfigParser(interpolation=None,strict=True)
        parser.optionxform=str.lower
        raw=ini.read_bytes()
        try:
            decoded=raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded=raw.decode("cp932",errors="replace")
        parser.read_string(decoded)
        sections=[name for name in parser.sections() if name.casefold()=="game"]
        if len(sections)!=1:
            raise ValueError("IA_VXACE_GAME_INI_INVALIDO")
        library=parser.get(sections[0],"Library",fallback="")
        scripts=parser.get(sections[0],"Scripts",fallback="Data\\Scripts.rvdata2")
    except (OSError,UnicodeError,configparser.Error) as exc:
        raise ValueError("IA_VXACE_GAME_INI_INVALIDO") from exc
    library=library.replace("\\","/").removeprefix("./")
    parts=library.split("/")
    if (len(parts) not in (1,2) or parts[-1].casefold() not in ("rgss300.dll","rgss301.dll")
            or (len(parts)==2 and parts[0].casefold()!="system")):
        raise ValueError("IA_VXACE_GAME_INI_INVALIDO")
    if len(parts)==2 and ((root/parts[0]).is_symlink() or not (root/parts[0]).is_dir()):
        raise ValueError("IA_VXACE_RUNTIME_NO_VERIFICADO")
    if not ordinary(root.joinpath(*parts),64*1024*1024):
        raise ValueError("IA_VXACE_RUNTIME_NO_VERIFICADO")
    for name in ("Game.rgssad","Game.rgss2a"):
        other=root/name
        if other.is_symlink() or other.exists():
            raise ValueError("IA_VXACE_ARCHIVO_DE_OTRO_MOTOR")
    normalized=scripts.replace("\\","/").removeprefix("./").casefold()
    if normalized!="data/scripts.rvdata2":
        raise ValueError("IA_VXACE_SCRIPTS_PATH_NO_ADMITIDO")

    archive=root/"Game.rgss3a"
    if archive.is_symlink() or archive.exists():
        if archive.is_symlink() or not ordinary(archive,VXACE_MAX_ARCHIVE_BYTES):
            raise ValueError("IA_VXACE_RGSS3A_INVALIDO")
        with archive.open("rb") as stream:
            header=stream.read(8)
        if header!=b"RGSSAD\x00\x03":
            raise ValueError("IA_VXACE_RGSS3A_INVALIDO")
        # The native archive helper performs the authoritative entry-table,
        # path and Scripts.rvdata2 validation before installation.
        return root,root

    data=root/"Data"
    if data.is_symlink() or not data.is_dir():
        raise ValueError("IA_VXACE_DATA_NO_DISPONIBLE")
    for name in ("Scripts.rvdata2","System.rvdata2","MapInfos.rvdata2"):
        file=data/name
        limit=512*1024*1024 if name=="Scripts.rvdata2" else 128*1024*1024
        if not ordinary(file,limit):
            raise ValueError("IA_VXACE_DATA_INCOMPLETA")
        with file.open("rb") as stream:
            if stream.read(2)!=b"\x04\x08":
                raise ValueError("IA_VXACE_MARSHAL_INVALIDO")
    return root,root


def rpgxp_game_root(exe_root:Path)->tuple[Path,Path]:
    """Explicit RGSS1 laboratory mode; no game code or Marshal objects executed."""
    invalid="IA_RPGXP_RECURSOS_NO_VERIFICADOS"
    candidate=Path(exe_root).absolute()
    for folder in (candidate,*candidate.parents):
        st=folder.lstat()
        if not stat.S_ISDIR(st.st_mode) or getattr(st,"st_file_attributes",0)&0x400:
            raise ValueError(invalid)
    root=candidate.resolve(strict=True)
    def pe32(file,dll):
        if not _ipc_regular(file,64*1024*1024):return False
        with file.open("rb") as f:
            dos=f.read(64)
            if len(dos)!=64 or dos[:2]!=b"MZ":return False
            offset=int.from_bytes(dos[60:64],"little")
            if not 64<=offset<=1024*1024:return False
            f.seek(offset);h=f.read(26)
        if len(h)!=26:return False
        flags=int.from_bytes(h[22:24],"little")
        return (h[:4]==b"PE\0\0" and h[4:6]==b"\x4c\x01"
                and h[24:26]==b"\x0b\x01"
                and int.from_bytes(h[20:22],"little")>=2
                and flags&2 and bool(flags&0x2000)==dll)
    ini=root/"Game.ini"
    if not _ipc_regular(ini,64*1024) or not pe32(root/"Game.exe",False):
        raise ValueError(invalid)
    raw=ini.read_bytes()
    if b"\0" in raw:raise ValueError(invalid)
    parser=configparser.ConfigParser(interpolation=None,strict=True)
    try:
        try:text=raw.decode("utf-8-sig")
        except UnicodeError:text=raw.decode("cp932",errors="strict")
        parser.read_string(text)
        sections=[s for s in parser.sections() if s.casefold()=="game"]
        if len(sections)!=1 or parser.defaults():raise ValueError(invalid)
        library=parser.get(sections[0],"Library",fallback="").replace("\\","/").removeprefix("./")
        scripts=parser.get(sections[0],"Scripts",fallback="").replace("\\","/").removeprefix("./")
    except (configparser.Error,UnicodeError) as exc:raise ValueError(invalid) from exc
    parts=library.split("/")
    if len(parts) not in (1,2) or (len(parts)==2 and parts[0].casefold()!="system"):
        raise ValueError(invalid)
    if not re.fullmatch(r"RGSS1[0-9]{2}[A-Z]?\.dll",parts[-1],re.I) or scripts.casefold()!="data/scripts.rxdata":
        raise ValueError(invalid)
    if len(parts)==2:_ipc_directory(root/parts[0],root)
    if not pe32(root.joinpath(*parts),True):raise ValueError(invalid)
    for name in ("Game.rgssad","Game.rgss2a","Game.rgss3a","js/rpg_core.js","js/rmmz_core.js",
                 "www/js/rpg_core.js","www/js/rmmz_core.js"):
        p=root/name
        if p.exists() or p.is_symlink():raise ValueError(invalid)
    data=_ipc_directory(root/"Data",root)
    for name in ("Scripts.rxdata","System.rxdata","MapInfos.rxdata"):
        file=data/name
        if not _ipc_regular(file,64*1024*1024):raise ValueError(invalid)
        with file.open("rb") as f:
            if f.read(2)!=b"\x04\x08":raise ValueError(invalid)
    return root,root


def verified_rpgxp_install(game,engine):
    root,_=rpgxp_game_root(game)
    folder=_ipc_directory(root/"IA Traductora",root)
    installed=_ipc_directory(folder/"install",root)
    journal=_ipc_directory(installed/"rpgxp",root)
    engine=Path(engine).absolute()
    expected=folder
    for part in (".local","Rpg","engine"):expected=_ipc_directory(expected/part,root)
    if engine!=expected:raise ValueError("IA_MOTOR_FUERA_DEL_JUEGO")
    def record(file,limit):
        if not _ipc_regular(file,limit):raise ValueError("IA_RPGXP_INSTALACION_NO_VERIFICADA")
        return json.loads(file.read_text("utf8"))
    owner=record(folder/"owner-v1.json",4096)
    r=record(journal/"receipt.json",8192)
    if (owner.get("schema")!="ia-traductora-owner-v1" or owner.get("product")!="SERVIDOR-IA-TRADUCTORA"
        or r.get("schema")!="ia-rpgxp-install-v1" or r.get("build")!="RPGXP-RGSS1-R43-LAB-2"
        or r.get("status")!="INSTALLED" or r.get("target_rel")!="Data/Scripts.rxdata"
        or owner.get("worker_sha256")!=r.get("worker_sha256")):
        raise ValueError("IA_RPGXP_INSTALACION_NO_VERIFICADA")
    _ipc_directory(engine/"rpgxp",root)
    for file,key,limit in ((root/"Data"/"Scripts.rxdata","after_sha256",64*1024*1024),
      (journal/"Scripts.original.rxdata","before_sha256",64*1024*1024),
      (engine/"rpgxp"/"IATraductoraXP.rb","plugin_sha256",1024*1024),
      (engine/"rpgxp-launcher.exe","launcher_sha256",128*1024*1024),
      (engine/"IATraductora.exe","worker_sha256",450*1024*1024)):
        want=r.get(key)
        if not isinstance(want,str) or not re.fullmatch(r"[0-9a-f]{64}",want) or not _ipc_regular(file,limit):
            raise ValueError("IA_RPGXP_INSTALACION_NO_VERIFICADA")
        with file.open("rb") as stream:
            actual=hashlib.file_digest(stream,"sha256").hexdigest()
        if actual!=want:raise ValueError("IA_RPGXP_INSTALACION_NO_VERIFICADA")


def verified_halva_runtime(game:Path, runtime:Path):
    # Only a declared, owned installation; the launcher may provide an
    # external temporary content directory. No scanning for unrelated caches.
    if game.is_symlink() or runtime.is_symlink():
        raise ValueError("IA_HALVA_RUTA_PERSISTENTE_NO_VERIFICADA")
    root=game.resolve(strict=True)
    _,content=game_root(runtime)
    if content!=runtime.resolve(strict=True):
        raise ValueError("IA_HALVA_RUTA_PERSISTENTE_NO_VERIFICADA")
    sidecar=root/"IA Traductora"
    receipt=sidecar/"install"/"halva"/"receipt.json"
    owner=sidecar/"owner-v1.json"
    packed=root/"GamePackages"/"EnginePackage.halva"
    def bounded(file,limit):
        if file.is_symlink() or not file.is_file() or not 0<file.stat().st_size<=limit:
            raise ValueError("IA_HALVA_INSTALACION_NO_VERIFICADA")
        return file.read_bytes()
    for folder in (sidecar,sidecar/"install",receipt.parent,root/"GamePackages"):
        if folder.is_symlink() or not folder.is_dir() or not folder.resolve().is_relative_to(root):
            raise ValueError("IA_HALVA_RUTA_PERSISTENTE_NO_VERIFICADA")
    bounded(root/"GameConfig.sbcf",1024*1024)
    r=json.loads(bounded(receipt,4096));o=json.loads(bounded(owner,2048))
    script=content/"js"/"plugins"/"IATraductora.js"
    if not script.resolve().is_relative_to(content):
        raise ValueError("IA_HALVA_RUTA_PERSISTENTE_NO_VERIFICADA")
    if r.get("schema")!="ia-traductora-halva-install-v1" or o.get("schema")!="ia-traductora-owner-v1" or \
       r.get("plugin_sha256")!=o.get("plugin_sha256") or \
       hashlib.sha256(bounded(script,1024*1024)).hexdigest()!=r.get("plugin_sha256") or \
       hashlib.sha256(bounded(packed,64*1024*1024)).hexdigest()!=r.get("after_sha256"):
        raise ValueError("IA_HALVA_INSTALACION_NO_VERIFICADA")
    return root,content

class Service:
    def __init__(self,game:Path,engine:Path,neural=None,*,halva_content=None,web_mode=False,rpgxp_mode=False):
        self.halva=halva_content is not None
        self.vxace=False
        self.rpgxp=rpgxp_mode
        self.web=web_mode
        # XP laboratory entry is deliberately not exposed through the
        # packaged CLI or the automatic worker launcher yet.
        if rpgxp_mode:
            if self.halva or web_mode:raise ValueError("IA_RPGXP_RECURSOS_NO_VERIFICADOS")
            self.game,self.content=rpgxp_game_root(game)
            expected=self.game
            for part in ("IA Traductora",".local","Rpg","engine"):
                expected=_ipc_directory(expected/part,self.game)
            if engine.absolute()!=expected:raise ValueError("IA_MOTOR_FUERA_DEL_JUEGO")
        elif web_mode:
            if self.halva:raise ValueError("IA_WEB_ARGUMENTOS_INVALIDOS")
            from web_runtime import web_profile
            self.game,_,_=web_profile(game)
            self.content=self.game
        elif self.halva:
            self.game,self.content=verified_halva_runtime(game,halva_content)
        else:
            try:
                self.game,self.content=game_root(game)
            except ValueError as original:
                # An ambiguous or damaged JS engine is not a VX Ace fallback.
                if str(original)!="IA_SOLAMENTE_RPG_MV_MZ":
                    raise
                try:
                    self.game,self.content=vxace_game_root(game)
                    self.vxace=True
                except (ValueError,OSError) as vxace_error:
                    candidate=Path(game)
                    if ((candidate/"Game.ini").is_file() and
                        any((candidate/name).exists() for name in
                            ("RGSS300.dll","RGSS301.dll","System/RGSS300.dll",
                             "System/RGSS301.dll","Game.rgss3a","Data/Scripts.rvdata2"))):
                        raise vxace_error
                    raise original
        engine=engine.resolve(strict=True)
        if engine.is_symlink() or not engine.is_relative_to(self.game):
            raise ValueError("IA_MOTOR_FUERA_DEL_JUEGO")
        if web_mode and engine!=self.game/"IA Traductora"/".local"/"Rpg"/"engine":
            raise ValueError("IA_MOTOR_FUERA_DEL_JUEGO")
        self.engine=engine
        self.neural=neural if neural is not None else NeuralOPUS(engine)
        self.token=secrets.token_hex(32)
        self.translations=0
        self.failures=0
        self.quality_rejected=0
        self.cache=OrderedDict()
        self.lock=threading.Lock()
        self.inference_lock=threading.RLock()
        self.memory=TranslationMemory(self.game)

    def translate(self,lang,text):
        with self.inference_lock:
            return self._translate_one(lang,text)

    def _translate_one(self,lang,text):
        if lang not in MODELS or not isinstance(text,str) or not (0<len(text)<=MAX_TEXT):
            raise ValueError("IA_SOLICITUD_INVALIDA")
        key=hashlib.sha256((lang+"\0"+text).encode()).hexdigest()
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key);return self.cache[key]
        disk=self.memory.get(key,lang,text)
        if disk is not None:
            with self.lock:
                self.cache[key]=disk
                while len(self.cache)>3000:self.cache.popitem(last=False)
            return disk
        try:
            output=self.neural.translate(lang,text)
        except RuntimeError as err:
            if "IA_QUALITY_" in str(err):
                with self.lock:self.quality_rejected+=1
            raise
        reason=native_quality_reason(lang,text,output)
        if reason is not None:
            with self.lock:self.quality_rejected+=1
            raise RuntimeError(reason)
        # No text is called translated until its validated bytes are committed.
        self.memory.put(key,lang,text,output)
        with self.lock:
            self.cache[key]=output
            while len(self.cache)>3000:self.cache.popitem(last=False)
            self.translations+=1
        return output

    def translate_batch(self,lang,texts):
        if lang not in MODELS or not isinstance(texts,list) or not (1<=len(texts)<=6):
            raise ValueError("IA_LOTE_INVALIDO")
        if any(not isinstance(t,str) or not (0<len(t)<=MAX_TEXT) for t in texts):
            raise ValueError("IA_SOLICITUD_INVALIDA")
        with self.inference_lock:
            results={}
            missing=[]
            for text in dict.fromkeys(texts):
                key=hashlib.sha256((lang+"\0"+text).encode()).hexdigest()
                with self.lock:
                    result=self.cache.get(key)
                if result is None:
                    result=self.memory.get(key,lang,text)
                if result is None:
                    missing.append((key,text))
                else:
                    results[text]={"translated":result}
            if missing:
                if hasattr(self.neural,"translate_many"):
                    generated=self.neural.translate_many(lang,[t for _,t in missing])
                else:
                    generated=[]
                    for _,t in missing:
                        try:generated.append(self.neural.translate(lang,t))
                        except RuntimeError as err:
                            if "IA_QUALITY_" not in str(err):raise
                            generated.append(None)
                if len(generated)!=len(missing):raise RuntimeError("IA_LOTE_RESPUESTA_INVALIDA")
                for (key,text),out in zip(missing,generated):
                    reason=native_quality_reason(lang,text,out)
                    if reason:
                        results[text]={"error":reason,"permanent":True}
                        with self.lock:self.quality_rejected+=1
                        continue
                    self.memory.put(key,lang,text,out)
                    with self.lock:
                        self.cache[key]=out
                        while len(self.cache)>3000:self.cache.popitem(last=False)
                        self.translations+=1
                    results[text]={"translated":out}
            # Same order and multiplicity as the requested list.
            return [results[t] for t in texts]

    def close(self):
        self.memory.close()

def make_handler(service:Service):
    class Handler(BaseHTTPRequestHandler):
        server_version="IATraductora/1"
        sys_version=""
        # VX Ace drains its HTTP threads before closing the persistent memory.
        # Bound stalled local clients so shutdown cannot wait forever for input.
        timeout=10 if (getattr(service,"vxace",False) or getattr(service,"rpgxp",False)) else None
        def log_message(self,*_):pass
        def send(self,status,obj):
            body=json.dumps(obj,ensure_ascii=False).encode("utf8")
            self.send_response(status)
            self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def allowed(self):return secrets.compare_digest(self.headers.get("X-IA-Token",""),service.token)
        def do_GET(self):
            if not self.allowed():return self.send(403,{"error":"IA_TOKEN_INVALIDO"})
            if self.path!="/status":return self.send(404,{"error":"IA_RUTA_INVALIDA"})
            self.send(200,{"schema":SCHEMA,"active":True,
                "translated":service.translations,"failed":service.failures,
                "cache":len(service.cache),
                "quality_rejected":service.quality_rejected,"batch":True})
        def do_POST(self):
            if not self.allowed():return self.send(403,{"error":"IA_TOKEN_INVALIDO"})
            if self.path not in ("/translate","/translate_batch"):return self.send(404,{"error":"IA_RUTA_INVALIDA"})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not (0<length<=(32768 if self.path=="/translate_batch" else 8192)):raise ValueError("IA_TAMANO")
                data=json.loads(self.rfile.read(length).decode("utf8"))
                if not isinstance(data,dict) or data.get("target")!="es":
                    raise ValueError("IA_IDIOMA")
                if self.path=="/translate_batch":
                    results=service.translate_batch(data.get("source"),data.get("texts"))
                    return self.send(200,{"results":results})
                answer=service.translate(data.get("source"),data.get("text"))
                self.send(200,{"translated":answer,"source":data["source"],"target":"es"})
            except (ValueError,UnicodeError):
                self.send(400,{"error":"IA_SOLICITUD_INVALIDA"})
            except Exception as error:
                service.failures+=1
                if isinstance(error,RuntimeError) and "IA_QUALITY_" in str(error):
                    category=str(error)
                    if not re.fullmatch(r"IA_QUALITY_[A-Z0-9_]{1,64}",category):
                        category="IA_QUALITY_RECHAZADA"
                    return self.send(422,{"error":"IA_CALIDAD_RECHAZADA","reason":category,"permanent":True})
                self.send(503,{"error":"IA_MOTOR_FALLO"})
    return Handler

def publish(service,port):
    folder=service.game/"IA Traductora"/".local"/"Rpg" if (getattr(service,"halva",False) or getattr(service,"vxace",False) or getattr(service,"rpgxp",False)) else service.content/"data"/"IATraductora"
    folder.mkdir(exist_ok=True,mode=0o700)
    if folder.is_symlink() or not folder.resolve().is_relative_to(service.game):
        raise RuntimeError("IA_PUENTE_INSEGURO")
    dest=folder/"bridge.json"
    if dest.is_symlink():raise RuntimeError("IA_PUENTE_INSEGURO")
    item={"schema":SCHEMA,"token":service.token,"port":port,
          "pid":os.getpid(),"start_unix":int(time.time())}
    tmp=folder/(".ia-"+secrets.token_hex(12)+".tmp")
    try:
        with tmp.open("x",encoding="utf8") as f:
            json.dump(item,f)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,dest)
    finally:
        if tmp.exists():tmp.unlink()
    return dest


# RGSS3 embeds Ruby 1.9.2 without the desktop Ruby socket/JSON libraries.
# Its core-only client uses a bounded, game-local spool. The same Service
# (quality gate, inference lock, models and SQLite memory) answers HTTP and IPC.
VXACE_IPC_SCHEMA = "IA-VXACE-SESSION-1"
VXACE_IPC_REQUEST = "IA-VXACE-REQUEST-1"
VXACE_IPC_RESPONSE = "IA-VXACE-RESPONSE-1"
VXACE_IPC_MAX = 96 * 1024
_VXACE_ID = re.compile(r"[0-9a-f]{16}\Z")
_VXACE_TOKEN = re.compile(r"[0-9a-f]{64}\Z")

def _ipc_regular(path, limit):
    try:
        info = path.lstat()
        return (stat.S_ISREG(info.st_mode)
                and not (getattr(info, "st_file_attributes", 0) & 0x400)
                and 0 < info.st_size <= limit)
    except OSError:
        return False

def _ipc_directory(path, root):
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & 0x400
            or not path.resolve(strict=True).is_relative_to(root)):
        raise RuntimeError("IA_VXACE_IPC_RUTA_INVALIDA")
    return path

def _ipc_atomic(path, data):
    tmp = path.parent / (".ia-" + secrets.token_hex(16) + ".tmp")
    try:
        with tmp.open("xb") as stream:
            stream.write(data)
            stream.flush()
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()

class VXAceFileBridge:
    """One authenticated session per worker; no arbitrary paths or commands."""
    profile="vxace"
    session_schema=VXACE_IPC_SCHEMA
    request_schema=VXACE_IPC_REQUEST
    response_schema=VXACE_IPC_RESPONSE

    def __init__(self, service, parent_pid):
        if not getattr(service,self.profile,False) or parent_pid <= 0 or not _VXACE_TOKEN.fullmatch(service.token):
            raise ValueError("IA_VXACE_IPC_SESION_INVALIDA")
        self.service = service
        self.parent_pid = parent_pid
        self.stop = threading.Event()
        root = service.game
        folder = root
        for part in ("IA Traductora", ".local", "Rpg"):
            folder = _ipc_directory(folder / part, root)
        self.descriptor = folder / (self.profile+"-session.txt")
        self.lock_path = folder / (self.profile+"-worker.lock")
        if self.lock_path.exists() and not _ipc_regular(self.lock_path, 1):
            raise RuntimeError("IA_VXACE_IPC_LOCK_INVALIDO")
        if self.lock_path.is_symlink():
            raise RuntimeError("IA_VXACE_IPC_LOCK_INVALIDO")
        self.lock = self.lock_path.open("a+b")
        self.thread = None
        self.session = None
        try:
            self.lock.seek(0, 2)
            if self.lock.tell() == 0:
                self.lock.write(b"\0")
                self.lock.flush()
            self.lock.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            base = folder / (self.profile+"-ipc")
            base.mkdir(exist_ok=True)
            _ipc_directory(base, root)
            session = base / service.token
            session.mkdir()
            self.session = _ipc_directory(session, root)
            if self.descriptor.is_symlink() or (
                    self.descriptor.exists() and not _ipc_regular(self.descriptor, 512)):
                raise RuntimeError("IA_VXACE_IPC_DESCRIPTOR_INVALIDO")
            descriptor = ("%s\n%s\n%d\n%d\n" % (
                self.session_schema, service.token, os.getpid(), parent_pid)).encode("ascii")
            _ipc_atomic(self.descriptor, descriptor)
        except Exception:
            self.lock.close()
            if self.session is not None:
                try: self.session.rmdir()
                except OSError: pass
            raise

    def process_once(self):
        # Session names are minted by the worker, never taken from a request.
        _ipc_directory(self.session, self.service.game)
        handled = 0
        with os.scandir(self.session) as entries:
            for entry in entries:
                if handled >= 8 or self.stop.is_set():
                    break
                if not entry.name.endswith(".req"):
                    continue
                request_id = entry.name[:-4]
                if not _VXACE_ID.fullmatch(request_id):
                    continue
                request = self.session / entry.name
                response = self.session / (request_id + ".res")
                if not _ipc_regular(request, VXACE_IPC_MAX) or response.exists() or response.is_symlink():
                    continue
                handled += 1
                try:
                    with request.open("rb") as stream:
                        raw = stream.read(VXACE_IPC_MAX + 1)
                    request.unlink()
                    if len(raw) > VXACE_IPC_MAX:
                        continue
                    lines = raw.decode("ascii").splitlines()
                    if (not 4 <= len(lines) <= 9 or lines[0] != self.request_schema
                            or not secrets.compare_digest(lines[1], self.service.token)
                            or lines[2] not in MODELS):
                        continue
                    lang = lines[2]
                    texts = []
                    for item in lines[3:]:
                        if not re.fullmatch(r"(?:[0-9a-f]{2})+", item):
                            raise ValueError("IA_VXACE_IPC_TEXTO_INVALIDO")
                        texts.append(bytes.fromhex(item).decode("utf-8"))
                    if any(not 0 < len(text) <= MAX_TEXT for text in texts):
                        continue
                    try:
                        result = self.service.translate_batch(lang, texts)
                        values = [
                            row["translated"].encode("utf-8").hex()
                            if isinstance(row.get("translated"), str) else "-"
                            for row in result
                        ]
                    except Exception:
                        values = ["-"] * len(texts)
                    answer = ("\n".join([self.response_schema, self.service.token,
                                          request_id] + values) + "\n").encode("ascii")
                    if len(answer) <= VXACE_IPC_MAX and not self.stop.is_set():
                        _ipc_atomic(response, answer)
                except (OSError, UnicodeError, ValueError):
                    continue
        return handled

    def start(self):
        def serve():
            while not self.stop.is_set():
                try:
                    self.process_once()
                except (OSError, RuntimeError):
                    return
                self.stop.wait(0.04)
        self.thread = threading.Thread(target=serve, name="IA-VXACE-IPC", daemon=True)
        self.thread.start()

    def stop_serving(self):
        self.stop.set()
        if self.thread is not None and self.thread.ident is not None:
            # No more IPC requests can enter the shared translation memory.
            self.thread.join()

    def close(self):
        self.stop_serving()
        try:
            if _ipc_regular(self.descriptor, 512):
                fields = self.descriptor.read_text("ascii").splitlines()
                if len(fields) == 4 and fields[1] == self.service.token:
                    self.descriptor.unlink()
        except (OSError, ValueError):
            pass
        try:
            _ipc_directory(self.session, self.service.game)
            # Only files with our strict request/response names; never recurse.
            for entry in self.session.iterdir():
                if (entry.suffix in (".req", ".res") and _VXACE_ID.fullmatch(entry.stem)
                        and _ipc_regular(entry, VXACE_IPC_MAX)):
                    entry.unlink()
            self.session.rmdir()
        except (OSError, RuntimeError):
            pass
        finally:
            self.lock.close()


class RPGXPFileBridge(VXAceFileBridge):
    # Same verified service, bounded hex IPC and persistent memory, distinct
    # engine-specific descriptor and protocol. The native launcher is next.
    profile="rpgxp"
    session_schema="IA-RPGXP-SESSION-1"
    request_schema="IA-RPGXP-REQUEST-1"
    response_schema="IA-RPGXP-RESPONSE-1"


def monitor_game_lifetime(http, parent_pid):
    """Follow the real Windows process HANDLE so PID reuse is harmless."""
    if os.name != "nt" or parent_pid <= 0:
        return
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.WaitForSingleObject.restype = ctypes.c_uint32
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_int
    handle = kernel.OpenProcess(0x00100000, 0, parent_pid)
    if not handle:
        raise RuntimeError("IA_PARENT_PID_INVALIDO")
    def watch():
        try:
            if kernel.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
                http.shutdown()
        finally:
            kernel.CloseHandle(handle)
    threading.Thread(target=watch, daemon=True, name="IA-Game-Lifetime").start()

def run(service,parent_pid=0,diagnostic_file=None):
    http=ThreadingHTTPServer(("127.0.0.1",0),make_handler(service))
    xp=getattr(service,"rpgxp",False)
    if service.vxace or xp:
        # ThreadingHTTPServer normally abandons daemon request handlers.
        # Keep them joinable here, so a final translation cannot race SQLite close.
        http.daemon_threads=False
        http.block_on_close=True
    dest=None
    ipc=None
    try:
        if (service.vxace or xp) and parent_pid > 0:
            ipc=(RPGXPFileBridge if xp else VXAceFileBridge)(service,parent_pid)
            ipc.start()
        dest=publish(service,http.server_port)
        monitor_game_lifetime(http,parent_pid)
        if (service.vxace or xp) and ipc is not None:
            write_startup_code(diagnostic_file,"IA_RPGXP_SESSION_READY" if xp else "IA_VXACE_SESSION_READY")
        http.serve_forever(poll_interval=0.5)
    finally:
        # Drain both transports, close SQLite, then withdraw session ownership.
        # A removed VX Ace descriptor must not announce completion while the
        # persistent database is still open. Keep the IPC lock until cleanup.
        try:
            try:
                if ipc is not None:ipc.stop_serving()
            finally:
                try:
                    http.server_close()
                finally:
                    service.close()
        finally:
            try:
                if dest is not None:
                    state=json.loads(dest.read_text("utf8"))
                    if state.get("token")==service.token:dest.unlink()
            except (OSError,ValueError):pass
            finally:
                if ipc is not None:ipc.close()

def safe_startup_code(error):
    # Neither a raw exception, a model path nor game dialogue may leave
    # the private worker through this diagnostic.
    raw = str(error).lower()
    # Enumerate safe startup categories; never expose a raw path or game text.
    allowed={"IA_RPGXP_INSTALACION_NO_VERIFICADA","IA_RPGXP_RECURSOS_NO_VERIFICADOS","IA_JUEGO_NO_VALIDO","IA_GAME_ROOT_FALTANTE","IA_SOLAMENTE_RPG_MV_MZ",
             "IA_VXACE_JUEGO_NO_VALIDO","IA_VXACE_GAME_INI_INVALIDO","IA_VXACE_RUNTIME_NO_VERIFICADO",
             "IA_VXACE_SCRIPTS_PATH_NO_ADMITIDO","IA_VXACE_RGSS3A_INVALIDO",
             "IA_VXACE_DATA_NO_DISPONIBLE","IA_VXACE_DATA_INCOMPLETA",
             "IA_VXACE_MARSHAL_INVALIDO","IA_VXACE_ARCHIVO_DE_OTRO_MOTOR",
             "IA_VXACE_IPC_SESION_INVALIDA","IA_VXACE_IPC_RUTA_INVALIDA",
             "IA_VXACE_IPC_LOCK_INVALIDO","IA_VXACE_IPC_DESCRIPTOR_INVALIDO",
             "IA_RPG_RUTAS_AMBIGUAS","IA_RPG_MZ_COMPRIMIDO_NO_VALIDO",
             "IA_MOTOR_FUERA_DEL_JUEGO","IA_MODELO_INCOMPLETO",
             "IA_DEPENDENCIAS_MODELO_FALTANTES","IA_PUENTE_INSEGURO",
             "IA_HALVA_RUTA_PERSISTENTE_NO_VERIFICADA","IA_HALVA_INSTALACION_NO_VERIFICADA",
             "IA_WEB_ARGUMENTOS_INVALIDOS","IA_WEB_RUTA_INVALIDA","IA_WEB_INDEX_INVALIDO",
             "IA_WEB_MODULO_NO_ADMITIDO","IA_WEB_RECURSOS_INCOMPLETOS","IA_WEB_PUERTO_OCUPADO"}
    if str(error) in allowed:return str(error)
    if re.fullmatch(r"IA_(?:MV_JSON|GODOT|UNITY_RA|SIGLUS)_[A-Z0-9_]{1,64}",str(error)):return str(error)
    if isinstance(error,MemoryError):return "IA_MEMORIA_INSUFICIENTE"
    if isinstance(error,sqlite3.Error):return "IA_CACHE_PERSISTENTE_INACCESIBLE"
    if "version" in raw and ("model" in raw or "binary" in raw):
        return "IA_MODELO_VERSION_INCOMPATIBLE"
    if "ia_parent_pid_invalido" in raw:
        return "IA_PARENT_PID_INVALIDO"
    if "ia_cache_" in raw:
        return "IA_CACHE_PERSISTENTE_INACCESIBLE"
    if "ia_modelo_config_eos_invalida" in raw:
        return "IA_MODELO_CONFIG_EOS_INVALIDA"
    if "ia_modelo_token_eos_invalido" in raw:
        return "IA_MODELO_TOKEN_EOS_INVALIDO"
    if "ia_quality_" in raw:
        category=str(error)
        if re.fullmatch(r"IA_QUALITY_[A-Z0-9_]{1,64}",category):
            return category
        return "IA_TRADUCCION_RECHAZADA_POR_CALIDAD"
    if "sentencepiece" in raw or "ctranslate2" in raw:
        return "IA_LIBRERIA_NEURONAL_FALTANTE"
    if "model" in raw and ("path" in raw or "file" in raw):
        return "IA_ARCHIVOS_OPUS_INCOMPLETOS"
    if isinstance(error, (FileNotFoundError, PermissionError, OSError)):
        return "IA_MODELO_INACCESIBLE"
    if "out of memory" in raw or "bad_alloc" in raw:
        return "IA_MEMORIA_INSUFICIENTE"
    return "IA_MOTOR_ERROR_NO_CLASIFICADO"

def write_startup_code(filename, code):
    if filename is None:
        return
    if len(code) > 90 or not code.startswith("IA_"):
        return
    try:
        file = Path(filename)
        if file.is_symlink() or not file.parent.is_dir():
            return
        if file.exists() and not _ipc_regular(file,1024):
            return
        _ipc_atomic(file,(json.dumps({"schema": "ia-traductora-startup-v1", "code": code})+"\n").encode("utf8"))
    except OSError:
        pass

def main():
    started=time.monotonic()
    p=argparse.ArgumentParser()
    p.add_argument("--unity-ra-exe",type=Path)
    p.add_argument("--unity-ra-session")
    p.add_argument("--game-root",type=Path)
    p.add_argument("--halva-content",type=Path)
    p.add_argument("--web-root",type=Path)
    p.add_argument("--renpy-root",type=Path)
    p.add_argument("--renpy-session")
    p.add_argument("--godot-root",type=Path)
    p.add_argument("--godot-session")
    p.add_argument("--godot-legacy-launch")
    p.add_argument("--godot-prepare")
    p.add_argument("--web-port",type=int,default=8765)
    p.add_argument("--web-no-browser",action="store_true")
    p.add_argument("--parent-pid",type=int,default=0)
    p.add_argument("--rpgxp-lab",action="store_true")
    p.add_argument("--mv-json-pilot",action="store_true")
    p.add_argument("--mv-json-direct",action="store_true")
    p.add_argument("--check-models",action="store_true")
    p.add_argument("--siglus-batch",action="store_true")
    p.add_argument("--siglus-live",action="store_true")
    p.add_argument("--siglus-live-selftest",action="store_true")
    p.add_argument("--siglus-live-prelaunch",action="store_true")
    p.add_argument("--siglus-live-restore",action="store_true")
    p.add_argument("--siglus-live-patch-root",type=Path)
    p.add_argument("--siglus-live-pipe")
    p.add_argument("--siglus-live-root",type=Path)
    p.add_argument("--siglus-live-nonce")
    p.add_argument("--siglus-live-engine",type=Path)
    p.add_argument("--siglus-live-cli",type=Path)
    p.add_argument("--siglus-cache-root",type=Path)
    p.add_argument("--diagnostic-file",type=Path)
    args=p.parse_args()
    try:
        if args.siglus_live_selftest:
            if (args.siglus_live or args.siglus_live_pipe is not None or
                args.siglus_live_root is not None or args.siglus_live_nonce is not None or
                args.siglus_live_engine is not None or args.siglus_live_cli is not None or
                args.siglus_cache_root is not None or args.siglus_live_prelaunch or
                args.siglus_live_restore or args.siglus_live_patch_root is not None or
                args.siglus_batch):
                raise ValueError("IA_SIGLUS_LIVE_SELFTEST_ARGUMENTOS_INVALIDOS")
            from siglus_live_protocol import encode_cache_snapshot, decode_cache_snapshot
            from siglus_live_runtime import run_siglus_live
            nonce="0123456789abcdef0123456789abcdef"
            fixture=[("こんにちは。","Hola."),("Thank you.","Gracias.")]
            if decode_cache_snapshot(encode_cache_snapshot(nonce,fixture),nonce)!=fixture:
                raise RuntimeError("IA_SIGLUS_LIVE_SELFTEST_CACHE_FAIL")
            if not callable(run_siglus_live):
                raise RuntimeError("IA_SIGLUS_LIVE_SELFTEST_RUNTIME_FAIL")
            sys.stdout.write("IA_SIGLUS_LIVE_RUNTIME_MODULES_OK\n")
            sys.stdout.flush()
            return
        if args.mv_json_pilot or args.mv_json_direct:
            write_startup_code(args.diagnostic_file,"IA_MV_JSON_FASE_ENTRADA")
        engine=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent
        if args.siglus_live_restore:
            if (args.siglus_live_prelaunch or args.siglus_live or
                args.siglus_live_selftest or args.siglus_batch or
                args.siglus_live_engine is None or args.siglus_live_patch_root is None or
                args.siglus_live_cli is not None or args.siglus_cache_root is not None or
                args.siglus_live_pipe is not None or args.siglus_live_root is not None or
                args.siglus_live_nonce is not None):
                raise ValueError("IA_SIGLUS_PRELAUNCH_RESTORE_ARGUMENTOS_INVALIDOS")
            from siglus_live_preparation import restore_siglus_prelaunch
            restored = restore_siglus_prelaunch(
                patch_root=args.siglus_live_patch_root,
                game_root=args.siglus_live_engine.parent,
            )
            sys.stdout.write(
                f"IA_SIGLUS_PRELAUNCH_RESTORED scenes={int(restored.get('restored_scenes', 0))}\\n"
            )
            sys.stdout.flush()
            return
        if args.siglus_live_prelaunch:
            if (args.siglus_live_restore or args.siglus_live or
                args.siglus_live_selftest or args.siglus_batch or
                args.siglus_live_engine is None or args.siglus_live_cli is None or
                args.siglus_cache_root is None or args.siglus_live_patch_root is None or
                args.siglus_live_pipe is not None or args.siglus_live_root is not None or
                args.siglus_live_nonce is not None):
                raise ValueError("IA_SIGLUS_PRELAUNCH_ARGUMENTOS_INVALIDOS")
            from siglus_live_runtime import run_siglus_prelaunch
            os.environ.setdefault("OMP_WAIT_POLICY","PASSIVE")
            threads=min(2,max(1,(os.cpu_count() or 2)//2))
            def report_prelaunch(progress):
                phase=str(progress.get("phase",""))
                scenes=int(progress.get("scenes_done",0))
                total=int(progress.get("scenes_total",0))
                texts=int(progress.get("texts_done",0))
                rejected=int(progress.get("rejected",0))
                translated=int(progress.get("texts_translated",0))
                sys.stdout.write(
                    f"IA_SIGLUS_PRELAUNCH_PROGRESS phase={phase} scenes={scenes}/{total} "
                    f"texts={texts} translated={translated} rejected={rejected}\\n"
                )
                sys.stdout.flush()
            summary=run_siglus_prelaunch(
                cache_root=args.siglus_cache_root,
                engine=engine,
                game_engine=args.siglus_live_engine,
                cli=args.siglus_live_cli,
                patch_root=args.siglus_live_patch_root,
                neural_factory=lambda folder:NeuralOPUS(folder,pilot_threads=threads),
                memory_factory=lambda root:TranslationMemory(root,"SiglusBeta"),
                translate_batch=translate_siglus_batch,
                quality=native_quality_reason,
                on_progress=report_prelaunch,
            )
            sys.stdout.write(
                "IA_SIGLUS_PRELAUNCH_OPTIONS_PATCHED "
                f"scenes={int(summary.get('patched_scenes',0))} "
                f"strings={int(summary.get('patched_strings',0))} "
                f"texts={int(summary.get('texts_translated',0))}/{int(summary.get('texts_total',0))} "
                f"rejected={int(summary.get('rejected',0))}\\n"
            )
            sys.stdout.flush()
            return
        if args.siglus_live_patch_root is not None:
            raise ValueError("IA_SIGLUS_PRELAUNCH_ARGUMENTOS_INVALIDOS")
        if args.siglus_live:
            if (args.siglus_live_pipe is None or args.siglus_live_root is None or
                args.siglus_live_nonce is None or args.siglus_live_engine is None or
                args.siglus_live_cli is None or args.siglus_cache_root is None or
                args.siglus_batch or args.unity_ra_exe is not None or
                args.unity_ra_session is not None or args.game_root is not None or
                args.siglus_cache_root.is_symlink() or not args.siglus_cache_root.is_dir() or
                args.siglus_live_root.is_symlink() or not args.siglus_live_root.is_dir()):
                raise ValueError("IA_SIGLUS_LIVE_ARGUMENTOS_INVALIDOS")
            _run_siglus_live(
                args.siglus_live_pipe, args.siglus_cache_root,
                args.siglus_live_root, args.siglus_live_nonce, engine,
                args.siglus_live_engine, args.siglus_live_cli
            )
            return
        if (args.siglus_live_pipe is not None or args.siglus_live_root is not None or
            args.siglus_live_nonce is not None or args.siglus_live_engine is not None or
            args.siglus_live_cli is not None):
            raise ValueError("IA_SIGLUS_LIVE_ARGUMENTOS_INVALIDOS")
        if args.siglus_batch:
            if (args.siglus_cache_root is None or args.unity_ra_exe is not None or
                args.unity_ra_session is not None or args.game_root is not None or
                args.halva_content is not None or args.web_root is not None or
                args.renpy_root is not None or args.renpy_session is not None or
                args.godot_root is not None or args.godot_session is not None or
                args.godot_legacy_launch is not None or args.godot_prepare is not None or
                args.parent_pid!=0 or args.rpgxp_lab or args.mv_json_pilot or
                args.mv_json_direct or args.check_models or args.web_no_browser or
                args.diagnostic_file is not None or args.siglus_cache_root.is_symlink() or
                not args.siglus_cache_root.is_dir()):
                raise ValueError("IA_SIGLUS_ARGUMENTOS_INVALIDOS")
            _run_siglus_batch(args.siglus_cache_root,engine)
            return
        if args.siglus_cache_root is not None:
            raise ValueError("IA_SIGLUS_ARGUMENTOS_INVALIDOS")
        if args.unity_ra_exe is not None or args.unity_ra_session is not None:
            if (args.unity_ra_exe is None or not args.unity_ra_session or args.parent_pid<=0 or
                args.game_root is not None or args.web_root is not None or args.halva_content is not None or
                args.renpy_root is not None or args.renpy_session is not None or args.godot_root is not None or
                args.godot_session is not None or args.godot_legacy_launch is not None or args.godot_prepare is not None or
                args.rpgxp_lab or args.check_models or args.mv_json_pilot or args.mv_json_direct or args.web_no_browser or os.name!="nt"):
                raise ValueError("IA_UNITY_RA_ARGUMENTOS_INVALIDOS")
            from unity_ra_runtime import run_unity_ra
            # Keep the original executable path for RA's reparse-point and
            # physical-identity checks. PyInstaller can use another spelling
            # of the same directory than the game argument. Other modes keep
            # their original resolved engine path.
            ra_engine=Path(sys.executable if getattr(sys,"frozen",False) else __file__).absolute().parent
            os.environ.setdefault("OMP_WAIT_POLICY","PASSIVE")
            threads=min(2,max(1,(os.cpu_count() or 2)//2))
            run_unity_ra(args.unity_ra_exe,ra_engine,args.unity_ra_session,args.parent_pid,
                         lambda folder:NeuralOPUS(folder,pilot_threads=threads),native_quality_reason,started)
            return
        if args.godot_prepare is not None:
            if (args.godot_root is None or args.godot_session is not None or args.godot_legacy_launch is not None or args.parent_pid!=0 or
                args.game_root is not None or args.web_root is not None or args.halva_content is not None or
                args.renpy_root is not None or args.renpy_session is not None or args.rpgxp_lab or
                args.check_models or args.mv_json_pilot or args.mv_json_direct or args.web_no_browser or os.name!="nt"):
                raise ValueError("IA_GODOT_ARGUMENTOS_INVALIDOS")
            from godot_prepare import run_prepare
            os.environ.setdefault("OMP_WAIT_POLICY","PASSIVE")
            threads=min(2,max(1,(os.cpu_count() or 2)//2))
            write_startup_code(args.diagnostic_file,"IA_GODOT_PREPARACION_VALIDANDO")
            run_prepare(args.godot_root,engine,args.godot_prepare,
                        lambda folder:NeuralOPUS(folder,pilot_threads=threads),native_quality_reason)
            write_startup_code(args.diagnostic_file,"IA_GODOT_PREPARACION_LISTA")
            return
        if args.godot_legacy_launch is not None:
            if (args.godot_root is None or args.godot_session is not None or args.parent_pid!=0 or
                args.game_root is not None or args.web_root is not None or args.halva_content is not None or
                args.renpy_root is not None or args.renpy_session is not None or args.rpgxp_lab or
                args.check_models or args.mv_json_pilot or args.mv_json_direct or args.web_no_browser or os.name!="nt"):
                raise ValueError("IA_GODOT_ARGUMENTOS_INVALIDOS")
            from godot_legacy_runtime import run_legacy
            os.environ.setdefault("OMP_WAIT_POLICY","PASSIVE")
            threads=min(2,max(1,(os.cpu_count() or 2)//2))
            write_startup_code(args.diagnostic_file,"IA_GODOT_MOTOR_VALIDANDO")
            run_legacy(args.godot_root,engine,args.godot_legacy_launch,
                       lambda folder:NeuralOPUS(folder,pilot_threads=threads),native_quality_reason,
                       checkpoint=lambda code:write_startup_code(args.diagnostic_file,code))
            return
        if args.godot_root is not None or args.godot_session is not None:
            if (args.godot_root is None or not args.godot_session or args.parent_pid<=0 or
                args.game_root is not None or args.web_root is not None or args.halva_content is not None or
                args.renpy_root is not None or args.renpy_session is not None or
                args.rpgxp_lab or args.check_models or args.mv_json_pilot or args.mv_json_direct or
                args.web_no_browser or os.name!="nt"):
                raise ValueError("IA_GODOT_ARGUMENTOS_INVALIDOS")
            from godot_runtime import run_godot
            os.environ.setdefault("OMP_WAIT_POLICY","PASSIVE")
            threads=min(2,max(1,(os.cpu_count() or 2)//2))
            write_startup_code(args.diagnostic_file,"IA_GODOT_MOTOR_VALIDANDO")
            run_godot(args.godot_root,engine,args.godot_session,args.parent_pid,
                      lambda folder:NeuralOPUS(folder,pilot_threads=threads),native_quality_reason,monitor_game_lifetime,
                      checkpoint=lambda code:write_startup_code(args.diagnostic_file,code))
            return
        if args.renpy_root is not None or args.renpy_session is not None:
            if (args.renpy_root is None or not args.renpy_session or args.parent_pid<=0 or
                args.game_root is not None or args.web_root is not None or args.halva_content is not None or
                args.rpgxp_lab or args.check_models or args.mv_json_pilot or args.mv_json_direct):
                raise ValueError("IA_RENPY_ARGUMENTOS_INVALIDOS")
            from renpy_runtime import run_renpy
            # RenPy only: leave CPU capacity for game rendering, even on
            # low-core machines. RPG/WEB keep their existing configuration.
            os.environ.setdefault("OMP_WAIT_POLICY","PASSIVE")
            threads=min(2,max(1,(os.cpu_count() or 2)//2))
            write_startup_code(args.diagnostic_file,"IA_RENPY_MOTOR_VALIDANDO")
            run_renpy(args.renpy_root,engine,args.renpy_session,args.parent_pid,
                      lambda folder:NeuralOPUS(folder,pilot_threads=threads),native_quality_reason,monitor_game_lifetime,
                      checkpoint=lambda code:write_startup_code(args.diagnostic_file,code))
            return
        if args.mv_json_pilot or args.mv_json_direct:
            if (args.mv_json_pilot and args.mv_json_direct) or args.rpgxp_lab or args.check_models or args.web_root is not None or args.halva_content is not None or args.game_root is None or args.parent_pid:
                raise ValueError("IA_MV_JSON_SOLICITUD_INVALIDA")
            # The production offline worker is installed in its normal
            # PyInstaller onedir layout, adjacent to the shared models.
            # Do not mutate the bootloader's environment or retry a denied launch.
            runtime_mode="source"
            if getattr(sys,"frozen",False):
                runtime_dir=engine
                internal=getattr(sys,"_MEIPASS",None)
                if (runtime_dir.name!="json-runtime" or not internal or
                    Path(internal).resolve(strict=True)!=(runtime_dir/"_internal").resolve(strict=True)):
                    raise ValueError("IA_MV_JSON_RUNTIME_NO_VERIFICADO")
                engine=runtime_dir.parent
                runtime_mode="onedir"
            from mv_json_pilot import run_pilot
            run_pilot(args.game_root,engine,
                      lambda folder:NeuralOPUS(folder,pilot_threads=2),
                      TranslationMemory,native_quality_reason,
                      checkpoint=lambda code:write_startup_code(args.diagnostic_file,code),
                      direct=args.mv_json_direct,runtime_mode=runtime_mode)
            write_startup_code(args.diagnostic_file,"IA_MV_JSON_CANDIDATO_LISTO")
            return
        if args.rpgxp_lab:
            if args.check_models or args.web_root is not None or args.halva_content is not None or args.game_root is None or args.parent_pid<=0:
                raise ValueError("IA_RPGXP_INSTALACION_NO_VERIFICADA")
            verified_rpgxp_install(args.game_root,engine)
            service=Service(args.game_root,engine,rpgxp_mode=True)
            try:
                service.neural.check_all()
            except Exception:
                service.close();raise
            run(service,args.parent_pid,args.diagnostic_file)
            return
        if args.check_models:
            neural = NeuralOPUS(engine)
            neural.check_all()
            neural.check_inference()
            write_startup_code(args.diagnostic_file,"IA_MODELOS_REALES_CT2_LISTOS")
            return
        if args.web_root is not None:
            if args.game_root is not None or args.halva_content is not None or not 1024<=args.web_port<=65535:
                raise ValueError("IA_WEB_ARGUMENTOS_INVALIDOS")
            from web_runtime import run_web
            write_startup_code(args.diagnostic_file,"IA_WEB_VALIDANDO")
            service=Service(args.web_root,engine,web_mode=True)
            run_web(service,args.web_port,args.web_no_browser,args.parent_pid,args.diagnostic_file,
                    make_handler,monitor_game_lifetime,write_startup_code)
            return
        if args.game_root is None:
            raise ValueError("IA_GAME_ROOT_FALTANTE")
        write_startup_code(args.diagnostic_file,"IA_VALIDANDO_ESTRUCTURA_RPG")
        service=Service(args.game_root,engine,halva_content=args.halva_content)
        write_startup_code(args.diagnostic_file,"IA_MODELOS_CARGADOS_SERVICIO_INICIANDO")
        run(service,args.parent_pid,args.diagnostic_file)
    except Exception as exc:
        code=safe_startup_code(exc)
        write_startup_code(args.diagnostic_file,code)
        if args.siglus_batch or args.siglus_live:
            # Emit only a stable diagnostic code; never print paths, model
            # configuration, or extracted game dialogue to the console pipe.
            sys.stderr.write(code+"\n")
            sys.stderr.flush()
        raise SystemExit(1)

if __name__=="__main__":main()
