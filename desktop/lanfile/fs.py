# -*- coding: utf-8 -*-
"""文件服务：路径沙箱、目录列表、搜索、读写、回收站。"""
from __future__ import annotations

import mimetypes
import os
import re
import shutil
import stat
import time
import uuid
from typing import Dict, Iterable, List, Optional, Tuple

from .config import Config, DATA_DIR, effective_shares, _under

try:
    from PIL import Image  # 可选依赖，没有就返回原图
    HAS_PIL = True
except Exception:
    HAS_PIL = False

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".heif", ".tif", ".tiff", ".ico"}
VIDEO_EXT = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".m4v", ".ts", ".webm", ".3gp", ".rmvb", ".mpg", ".mpeg"}
AUDIO_EXT = {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".wma", ".ape", ".opus"}
TEXT_EXT = {".txt", ".md", ".log", ".ini", ".cfg", ".conf", ".json", ".xml", ".html", ".htm", ".css", ".js",
            ".ts", ".py", ".java", ".kt", ".c", ".cpp", ".h", ".hpp", ".cs", ".go", ".rs", ".php", ".rb",
            ".sh", ".bat", ".cmd", ".ps1", ".sql", ".yml", ".yaml", ".toml", ".csv", ".tsv", ".srt", ".ass"}
DOC_EXT = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".wps", ".et", ".dps", ".rtf", ".odt"}
ARCHIVE_EXT = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso", ".cab"}
EXE_EXT = {".exe", ".msi", ".apk", ".dmg", ".pkg", ".deb", ".rpm", ".appimage"}


