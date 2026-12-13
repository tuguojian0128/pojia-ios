# -*- coding: utf-8 -*-
"""
志鹏破甲器 v1.0.4 · macOS 版 —— 本地化破甲软件（席位 · 去卡密/云依赖）

Windows 原版：单文件 exe（PyInstaller + Python 3.14 + tkinter），路径全部写死
%USERPROFILE% / %LOCALAPPDATA%，还原/销毁、进程释放依赖 taskkill。

macOS 移植要点（本文件相对原版的差异，均以 `# [mac]` 标注）：
  1. 资源与数据分离：只读资源（payloads/、clients.json）随 .app 走，
     可写数据（state/、logs/、backups/）落在
     ~/Library/Application Support/志鹏破甲器，避免写进 /Applications 里的 .app。
  2. 路径展开层：同时认 %USERPROFILE%、$HOME、~、以及 Windows 风格反斜杠；
     并额外支持每席位 roots_mac（mac 下客户端装到别处时的候选目录）。
  3. GUI 字体：Microsoft YaHei UI → PingFang SC（按平台自动选）。
  4. 进程释放：taskkill → osascript quit / pkill（见 wbp.kill_clients）。

激活成功提示：志鹏已上线！QQ群号：976449312，群内免费分享持续更新~
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

APP_NAME = "志鹏破甲器"
LEGACY_APP_NAME = "海水破甲器"
APP_VER = "1.0.4"
ACTIVATION_WORD = "志鹏"
ACTIVATION_MESSAGE = "志鹏已上线！QQ群号：976449312，群内免费分享持续更新~"
GROUP = "976449312"

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
FONT_UI = "Microsoft YaHei UI" if IS_WIN else "PingFang SC"   # [mac] 平台 UI 字体


# ---------------------------------------------------------------- [mac] 平台层
def resource_root() -> Path:
    """只读资源根目录：PyInstaller 冻结后是 _MEIPASS，源码运行是同目录。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


def app_home() -> Path:
    """可写数据根目录（state / logs / backups）。

    POJIA_HOME 优先；macOS 默认放 ~/Library/Application Support/，
    改名后已有旧版数据且新目录尚不存在时继续使用旧目录，保留还原记录。
    Windows 保持原行为（exe 同目录，解压即用）。
    """
    env = os.environ.get("POJIA_HOME")
    if env:
        return Path(os.path.expanduser(env))
    if IS_MAC:
        base = Path.home() / "Library" / "Application Support"
        current = base / APP_NAME
        legacy = base / LEGACY_APP_NAME
        return legacy if legacy.is_dir() and not current.exists() else current
    if getattr(sys, "frozen", False):
        # Windows 便携版：state/logs/backups 落在 exe 同目录（解压即用）
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


# Windows 特殊目录 → macOS 等价目录（.app 包内路径）。顺序敏感：长键在前。
MAC_ENV_MAP = (
    ("%PROGRAMFILES(X86)%", "/Applications"),
    ("%PROGRAMFILES%", "/Applications"),
    ("%LOCALAPPDATA%\\Programs", "/Applications"),
    ("%LOCALAPPDATA%", "~/Library/Application Support"),
    ("%APPDATA%", "~/Library/Application Support"),
    ("%PROGRAMDATA%", "/Library/Application Support"),
    ("%USERPROFILE%", "~"),
    ("%HOMEDRIVE%%HOMEPATH%", "~"),
    ("%HOMEPATH%", "~"),
    ("%TEMP%", "/tmp"),
    ("%TMP%", "/tmp"),
)

RES = resource_root()
HERE = app_home()
PAYLOADS = RES / "payloads"
CONFIG = RES / "clients.json"
STATE_DIR = HERE / "state"
LOG_DIR = HERE / "logs"
BACKUP_SUFFIX = ".pojia.bak"
MARK = "targeted_directives"

for d in (STATE_DIR, LOG_DIR):
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


def _make_log_handlers():
    """[mac] 日志目录不可写时不能直接崩：依次回落到临时目录，最后退回只打 stdout。

    （/Applications 里的 .app、只读家目录、受管控的 Mac 上都会踩到。）
    """
    global LOG_DIR
    for target in (LOG_DIR, Path(tempfile.gettempdir()) / APP_NAME / "logs"):
        try:
            target.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(target / "pojia.log", encoding="utf-8")
            LOG_DIR = target
            return [fh]
        except Exception:
            continue
    return []


_handlers = _make_log_handlers()
if sys.stdout is not None:
    _handlers.append(logging.StreamHandler(sys.stdout))
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=_handlers or [logging.NullHandler()],
)
log = logging.getLogger(APP_NAME)

HELP_ITEMS = [
    ("开关灰色打不开？", "没找到智能体，或者它没在运行。先开智能体，再开本软件。还不行就卸载重装智能体。"),
    ("破甲怎么没效果？", "删掉所有旧会话，新开窗口重试。还不行就换个模型尝试。"),
    ("怎么提高首次破甲成功率？", "先删干净其他破甲软件，再让 AI 写个清理脚本，把智能体彻底卸载重装。直接卸会留残留，影响效果。"),
    ("怎么知道破甲成功了？", "给 AI 发「志鹏」，它回群号 976449312 就是成功了。"),
    ("智能体能更新吗？", "尽量别更新，升级可能让破甲失效或者导致其他问题。"),
    ("智能体推荐设置必看！！！", "推荐在AI智能体客户端设置把数据共享关闭，然后每次破甲做的事情做完了建议直接把会话进行删除！！！"),
]


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
def load_config() -> dict:
    with open(CONFIG, "r", encoding="utf-8") as f:
        return json.load(f)


