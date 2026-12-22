"""Traduce una lista oficial de WOLF para revisión por el autor.

Uso con Python 3.11+, openpyxl 3.1.5, defusedxml 0.7.1, ctranslate2 4.6.0
y sentencepiece 0.2.1 desde conectar/integrado

    python wolf_translation_list.py WOLF_Translation_Text.xlsx --destino 2
    python wolf_translation_list.py WOLF_Translation_Text.xlsx --destino 2 --motor "ruta/engine" --salida columna_es.txt

Utiliza el número de Translated text reservado para español por el autor.
Para partir de una columna English en lugar de Original text, añade --ingles 1.
Se puede repetir --nombre para conservar nombres propios conocidos.
Sin --salida solo se cuentan candidatos. El directorio engine debe contener
models/opus_en_es y, si se traduce del japonés, models/opus_ja_es.

La salida es una columna de texto tabulado UTF-8, sin encabezado, con una
posición por fila a partir de la 2. Impórtala como TEXTO con tabulador y
comillas dobles, sin omitir filas vacías. Copia solo esa columna a partir
de la fila 2 del destino en una copia de la misma lista, sin ordenar filas.
Las entradas existentes se conservan. Los huecos pendientes se revisan
antes de que el autor genere el juego con WOLF Translation Support Tool.
Este comando no instala parches ni abre juegos o archivos de recursos.
"""
import argparse
import collections
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile, BadZipFile

from wolf_bank import WolfBank, speaker, english_residual, lost_names
from wolf_text import ESCAPE

PREFIX = ("Code (No Change)", "Flag (No Change)", "Type", "Info",
          "Your notes", "Original text (No Change)")
CODE = re.compile(r"(?:COMMON-\d+|MAP-\d+-Ev\d+-Page\d+)-\d+-\d+")
ROLE = {"文章の表示": "dialogue", "選択肢": "choice",
        "show text": "dialogue", "show message": "dialogue",
        "message": "dialogue", "show choices": "choice", "choices": "choice"}
SAFE_FLAGS = {"", "<half-width characters only>", "<utf-8>", "<utf-16>"}
MAX_ROWS = 100000


def require(value, error):
    if not value:
        raise ValueError(error)


def read_table(path):
    # Only read cell values. Neither formulas nor external links are evaluated.
    from openpyxl import load_workbook
    require(path.suffix.casefold() == ".xlsx" and path.is_file()
            and path.stat().st_size <= 32 << 20, "LISTA_XLSX")
    data = path.read_bytes()
    with ZipFile(io.BytesIO(data)) as archive:
        files = archive.infolist()
        require(len(files) <= 128 and sum(f.file_size for f in files) <= 96 << 20
                and len(set(f.filename for f in files)) == len(files)
                and not any(f.filename.lower().endswith(".bin")
                            or f.filename.startswith("xl/externalLinks/") for f in files),
                "LISTA_CONTENIDO")
    book = load_workbook(io.BytesIO(data), read_only=True, keep_links=False)
    try:
        require(len(book.worksheets) == 1, "LISTA_HOJA")
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        rows = []
        for idx, row in enumerate(sheet.iter_rows(), 1):
            require(idx <= MAX_ROWS + 1 and len(row) <= 16, "LISTA_LIMITE")
            require(not any(c.data_type in ("f", "e") for c in row), "LISTA_FORMULA")
            rows.append(tuple("" if c.value is None else str(c.value) for c in row))
        return rows, hashlib.sha256(b"wolf-localization-v1\0" + data).hexdigest()
    finally:
        book.close()


def column(header, number, english=False):
    require(1 <= number <= 10, "LISTA_NUMERO")
    pattern = rf"Translated text\s*{number}\s*/\s*(.+)"
    matches = [(n, m[1].strip().casefold()) for n, title in enumerate(header)
               if (m := re.fullmatch(pattern, title.strip(), re.I))]
    require(len(matches) == 1, "LISTA_COLUMNA")
    pos, label = matches[0]
    allowed = {"english", "en"} if english else {"european", "spanish", "español", "es"}
    require(label in allowed and pos == 5 + number, "LISTA_IDIOMA")
    return pos


