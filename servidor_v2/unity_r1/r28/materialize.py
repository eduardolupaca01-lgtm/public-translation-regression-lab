"""Rehydrate only the exact R27-approved public fixture outputs."""
import contextlib
import copy
import shutil
import stat
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r27"))
import tables
from tables import labels, Catalog, updated_local_catalog, legacy_typetrees, crc
from player import digest, inspect, ordinary, relative_parts

RUN = "46511673646"
COMMIT = "3a5a213552915dd296ae52b6d6c6a39f170485d4"
BUNDLE = "StandaloneWindows64/localization-string-tables-english(en)_assets_all.bundle"
BEFORE = "10abd535843dcde02c42c114f9b1bdfacbc8acc51b18429e219f79686fdb0c8e"
AFTER = "641d25ecf346c37148a112895355230489f6c558d094dd4515c291391160cba7"
CATALOG_AFTER = "68131970109a45bfba4d312df4d08e3fad71473142b1729d182f23a27e2c85eb"
ORIGINAL_CRC = 3376032826
TRANSLATED_CRC = 1484845490

def load_evidence(discovery_path, plan_path, report_path):
    doc = labels.validate_discovery(labels.read(discovery_path), RUN, COMMIT)
    plan = labels.validate_plan(labels.read(plan_path), doc)
    report = labels.read(report_path)
    required = ("pass", "typed_roundtrip", "unselected_objects_unchanged",
                "catalog_crc_updated", "exact_originals_restored")
    if any(report.get(k) is not True for k in required):
        raise ValueError("r27-approval-required")
    if (report.get("schema"), report.get("mode"), report.get("archive_sha256"),
            report.get("translated_labels"), report.get("catalog_candidate_sha256")) != (
            "unity-r27-il2cpp-tables-v1", "roundtrip", labels.ARCHIVE_PIN, 8, CATALOG_AFTER):
        raise ValueError("r27-evidence-identity")
    proof = report.get("bundle_crc", {})
    if set(proof) != {BUNDLE}:
        raise ValueError("r27-bundle-scope")
    p = proof[BUNDLE]
    if (p.get("old_sha256"), p.get("new_sha256"), p.get("original_catalog_crc"),
            p.get("calculated_original_crc"), p.get("calculated_translated_crc"),
            p.get("local_direct")) != (BEFORE, AFTER, ORIGINAL_CRC, ORIGINAL_CRC,
                                      TRANSLATED_CRC, True):
        raise ValueError("r27-bundle-proof")
    if len(plan["rows"]) != 8 or plan["neural_calls"] != 8:
        raise ValueError("r27-label-count")
    return doc, plan

def extract(archive, dest):
    if not ordinary(archive) or digest(archive) != labels.ARCHIVE_PIN:
        raise ValueError("publisher-archive-pin")
    dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        items = z.infolist()
        if not 1 <= len(items) <= 20000:
            raise ValueError("archive-entry-count")
        names = set()
        total = 0
        for info in items:
            name = info.filename.rstrip("/")
            relative_parts(name)
            key = name.casefold()
            if key in names or stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
                raise ValueError("archive-entry")
            names.add(key)
            total += info.file_size
            if not 0 <= info.file_size <= 1024**3 or total > 3*1024**3:
                raise ValueError("archive-size")
        for info in items:
            target = dest.joinpath(*relative_parts(info.filename.rstrip("/")))
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst, 1024**2)
                if target.stat().st_size != info.file_size:
                    raise ValueError("archive-extracted-size")
    candidates = [p for p in dest.rglob("catalog.json")
                  if p.parent.name.casefold() == "aa"
                  and p.parent.parent.name.casefold() == "streamingassets"
                  and p.parents[2].name.casefold().endswith("_data")]
    if len(candidates) != 1:
        raise ValueError("publisher-catalog-location")
    catalog = candidates[0]
    data = catalog.parents[2]
    player = data.parent / (data.name[:-5] + ".exe")
    identity = inspect(player)
    if (identity["version"], identity["arch"], identity["backend"]) != (
            "2020.3.12f1", "x64", "il2cpp"):
        raise ValueError("actual-il2cpp-player-identity")
    if digest(catalog) != labels.CATALOG_PIN:
        raise ValueError("extracted-catalog-pin")
    return player, catalog