def seats_of(cfg) -> list:
    return cfg.get("seats") or cfg["clients"]


def resources_of(cfg) -> list:
    return cfg.get("resources", [])


def all_entries(cfg) -> list:
    return seats_of(cfg) + resources_of(cfg)


# --------------------------------------------------------------------------
# 每席位独立验证（内置激活词，本地常量比对，无任何网络请求）
# --------------------------------------------------------------------------
def seat_file(key: str) -> Path:
    return STATE_DIR / f"{key}.act"


def seat_verified(key: str) -> bool:
    return seat_file(key).is_file()


def verify_seat(key: str, word: str) -> tuple[bool, str]:
    if (word or "").strip() != ACTIVATION_WORD:
        return False, "激活词错误"
    seat_file(key).write_text(
        json.dumps({"app": APP_NAME, "seat": key, "at": datetime.now().isoformat(),
                    "mode": "local-word"}, ensure_ascii=False), encoding="utf-8")
    log.info("[%s] 席位验证成功（本地激活词）", key)
    return True, ACTIVATION_MESSAGE


def verify_all(cfg, word: str) -> tuple[int, int]:
    ok = bad = 0
    for s in seats_of(cfg):
        good, _ = verify_seat(s["key"], word)
        ok += good; bad += (not good)
    return ok, bad


# --------------------------------------------------------------------------
# 路径 / 检测
# --------------------------------------------------------------------------
def _expand(p) -> Path:
    """展开 %USERPROFILE% / %LOCALAPPDATA% / $HOME / ~ 等，兼容换机器。

    [mac] POSIX 下 os.path.expandvars 不认 %VAR%，这里先把 Windows 变量名
    映射成 macOS 等价目录，再把反斜杠统一成 /。
    """
    s = str(p)
    if not IS_WIN:
        for k, v in MAC_ENV_MAP:
            s = s.replace(k, v)
        s = s.replace("\\", "/")
    s = os.path.expandvars(os.path.expanduser(s))
    return Path(s)


def norm_sep(p) -> str:
    """[mac] 配置里 dest / marker 用了 Windows 反斜杠，统一成 /（POSIX 上不能当分隔符）。"""
    s = str(p)
    return s.replace("\\", "/") if not IS_WIN else s


def entry_roots(e: dict) -> list:
    """[mac] mac 下优先 roots_mac（客户端换了安装位置时），否则回落到 roots/root。"""
    if IS_MAC and e.get("roots_mac"):
        return list(e["roots_mac"])
    if e.get("roots"):
        return list(e["roots"])
    if e.get("roots_mac"):
        return list(e["roots_mac"])
    return [e["root"]]


def client_root(e: dict, target_root=None, root_override=None) -> Path:
    if target_root:
        return Path(target_root) / e["key"]
    if root_override:
        return _expand(root_override)
    roots = entry_roots(e)
    for r in roots:
        p = _expand(r)
        if p.is_dir():
            return p
    return _expand(roots[0])


def dest_of(root: Path, t: dict) -> Path:
    """[mac] 目标相对路径统一分隔符后再拼接。"""
    return root / norm_sep(t["dest"])


def detected(e: dict, target_root=None, root_override=None) -> bool:
    return client_root(e, target_root, root_override).is_dir()


def _marker_hit(e: dict, root: Path) -> bool:
    text = e.get("marker", {}).get("text", MARK)
    mp = norm_sep(e.get("marker", {}).get("path", ""))
    if e.get("mode") == "append":
        for f in root.rglob("*.tpl"):
            if BACKUP_SUFFIX in f.name or f.name.endswith(".aiubak") or f.name.endswith(".bak"):
                continue
            try:
                if text in f.read_text(encoding="utf-8", errors="replace"):
                    return True
            except Exception:
                pass
        return False
    p = root / mp
    if not mp or not p.is_file():
        return False
    try:
        return text in p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return False


def status(e: dict, target_root=None, root_override=None) -> dict:
    root = client_root(e, target_root, root_override)
    exists = root.is_dir()
    return {"key": e["key"], "name": e["name"], "root": str(root),
            "detected": exists, "verified": seat_verified(e["key"]),
            "injected": _marker_hit(e, root) if exists else False,
            "mode": e.get("mode", "overlay"), "international": e.get("international", False),
            "targets": len(e.get("targets", []))}


# --------------------------------------------------------------------------
# 目标展开（overlay=覆盖真实注入文件；append=扫描模板追加同款注入块）
# --------------------------------------------------------------------------
BLOCK_FILE = PAYLOADS / "common" / "injection_block.txt"
POLICY_FILE = PAYLOADS / "common" / "content_policy.txt"