class FsError(Exception):
    def __init__(self, message: str, code: str = "error", status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def kind_of(path: str, is_dir: bool) -> str:
    if is_dir:
        return "dir"
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext == ".apk":
        return "apk"
    if ext in DOC_EXT:
        return "pdf" if ext == ".pdf" else "doc"
    if ext in ARCHIVE_EXT:
        return "archive"
    if ext in TEXT_EXT:
        return "text"
    if ext in EXE_EXT:
        return "exe"
    return "file"


class FileService:
    def __init__(self, config: Config):
        self.config = config
        self.trash_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "trash")

    # ---------- 根目录与路径沙箱 ----------
    def roots(self) -> List[str]:
        roots = effective_shares(self.config)
        # 手机端「共享到电脑」的统一落点，加入沙箱根以便 /api/upload 写入
        try:
            phone_root = os.path.join(DATA_DIR, "phone_shares")
            os.makedirs(phone_root, exist_ok=True)
            if phone_root not in roots:
                roots.append(phone_root)
        except Exception:
            pass
        return roots

    def _excluded(self, path: str) -> bool:
        norm = os.path.normcase(os.path.abspath(path))
        for ex in (self.config.exclude or []):
            ex = os.path.expanduser(ex)
            if not ex:
                continue
            if os.path.isabs(ex):
                if _under(path, ex):
                    return True
            else:
                if os.path.normcase(os.sep + ex.strip(os.sep) + os.sep) in norm + os.sep:
                    return True
        return False

    def resolve(self, raw: str, must_exist: bool = True) -> str:
        """把客户端传来的路径解析为真实绝对路径，并做沙箱校验。"""
        if not raw:
            raise FsError("缺少 path 参数", "bad_path")
        raw = raw.replace("\x00", "")
        p = os.path.expanduser(raw)
        if not os.path.isabs(p):
            # 允许 "/" 或 "C:" 这类根写法
            if p in ("", "."):
                raise FsError("缺少 path 参数", "bad_path")
            raise FsError("必须使用绝对路径", "bad_path")
        p = os.path.normpath(p)

        roots = self.roots()
        # 先按字面路径判断是否在共享范围内
        if not any(_under(p, r) for r in roots):
            raise FsError("该路径不在共享范围内", "forbidden", 403)

        if must_exist and not os.path.exists(p):
            raise FsError("路径不存在", "not_found", 404)

        # 再用 realpath 挡住符号链接逃逸
        try:
            real = os.path.realpath(p)
        except Exception:
            real = p
        if not any(_under(real, os.path.realpath(r)) for r in roots):
            raise FsError("该路径不在共享范围内", "forbidden", 403)

        if self._excluded(p):
            raise FsError("该路径已被禁止访问", "forbidden", 403)
        return p

    # ---------- 列举 ----------
    def _entry(self, parent: str, name: str) -> Optional[Dict]:
        full = os.path.join(parent, name)
        try:
            st = os.stat(full, follow_symlinks=False)
        except Exception:
            return None
        is_dir = stat.S_ISDIR(st.st_mode)
        item = {
            "name": name,
            "path": full,
            "is_dir": is_dir,
            "size": 0 if is_dir else st.st_size,
            "mtime": int(st.st_mtime),
            "kind": kind_of(full, is_dir),
        }
        if is_dir:
            item["count"] = self._quick_count(full)
        return item

    @staticmethod
    def _quick_count(path: str, cap: int = 9999) -> int:
        n = 0
        try:
            with os.scandir(path) as it:
                for _ in it:
                    n += 1
                    if n >= cap:
                        break
        except Exception:
            return 0
        return n

    def list_dir(self, path: str, sort: str = "name", show_hidden: bool = False) -> Dict:
        path = self.resolve(path)
        if not os.path.isdir(path):
            raise FsError("不是目录", "not_dir")
        items: List[Dict] = []
        try:
            with os.scandir(path) as it:
                for e in it:
                    if not show_hidden and e.name.startswith("."):
                        continue
                    if os.name == "nt":
                        try:
                            attrs = e.stat(follow_symlinks=False).st_file_attributes
                            if attrs & stat.FILE_ATTRIBUTE_HIDDEN and not show_hidden:
                                continue
                        except Exception:
                            pass
                    ent = self._entry(path, e.name)
                    if ent:
                        items.append(ent)
        except PermissionError:
            raise FsError("没有权限读取该目录", "no_perm", 403)
        except OSError as ex:
            raise FsError(f"读取目录失败：{ex.strerror or ex}", "io_error", 500)

        if sort == "time":
            items.sort(key=lambda x: (not x["is_dir"], -x["mtime"]))
        elif sort == "size":
            items.sort(key=lambda x: (not x["is_dir"], -x["size"]))
        elif sort == "type":
            items.sort(key=lambda x: (not x["is_dir"], x["kind"], x["name"].lower()))
        else:
            items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))

        # 盘符根 / 共享根的上层没有意义：parent 必须指向上级，不能指向自己，
        # 否则手机端点返回时会重新加载同一层，表现为"点了没反应"。
        parent = os.path.dirname(path)
        if os.path.normcase(parent) == os.path.normcase(path):
            parent = ""
        elif not any(_under(parent, r) for r in self.roots()):
            parent = ""
        return {
            "path": path,
            "name": os.path.basename(path) or path,
            "parent": parent,
            "items": items,
            "total": len(items),
            "writable": self.can_write(path),
        }

    def can_write(self, path: str) -> bool:
        if not self.config.allow_write:
            return False
        try:
            return os.access(path, os.W_OK)
        except Exception:
            return False

    def stat_path(self, path: str) -> Dict:
        p = self.resolve(path)
        st = os.stat(p)
        return {
            "path": p,
            "name": os.path.basename(p),
            "is_dir": os.path.isdir(p),
            "size": st.st_size,
            "mtime": int(st.st_mtime),
            "kind": kind_of(p, os.path.isdir(p)),
            "mode": oct(st.st_mode),
        }

    # ---------- 搜索 ----------
    def search(self, root: str, keyword: str, limit: int = 200, max_seconds: float = 12.0,
               ext: str = "", min_size: Optional[int] = None,
               max_size: Optional[int] = None) -> Dict:
        """按名称/扩展名/大小搜索。

        - keyword：支持中文、英文、简化名（忽略空格/连字符/下划线/大小写、忽略扩展名后仍可匹配）
        - ext：`jpg` / `*.jpg` / `jpg,png,mp4`（逗号分隔，不区分大小写）
        - min_size / max_size：字节数，仅对文件生效
        """
        root = self.resolve(root)
        kw = (keyword or "").strip()
        kw_low = kw.lower()
        exts = [e.strip().lower().lstrip("*").lstrip(".") for e in (ext or "").split(",")]
        exts = [e for e in exts if e]
        if not kw and not exts and min_size is None and max_size is None:
            raise FsError("请输入搜索关键词或筛选条件", "bad_query")

        def _norm(s: str) -> str:
            return re.sub(r"[\s\-_.·()（）\[\]]+", "", s.lower())

        kw_norm = _norm(kw)
        started = time.time()
        results: List[Dict] = []
        truncated = False
        skip_dirs = {"$recycle.bin", "system volume information", "node_modules", ".git", "__pycache__",
                     "appdata", "windows", "program files", "program files (x86)"}

        def _match_name(name: str) -> bool:
            if not kw_low:
                return True
            low = name.lower()
            if kw_low in low:
                return True
            stem = os.path.splitext(name)[0]
            if kw_norm and (kw_norm in _norm(name) or kw_norm in _norm(stem)):
                return True
            return False

        for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
            if time.time() - started > max_seconds or len(results) >= limit:
                truncated = True
                break
            dirnames[:] = [d for d in dirnames if d.lower() not in skip_dirs and not d.startswith(".")]
            size_filter = min_size is not None or max_size is not None
            # 有大小筛选时不列目录（目录没有文件大小）
            names = [] if size_filter else dirnames
            for name in names + filenames:
                if not _match_name(name):
                    continue
                full = os.path.join(dirpath, name)
                is_file = os.path.isfile(full)
                if is_file and exts:
                    if os.path.splitext(name)[1].lower().lstrip(".") not in exts:
                        continue
                if is_file and size_filter:
                    try:
                        sz = os.path.getsize(full)
                    except OSError:
                        continue
                    if min_size is not None and sz < min_size:
                        continue
                    if max_size is not None and sz > max_size:
                        continue
                elif size_filter and not is_file:
                    continue
                ent = self._entry(dirpath, name)
                if ent:
                    results.append(ent)
                if len(results) >= limit:
                    truncated = True
                    break
            if truncated:
                break
        return {"root": root, "keyword": keyword, "items": results,
                "total": len(results), "truncated": truncated,
                "ext": ext, "min_size": min_size, "max_size": max_size}

    # ---------- 读文件 ----------
    def open_file(self, path: str) -> Tuple[str, os.stat_result]:
        p = self.resolve(path)
        if os.path.isdir(p):
            raise FsError("不能下载目录", "is_dir")
        return p, os.stat(p)

    def read_text(self, path: str) -> Dict:
        p = self.resolve(path)
        limit = max(64, int(self.config.max_text_kb)) * 1024
        size = os.path.getsize(p)
        with open(p, "rb") as f:
            raw = f.read(limit + 1)
        truncated = len(raw) > limit
        raw = raw[:limit]
        for enc in ("utf-8-sig", "utf-8", "gb18030", "utf-16", "latin-1"):
            try:
                text = raw.decode(enc)
                return {"path": p, "text": text, "encoding": enc, "size": size, "truncated": truncated}
            except UnicodeDecodeError:
                continue
        return {"path": p, "text": raw.decode("utf-8", errors="replace"), "encoding": "binary",
                "size": size, "truncated": truncated}

    def thumbnail(self, path: str, max_side: int = 512) -> Optional[bytes]:
        if not HAS_PIL:
            return None
        p = self.resolve(path)
        ext = os.path.splitext(p)[1].lower()
        if ext not in IMAGE_EXT:
            return None
        try:
            with Image.open(p) as im:
                im = im.convert("RGB")
                im.thumbnail((max_side, max_side))
                import io
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=80)
                return buf.getvalue()
        except Exception:
            return None

    # ---------- 写操作 ----------
    def _require_write(self) -> None:
        if not self.config.allow_write:
            raise FsError("电脑端已关闭写入权限", "readonly", 403)

    def _require_delete(self) -> None:
        if not self.config.allow_write:
            raise FsError("电脑端已关闭写入权限", "readonly", 403)
        if not self.config.allow_delete:
            raise FsError("电脑端已关闭删除权限", "no_delete", 403)

    @staticmethod
    def _safe_name(name: str) -> str:
        name = (name or "").strip().replace("\x00", "")
        # 去掉路径分隔符与 Windows 保留字符
        for ch in '\\/:*?"<>|':
            name = name.replace(ch, "_")
        name = name.strip(". ")
        if not name:
            raise FsError("名称不能为空", "bad_name")
        if name in (".", ".."):
            raise FsError("名称非法", "bad_name")
        return name[:255]

    def mkdir(self, parent: str, name: str) -> Dict:
        self._require_write()
        parent = self.resolve(parent)
        name = self._safe_name(name)
        target = os.path.join(parent, name)
        self.resolve(target, must_exist=False)
        try:
            os.mkdir(target)
        except FileExistsError:
            raise FsError("同名文件夹已存在", "exists", 409)
        except OSError as ex:
            raise FsError(f"创建失败：{ex.strerror or ex}", "io_error", 500)
        return self._entry(parent, name) or {}

    def rename(self, path: str, new_name: str) -> Dict:
        self._require_delete()
        p = self.resolve(path)
        parent = os.path.dirname(p)
        new_name = self._safe_name(new_name)
        target = os.path.join(parent, new_name)
        if os.path.normcase(target) == os.path.normcase(p):
            raise FsError("新名称与原名称相同", "same_name")
        self.resolve(target, must_exist=False)
        if os.path.exists(target):
            raise FsError("同名文件已存在", "exists", 409)
        try:
            os.rename(p, target)
        except OSError as ex:
            raise FsError(f"重命名失败：{ex.strerror or ex}", "io_error", 500)
        return self._entry(parent, new_name) or {}

    def delete(self, paths: Iterable[str], permanent: bool = False) -> Dict:
        self._require_delete()
        results = []
        for raw in paths:
            try:
                p = self.resolve(raw)
                if p in self.roots():
                    raise FsError("不能删除共享根目录", "forbidden", 403)
                if permanent:
                    if os.path.isdir(p) and not os.path.islink(p):
                        shutil.rmtree(p)
                    else:
                        os.remove(p)
                    results.append({"path": p, "ok": True, "mode": "permanent"})
                else:
                    results.append({"path": p, "ok": True, "mode": "trash", **self._move_to_trash(p)})
            except FsError as ex:
                results.append({"path": raw, "ok": False, "error": ex.message})
            except OSError as ex:
                results.append({"path": raw, "ok": False, "error": ex.strerror or str(ex)})
        return {"results": results}

    def _move_to_trash(self, path: str) -> Dict:
        os.makedirs(self.trash_dir, exist_ok=True)
        base = os.path.basename(path.rstrip("\\/")) or "item"
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest_dir = os.path.join(self.trash_dir, f"{stamp}_{uuid.uuid4().hex[:6]}")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, base)
        shutil.move(path, dest)
        return {"trashed_to": dest}

    def save_upload(self, directory: str, filename: str, stream, size_hint: int = 0,
                    overwrite: bool = True) -> Dict:
        self._require_write()
        directory = self.resolve(directory)
        if not os.path.isdir(directory):
            raise FsError("目标不是目录", "not_dir")
        name = self._safe_name(filename)
        max_bytes = max(1, int(self.config.max_upload_mb)) * 1024 * 1024
        if size_hint and size_hint > max_bytes:
            raise FsError(f"文件超过上限 {self.config.max_upload_mb} MB", "too_large", 413)

        target = os.path.join(directory, name)
        base, ext = os.path.splitext(name)
        n = 1
        if os.path.exists(target) and not overwrite:
            while os.path.exists(target):
                target = os.path.join(directory, f"{base}({n}){ext}")
                n += 1

        tmp = target + ".lanfile-part"
        written = 0
        # 已知长度时严格按 Content-Length 读取，避免在 keep-alive 连接上等待 EOF
        remaining = size_hint if size_hint > 0 else -1
        try:
            with open(tmp, "wb") as f:
                while remaining != 0:
                    want = 1024 * 256 if remaining < 0 else min(1024 * 256, remaining)
                    chunk = stream.read(want)
                    if not chunk:
                        break
                    written += len(chunk)
                    if remaining > 0:
                        remaining -= len(chunk)
                    if written > max_bytes:
                        raise FsError(f"文件超过上限 {self.config.max_upload_mb} MB", "too_large", 413)
                    f.write(chunk)
            os.replace(tmp, target)
        except FsError:
            try:
                os.remove(tmp)
            except Exception:
                pass
            raise
        except OSError as ex:
            try:
                os.remove(tmp)
            except Exception:
                pass
            raise FsError(f"写入失败：{ex.strerror or ex}", "io_error", 500)
        except Exception:
            # 取消上传等非 FsError 异常也要清掉半成品临时文件
            try:
                os.remove(tmp)
            except Exception:
                pass
            raise
        return {"path": target, "size": written, "name": os.path.basename(target)}

    # ---------- 磁盘 ----------
    def usage(self) -> List[Dict]:
        out = []
        for r in self.roots():
            try:
                u = shutil.disk_usage(r)
                out.append({
                    "path": r,
                    "label": r,
                    "total": u.total,
                    "used": u.used,
                    "free": u.free,
                })
            except Exception:
                continue
        return out

    def clear_trash(self) -> Dict:
        self._require_delete()
        if not os.path.isdir(self.trash_dir):
            return {"removed": 0}
        shutil.rmtree(self.trash_dir, ignore_errors=True)
        return {"removed": 1}


