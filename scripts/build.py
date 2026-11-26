"""Validate source data and build the local SQLite and offline Wiki snapshots."""

import json
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from wiki_view import project

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DIST = ROOT / "dist"


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def serialize(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def unique_map(items, label):
    indexed = {item["id"]: item for item in items}
    if len(indexed) != len(items):
        raise ValueError(f"Duplicate {label} IDs")
    return indexed


def load_snapshot():
    catalog = read("catalog.json")
    imported = read("imported.json")
    editorial = read("editorial.json")
    references = read("reference-index.json")
    client = read("client.json")
    sources = unique_map(imported["sources"] + client["sources"] + editorial["sources"], "source")
    entries = unique_map(imported["entries"], "entry")
    validated_refs = unique_map(references, "reference")
    for item in list(validated_refs.values()) + client["entries"] + editorial["entries"]:
        entry_id = item["id"]
        default = dict(id=entry_id, seasonId=catalog["activeSeason"], categoryId=entry_id.split(":")[1],
                       aliases=[], gameVersion="4.7", properties={}, summary=None, verification="community",
                       sources=[], facts=[], relations=[])
        entry = entries.setdefault(entry_id, default)
        for field, value in item.items():
            if field == "properties":
                entry[field].update(value)
            elif field in ("sources", "facts", "relations", "aliases"):
                entry[field].extend(element for element in value if element not in entry[field])
            elif field == "summary" and not value:
                continue
            else:
                entry[field] = value
    for item in client["entries"]:
        verified = entries[item["id"]]
        if item["verification"] == "client" and verified["verification"] == "pending":
            verified["verification"] = "client"
    sources = project(entries, sources, read("role-notes.json"))
    numbers = read("combat-numbers.json")
    for source in numbers["sources"]:
        sources.setdefault(source["id"], source)
    for entry_id, facts in numbers["entries"].items():
        entry = entries[entry_id]
        entry["facts"].extend(facts)
        entry["sources"].extend({"sourceId": f["sourceId"], "locator": ""} for f in facts)
        if not entry.get("summary") and entry["categoryId"] in ("aura", "strategy"):
            effect = next((f["value"] for f in facts if f["label"] in ("光环效果", "策略效果")), None)
            if isinstance(effect, str) and effect:
                entry["summary"] = effect
    for source in sources.values():
        if urlsplit(source["url"]).scheme != "https":
            raise ValueError(f"Expected HTTPS for {source['id']}")
        source.setdefault("checkedOn", catalog["snapshot"])
        source.setdefault("revision", None)
    category_ids = unique_map(catalog["categories"], "category")
    season_ids = unique_map(catalog["seasons"], "season")
    for entry in entries.values():
        if entry["categoryId"] not in category_ids or entry["seasonId"] not in season_ids:
            raise ValueError(f"Invalid category or season for {entry['id']}")
        if not entry.get("name") or not entry["sources"]:
            raise ValueError(f"Missing name or source for {entry['id']}")
        citations = {(citation["sourceId"], citation.get("locator", "")) for citation in entry["sources"]}
        entry["sources"] = [dict(sourceId=source_id, locator=locator) for source_id, locator in sorted(citations)]
        for citation in entry["sources"] + entry["facts"]:
            if citation["sourceId"] not in sources:
                raise ValueError(f"Unknown source {citation['sourceId']} on {entry['id']}")
        for relation in entry["relations"]:
            if relation["targetId"] not in entries:
                raise ValueError(f"Unknown relation {relation['targetId']} on {entry['id']}")
    coverage = [{**item, "note": f"{item['done']} {item['todo']}"} for item in editorial["coverage"]]
    return {**catalog, "sources": list(sources.values()), "entries": list(entries.values()), "coverage": coverage}


def database(path, snapshot):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript((DATA / "schema.sql").read_text(encoding="utf-8"))
        db.executemany("INSERT INTO metadata VALUES (?,?)",
                       [(key, serialize(snapshot[key])) for key in ("schemaVersion", "snapshot", "activeSeason")])
        db.executemany("INSERT INTO seasons VALUES (?,?,?,?,?)",
                       [(s["id"], s["name"], s["gameVersion"], s["startDate"], s["endDate"]) for s in snapshot["seasons"]])
        db.executemany("INSERT INTO categories VALUES (?,?,?,?,?)",
                       [(c["id"], c["name"], c["group"], c["description"], i) for i, c in enumerate(snapshot["categories"])])
        db.executemany("INSERT INTO sources VALUES (?,?,?,?,?,?)",
                       [(s["id"], s["title"], s["url"], s["kind"], s["revision"], s["checkedOn"]) for s in snapshot["sources"]])
        db.executemany("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?)",
                       [(e["id"], e["seasonId"], e["categoryId"], e["name"], e["summary"], e["verification"],
                         e["gameVersion"], serialize(e["properties"]), serialize(e["aliases"])) for e in snapshot["entries"]])
        for entry in snapshot["entries"]:
            db.executemany("INSERT INTO entry_sources VALUES (?,?,?)",
                           [(entry["id"], c["sourceId"], c.get("locator", "")) for c in entry["sources"]])
            db.executemany("INSERT INTO facts VALUES (?,?,?,?,?,?)",
                           [(entry["id"], i, f["label"], serialize(f["value"]), f["sourceId"], f.get("locator", ""))
                            for i, f in enumerate(entry["facts"])])
            db.executemany("INSERT INTO relations VALUES (?,?,?)",
                           [(entry["id"], r["targetId"], r["type"]) for r in entry["relations"]])
        db.executemany("INSERT INTO coverage VALUES (?,?,?,?,?,?,?)",
                       [(c["seasonId"], c["categoryId"], c["scope"], c["state"], c["note"], c["done"], c["todo"])
                        for c in snapshot["coverage"]])
        if db.execute("PRAGMA foreign_key_check").fetchall() or db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("SQLite integrity validation failed")


def summary(entry):
    return {k: entry[k] for k in ("id", "seasonId", "categoryId", "name", "summary", "verification", "aliases", "properties")}


def write_atomic(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w", delete=False) as temporary:
        temporary.write(text)
        staged = Path(temporary.name)
    staged.replace(path)


def main():
    snapshot = load_snapshot()
    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DATA) as folder:
        temp_db = Path(folder) / "currency-wars.sqlite3"
        database(temp_db, snapshot)
        temp_db.replace(DATA / temp_db.name)
    for asset in (ROOT / "web").iterdir():
        if asset.is_file():
            shutil.copy2(asset, DIST / asset.name)
    output = serialize(snapshot)
    write_atomic(DIST / "data.js", "window.CURRENCY_WARS_DATA = " + output + ";\n")
    api = DIST / "api" / "v1"
    api.mkdir(parents=True, exist_ok=True)
    write_atomic(api / "snapshot.json", output + "\n")
    print(f"Built {len(snapshot['entries'])} entries, {len(snapshot['sources'])} sources")


if __name__ == "__main__":
    main()
