"""Intercambio offline WOLF / Translator++ (WolfTL, JSON ya exportado).

Analiza una exportación autorizada, sin abrir paquetes ni tocar el juego.
    python wolf_translatorpp.py "ruta/dump"
    python wolf_translatorpp.py "ruta/dump" --motor "ruta/engine" --salida es.csv
    python wolf_translatorpp.py "ruta/dump" --proyecto original.trans --motor "ruta/engine" --salida nuevo.trans

El CSV contiene pares origen/destino sin cabecera, importables en Translator++.
La copia .trans conserva las filas, contextos y demás columnas del proyecto.
El destino es una columna vacía (1 por defecto); no sobrescribe traducciones.
La aplicación nativa es responsabilidad del exportador compatible con el juego.
No se afirma que los JSON se lean durante la partida.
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

from calidad_ja import numeric_signature
from wolf_bank import WolfBank, english_residual, lost_names, speaker
from wolf_text import ESCAPE, database_role, probable_display_text
from wolf_translation_list import safe_value
from wolf_inventory import ordinary

MAX_FILE = 192 << 20
MAX_TOTAL = 512 << 20
MAX_FILES = 4096
MAX_FIELDS = 2_000_000
ROLES = {"dialogue", "choice", "picture", "hud"}
PATH = re.compile(r"(?:dump/)?(common|mps|db)/([^/\\:\x00-\x1f]+\.json)\Z", re.I)


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def relative(filename):
    need(isinstance(filename, str), "TPLUS_RUTA")
    m = PATH.fullmatch(filename.replace("\\", "/"))
    need(m and m[2].lower() not in (".json", "..json"), "TPLUS_RUTA")
    return m[1].lower() + "/" + m[2]


def unique_object(pairs):
    out = {}
    for k, v in pairs:
        need(k not in out, "TPLUS_JSON_DUPLICADO")
        out[k] = v
    return out


def parse(raw):
    need(len(raw) <= MAX_FILE, "TPLUS_TAMANO")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object,
                      parse_constant=lambda _: need(False, "TPLUS_JSON_NUMERO"))


def list_of(obj, key):
    value = obj.get(key, [])
    need(isinstance(value, list), "TPLUS_LISTA")
    return value


def maybe_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 1200:
        return False
    plain = ESCAPE.sub("", value)
    return bool(re.search(r"[A-Za-zÀ-ÿぁ-ヿ一-鿿]", plain) and
                not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value) and
                not re.search(r"(?:https?://|(?:^|[\\/])[^\r\n]+\.(?:png|jpg|jpeg|bmp|gif|webp|ogg|wav|mp3|dat|data|mps|json|txt)(?:$|\s))", plain, re.I))


def command_role(command):
    need(isinstance(command, dict) and type(command.get("code")) is int
         and isinstance(command.get("codeStr"), str)
         and "/" not in command["codeStr"], "TPLUS_COMANDO")
    strings = list_of(command, "stringArgs")
    ints = list_of(command, "intArgs")
    need(len(strings) <= 200 and all(isinstance(v, str) for v in strings)
         and len(ints) <= 200 and all(type(v) is int for v in ints), "TPLUS_ARGUMENTOS")
    code = command["code"]
    if code == 101 and len(strings) == 1:
        return "dialogue"
    if code == 102 and 1 <= len(strings) <= 20:
        return "choice"
    if code == 150 and len(strings) == 1 and len(ints) >= 11 and ints[0] & 255 == 32:
        return "picture"
    return None


def walk_strings(doc):
    stack = [(doc, 0)]
    while stack:
        value, depth = stack.pop()
        need(depth <= 40, "TPLUS_PROFUNDIDAD")
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            stack.extend((v, depth+1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth+1) for v in value)


class ExportIndex:
    def __init__(self):
        self.files = {}
        self.global_counts = collections.Counter()
        self.stats = collections.Counter()
        self.hash = hashlib.sha256(b"wolf-translatorpp-open-v1\0")

    def document(self, filename, doc, raw_sha=b""):
        rel = relative(filename)
        need(rel not in self.files and len(self.files) < MAX_FILES
             and isinstance(doc, dict), "TPLUS_ARCHIVO")
        contexts = collections.defaultdict(dict)
        counts = collections.Counter()
        self.hash.update(rel.encode() + b"\0" + raw_sha)
        self.stats["archivos"] += 1

        def add(address, value, role):
            if not role or not maybe_text(value):
                return
            address = "/".join(map(str, address))
            need(address not in contexts[value], "TPLUS_CONTEXTO_DUPLICADO")
            contexts[value][address] = role
            self.stats["campos_mostrables"] += 1
            self.stats["campos_" + role] += 1
            if probable_display_text(ESCAPE.sub("", value)):
                self.stats["campos_prosa"] += 1

        def commands(items, prefix):
            for i, command in enumerate(items):
                role = command_role(command)
                self.stats["comandos"] += 1
                if role:
                    for j, value in enumerate(command["stringArgs"]):
                        add((*prefix, i, command["codeStr"], "stringArgs", j), value, role)

        if rel.startswith("common/"):
            need("commands" in doc and type(doc.get("id")) is int, "TPLUS_COMMON")
            commands(list_of(doc, "commands"), ("commands",))
        elif rel.startswith("mps/"):
            need("events" in doc, "TPLUS_MAPA")
            for ei, event in enumerate(list_of(doc, "events")):
                need(isinstance(event, dict), "TPLUS_EVENTO")
                for pi, page in enumerate(list_of(event, "pages")):
                    need(isinstance(page, dict) and "list" in page, "TPLUS_PAGINA")
                    commands(list_of(page, "list"), ("events", ei, "pages", pi, "list"))
        else:
            need("types" in doc, "TPLUS_BD")
            for ti, table in enumerate(list_of(doc, "types")):
                need(isinstance(table, dict) and isinstance(table.get("name"), str), "TPLUS_TABLA")
                schema = list_of(table, "fields")
                need(all(isinstance(f, dict) and isinstance(f.get("name"), str) for f in schema), "TPLUS_ESQUEMA")
                self.stats["tablas"] += 1
                for ri, row in enumerate(list_of(table, "data")):
                    need(isinstance(row, dict), "TPLUS_FILA")
                    cells = list_of(row, "data")
                    # Do not trust an incomplete or misaligned schema row.
                    if len(cells) != len(schema):
                        self.stats["filas_bd_desalineadas"] += 1
                        continue
                    for fi, (cell, field) in enumerate(zip(cells, schema)):
                        need(isinstance(cell, dict), "TPLUS_CELDA")
                        if not isinstance(cell.get("value"), str):
                            continue
                        self.stats["celdas_bd_cadena"] += 1
                        if cell.get("name") != field["name"]:
                            self.stats["celdas_bd_desalineadas"] += 1
                            continue
                        role = database_role(table["name"], field["name"], ri)
                        add(("types", ti, "data", ri, "data", fi, "value"), cell["value"], role)
        # Include metadata, names, identifiers, comments, file names, etc. as
        # collisions, even if the Translator++ parser did not register them.
        for value in walk_strings(doc):
            self.stats["campos_cadena"] += 1
            need(self.stats["campos_cadena"] <= MAX_FIELDS, "TPLUS_CAMPOS")
            if value:
                if value in contexts:
                    counts[value] += 1
                if probable_display_text(ESCAPE.sub("", value)):
                    self.stats["todas_probas"] += 1
            # Global counts are kept only as hashes; no game text is logged.
            if value and len(value) <= 1200:
                h = hashlib.sha256(value.encode("utf-8")).digest()
                self.global_counts[h] += 1
        self.files[rel] = (dict(contexts), counts)

    def pairs(self):
        # Spreadsheet import is keyed by source text. Reject any source used
        # outside a validated display slot, even in another resource.
        all_slots = collections.defaultdict(list)
        for contexts, _ in self.files.values():
            for src, slots in contexts.items():
                all_slots[src].extend(slots.values())
        for src, roles in all_slots.items():
            if (self.global_counts[hashlib.sha256(src.encode()).digest()] == len(roles)
                    and len(set(roles)) == 1):
                yield roles[0], src
            else:
                self.stats["pares_ambiguos"] += 1

    def inspect(self):
        result = dict(self.stats)
        result["fuentes_mostrables"] = len({s for c, _ in self.files.values() for s in c})
        result["prosa_sin_confirmar"] = max(0, result.get("todas_probas", 0)-result.get("campos_prosa", 0))
        result["presentacion_verificada"] = False
        return result


def read_dump(folder, cancelled=lambda: False):
    need(ordinary(folder) and folder.is_dir(), "TPLUS_DUMP")
    index = ExportIndex()
    total = 0
    for group in ("common", "db", "mps"):
        sub = folder / group
        if not sub.exists():
            continue
        need(ordinary(sub) and sub.is_dir(), "TPLUS_DUMP")
        for p in sorted(sub.iterdir(), key=lambda p: p.name.casefold()):
            need(not cancelled(), "TPLUS_CANCELADO")
            if p.suffix.casefold() != ".json":
                continue
            need(ordinary(p) and p.is_file(), "TPLUS_ARCHIVO")
            size = p.stat().st_size
            total += size
            need(0 < size <= MAX_FILE and total <= MAX_TOTAL, "TPLUS_TAMANO")
            raw = p.read_bytes()
            need(len(raw) == size, "TPLUS_CAMBIO")
            index.document(group + "/" + p.name, parse(raw), hashlib.sha256(raw).digest())
    need(index.files, "TPLUS_EXPORTACION_VACIA")
    return index


def project_rows(index, project, dest):
    need(1 <= dest <= 16 and isinstance(project, dict), "TPLUS_DESTINO")
    p = project.get("project")
    need(isinstance(p, dict) and p.get("gameEngine") == "wolfrpg"
         and p.get("parser", "wolfTL") == "wolfTL"
         and isinstance(p.get("files"), dict), "TPLUS_PROYECTO_WOLFTL")
    for path, resource in p["files"].items():
        # Ignore UI/cache metadata outside the three exported resource groups.
        try:
            rel = relative(path)
        except ValueError:
            index.stats["proyecto_recurso_ajeno"] += 1
            continue
        need(isinstance(resource, dict), "TPLUS_PROYECTO_ARCHIVO")
        if rel not in index.files:
            index.stats["proyecto_recurso_no_encontrado"] += 1
            continue
        contexts, counts = index.files[rel]
        rows = list_of(resource, "data")
        refs = list_of(resource, "context")
        tags = list_of(resource, "tags")
        need(len(rows) <= 200000, "TPLUS_FILAS")
        seen = collections.Counter(r[0] for r in rows if isinstance(r, list) and r and isinstance(r[0], str))
        for i,row in enumerate(rows):
            need(isinstance(row, list) and len(row) <= 64, "TPLUS_FILA_PROYECTO")
            if not row or not isinstance(row[0], str) or not row[0]:
                continue
            src = row[0]
            # Translator++ uses the last nonempty translation column.
            # Never overwrite or silently supersede a user's other columns.
            if any(v not in ("", None) for v in row[1:]):
                index.stats["proyecto_traduccion_previa"] += 1
                continue
            if i < len(tags) and tags[i]:
                index.stats["proyecto_etiquetado"] += 1
                continue
            slots = contexts.get(src)
            if not slots or seen[src] != 1 or counts[src] != len(slots):
                index.stats["proyecto_no_verificado"] += 1
                continue
            prefixes = (rel + "/", "dump/" + rel + "/")
            found = set()
            if i < len(refs) and isinstance(refs[i], list):
                for ctx in refs[i]:
                    if isinstance(ctx, str):
                        ctx = ctx.replace("\\", "/")
                        found.add(next((ctx[len(pr):] for pr in prefixes if ctx.startswith(pr)), None))
                    else:
                        found.add(None)
            if found != set(slots) or len(set(slots.values())) != 1:
                index.stats["proyecto_contexto_distinto"] += 1
                continue
            yield row, next(iter(slots.values())), src


def translated(bank, entries, stats):
    # Batch non-destructively. Preserve engine markers, speaker names and numbers.
    entries = list(entries)
    for start in range(0, len(entries), 32):
        batch = entries[start:start+32]
        keys = dict.fromkeys(k for _, role, src in batch for k in bank.segments(role, src))
        if keys:
            bank.infer(list(keys))
        for obj, role, src in batch:
            dst = bank.lookup(role, src)
            actor = speaker(src)
            if (not isinstance(dst, str) or not dst.strip() or src == dst
                    or not safe_value(src) or not safe_value(dst)
                    or ESCAPE.findall(src) != ESCAPE.findall(dst)
                    or numeric_signature(src) != numeric_signature(dst)
                    or (actor and not dst.startswith(actor))
                    or english_residual(src[len(actor):], dst[len(actor):], bank.names)
                    or lost_names(src, dst, bank.names)):
                stats["revisar"] += 1
                continue
            stats["traducidas"] += 1
            yield obj, src, dst


def output_bytes(index, bank, project=None, dest=1):
    if project is not None:
        work = list(project_rows(index, project, dest))
        index.stats["candidatas_proyecto"] = len(work)
        for row, _, target in translated(bank, work, index.stats):
            row.extend([""] * max(0, dest+1-len(row)))
            row[dest] = target
        return (json.dumps(project, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    work = [(None, role, src) for role, src in index.pairs()]
    index.stats["candidatas_csv"] = len(work)
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerows((src, dst) for _, src, dst in translated(bank, work, index.stats))
    return buf.getvalue().encode("utf-8-sig")


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    cli.add_argument("dump", type=Path)
    cli.add_argument("--proyecto", type=Path)
    cli.add_argument("--motor", type=Path)
    cli.add_argument("--salida", type=Path)
    cli.add_argument("--destino", type=int, default=1)
    cli.add_argument("--nombre", action="append", default=[])
    args = cli.parse_args()
    try:
        index = read_dump(args.dump)
        project = None
        if args.proyecto:
            need(args.proyecto.suffix.casefold() == ".trans" and args.proyecto.is_file()
                 and not args.proyecto.is_symlink() and args.proyecto.stat().st_size <= MAX_FILE, "TPLUS_PROYECTO")
            project = parse(args.proyecto.read_bytes())
        if args.salida:
            need(args.salida.suffix.casefold() == (".trans" if project is not None else ".csv")
                 and not args.salida.exists(), "TPLUS_SALIDA_NUEVA")
            need(args.motor and (args.motor/"models").is_dir(), "TPLUS_MOTOR")
            with tempfile.TemporaryDirectory(prefix="wolf-tplus-") as side:
                bank = WolfBank(args.motor, side, index.hash.hexdigest(), collections.defaultdict(int))
                try:
                    bank.names.update(v.strip().casefold() for v in args.nombre if v.strip())
                    data = output_bytes(index, bank, project, args.destino)
                finally:
                    bank.close()
            need(index.stats["traducidas"] > 0, "TPLUS_SIN_TRADUCCIONES")
            with args.salida.open("xb") as f:
                f.write(data)
        elif project is not None:
            index.stats["candidatas_proyecto"] = sum(1 for _ in project_rows(index, project, args.destino))
        else:
            index.stats["candidatas_csv"] = sum(1 for _ in index.pairs())
        print(json.dumps(index.inspect(), sort_keys=True))
    except (OSError, ValueError, ImportError, RuntimeError, RecursionError) as exc:
        code = str(exc)
        cli.error(code if re.fullmatch(r"TPLUS_[A-Z_]+", code) else type(exc).__name__)


if __name__ == "__main__":
    main()