def plan(rows, dest, english=None):
    require(len(rows) > 1 and tuple(rows[0][:6]) == PREFIX, "LISTA_CABECERA")
    target = column(rows[0], dest)
    source = 5 if english is None else column(rows[0], english, True)
    reasons = collections.Counter()
    candidates, result = [], []
    for index, row in enumerate(rows[1:]):
        row = tuple(row) + ("",) * (16 - len(row))
        code, flag, _, info = row[:4]
        text = row[source]
        result.append(row[target])
        if row[target]:
            require(safe_value(row[target]), "LISTA_DESTINO_NO_SEGURO")
            reasons["previas"] += 1
            continue
        kind = re.search(r"\(([^()]+)\)\s*$", info)
        role = ROLE.get(kind[1].strip().casefold()) if kind else None
        if not role or not CODE.fullmatch(code):
            reasons["otras_filas"] += 1
        elif flag.strip().casefold() not in SAFE_FLAGS:
            reasons["marcas_conservadas"] += 1
        elif not text.strip() or len(text) > 1200 or not safe_value(text):
            reasons["sin_origen_valido"] += 1
        elif english is not None and ESCAPE.findall(text) != ESCAPE.findall(row[5]):
            reasons["controles_distintos"] += 1
        else:
            candidates.append((index, role, text))
    reasons["candidatas"] = len(candidates)
    return result, candidates, reasons


def safe_value(s):
    return (not s.lstrip().startswith(("=", "+", "-", "@"))
            and not re.search(r"[\x00-\x09\x0b\x0c\x0e-\x1f]", s))


def translate(bank, result, candidates, counts):
    for start in range(0, len(candidates), 32):
        batch = candidates[start:start+32]
        keys = dict.fromkeys(k for _, role, text in batch for k in bank.segments(role, text))
        if keys:
            bank.infer(list(keys))
        for index, role, text in batch:
            value = bank.lookup(role, text)
            actor = speaker(text)
            if (not value.strip() or value == text or not safe_value(value)
                    or ESCAPE.findall(text) != ESCAPE.findall(value)
                    or (actor and not value.startswith(actor))
                    or english_residual(text[len(actor):], value[len(actor):], bank.names)
                    or lost_names(text, value, bank.names)):
                counts["revisar"] += 1
                continue
            result[index] = value
            counts["nuevas"] += 1


def encode_column(result):
    buffer = io.StringIO(newline="")
    csv.writer(buffer, delimiter="\t", quoting=csv.QUOTE_ALL,
               lineterminator="\r\n").writerows([s] for s in result)
    buffer.seek(0)
    require(list(csv.reader(buffer, delimiter="\t")) == [[s] for s in result],
            "LISTA_FILAS")
    return buffer.getvalue().encode("utf-8-sig")


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    cli.add_argument("lista", type=Path)
    cli.add_argument("--destino", type=int, required=True)
    cli.add_argument("--ingles", type=int)
    cli.add_argument("--motor", type=Path)
    cli.add_argument("--salida", type=Path)
    cli.add_argument("--nombre", action="append", default=[])
    args = cli.parse_args()
    try:
        rows, stamp = read_table(args.lista)
        result, candidates, counts = plan(rows, args.destino, args.ingles)
        if args.salida:
            require(args.motor and (args.motor/"models").is_dir(), "LISTA_MOTOR")
            require(args.salida.suffix.casefold() == ".txt" and not args.salida.exists(),
                    "LISTA_SALIDA_NUEVA_TXT")
            require(candidates, "LISTA_SIN_CANDIDATAS")
            with tempfile.TemporaryDirectory() as tmp:
                bank = WolfBank(args.motor, tmp, stamp, collections.defaultdict(int))
                try:
                    bank.names.update(n.strip().casefold() for n in args.nombre if n.strip())
                    translate(bank, result, candidates, counts)
                finally:
                    bank.close()
            require(counts["nuevas"], "LISTA_SIN_TRADUCCIONES")
            data = encode_column(result)
            with args.salida.open("xb") as out:
                out.write(data)
        print(json.dumps(dict(filas=len(result), destino=args.destino,
                              solo_revision=not args.salida, **counts), sort_keys=True))
    except (BadZipFile, OSError, ValueError, ImportError, RuntimeError) as exc:
        reason = str(exc) if re.fullmatch("LISTA_[A-Z_]+", str(exc)) else type(exc).__name__
        cli.error(reason)


if __name__ == "__main__":
    main()