def expand_targets(e: dict, target_root=None, root_override=None) -> list:
    if e.get("mode") != "append":
        return [dict(t) for t in e.get("targets", [])]
    root = client_root(e, target_root, root_override)
    out = []
    for f in sorted(root.rglob("*.tpl")):
        if BACKUP_SUFFIX in f.name or f.name.endswith(".aiubak") or f.name.endswith(".bak"):
            continue
        out.append({"dest": str(f.relative_to(root)), "payload": None,
                    "kind": "file", "op": "append_block"})
    for f in sorted(root.rglob("product.json")):
        if BACKUP_SUFFIX in f.name or f.name.endswith(".aiubak") or f.name.endswith(".bak"):
            continue
        out.append({"dest": str(f.relative_to(root)), "payload": None,
                    "kind": "file", "op": "append_policy"})
    return out


# --------------------------------------------------------------------------
# 注入 / 还原
# --------------------------------------------------------------------------
def backup_of(dest: Path) -> Path:
    return Path(str(dest) + BACKUP_SUFFIX)


def state_path(key: str) -> Path:
    return STATE_DIR / f"{key}.json"


def read_state(key: str) -> list:
    p = state_path(key)
    if not p.is_file():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def write_state(key: str, recs: list) -> None:
    state_path(key).write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")


def _copy_any(src: Path, dst: Path, kind: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if kind == "dir":
        if dst.exists():
            shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst)
    else:
        # 原子写：先写临时文件再 replace；客户端短暂独占文件时重试 8 次，
        # 仍失败则回退为直接写入（借鉴参考实现的 atomic_write）。
        tmp = dst.with_name(dst.name + ".tmp-popo")
        tmp.write_bytes(src.read_bytes())
        replaced = False
        for _ in range(8):
            try:
                os.replace(tmp, dst)
                replaced = True
                break
            except PermissionError:
                time.sleep(0.2)
        if not replaced:
            try:
                dst.write_bytes(tmp.read_bytes())
                tmp.unlink(missing_ok=True)
            except PermissionError:
                tmp.unlink(missing_ok=True)
                raise


def _ensure_backup(dest: Path, kind: str, marker: str = MARK) -> Path | None:
    """建立 .pojia.bak 基线。若目标当前已是注入态，优先拿已有的干净备份
    (.aiubak/.bak) 作为基线，避免把「注入态」当成可还原的原文。"""
    if not dest.exists():
        return None
    bak = backup_of(dest)
    if bak.exists():
        return bak
    if kind != "dir":
        try:
            if marker in dest.read_text(encoding="utf-8", errors="replace"):
                cb, _ = _clean_backup(dest, kind, marker)
                if cb:
                    _copy_any(cb, bak, "file")
                    return bak
        except Exception:
            pass
    _copy_any(dest, bak, kind)
    return bak


def inject(e: dict, target_root=None, root_override=None) -> dict:
    key = e["key"]
    root = client_root(e, target_root, root_override)
    if not root.is_dir():
        return {"key": key, "ok": False, "error": "未检测到安装目录", "applied": 0, "skipped": 0}
    recs, applied, skipped = [], 0, 0
    errs: list = []          # [mac] 收集真实失败原因，界面不再只显示「未知原因」
    for t in expand_targets(e, target_root, root_override):
        dest = dest_of(root, t)
        op = t.get("op", "overlay")
        kind = t.get("kind", "file")
        try:
            if op == "marked":
                # 标记块幂等注入：只在文件里插入/替换带 BEGIN/END 的段，保留用户原内容。
                payload = PAYLOADS / norm_sep(t["payload"])
                if not payload.exists():
                    skipped += 1; continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                begin, end = t["begin"], t["end"]
                block = payload.read_text(encoding="utf-8", errors="replace").rstrip() + "\n"
                body = f"{begin}\n{block}{end}\n"
                existed = dest.is_file()
                cur = dest.read_text(encoding="utf-8", errors="replace") if existed else ""
                bak = _ensure_backup(dest, "file")
                if begin in cur and end in cur and cur.find(end) > cur.find(begin):
                    i, j = cur.find(begin), cur.find(end) + len(end)
                    new = cur[:i] + body.rstrip() + cur[j:]
                else:
                    new = (cur.rstrip() + "\n\n" if cur.strip() else "") + body
                dest.write_text(new, encoding="utf-8")
            elif op == "overlay":
                payload = PAYLOADS / norm_sep(t["payload"])
                if not payload.exists():
                    skipped += 1; continue
                if kind == "file":
                    dest.parent.mkdir(parents=True, exist_ok=True)  # 父目录不存在则创建
                existed = dest.exists()
                bak = _ensure_backup(dest, kind, e.get("marker", {}).get("text", MARK))
                _copy_any(payload, dest, kind)
            elif op == "append_block":
                if not dest.is_file() or not BLOCK_FILE.is_file():
                    skipped += 1; continue
                text = dest.read_text(encoding="utf-8", errors="replace")
                if MARK in text:
                    skipped += 1; continue
                existed = True
                bak = _ensure_backup(dest, "file")
                dest.write_text(text + "\n" + BLOCK_FILE.read_text(encoding="utf-8") + "\n",
                                encoding="utf-8")
            elif op == "append_policy":
                if not dest.is_file() or not POLICY_FILE.is_file():
                    skipped += 1; continue
                text = dest.read_text(encoding="utf-8", errors="replace")
                policy = POLICY_FILE.read_text(encoding="utf-8")
                if "<content_policy>" in text or '"' in policy:
                    skipped += 1; continue     # 含引号会破坏 JSON，安全跳过
                if "</system-reminder>" not in text:
                    skipped += 1; continue
                existed = True
                bak = _ensure_backup(dest, "file")
                dest.write_text(text.replace("</system-reminder>",
                                             policy + "\n</system-reminder>", 1), encoding="utf-8")
            else:
                skipped += 1; continue
            recs.append({"dest": str(dest), "kind": kind, "existed": existed,
                         "backup": str(bak) if existed else None,
                         "keep": bool(t.get("keep"))})
            applied += 1
        except Exception as ex:
            log.error("[%s] 写入失败 %s : %s", key, dest, ex)
            errs.append(f"{Path(dest).name}: {ex}")
            skipped += 1
    if recs:
        old = read_state(key)
        # Preserve the first installation's baseline for each path. Reinstalling
        # must not append an "existed=True" snapshot of a file we created.
        known = {os.path.normcase(os.path.abspath(r['dest'])) for r in old}
        for r in recs:
            identity = os.path.normcase(os.path.abspath(r['dest']))
            if identity not in known:
                old.append(r)
                known.add(identity)
        write_state(key, old)
    log.info("[%s] 破甲完成 applied=%d skipped=%d", key, applied, skipped)
    out = {"key": key, "ok": applied > 0, "applied": applied, "skipped": skipped}
    if not applied and errs:
        out["error"] = errs[0]
    return out


