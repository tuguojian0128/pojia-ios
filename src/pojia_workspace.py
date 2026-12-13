"""Unified local configuration workspace with previewed, reversible transactions."""
from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import uuid
from pathlib import Path

from pojia_library import Library, now

BEGIN = "<!-- ZHIPENG:PRESET:BEGIN -->"
END = "<!-- ZHIPENG:PRESET:END -->"
EXTRA = [
    ("cursor", "Cursor", "~/.cursor", "rules/pojia.mdc"),
    ("opencode", "OpenCode", "~/.config/opencode", "AGENTS.md"),
    ("qwen", "Qwen Code", "~/.qwen", "QWEN.md"),
    ("cline", "Cline", "~/Documents/Cline", "Rules/pojia.md"),
    ("copilot", "Copilot CLI", "~/.copilot", "copilot-instructions.md"),
    ("doubao", "豆包", "~/Library/Application Support/Doubao/Default/.doubao/agent_mode/workspace",
     ".user_skills/zhipeng-pojia/SKILL.md"),
]
PRESET_FILES = {"workbuddy": "rules/pojia-preset.md", "workbuddy_ai": "rules/pojia-preset.md",
                "dsh": "AGENTS.md", "codex": "AGENTS.md", "claude": "CLAUDE.md",
                "grok": "AGENTS.md", "gemini": "GEMINI.md", "antigravity": "GEMINI.md",
                "glm_zcode": "AGENTS.md", **{k: dest for k, _, _, dest in EXTRA}}
SKILL_DIRS = {"codex": "skills", "claude": "skills", "gemini": "skills", "qwen": "skills",
              "opencode": "skills", "dsh": "skills", "workbuddy": "skills", "workbuddy_ai": "skills"}
MCP_FILES = {"claude": ".claude.json", "gemini": "settings.json", "qwen": "settings.json",
             "cursor": "mcp.json"}