def prepare(root, doc, plan):
    archive, _, raw, mapping, paths = tables.acquire(root)
    env, bundles, records = tables.read_tables(mapping, paths)
    if tables.discovery(records, RUN, COMMIT) != doc:
        raise ValueError("r27-discovery-drift")
    expected = {}
    for row in plan["rows"]:
        name = row["table"]
        if row["bundle"] != BUNDLE:
            raise ValueError("r27-plan-bundle")
        tree = expected.setdefault(name, copy.deepcopy(records[name]["tree"]))
        hits = [r for r in tree["m_TableData"] if r["m_Id"] == row["id"]]
        if len(hits) != 1 or hits[0]["m_Localized"] != row["source"]:
            raise ValueError("r27-plan-row-drift")
        hits[0]["m_Localized"] = labels.answer(row, row["answer"])
    for name, tree in expected.items():
        obj = records[name]["object"]
        original = obj.get_raw_data()
        with legacy_typetrees():
            if obj.save_typetree(records[name]["tree"]) != original:
                raise ValueError("r27-no-op-drift")
            obj.save_typetree(tree)
    old = paths[BUNDLE].read_bytes()
    new = bundles[BUNDLE].save(packer="none")
    if (labels.sha(old), labels.sha(new), crc(old), crc(new)) != (
            BEFORE, AFTER, ORIGINAL_CRC, TRANSLATED_CRC):
        raise ValueError("r27-exact-bundle-reproduction")
    entries = {m["bundle_entry"] for m in mapping.values() if m["bundle"] == BUNDLE}
    if len(entries) != 1:
        raise ValueError("r27-catalog-bundle-entry")
    entry = next(iter(entries))
    option = Catalog(raw).options(entry)
    if option["crc"] != ORIGINAL_CRC or option["size"] != len(old) or option["use_web_for_local"]:
        raise ValueError("r27-catalog-original-option")
    updated = updated_local_catalog(raw, {entry: (len(new), TRANSLATED_CRC)})
    if labels.sha(updated) != CATALOG_AFTER:
        raise ValueError("r27-exact-catalog-reproduction")
    player, catalog = extract(archive, root / "player")
    target = catalog.parent.joinpath(*relative_parts(BUNDLE))
    if not ordinary(target) or target.read_bytes() != old or catalog.read_bytes() != raw:
        raise ValueError("actual-player-resource-drift")
    return player, [(target, old, new), (catalog, raw, updated)]

def snapshot(game):
    result = {}
    for p in game.rglob("*"):
        if ordinary(p, True):
            continue
        if not ordinary(p):
            raise ValueError("nonordinary-player-entry")
        result[p.relative_to(game).as_posix()] = digest(p)
    if not result:
        raise ValueError("empty-player-inventory")
    return result

@contextlib.contextmanager
def installed(changes):
    """Reversible QA-only publication with exact pre/post bytes."""
    if len({p for p,_,_ in changes}) != len(changes):
        raise ValueError("duplicate-change")
    if any(not ordinary(p) or p.read_bytes() != old for p,old,_ in changes):
        raise ValueError("preexisting-resource-drift")
    applied = []
    try:
        for path, old, new in changes:
            tables.replace_exact(path, old, new)
            applied.append((path, old, new))
        yield
    finally:
        errors=[]
        for path, old, new in reversed(applied):
            try:
                tables.replace_exact(path, new, old)
            except Exception as e:
                errors.append(str(e))
        if errors or any(not ordinary(p) or p.read_bytes()!=old for p,old,_ in applied):
            raise RuntimeError("r28-exact-restore:"+";".join(errors))
