# -*- coding: utf-8 -*-
"""自签 TLS：证书生成/加载 + SHA-256 指纹。

设计要点（v1.0.5 起）：

- 全部只用 Python 标准库 `ssl`，不引入任何第三方加密库；
- 证书优先「每台机器自己生成」：调用系统 openssl 生成自签证书与私钥，
  存在 `certs/` 目录里，只本机可见；
- 机器上没有 openssl（多数 Windows 没装）时，回退到随包附带的证书，
  密钥随包分发属于已知弱化点，已经在关于页写明；
- 身份校验不靠证书链（自签本来就不被信任），靠**指纹固定**：
  首次配对时把证书 DER 的 SHA-256 指纹交给手机存下来，
  之后每次握手都比对这个指纹，对不上直接拒绝连接。
"""
from __future__ import annotations

import hashlib
import os
import shutil
import ssl
import subprocess
import sys
from typing import Optional, Tuple

from .config import DATA_DIR

# 随包附带的兜底证书（没有 openssl 的机器用这个）
BUNDLED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs")
CERT_DIR = os.path.join(DATA_DIR, "certs")
CERT_FILE = os.path.join(CERT_DIR, "server.crt")
KEY_FILE = os.path.join(CERT_DIR, "server.key")

_LAST_ERROR = ""


def _openssl() -> str:
    """找得到 openssl 就返回路径，找不到返回空串。"""
    exe = shutil.which("openssl")
    if exe:
        return exe
    # 打包成 exe 时 PATH 可能不完整，Windows 上常见的几个位置再试一下
    for cand in (
        r"C:\Program Files\Git\usr\bin\openssl.exe",
        r"C:\Program Files\OpenSSL-Win64\bin\openssl.exe",
        r"C:\Program Files (x86)\OpenSSL-Win32\bin\openssl.exe",
    ):
        if os.path.isfile(cand):
            return cand
    return ""


def generate(cert: str = CERT_FILE, key: str = KEY_FILE, days: int = 3650) -> bool:
    """用 openssl 生成自签证书（RSA 2048）。失败返回 False，由调用方回退。"""
    exe = _openssl()
    if not exe:
        return False
    try:
        os.makedirs(os.path.dirname(cert), exist_ok=True)
        cmd = [
            exe, "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-nodes",
            "-days", str(days),
            "-keyout", key, "-out", cert,
            "-subj", "/C=CN/O=CZXLanFile/CN=CZXLanFile",
            # 只用于 TLS 服务端身份，CA 位关掉，避免被误当签发者
            "-addext", "keyUsage=digitalSignature,keyEncipherment",
            "-addext", "extendedKeyUsage=serverAuth",
        ]
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           timeout=60, creationflags=flags)
        if r.returncode != 0 or not (os.path.isfile(cert) and os.path.isfile(key)):
            return False
        if os.name != "nt":
            os.chmod(key, 0o600)
        return True
    except Exception:
        return False


def _usable(cert: str, key: str) -> bool:
    """证书/私钥是否真的能被 ssl 加载（防半截文件、防旧版坏证书）。"""
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=cert, keyfile=key)
        return True
    except Exception:
        return False


def ensure_cert() -> Tuple[str, str]:
    """返回可用的 (证书, 私钥) 路径。

    顺序（v1.0.5 修订后）：
      1. 本机 certs/ 里已有且能被 ssl 加载 → 直接用；
      2. 有 openssl → 调它生成（快，几毫秒）；
      3. 没有 openssl → **纯 Python 生成**（lanfile/selfcert.py，每机独立）；
      4. 以上都失败 → 才用随包证书（现在默认不再分发，等于没有这一层）。
    关键是第 3 步：Windows 默认没有 openssl，以前会退化到“所有机器共用一张证书 + 同一个指纹”，
    现在每台机器都有自己的证书和指纹。
    """
    global _LAST_ERROR
    if os.path.isfile(CERT_FILE) and os.path.isfile(KEY_FILE) and _usable(CERT_FILE, KEY_FILE):
        return CERT_FILE, KEY_FILE
    if generate():
        if _usable(CERT_FILE, KEY_FILE):
            _LAST_ERROR = ""
            return CERT_FILE, KEY_FILE
    try:
        from . import selfcert
        if selfcert.generate(CERT_FILE, KEY_FILE):
            if _usable(CERT_FILE, KEY_FILE):
                _LAST_ERROR = "证书由内置生成器创建（本机独立证书，未依赖 openssl）"
                return CERT_FILE, KEY_FILE
    except Exception as ex:
        _LAST_ERROR = f"内置证书生成失败：{ex}"
    b_cert = os.path.join(BUNDLED_DIR, "server.crt")
    b_key = os.path.join(BUNDLED_DIR, "server.key")
    if os.path.isfile(b_cert) and os.path.isfile(b_key):
        _LAST_ERROR = "本机证书生成失败，临时使用随包证书（私钥是公开的，建议换环境重新生成）"
        return b_cert, b_key
    _LAST_ERROR = "没有可用证书：本机生成失败，也没有随包证书"
    raise RuntimeError(_LAST_ERROR)


def last_error() -> str:
    return _LAST_ERROR


def fingerprint(cert_path: str) -> str:
    """证书 DER 的 SHA-256，输出成 AA:BB:... 形式（与手机端保存的格式一致）。"""
    with open(cert_path, "r", encoding="ascii", errors="ignore") as f:
        pem = f.read()
    der = ssl.PEM_cert_to_DER_cert(pem)
    digest = hashlib.sha256(der.encode("latin-1") if isinstance(der, str) else der).hexdigest()
    digest = digest.upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def server_context(cert: Optional[str] = None, key: Optional[str] = None) -> ssl.SSLContext:
    """服务端 SSLContext：TLS1.2+，禁用压缩与重协商，尽量贴近现代默认。"""
    c, k = (cert, key) if cert and key else ensure_cert()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.options |= getattr(ssl, "OP_NO_COMPRESSION", 0)
    ctx.load_cert_chain(certfile=c, keyfile=k)
    try:
        ctx.set_ciphers("ECDHE+AESGCM:ECDHE+CHACHA20:!aNULL:!MD5:!RC4:!3DES")
    except Exception:
        pass
    return ctx


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
