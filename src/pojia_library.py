"""Offline vocabulary, prompt and composition library. Imported text is data."""
from __future__ import annotations

import contextlib
from collections import Counter
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "pojia-library/1"
MAX_TEXT = 2 * 1024 * 1024
VAR = re.compile(r"\{\{\s*([\w.-]+)\s*\}\}")
KINDS = {"phrase", "preset", "term"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate(record):
    if not isinstance(record, dict):
        raise ValueError("词条必须是对象")
    r = dict(record)
    r.setdefault("id", uuid.uuid4().hex)
    if not re.fullmatch(r"[\w.-]{1,100}", r["id"]):
        raise ValueError("词条 ID 格式错误")
    for key in ("name", "body", "category", "source", "author", "license"):
        r.setdefault(key, "")
        if not isinstance(r[key], str):
            raise ValueError(f"{key} 必须是文本")
    if not r["name"].strip() or len(r["name"]) > 160:
        raise ValueError("名称不能为空，且不得超过 160 字")
    if len(r["body"].encode("utf-8")) > MAX_TEXT:
        raise ValueError("单条正文超过 2 MiB")
    if r.get("kind") not in KINDS:
        raise ValueError("类型应为 phrase / term / preset")
    for key in ("tags", "clients", "items"):
        r.setdefault(key, [])
        if not isinstance(r[key], list) or not all(isinstance(x, str) for x in r[key]):
            raise ValueError(f"{key} 必须是文本列表")
        r[key] = list(dict.fromkeys(r[key]))
    r.setdefault("variables", {})
    if not isinstance(r["variables"], dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in r["variables"].items()):
        raise ValueError("变量必须是名称到文本的映射")
    r["sha256"] = digest(r["body"])
    return r


class Library:
    def __init__(self, home: Path, resources: Path):
        self.home, self.resources = Path(home), Path(resources)
        self.home.mkdir(parents=True, exist_ok=True)
        self.db = self.home / "library.sqlite3"
        self._catalog = None
        with self.connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS history(
                    revision INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL,
                    at TEXT NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
            """)
            seed = self.resources / "library_seed.json"
            if seed.is_file() and not c.execute("SELECT 1 FROM meta WHERE key='seed-1'").fetchone():
                for raw in json.loads(seed.read_text(encoding="utf-8"))["records"]:
                    r = validate(raw)
                    c.execute("INSERT OR IGNORE INTO records VALUES (?, ?)",
                              (r["id"], json.dumps(r, ensure_ascii=False)))
                c.execute("INSERT INTO meta VALUES ('seed-1', '1')")

    @contextlib.contextmanager
    def connect(self):
        c = sqlite3.connect(self.db, timeout=10)
        try:
            c.execute("PRAGMA journal_mode=WAL")
            with c:
                yield c
        finally:
            c.close()

    def get(self, key):
        with self.connect() as c:
            row = c.execute("SELECT data FROM records WHERE id=?", (key,)).fetchone()
        if row:
            return json.loads(row[0])
        for r in self.catalog():
            if r["id"] == key:
                return dict(r)
        raise ValueError("词条不存在：" + key)

    def list(self, query="", category="", kind="", client="", resources=False):
        with self.connect() as c:
            records = [json.loads(x[0]) for x in c.execute("SELECT data FROM records ORDER BY rowid")]
        if resources:
            records += self.catalog()
        words = query.casefold().split()
        return [r for r in records
                if (not kind or r["kind"] == kind)
                and (not category or r["category"] == category)
                and (not client or not r["clients"] or client in r["clients"])
                and all(w in " ".join((r["name"], r["body"], r["category"],
                                        " ".join(r["tags"]))).casefold() for w in words)]

    def save(self, raw):
        if str(raw.get("id", "")).startswith("resource."):
            raise ValueError("参考资料为只读，请先另存副本")
        r = validate(raw)
        r["updated_at"] = now()
        r.setdefault("created_at", r["updated_at"])
        with self.connect() as c:
            old = c.execute("SELECT data FROM records WHERE id=?", (r["id"],)).fetchone()
            if old:
                previous = json.loads(old[0])
                semantic = lambda x: {k: v for k, v in x.items() if k not in {'updated_at', 'created_at'}}
                if semantic(previous) == semantic(r):
                    return previous
                c.execute("INSERT INTO history(id,at,data) VALUES (?,?,?)", (r["id"], now(), old[0]))
            c.execute("INSERT OR REPLACE INTO records VALUES (?,?)",
                      (r["id"], json.dumps(r, ensure_ascii=False)))
        return r

    def delete(self, key):
        if key.startswith('resource.'):
            raise ValueError('原包参考资料为只读，不能删除')
        with self.connect() as c:
            # A composition must not silently lose one of its inputs.
            for (data,) in c.execute("SELECT data FROM records"):
                r = json.loads(data)
                if key in r.get("items", []):
                    raise ValueError("此词条仍被预设引用：" + r["name"])
            old = c.execute("SELECT data FROM records WHERE id=?", (key,)).fetchone()
            if old:
                c.execute("INSERT INTO history(id,at,data) VALUES (?,?,?)", (key, now(), old[0]))
                c.execute("DELETE FROM records WHERE id=?", (key,))

    def history(self, key):
        with self.connect() as c:
            return [{"revision": rev, "at": at, "record": json.loads(data)} for rev, at, data in
                    c.execute("SELECT revision,at,data FROM history WHERE id=? ORDER BY revision DESC", (key,))]

    def trash(self):
        with self.connect() as c:
            rows = c.execute("""SELECT h.data FROM history h
                WHERE h.revision = (SELECT max(revision) FROM history WHERE id=h.id)
                AND NOT EXISTS (SELECT 1 FROM records r WHERE r.id=h.id)
                ORDER BY h.revision DESC""").fetchall()
        return [json.loads(x[0]) for x in rows]

    def compose(self, key, variables=None, client=""):
        seen, pieces, notes, defaults = set(), [], [], {}

        def visit(k, stack):
            if k in stack:
                raise ValueError("预设存在循环引用：" + " → ".join(stack + [k]))
            if len(stack) > 60:
                raise ValueError("预设组合层级超过 60 层")
            if k in seen:
                return
            r = self.get(k)
            if client and r["clients"] and client not in r["clients"]:
                raise ValueError(f"{r['name']} 不适用于 {client}")
            for child in r.get("items", []):
                visit(child, stack + [k])
            defaults.update(r.get("variables", {}))
            if r["body"].strip():
                pieces.append(f"## {r['name']}\n\n{r['body'].strip()}")
            seen.add(k)
            notes.append({k: r[k] for k in ("id", "name", "source", "author", "license", "sha256")})

        visit(key, [])
        defaults.update(variables or {})
        text = "\n\n".join(pieces) + "\n"
        needed = sorted(set(VAR.findall(text)))
        missing = [v for v in needed if v not in defaults]
        if missing:
            raise ValueError("请填写变量：" + "、".join(missing))
        text = VAR.sub(lambda m: defaults[m[1]], text)
        if len(text.encode('utf-8')) > 12 * MAX_TEXT:
            raise ValueError('生成正文超过 24 MiB，请精简组合')
        if not text.strip():
            raise ValueError("预设正文不能为空")
        lines = [re.sub(r"\s+", " ", x.strip()) for x in text.splitlines() if x.strip()]
        duplicates = sorted(x for x, count in Counter(lines).items() if count > 1 and not x.startswith('#'))
        return {"text": text, "sha256": digest(text), "variables": needed, "sources": notes,
                "characters": len(text), "bytes": len(text.encode("utf-8")),
                "warnings": ["重复句：" + s[:100] for s in duplicates[:12]]}

    def export_file(self, path, keys):
        records, seen = [], set()

        def visit(key):
            if key in seen:
                return
            seen.add(key)
            r = self.get(key)
            for child in r.get("items", []):
                visit(child)
            if r["id"].startswith("resource."):
                r = dict(r, id="import." + r["id"].split(".", 1)[1], kind="phrase")
            records.append(r)

        for key in keys:
            visit(key)
        for r in records:
            r["items"] = ["import." + x.split(".", 1)[1] if x.startswith("resource.") else x
                          for x in r.get("items", [])]
        Path(path).write_text(json.dumps({"schema": SCHEMA, "records": records},
                                        ensure_ascii=False, indent=2), encoding="utf-8")
        return len(records)

    def import_file(self, path):
        path = Path(path)
        if path.stat().st_size > 12 * MAX_TEXT:
            raise ValueError("导入包超过 24 MiB")
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix.lower() != ".json":
            r = self.save({"kind": "phrase", "name": path.stem, "body": text,
                           "category": "导入", "source": path.name, "license": "未声明"})
            return [r]
        pack = json.loads(text)
        if not isinstance(pack, dict) or pack.get("schema") != SCHEMA or not isinstance(pack.get("records"), list):
            raise ValueError("不是支持的 pojia-library/1 词库包")
        if len(pack["records"]) > 2000:
            raise ValueError("单包最多 2000 条")
        records = []
        for raw in pack["records"]:
            r = validate(raw)
            if raw.get("sha256") != r["sha256"]:
                raise ValueError("正文校验失败：" + r["name"])
            records.append(r)
        if len({r["id"] for r in records}) != len(records):
            raise ValueError("导入包含重复 ID")
        # Remap the entire graph, including colliding presets and dependencies.
        mapping = {r["id"]: uuid.uuid4().hex for r in records}
        for r in records:
            unknown = set(r["items"]) - mapping.keys()
            if unknown:
                raise ValueError("预设缺少依赖词条：" + "、".join(sorted(unknown)))
            r["id"] = mapping[r["id"]]
            r["items"] = [mapping[k] for k in r["items"]]
            r["updated_at"] = now()
        graph = {r["id"]: r["items"] for r in records}

        checked = set()
        def check(k, trail):
            if k in trail:
                raise ValueError("导入包存在循环引用")
            if len(trail) > 60:
                raise ValueError("预设组合层级超过 60 层")
            if k in checked:
                return
            for child in graph[k]:
                check(child, trail | {k})
            checked.add(k)
        for k in graph:
            check(k, set())
        with self.connect() as c:
            for r in records:
                c.execute("INSERT INTO records VALUES (?,?)", (r["id"], json.dumps(r, ensure_ascii=False)))
        return records

    def catalog(self):
        if self._catalog is not None:
            return self._catalog
        self._catalog = []
        base = self.resources / "payloads"
        for p in sorted(base.rglob("*")):
            if p.suffix.lower() not in {".md", ".txt", ".tpl"} or not p.is_file() or p.stat().st_size > MAX_TEXT:
                continue
            rel = p.relative_to(base).as_posix()
            body = p.read_text(encoding="utf-8", errors="replace")
            self._catalog.append({"id": "resource." + digest(rel)[:24], "kind": "resource",
                                  "name": p.name, "body": body, "category": rel.split('/')[0],
                                  "source": "550550123/pojia-public · payloads/" + rel,
                                  "author": "原项目作者", "license": "上游未声明",
                                  "tags": rel.replace('/', ' ').split(), "clients": [], "items": [],
                                  "variables": {}, "sha256": digest(body)})
        return self._catalog