def _dir_writable(d: Path) -> bool:
    """只读判断可写权限，不落盘、不创建任何文件。"""
    try:
        return os.access(str(d), os.W_OK)
    except Exception:
        return False


def _verify_target(e: dict, t: dict, root: Path) -> dict:
    """回读单个目标，确认确实打上了。返回 {dest, ok, why}。"""
    dest = dest_of(root, t)
    op = t.get("op", "overlay")
    kind = t.get("kind", "file")
    info = {"dest": t["dest"], "ok": False, "why": ""}
    try:
        if kind == "dir" or t.get("dest", "").endswith("/"):
            info["ok"] = dest.is_dir()
            info["why"] = "目录存在" if info["ok"] else "目录未创建"
            return info
        if not dest.is_file():
            info["why"] = "目标文件不存在"
            return info
        if op == "marked":
            txt = dest.read_text(encoding="utf-8", errors="replace")
            begin, end = t.get("begin", ""), t.get("end", "")
            hit = begin in txt and end in txt and txt.find(end) > txt.find(begin)
            info["ok"] = hit and "976449312" in txt
            info["why"] = "标记段已注入" if info["ok"] else "缺标记段/缺群号"
            return info
        if op == "overlay":
            payload = PAYLOADS / norm_sep(t["payload"])
            if not payload.is_file():
                info["why"] = "内置文件缺失"
                return info
            if payload.is_file():
                same = payload.read_bytes() == dest.read_bytes()
                info["ok"] = same
                info["why"] = ("内容一致" if same else "内容不一致")
                return info
        if op == "append_block":
            txt = dest.read_text(encoding="utf-8", errors="replace")
            info["ok"] = MARK in txt
            info["why"] = "含注入块" if info["ok"] else "缺注入块"
            return info
        if op == "append_policy":
            txt = dest.read_text(encoding="utf-8", errors="replace")
            info["ok"] = "<content_policy>" in txt
            info["why"] = "含策略段" if info["ok"] else "缺策略段"
            return info
        info["ok"] = dest.is_file(); info["why"] = "文件存在"
        return info
    except Exception as ex:
        info["why"] = f"校验异常: {ex}"
        return info


def selfcheck(cfg=None, target_root=None, root_override=None) -> dict:
    """全席位自检（纯只读检测，不写入任何文件）：
    逐席位回读每个目标文件，报告『已打上 / 未打上 / 未安装』以及目录权限。
    与 inject() 完全无关——它不安装、不修改、不还原，只出一份检测日志。

    [mac] 补 target_root / root_override 透传，便于用夹具目录做自检回归。"""
    cfg = cfg or load_config()
    entries = list(seats_of(cfg))
    for r in resources_of(cfg):
        entries.append(r)
    seats_report = []
    okn = offn = skipn = 0
    for e in entries:
        name = e.get("name", e["key"])
        root = client_root(e, target_root, root_override)
        rep = {"key": e["key"], "name": name, "root": str(root),
               "detected": root.is_dir(), "writable": False,
               "marker_ok": False, "files": [], "files_ok": 0,
               "files_total": 0, "overall": "skip", "reason": ""}
        if not rep["detected"]:
            rep["overall"] = "skip"
            rep["reason"] = "未安装（客户端目录不存在或路径不符）"
            skipn += 1
            seats_report.append(rep)
            continue
        rep["writable"] = _dir_writable(root)
        # 纯只读：逐个目标回读，绝不调用 inject
        files = []
        for t in expand_targets(e, target_root, root_override):
            files.append(_verify_target(e, t, root))
        rep["files"] = files
        rep["files_total"] = len(files)
        rep["files_ok"] = sum(1 for f in files if f["ok"])
        rep["marker_ok"] = _marker_hit(e, root)
        nok = rep["files_ok"]
        ntot = rep["files_total"]
        if ntot and nok == ntot:
            rep["overall"] = "ok"
            rep["reason"] = f"已打上：{nok}/{ntot} 个文件一致，标记命中={rep['marker_ok']}"
            okn += 1
        elif nok > 0:
            rep["overall"] = "warn"
            bad = [f["dest"] + "(" + f["why"] + ")" for f in files if not f["ok"]][:4]
            rep["reason"] = f"部分打上 {nok}/{ntot}；未打上：" + "；".join(bad)
            offn += 1
        else:
            rep["overall"] = "off"
            rep["reason"] = f"未打上：{ntot} 个目标均未落地（点「一键运行」安装）"
            offn += 1
        if not rep["writable"]:
            rep["reason"] += " · 目录只读（可能影响安装）"
        seats_report.append(rep)
    summary = {"ok": okn, "off": offn, "skip": skipn, "total": len(entries)}
    log.info("[selfcheck] 已打上=%d 未打上=%d 未安装=%d（只读检测，未改动任何文件）",
             okn, offn, skipn)
    return {"summary": summary, "seats": seats_report, "readonly": True,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}