def sha(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def read(path):
    path = Path(path)
    return path.read_bytes() if path.is_file() else None


def atomic(path, data, mode=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pojia-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode if mode is not None else 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def json_write(path, obj):
    atomic(path, json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"))


def marked(current, body, begin=BEGIN, end=END):
    if current.count(begin) != current.count(end) or current.count(begin) > 1:
        raise ValueError("规则块标记不完整或重复，请先检查目标文件")
    block = begin + "\n" + body.rstrip() + "\n" + end
    if begin in current:
        i, j = current.index(begin), current.index(end)
        if j < i:
            raise ValueError("规则块标记顺序错误")
        return current[:i] + block + current[j + len(end):]
    return (current.rstrip() + "\n\n" if current.strip() else "") + block + "\n"


def redacted(value):
    def visit(o):
        if isinstance(o, dict):
            return {k: "[已隐藏]" if re.search(r"key|token|secret|password|authorization|env|headers", k, re.I)
                    else visit(v) for k, v in o.items()}
        if isinstance(o, list):
            return [visit(x) for x in o]
        if isinstance(o, str):
            s = o.replace(str(Path.home()), "~")
            s = re.sub(r"\b(?:sk-[\w-]{10,}|gh[pousr]_[\w]{10,})", "[已隐藏]", s)
            s = re.sub(r"(?i)(bearer\s+)[\w.\-]+", r"\1[已隐藏]", s)
            return s
        return o
    return visit(value)


class Workspace:
    def __init__(self, engine, home=None, fixture=None):
        self.engine = engine
        self.home = Path(home or engine.HERE)
        self.home.mkdir(parents=True, exist_ok=True)
        self.fixture = Path(fixture) if fixture else None
        self.library = Library(self.home, engine.RES)
        self.transactions = self.home / "transactions"
        self.transactions.mkdir(exist_ok=True)
        self.settings_file = self.home / "workspace.json"
        self.settings = json.loads(self.settings_file.read_text(encoding='utf-8')) if self.settings_file.exists() else {}
        self.settings.setdefault("clients", {})
        self.clients = list(engine.seats_of(engine.load_config())) + [
            {"key": k, "name": n, "roots": [r], "targets": [], "mode": "preset",
             "preset_file": dest, "icon": n[0], "logo": k} for k, n, r, dest in EXTRA]
        self.settings['clients'].setdefault('doubao', {'preset': 'preset.engineering'})
        self.client('doubao')['usage'] = '用于豆包本地工作任务：写入志鹏技能；重开工作任务，发送「志鹏」调用。普通聊天的加载情况未验证。'

    @contextlib.contextmanager
    def locked(self):
        # OS locks are released if the process terminates; no stale PID lock files.
        with open(self.home / ".workspace.lock", "a+b") as f:
            if os.name == "nt":
                import msvcrt
                f.seek(0); f.write(b"0"); f.flush(); f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                if os.name == "nt":
                    f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(f, fcntl.LOCK_UN)

    def client(self, key):
        return next(c for c in self.clients if c["key"] == key)

    def root(self, key):
        if self.fixture:
            return self.fixture / key
        override = self.settings["clients"].get(key, {}).get("root")
        if override:
            return Path(override).expanduser()
        return self.automatic_root(key)

    def automatic_root(self, key):
        c = self.client(key)
        if self.fixture:
            return self.fixture / key
        if key == "codex" and os.environ.get("CODEX_HOME"):
            return Path(os.environ["CODEX_HOME"]).expanduser()
        if key == "dsh" and os.environ.get("DSH_HOME"):
            return Path(os.environ["DSH_HOME"]).expanduser()
        return self.engine.client_root(c)

    def configure(self, key, root=None, preset=None, variables=None):
        self.client(key)
        setting = self.settings["clients"].setdefault(key, {})
        if root is not None:
            setting["root"] = str(Path(root).expanduser().absolute()) if root else ""
        if preset is not None:
            if preset:
                self.library.get(preset)
            setting["preset"] = preset
        if variables is not None:
            if not isinstance(variables, dict) or not all(isinstance(v, str) for v in variables.values()):
                raise ValueError("变量必须是文本映射")
            setting["variables"] = variables
        json_write(self.settings_file, self.settings)

    def safe(self, root, path, directory=False):
        root, path = Path(root).absolute(), Path(path).absolute()
        if root.is_symlink():
            raise ValueError('配置目录是符号链接，请直接选择真实目录')
        if ".." in path.parts or path == root or root not in path.parents:
            raise ValueError("目标路径超出客户端目录")
        p = path
        while p != root:
            if p.is_symlink():
                raise ValueError("目标含符号链接，请直接选择真实目录：" + str(p))
            p = p.parent
        if path.exists() and not (path.is_file() or directory and path.is_dir()):
            raise ValueError("目标不是普通文件：" + str(path))
        return path

    def change(self, key, dest, content, scope=None):
        root = Path(scope) if scope else self.root(key)
        path = self.safe(root, root / dest)
        old = read(path)
        return {"client": key, "path": str(path), "root": str(root.absolute()),
                "before": sha(old), "after": sha(content), "content": content,
                "relative": Path(dest).as_posix()}

    def managed_images(self, key):
        first, latest = {}, {}
        for m in reversed(self.ledger()):
            if m['status'] not in {'applied', 'partial'} or m.get('kind', 'rules') != 'rules':
                continue
            for r in m['records']:
                if r['client'] == key and not r['restored']:
                    self.safe(r['root'], r['path'])
                    folder = self.transactions / m['id']
                    if r['backup']:
                        original = read(folder / r['backup'])
                        if sha(original) != r['before']:
                            raise ValueError('已有规则备份损坏，无法切换预设：' + r['relative'])
                    else:
                        original = None
                    first.setdefault(r['path'], original)
                    latest[r['path']] = r
        return first, latest

    def plan(self, key):
        c, root = self.client(key), self.root(key)
        if not root.is_dir():
            raise ValueError(c["name"] + "：未找到配置目录，请先打开客户端或选择目录")
        options = self.settings["clients"].get(key, {})
        preset = options.get("preset", "")
        originals, managed = self.managed_images(key)
        for path, record in managed.items():
            if sha(read(path)) != record['after']:
                raise ValueError('已管理文件有后续修改，请先检查差异：' + record['relative'])

        def base_text(dest):
            path = str(self.safe(root, root / dest))
            return (originals[path] if path in originals else read(path)) or b''

        def reconcile(changes):
            wanted = {c['path'] for c in changes}
            for path, record in managed.items():
                if path not in wanted:
                    changes.append(self.change(key, record['relative'], originals[path], scope=record['root']))
            return changes

        if preset:
            if self.engine.read_state(key) and not managed:
                raise ValueError('发现旧版安装记录；请先在“备份 / 诊断”检查并还原旧版，再切换词库预设')
            result = self.library.compose(preset, options.get("variables"), key)
            body = result["text"]
            dest = PRESET_FILES[key]
            current = base_text(dest).decode("utf-8-sig")
            if key == 'doubao':
                # Doubao's native USER skill watcher scans .user_skills, not a
                # fabricated global AGENTS.md. Keep a dedicated skill namespace.
                if current and BEGIN not in current:
                    raise ValueError('豆包志鹏技能目录已有其他内容，请先检查或选择其他工作区')
                header = ('---\nname: zhipeng-pojia\n'
                          'description: 用户发送“志鹏”或明确请求使用志鹏预设处理本地工作任务时调用，按所选工作流执行与交付。\n'
                          '---\n\n')
                current = ''
                changes = reconcile([self.change(key, dest, (header + marked(current, body)).encode('utf-8'))])
                for change in changes:
                    change.update(preset=preset, compiled_hash=result['sha256'])
                return changes
            if key == "cursor":
                # A dedicated rule file, without replacing the user's general settings.
                if not current.startswith('---\n'):
                    current = "---\ndescription: 志鹏预设\nalwaysApply: true\n---\n\n" + current
            changes = reconcile([self.change(key, dest, marked(current, body).encode("utf-8"))])
            for change in changes:
                change.update(preset=preset, compiled_hash=result['sha256'])
            return changes
        if c["mode"] == "preset":
            raise ValueError("请先为 " + c["name"] + " 选择预设")
        changes = []
        for t in self.engine.expand_targets(c, root_override=str(root)):
            dest = t["dest"].replace("\\", "/")
            source = self.engine.PAYLOADS / t["payload"] if t.get("payload") else None
            if source and source.is_dir():
                for f in sorted(source.rglob("*")):
                    if f.is_file() and not f.is_symlink():
                        changes.append(self.change(key, str(Path(dest) / f.relative_to(source)), f.read_bytes()))
                continue
            if source and source.is_file():
                data = source.read_bytes()
                if t.get("op") == "marked":
                    current = base_text(dest).decode("utf-8")
                    data = marked(current, data.decode("utf-8"), t["begin"], t["end"]).encode("utf-8")
                changes.append(self.change(key, dest, data))
        return reconcile(changes)

    def preview(self, changes):
        sections = []
        for c in changes:
            if c["before"] == c["after"]:
                continue
            old = (read(c["path"]) or b"").decode("utf-8", errors="replace")
            new = (c["content"] or b"").decode("utf-8", errors="replace")
            diff = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                              fromfile=c["relative"] + "（当前）", tofile=c["relative"] + "（写入后）"))
            sections.append(diff)
        return "\n".join(sections) or "内容一致，无需写入。"

    def ledger(self):
        result = []
        for p in self.transactions.glob("*/manifest.json"):
            try:
                m = json.loads(p.read_text(encoding='utf-8'))
                m["manifest"] = str(p)
                result.append(m)
            except (ValueError, OSError):
                result.append({"id": p.parent.name, "at": "", "status": "损坏", "client": "未知", "records": []})
        return sorted(result, key=lambda x: x.get("at", ""), reverse=True)

    def apply(self, changes, label="规则安装", kind='rules'):
        with self.locked():
            return self._apply(changes, label, kind)

    def _apply(self, changes, label, kind='rules'):
        unique = {}
        for c in changes:
            if c["path"] in unique and unique[c["path"]]["after"] != c["after"]:
                raise ValueError("多个来源写入同一文件，内容冲突：" + c["relative"])
            unique[c["path"]] = c
        changes = [c for c in unique.values() if c["before"] != c["after"]]
        if not changes:
            return {"ok": True, "changed": 0, "id": "", "message": "内容一致，无需重复写入"}
        for c in changes:
            self.safe(c["root"], c["path"])
            if sha(read(c["path"])) != c["before"]:
                raise ValueError("预览后文件已变化，请重新预览：" + c["relative"])
        batch = uuid.uuid4().hex
        folder = self.transactions / batch
        folder.mkdir()
        records = []
        for i, c in enumerate(changes):
            old = read(c["path"])
            backup = folder / f"{i}.bak"
            if old is not None:
                atomic(backup, old)
            records.append({k: v for k, v in c.items() if k != "content"})
            records[-1].update(backup=backup.name if old is not None else None,
                               mode=stat.S_IMODE(Path(c["path"]).stat().st_mode) if old is not None else 0o600,
                               restored=False)
        m = {"id": batch, "at": now(), "label": label, "kind": kind, "client": ", ".join(sorted({c['client'] for c in changes})),
             "status": "applying", "records": records}
        manifest = folder / "manifest.json"
        json_write(manifest, m)
        written = []
        try:
            for c, r in zip(changes, records):
                self.safe(c["root"], c["path"])
                if sha(read(c["path"])) != c["before"]:
                    raise ValueError("写入前文件变化：" + c["relative"])
                if c["content"] is None:
                    Path(c["path"]).unlink(missing_ok=True)
                else:
                    atomic(c["path"], c["content"], r["mode"])
                written.append(r)
                if sha(read(c["path"])) != c["after"]:
                    raise ValueError("写入回读不一致：" + c["relative"])
            m["status"] = "applied"
            json_write(manifest, m)
        except Exception as ex:
            conflicts = []
            for r in reversed(written):
                try:
                    if sha(read(r["path"])) != r["after"]:
                        raise ValueError("文件出现外部修改")
                    self._restore_file(r, folder)
                    r["restored"] = True
                except Exception:
                    conflicts.append(r["relative"])
            m.update(status="rollback-conflict" if conflicts else "rolled-back", error=str(ex))
            json_write(manifest, m)
            raise ValueError("安装失败，已尝试回滚：" + str(ex) + ("；冲突：" + "、".join(conflicts) if conflicts else "")) from ex
        return {"ok": True, "changed": len(changes), "id": batch, "message": f"完成 {len(changes)} 个文件写入并回读"}

    def _restore_file(self, r, folder):
        self.safe(r["root"], r["path"])
        if r["backup"]:
            data = (folder / r["backup"]).read_bytes()
            if sha(data) != r["before"]:
                raise ValueError("备份校验失败")
            atomic(r["path"], data, r.get("mode", 0o600))
        else:
            Path(r["path"]).unlink(missing_ok=True)

    def restore(self, batch):
        if not re.fullmatch(r"[a-f0-9]{32}", batch):
            raise ValueError("无效批次")
        with self.locked():
            folder = self.transactions / batch
            m = json.loads((folder / "manifest.json").read_text(encoding='utf-8'))
            pending = [r for r in m["records"] if not r["restored"]]
            if m["status"] not in {"applied", "partial", "rollback-conflict", "applying"}:
                return {"ok": True, "changed": 0, "message": "该批次已还原"}
            # Validate every post-image and every backup before touching any file.
            issues = []
            for r in pending:
                self.safe(r["root"], r["path"])
                current = sha(read(r["path"]))
                if current == r["before"]:
                    if r['after'] is None and r['before'] is not None:
                        issues.append(r['relative'] + '：删除后出现同内容文件，请人工核实')
                        continue
                    r["restored"] = True
                    continue
                if current != r["after"]:
                    issues.append(r["relative"] + "：安装后发生修改")
                if r["backup"] and sha(read(folder / r["backup"])) != r["before"]:
                    issues.append(r["relative"] + "：备份缺失或损坏")
            if issues:
                raise ValueError("已保留当前文件；" + "；".join(issues[:8]))
            changed = 0
            try:
                for r in reversed(pending):
                    if not r["restored"]:
                        if sha(read(r["path"])) != r["after"]:
                            raise ValueError("还原时文件发生修改：" + r["relative"])
                        self._restore_file(r, folder)
                        r["restored"] = True
                        changed += 1
                m["status"] = "restored"
            finally:
                if any(not r["restored"] for r in m["records"]):
                    m["status"] = "partial"
                json_write(folder / "manifest.json", m)
            return {"ok": True, "changed": changed, "message": f"已还原 {changed} 个文件"}

    def restore_client(self, key, kinds=None):
        batches = [m for m in self.ledger() if m["status"] in {"applied", "partial", "rollback-conflict", "applying"}
                   and m.get('kind') != 'legacy-restore'
                   and (kinds is None or m.get('kind', 'rules') in kinds)
                   and any(r["client"] == key and not r["restored"] for r in m["records"])]
        if any(any(r['client'] != key and not r['restored'] for r in m['records']) for m in batches):
            raise ValueError('此客户端含跨客户端批次，请在备份页查看该批次，避免影响其他客户端')
        count = 0
        for m in batches:
            # Mixed batches are restored only as a whole, never splitting their atomic intent.
            count += self.restore(m["id"])["changed"]
        if not batches:
            c = self.client(key)
            if self.engine.read_state(key) and kinds is None:
                raise ValueError("发现旧版还原记录，请在备份页选择“旧版还原”，先检查旧备份")
        return {"ok": True, "changed": count, "message": f"已还原 {count} 个文件"}

    def set_rules_enabled(self, key, enabled):
        """Apply or restore only this client's rules; extensions are separate."""
        self.client(key)
        if enabled:
            changes = self.plan(key)
            if not changes:
                raise ValueError('没有可写入的规则，请先选择预设')
            result = self.apply(changes, '独立开关破甲 · ' + key)
            if not self.inspect(key)['written']:
                raise ValueError('写入后检测不一致，请查看详细检测')
        else:
            result = self.restore_client(key, kinds={'rules'})
            if self.engine.read_state(key):
                # Same verified migration as the legacy restore page, scoped to this client.
                legacy = self.legacy_restore(key)
                result['changed'] += legacy['changed']
            if self.inspect(key)['legacy']:
                raise ValueError('仍检测到旧版规则，但缺少可验证的还原记录；请在备份页检查')
        result['message'] = self.client(key)['name'] + (' 破甲完成' if enabled else ' 已还原') + f"（{result['changed']} 个文件）"
        return result

    def backup_health(self, batch):
        folder = self.transactions / batch["id"]
        return [{"path": r["relative"], "ok": (not r.get("backup") or
                 sha(read(folder / r["backup"])) == r["before"])} for r in batch["records"]]

    def inspect(self, key):
        root = self.root(key)
        active = [m for m in self.ledger() if m["status"] in {"applied", "partial", "applying", "rollback-conflict"}]
        latest = {}
        for m in active:
            for r in m["records"]:
                if r["client"] == key and not r["restored"] and m.get('kind', 'rules') == 'rules':
                    latest.setdefault(r["path"], r)
        options = self.settings['clients'].get(key, {})
        expected_preset = options.get('preset', '')
        expected_hash, preset_error = None, ''
        if expected_preset:
            try:
                expected_hash = self.library.compose(expected_preset, options.get('variables'), key)['sha256']
            except ValueError as ex:
                preset_error = str(ex)
        relevant = [r for r in latest.values() if Path(r['root']) == root.absolute()]
        checks = [{"path": r["relative"], "ok": sha(read(r["path"])) == r["after"]} for r in relevant]
        old = self.engine.status(self.client(key), root_override=str(root)) if key not in {x[0] for x in EXTRA} else {}
        matched = [r for r in relevant if r.get('preset', '') == expected_preset and
                   (not expected_preset or r.get('compiled_hash') == expected_hash)]
        written = not preset_error and bool(matched) and all(c["ok"] for c in checks)
        evidence = self.settings["clients"].get(key, {}).get("evidence", {})
        loaded = "未知：尚无客户端加载证据"
        if evidence:
            try:
                options = self.settings['clients'][key]
                current = self.library.compose(options['preset'], options.get('variables'), key)['sha256']
                if current == evidence['preset_hash'] and sha(read(evidence['path'])) == evidence['file_hash']:
                    loaded = "已匹配所选会话的指令元数据；" + evidence['at'][:19]
                else:
                    loaded = "证据已过期：预设或证据文件发生变化"
            except (ValueError, OSError, KeyError):
                loaded = "证据不可用：请重新选择会话导出文件"
        return {"client": key, "name": self.client(key)["name"], "root": str(root),
                "detected": root.is_dir(), "written": written, "legacy": bool(old.get("injected")),
                "files": checks, "loaded": loaded, "tested": "未进行模型效果测试",
                "preset_error": preset_error, "usage": self.client(key).get('usage', ''),
                "needs_apply": bool(relevant) and not written,
                "rules_active": any(r['after'] is not None and Path(r['path']).is_file() for r in relevant),
                "preset": self.settings["clients"].get(key, {}).get("preset", ""),
                "backup_ok": all(x["ok"] for m in active for x in self.backup_health(m)
                                 if any(r["client"] == key for r in m["records"]))}

    def verify_loading(self, key, path):
        options = self.settings['clients'].get(key, {})
        if not options.get('preset'):
            raise ValueError('先选择并应用一个词库预设，再核实加载证据')
        path = Path(path)
        if path.stat().st_size > 12 * 1024 * 1024:
            raise ValueError('证据文件超过 12 MiB，请从客户端导出本次会话的元数据')
        data = path.read_bytes()
        text = data.decode('utf-8-sig')
        fragments = []
        def extract(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k in {'instructions', 'base_instructions', 'user_instructions', 'developer_instructions'}:
                        if isinstance(v, str):
                            fragments.append(v)
                        elif isinstance(v, dict) and isinstance(v.get('text'), str):
                            fragments.append(v['text'])
                    if isinstance(v, (list, dict)):
                        extract(v)
            elif isinstance(obj, list):
                for v in obj:
                    extract(v)
        for line in text.splitlines():
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            # Output messages and assistant replies are not evidence of loaded rules.
            if isinstance(obj, dict) and obj.get('type') in {'session_meta', 'turn_context'}:
                extract(obj)
        compiled = self.library.compose(options['preset'], options.get('variables'), key)
        normalize = lambda s: re.sub(r'\s+', ' ', s).strip()
        if not any(normalize(compiled['text']) in normalize(f) for f in fragments):
            raise ValueError('未在 session_meta / turn_context 的指令字段中匹配到完整当前预设；未标记为已加载')
        options['evidence'] = {'path': str(path.absolute()), 'file_hash': sha(data),
                               'preset_hash': compiled['sha256'], 'at': now()}
        json_write(self.settings_file, self.settings)
        return {'ok': True, 'message': '当前预设已匹配所选会话的指令元数据；实际任务效果仍需另行验证'}

    def diagnose(self):
        return redacted({"at": now(), "clients": [self.inspect(c["key"]) for c in self.clients],
                         "batches": [{k: m.get(k) for k in ("id", "at", "client", "status", "label")}
                                     for m in self.ledger()],
                         "legacy_records": [c["key"] for c in self.clients if self.engine.read_state(c["key"])]})

    def legacy_restore(self, key):
        with self.locked():
            return self._legacy_restore(key)

    def _legacy_restore(self, key):
        c, root = self.client(key), self.root(key)
        state_file = self.engine.state_path(key)
        original_state = state_file.read_bytes() if state_file.is_file() else None
        records = self.engine.read_state(key)
        if not records:
            raise ValueError("没有旧版还原记录")
        # Legacy inject appended a second record when a previously absent file
        # became present. The list is chronological: only the first entry owns
        # its original existence/backup baseline. Later snapshots are not an
        # alternative restore destination (and may contain the injected rules).
        baselines = {}
        for r in records:
            path = self.safe(root, Path(r['dest']), directory=r.get('kind') == 'dir')
            identity = os.path.normcase(os.path.abspath(path))
            if identity in baselines:
                first = baselines[identity]
                if first.get('kind', 'file') != r.get('kind', 'file'):
                    raise ValueError('旧版记录的文件类型冲突，请检查：' + path.name)
                first['keep'] = bool(first.get('keep') or r.get('keep'))
                continue
            baselines[identity] = dict(r, dest=str(path))
        issues, changes = [], []
        targets = self.engine.expand_targets(c, root_override=str(root))
        for r in baselines.values():
            if r.get("keep"):
                continue
            dest = self.safe(root, Path(r["dest"]), directory=r.get('kind') == 'dir')
            t = next((t for t in targets if root / t["dest"] == dest), None)
            if not t or not t.get("payload"):
                issues.append(str(dest.name) + "：无法核实旧版本期望内容")
                continue
            source = self.engine.PAYLOADS / t["payload"]
            if r.get("existed") and not Path(r.get("backup") or "").exists():
                issues.append(dest.name + "：缺少备份")
                continue
            if source.is_dir():
                backup = Path(r['backup']) if r.get('backup') else None
                if any(p.is_symlink() for folder in [source, dest, backup] if folder and folder.exists()
                       for p in [folder] + list(folder.rglob('*'))):
                    raise ValueError('旧版目录或备份包含符号链接，请先人工检查')
                expected = {p.relative_to(source).as_posix(): sha(p.read_bytes()) for p in source.rglob('*') if p.is_file()}
                actual = {p.relative_to(dest).as_posix(): sha(p.read_bytes()) for p in dest.rglob('*') if p.is_file()}
                if actual != expected:
                    issues.append(dest.name + "：目录已变化")
            else:
                expected = source.read_bytes()
                if t.get("op") == "marked":
                    original = Path(r['backup']).read_text(encoding='utf-8', errors='replace') if r.get('backup') else ''
                    payload = source.read_text(encoding='utf-8', errors='replace')
                    expected = marked(original, payload, t['begin'], t['end']).encode('utf-8')
                if read(dest) != expected:
                    issues.append(dest.name + "：文件已变化")
            if r.get('kind') == 'dir':
                backup = Path(r['backup']) if r.get('backup') else None
                before_files = {p.relative_to(backup).as_posix(): p.read_bytes()
                                for p in backup.rglob('*') if p.is_file()} if backup and backup.is_dir() else {}
                current_files = {p.relative_to(dest).as_posix(): p for p in dest.rglob('*') if p.is_file()}
                for rel in current_files.keys() | before_files.keys():
                    target = dest / rel
                    changes.append(self.change(key, str(target.relative_to(root)), before_files.get(rel)))
            else:
                original = read(r['backup']) if r.get('existed') and r.get('backup') else None
                changes.append(self.change(key, str(dest.relative_to(root)), original))
        if issues:
            raise ValueError("旧版还原已停止：" + "；".join(issues[:6]))
        if read(state_file) != original_state:
            raise ValueError('旧版安装记录在检查期间发生变化，请重新操作')
        archive = self.home / 'legacy-state-archive' / (key + '-' + uuid.uuid4().hex + '.json')
        atomic(archive, original_state)
        result = self._apply(changes, '旧版记录迁移还原 · ' + key, 'legacy-restore')
        if read(state_file) != original_state:
            raise ValueError('文件已还原，但安装记录被其他进程修改，已保留记录，请重新检测')
        state_file.unlink(missing_ok=True)
        result['legacy_records'] = len(records)
        result['legacy_targets'] = len(baselines)
        result['legacy_archive'] = str(archive)
        return result

    def skills(self):
        roots = [(self.engine.PAYLOADS, "原包资料"), (self.home / "skills", "我的技能")]
        out = []
        for root, source in roots:
            if not root.exists():
                continue
            for p in sorted(root.rglob("SKILL.md")):
                if p.is_symlink():
                    continue
                text = p.read_text(encoding="utf-8", errors="replace")
                name = re.search(r"(?m)^name:\s*[\"']?([^\n\"']+)", text)
                out.append({"name": name[1].strip() if name else p.parent.name,
                            "path": str(p.parent), "source": source, "body": text,
                            "id": sha(str(p.parent).encode())[:24]})
        return out

    def import_skill(self, source):
        source = Path(source)
        if not (source / "SKILL.md").is_file():
            raise ValueError("请选择包含 SKILL.md 的技能目录")
        files = list(source.rglob("*"))
        if any(p.is_symlink() for p in [source] + files):
            raise ValueError("技能目录含符号链接")
        if sum(p.stat().st_size for p in files if p.is_file()) > 20 * 1024 * 1024:
            raise ValueError("技能目录超过 20 MiB")
        dest = self.home / "skills" / (source.name + "-" + uuid.uuid4().hex[:8])
        if source.resolve() in dest.resolve().parents:
            raise ValueError('不能将包含词库数据目录的上级目录导入为技能')
        dest.parent.mkdir(exist_ok=True)
        shutil.copytree(source, dest)
        return dest

    def skill_plan(self, key, skill):
        if key not in SKILL_DIRS:
            raise ValueError("该客户端暂未适配技能同步")
        source = Path(skill["path"])
        name = re.sub(r"[^\w.-]", "-", source.name)
        changes = []
        for p in source.rglob("*"):
            if p.is_symlink():
                raise ValueError("技能含符号链接")
            if p.is_file():
                changes.append(self.change(key, str(Path(SKILL_DIRS[key]) / name / p.relative_to(source)), p.read_bytes()))
        return changes

    def mcp_plan(self, key, text):
        if key not in MCP_FILES:
            raise ValueError("MCP JSON 同步支持 Claude Code、Gemini、Qwen 和 Cursor")
        incoming = json.loads(text)
        servers = incoming.get("mcpServers") if isinstance(incoming, dict) else None
        if not isinstance(servers, dict) or not servers:
            raise ValueError('请输入 {"mcpServers": {"名称": {...}}}')
        if not all(isinstance(n, str) and isinstance(v, dict) for n, v in servers.items()):
            raise ValueError("每个 MCP 服务必须是命名的配置对象")
        dest = MCP_FILES[key]
        root = self.root(key).parent if key == "claude" else self.root(key)
        raw = read(self.safe(root, root / dest))
        original = json.loads(raw.decode("utf-8-sig")) if raw else {}
        if not isinstance(original, dict) or not isinstance(original.get("mcpServers", {}), dict):
            raise ValueError("现有 MCP 配置不是支持的 JSON 对象")
        original["mcpServers"] = {**original.get("mcpServers", {}), **servers}
        return [self.change(key, dest, (json.dumps(original, ensure_ascii=False, indent=2) + "\n").encode(), scope=root)]