# 不依赖系统的 MIME 注册表：Windows 上 .mkv/.flv 等常被关联成未知类型，
# 而安卓播放器对 Content-Type 很敏感，这里统一钉死。
MIME_FIX = {
    ".mp4": "video/mp4", ".m4v": "video/x-m4v", ".mkv": "video/x-matroska",
    ".webm": "video/webm", ".avi": "video/x-msvideo", ".mov": "video/quicktime",
    ".wmv": "video/x-ms-wmv", ".flv": "video/x-flv", ".ts": "video/mp2t",
    ".m2ts": "video/mp2t", ".3gp": "video/3gpp", ".3g2": "video/3gpp2",
    ".mpg": "video/mpeg", ".mpeg": "video/mpeg", ".vob": "video/mpeg",
    ".rmvb": "application/vnd.rn-realmedia-vbr", ".rm": "application/vnd.rn-realmedia",
    ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac",
    ".flac": "audio/flac", ".wav": "audio/wav", ".ogg": "audio/ogg",
    ".opus": "audio/opus", ".wma": "audio/x-ms-wma", ".ape": "audio/x-ape",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
    ".heic": "image/heic", ".heif": "image/heif", ".avif": "image/avif",
    ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".csv": "text/csv; charset=utf-8", ".pdf": "application/pdf",
}


def guess_mime(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in MIME_FIX:
        return MIME_FIX[ext]
    mime, _ = mimetypes.guess_type(path)
    return mime or "application/octet-stream"