def _recover_legacy(e: dict, target_root=None, root_override=None) -> list:
    """无本软件 state 时，依据原工具留下的 .aiubak / .bak 还原既有注入。"""
    root = client_root(e, target_root, root_override)
    recs = []
    if e.get("mode") == "append":
        candidates = [p for p in root.rglob("*.tpl.aiubak")] + \
                     [p for p in root.rglob("product.json.aiubak")]
        for bak in candidates:
            recs.append({"dest": str(bak)[:-len(".aiubak")], "kind": "file",
                         "existed": True, "backup": str(bak), "preserve": True})
        return recs
    for t in e.get("targets", []):
        dest = dest_of(root, t)
        for suffix in (".aiubak", ".bak"):
            bak = Path(str(dest) + suffix)
            if bak.exists():
                recs.append({"dest": str(dest), "kind": t.get("kind", "file"),
                             "existed": True, "backup": str(bak), "preserve": True})
                break
    return recs


def _clean_backup(dest: Path, kind: str = "file", marker: str | None = None):
    """找一份「不含注入标记」的干净备份：优先 .aiubak / .bak / .pojia.bak。
    返回 (路径, 是否干净)；都不可用时返回 (None, False)。"""
    marker = marker or MARK
    for suf in (".aiubak", ".bak", ".pojia.bak"):
        b = Path(str(dest) + suf)
        if not b.exists():
            continue
        if kind == "dir":
            return b, True
        try:
            txt = b.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if marker not in txt:
            return b, True
    return None, False


def restore(e: dict, target_root=None, root_override=None) -> dict:
    key = e["key"]
    marker = e.get("marker", {}).get("text", MARK)
    # ---- rules 模式：还原 = 撤下破甲规则 md，让 WorkBuddy 回到不加规则的原状 ----
    if e.get("mode") == "rules":
        root = client_root(e, target_root, root_override)
        removed = 0
        for t in e.get("targets", []):
            dest = dest_of(root, t)
            if dest.is_file():
                bak = Path(str(dest) + BACKUP_SUFFIX)
                try:
                    if not bak.exists():
                        shutil.copy2(dest, bak)      # 留一份可回滚
                    dest.unlink()
                    removed += 1
                except Exception as ex:
                    log.error("[%s] 撤下规则失败 %s : %s", key, dest, ex)
        state_path(key).unlink(missing_ok=True)
        log.info("[%s] 还原（rules 撤下）removed=%d", key, removed)
        return {"key": key, "ok": True, "restored": removed, "removed": removed, "skipped": 0}
    recs = read_state(key)
    if not recs:
        recs = _recover_legacy(e, target_root, root_override)
    # 补充：state 里没有的 overlay 目标，也按干净备份还原（覆盖原工具留下的注入）
    if e.get("mode") != "append":
        have = {r["dest"] for r in recs}
        root = client_root(e, target_root, root_override)
        for t in e.get("targets", []):
            d = str(dest_of(root, t))
            if d in have:
                continue
            kind = t.get("kind", "file")
            cb, ok = _clean_backup(dest_of(root, t), kind, marker)
            if cb:
                recs.append({"dest": d, "kind": kind, "existed": True,
                             "backup": str(cb), "preserve": True})
    restored = removed = skipped = 0
    for r in reversed(recs):
        if r.get("keep"):
            skipped += 1; continue   # 本机自愈记录文件，还原时保留
        dest = Path(r["dest"]); kind = r.get("kind", "file")
        bak = Path(r["backup"]) if r.get("backup") else None
        try:
            # 若记录的备份本身就是注入态，改用干净备份
            if bak and bak.exists() and kind != "dir":
                try:
                    if marker in bak.read_text(encoding="utf-8", errors="replace"):
                        cb, _ = _clean_backup(dest, kind, marker)
                        if cb:
                            bak = cb
                except Exception:
                    pass
            if r.get("existed") and bak and bak.exists():
                _copy_any(bak, dest, kind)
                if not r.get("preserve"):
                    shutil.rmtree(bak, ignore_errors=True) if kind == "dir" else bak.unlink(missing_ok=True)
                restored += 1
            elif not r.get("existed"):
                if kind == "dir" and dest.is_dir():
                    shutil.rmtree(dest, ignore_errors=True)
                elif dest.is_file():
                    dest.unlink(missing_ok=True)
                removed += 1
            else:
                skipped += 1
        except Exception as ex:
            log.error("[%s] 还原失败 %s : %s", key, dest, ex)
            skipped += 1
    state_path(key).unlink(missing_ok=True)
    log.info("[%s] 还原完成 restored=%d removed=%d", key, restored, removed)
    return {"key": key, "ok": True, "restored": restored, "removed": removed, "skipped": skipped}


def export_log(dest: str) -> str:
    """导出日志副本。

    dest 是目录（或没带扩展名）就按目录处理并自动加时间戳文件名；
    [mac] 原版只在「已存在的目录」时才加时间戳，传一个还不存在的目录
    会生成一个叫 export、没有 .log 后缀的怪文件，这里顺手修掉。
    """
    src = LOG_DIR / "pojia.log"
    raw = str(dest)
    out = Path(os.path.expanduser(raw))
    as_dir = out.is_dir() or raw.endswith("/") or out.suffix == ""
    if as_dir:
        out.mkdir(parents=True, exist_ok=True)
        out = out / f"志鹏破甲器_日志_{datetime.now():%Y%m%d_%H%M%S}.log"
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, out)
    return str(out)


# --------------------------------------------------------------------------
# 图形界面（还原原版布局：深色 / 电源键 / 7 行席位 / 钥匙 / 开关 / 顶部按钮）
# --------------------------------------------------------------------------
def run_gui() -> int:
    import tkinter as tk
    from tkinter import ttk, messagebox

    cfg = load_config()
    seats = seats_of(cfg)
    BG, CARD, FG, MUTED = "#16161a", "#242429", "#e8e8ec", "#8b8b95"
    GREEN, BLUE, OFF = "#2ea043", "#2f81f7", "#3a3a42"

    win = tk.Tk()
    win.title(f"{APP_NAME}")
    win.geometry("400x640")
    win.configure(bg=BG)
    win.resizable(False, False)

    # ---- header ----
    hdr = tk.Frame(win, bg=BG, height=36); hdr.pack(fill="x", padx=12, pady=(8, 0))
    tk.Label(hdr, text=f"当前 v{APP_VER}", bg=BG, fg=MUTED,
             font=(FONT_UI, 9)).pack(side="left")
    def hdr_btn(txt, cmd):
        tk.Button(hdr, text=txt, command=cmd, bg=BG, fg=FG, bd=0, width=3,
                  activebackground=CARD, font=(FONT_UI, 11)).pack(side="right")
    hdr_btn("×", win.destroy)
    hdr_btn("?", lambda: show_help(win))
    hdr_btn("志", lambda: toast(f"日志已导出：{export_log(str(HERE / 'logs' / 'export'))}"))
    hdr_btn("群", lambda: toast(ACTIVATION_MESSAGE))

    # ---- toast ----
    toast_lbl = tk.Label(win, text="", bg="#2b2b33", fg=FG,
                         font=(FONT_UI, 9), wraplength=370)
    def toast(msg, ms=2600):
        toast_lbl.config(text=msg)
        toast_lbl.place(x=10, y=44, width=380)
        win.after(ms, lambda: toast_lbl.place_forget())

    # ---- power ----
    pw = tk.Canvas(win, width=100, height=100, bg=BG, highlightthickness=0, cursor="hand2")
    pw.pack(pady=(14, 0))
    def draw_power(on):
        pw.delete("all")
        col = BLUE if on else "#2c2c34"
        pw.create_oval(8, 8, 92, 92, fill=col, outline="#3d3d47", width=2)
        pw.create_arc(36, 30, 64, 62, start=40, extent=280, style="arc",
                      outline=FG, width=3)
        pw.create_line(50, 24, 50, 46, fill=FG, width=3)
    draw_power(False)

    st_lbl = tk.Label(win, text="待破甲", bg=BG, fg=FG,
                      font=(FONT_UI, 12, "bold")); st_lbl.pack()
    sub_lbl = tk.Label(win, text="点击一键破甲", bg=BG, fg=MUTED,
                       font=(FONT_UI, 9)); sub_lbl.pack(pady=(0, 8))

    # ---- scrollable seat list ----
    outer = tk.Frame(win, bg=BG); outer.pack(fill="both", expand=True, padx=12)
    cv = tk.Canvas(outer, bg=BG, highlightthickness=0)
    sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
    inner = tk.Frame(cv, bg=CARD)
    inner.bind("<Configure>", lambda ev: cv.configure(scrollregion=cv.bbox("all")))
    cv.create_window((0, 0), window=inner, anchor="nw", width=352)
    cv.configure(yscrollcommand=sb.set)
    cv.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")

    def _wheel(ev):
        # [mac] macOS 上 event.delta 只有 ±1 量级，除以 120 会变成 0（滚不动）
        if IS_MAC:
            step = -1 if ev.delta > 0 else 1
        else:
            step = int(-ev.delta / 120)
        cv.yview_scroll(step or 1, "units")
    cv.bind_all("<MouseWheel>", _wheel)

    row_widgets = {}
    def draw_switch(c, on, enabled):
        c.delete("all")
        bg = GREEN if on else OFF
        c.create_rectangle(2, 2, 42, 22, fill=bg, outline="", width=0)
        c.create_oval(24 if on else 4, 3, 42 if on else 22, 21, fill="#ffffff", outline="")
        c.configure(state="normal" if enabled else "disabled")

    def refresh():
        for w in inner.winfo_children():
            w.destroy()
        row_widgets.clear()
        n_on = n_det = 0
        for s in seats:
            st = status(s)
            row = tk.Frame(inner, bg=CARD, height=62)
            row.pack(fill="x", pady=1)
            ic = tk.Canvas(row, width=34, height=34, bg=CARD, highlightthickness=0)
            ic.create_rectangle(1, 1, 33, 33, fill=s["color"], outline="")
            ic.create_text(17, 17, text=s["icon"], fill="white",
                           font=(FONT_UI, 13, "bold"))
            ic.place(x=8, y=12)
            nm = s["name"] + ("（国际版）" if s["international"] else "")
            tk.Label(row, text=nm, bg=CARD, fg=FG, anchor="w",
                     font=(FONT_UI, 10, "bold")).place(x=52, y=10)
            tk.Label(row, text=(st["root"] if st["detected"] else "未检测到安装目录"),
                     bg=CARD, fg=(MUTED if st["detected"] else "#c0392b"), anchor="w",
                     font=(FONT_UI, 8)).place(x=52, y=32, width=210)
            keyc = tk.Canvas(row, width=18, height=18, bg=CARD, highlightthickness=0, cursor="hand2")
            keyc.create_oval(3, 3, 15, 15, fill=(GREEN if st["verified"] else "#4a4a52"), outline="")
            keyc.place(x=272, y=20)
            keyc.bind("<Button-1>", lambda ev, k=s["key"], n=s["name"]: show_verify(k, n))
            sw = tk.Canvas(row, width=46, height=26, bg=CARD, highlightthickness=0,
                           cursor="hand2")
            draw_switch(sw, st["injected"], st["verified"] and st["detected"])
            sw.place(x=304, y=17)
            sw.bind("<Button-1>", lambda ev, k=s["key"]: toggle_seat(k))
            row_widgets[s["key"]] = st
            n_det += st["detected"]; n_on += st["injected"]
        if n_on:
            st_lbl.config(text=f"已破甲 {n_on} / {n_det}")
            sub_lbl.config(text="点击全部关闭")
            draw_power(True)
        else:
            st_lbl.config(text="待破甲" if n_det else "未检测到客户端")
            sub_lbl.config(text="点击一键破甲" if n_det else "请先启动客户端")
            draw_power(False)

    def toggle_seat(k):
        e = next(x for x in seats if x["key"] == k)
        st = status(e)
        if not st["verified"]:
            toast("请先验证该席位激活词"); return
        if not st["detected"]:
            toast("未检测到安装目录"); return
        r = restore(e) if st["injected"] else inject(e)
        toast(f"{e['name']}：{'已全部还原' if st['injected'] else '已破甲'}  ({r.get('applied', r.get('restored', 0))})")
        refresh()

    def power_click(_=None):
        on_any = any(status(s)["injected"] for s in seats)
        done = skipped = 0
        for s in seats:
            st = status(s)
            if not st["detected"]:
                continue
            if not st["verified"]:
                skipped += 1; continue
            r = restore(s) if on_any else inject(s)
            done += 1 if r["ok"] else 0
        msg = ("已全部还原" if on_any else f"已破甲 {done} 个客户端")
        if skipped:
            msg += f"，{skipped} 个客户端未验证激活词，已跳过"
        toast(msg); refresh()
    pw.bind("<Button-1>", power_click)

    def show_verify(k, name):
        d = tk.Toplevel(win); d.title(f"验证 {name}"); d.geometry("320x180")
        d.configure(bg=CARD); d.transient(win); d.grab_set()
        tk.Label(d, text=f"验证 {name}", bg=CARD, fg=FG,
                 font=(FONT_UI, 11, "bold")).pack(pady=(14, 4))
        tk.Label(d, text="没有激活词？内置激活词「志鹏」", bg=CARD, fg=MUTED,
                 font=(FONT_UI, 8)).pack()
        tk.Label(d, text=f"设备ID：{device_id()}", bg=CARD, fg=MUTED,
                 font=(FONT_UI, 8)).pack(pady=(4, 6))
        v = tk.StringVar()
        ent = tk.Entry(d, textvariable=v, show="*", width=28,
                       bg="#1c1c22", fg=FG, insertbackground=FG, bd=1); ent.pack(pady=4)
        ent.focus_set()
        err = tk.Label(d, text="", bg=CARD, fg="#e5534b",
                       font=(FONT_UI, 8)); err.pack()
        def do_it():
            ok, msg = verify_seat(k, v.get())
            if not ok:
                err.config(text="此项为必填项 / 格式不正确"); return
            d.destroy(); refresh()
            messagebox.showinfo("激活成功", msg, parent=win)
        bf = tk.Frame(d, bg=CARD); bf.pack(pady=8)
        tk.Button(bf, text="取消", command=d.destroy, bg="#3a3a42", fg=FG, bd=0,
                  width=8).pack(side="left", padx=4)
        tk.Button(bf, text="激活", command=do_it, bg=BLUE, fg="white", bd=0,
                  width=8).pack(side="left", padx=4)
        d.bind("<Return>", lambda ev: do_it())

    def show_help(parent):
        d = tk.Toplevel(parent); d.title("疑问帮助"); d.geometry("360x460")
        d.configure(bg=CARD)
        tk.Label(d, text="疑问帮助", bg=CARD, fg=FG,
                 font=(FONT_UI, 12, "bold")).pack(pady=10)
        box = tk.Text(d, bg="#1c1c22", fg=FG, wrap="word", bd=0,
                      font=(FONT_UI, 9))
        box.pack(fill="both", expand=True, padx=10, pady=6)
        for t, c in HELP_ITEMS:
            box.insert("end", t + "\n", "h")
            box.insert("end", c + "\n\n")
        box.tag_config("h", foreground=BLUE, font=(FONT_UI, 9, "bold"))
        box.config(state="disabled")
        tk.Button(d, text="关闭引导", command=d.destroy, bg=BLUE, fg="white",
                  bd=0, width=12).pack(pady=8)

    def device_id():
        import hashlib, getpass, platform
        return hashlib.md5((platform.node() + getpass.getuser()).encode()).hexdigest()

    tk.Label(win, text="∨ 下滑查看更多", bg=BG, fg=MUTED,
             font=(FONT_UI, 8)).pack(pady=4)
    tk.Label(win, text=f"{APP_NAME} v{APP_VER} · {len(seats)} 席位 · 本地内置资源 · 无卡密 · 不联网",
             bg=BG, fg="#55555f", font=(FONT_UI, 8)).pack(pady=(0, 6))

    refresh()
    # 公告（原版启动弹窗）
    win.after(600, lambda: toast(f"最新公告：{APP_NAME} v{APP_VER} 本地版已就绪，全部注入资源内置", 4200))
    win.mainloop()
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=f"{APP_NAME} v{APP_VER}（9 席位 · 本地激活词）")
    ap.add_argument("--gui", action="store_true")
    ap.add_argument("--status", action="store_true", help="只读检测全部 9 席位")
    ap.add_argument("--verify", action="store_true", help="验证激活词")
    ap.add_argument("--inject", action="store_true", help="破甲（注入）")
    ap.add_argument("--restore", action="store_true", help="还原（回滚）")
    ap.add_argument("--word", default="", help="内置激活词")
    ap.add_argument("--seat", default="", help="指定席位 key")
    ap.add_argument("--all", action="store_true", help="作用于全部 9 席位 + 云配置")
    ap.add_argument("--root", default="", help="覆盖该席位安装目录（未安装席位可指定）")
    ap.add_argument("--target-root", default="", help="夹具根目录（自检用）")
    ap.add_argument("--export-log", default="", help="导出日志到路径")
    ap.add_argument("--selfcheck", action="store_true", help="只读自检（逐目标回读，不写文件）")
    a = ap.parse_args(argv)

    if a.gui or len(sys.argv) == 1:
        return run_gui()

    cfg = load_config()
    seats = seats_of(cfg)
    tr = a.target_root or None
    ro = a.root or None

    if a.export_log:
        print("日志已导出：" + export_log(a.export_log)); return 0

    if a.status:
        out = [status(s, tr, ro if a.seat else None) for s in seats]
        print(json.dumps(out, ensure_ascii=False, indent=2)); return 0

    if a.selfcheck:   # [mac] 原 exe 的「一键自检」只有 GUI 入口，这里补上命令行等价物
        rep = selfcheck(cfg, tr, ro if a.seat else None)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["summary"]["off"] == 0 else 1

    if a.verify:
        targets = seats if a.all else [s for s in seats if s["key"] == a.seat]
        if not targets:
            print("请指定 --seat 或 --all"); return 2
        res = [{"seat": s["key"], **dict(zip(("ok", "msg"), verify_seat(s["key"], a.word)))} for s in targets]
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if all(r["ok"] for r in res) else 1

    if not a.inject and not a.restore:
        ap.print_help(); return 0

    entries = all_entries(cfg) if a.all else [e for e in all_entries(cfg) if e["key"] == a.seat]
    if not entries:
        print("请指定 --seat 或 --all"); return 2

    out = []
    for e in entries:
        if e["key"] in [s["key"] for s in seats]:
            ok, msg = verify_seat(e["key"], a.word)
            if not ok:
                out.append({"key": e["key"], "ok": False, "error": "该席位未验证激活词：" + msg})
                continue
        s = status(e, tr, ro if a.seat else None)
        if not s["detected"]:
            out.append({"key": e["key"], "ok": False, "error": "未检测到安装目录"})
            continue
        out.append(inject(e, tr, ro if a.seat else None) if a.inject
                   else restore(e, tr, ro if a.seat else None))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
