# -*- coding: utf-8 -*-
"""纯 Python 自签证书生成（不依赖 openssl，也不依赖任何第三方库）。

为什么需要它（v1.0.5 修订）：

- 之前只有「调系统 openssl 生成」一条路，Windows 默认没有 openssl，
  于是所有没装的机器都退回**随包那张证书**——私钥随程序一起分发，
  别人的程序和自己电脑端的指纹完全相同，同网段的人可以冒充“官方电脑端”。
- 这里用标准库手写 RSA-2048 密钥生成 + X.509 v3 自签证书 + PEM 编码，
  让每一台机器第一次启动时都生成**只属于自己的**证书，指纹各不相同。

实现范围（够用就好，不是通用密码库）：
- RSA 密钥：Miller-Rabin 素性检测，PKCS#1 v1.5 签名（SHA-256）；
- 证书：v3，keyUsage=digitalSignature,keyEncipherment，
  extendedKeyUsage=serverAuth，basicConstraints=CA:false，有效期默认 3650 天；
- 输出：PEM `CERTIFICATE` + PEM `RSA PRIVATE KEY`（PKCS#1），
  ssl.load_cert_chain 直接可用。
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Tuple

# ---------------------------------------------------------------- DER 编码


def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(body)]) + body


def _tlv(tag: int, payload: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(payload)) + payload


def _seq(*items: bytes) -> bytes:
    return _tlv(0x30, b"".join(items))


def _set(*items: bytes) -> bytes:
    return _tlv(0x31, b"".join(items))


def _int(n: int) -> bytes:
    if n == 0:
        return _tlv(0x02, b"\x00")
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    if body[0] & 0x80:
        body = b"\x00" + body
    return _tlv(0x02, body)


def _null() -> bytes:
    return b"\x05\x00"


def _oid(dotted: str) -> bytes:
    parts = [int(x) for x in dotted.split(".")]
    body = bytes([40 * parts[0] + parts[1]])
    for v in parts[2:]:
        if v < 0x80:
            body += bytes([v])
            continue
        chunks = []
        while v:
            chunks.append(v & 0x7F)
            v >>= 7
        chunks.reverse()
        body += bytes([c | 0x80 for c in chunks[:-1]] + [chunks[-1]])
    return _tlv(0x06, body)


def _bit_string(data: bytes, unused: int = 0) -> bytes:
    return _tlv(0x03, bytes([unused]) + data)


def _utf8(s: str) -> bytes:
    return _tlv(0x0C, s.encode("utf-8"))


def _utctime(dt: datetime) -> bytes:
    return _tlv(0x17, dt.strftime("%y%m%d%H%M%SZ").encode("ascii"))


OID_RSA = "1.2.840.113549.1.1.1"
OID_SHA256_RSA = "1.2.840.113549.1.1.11"
OID_CN = "2.5.4.3"
OID_O = "2.5.4.10"
OID_C = "2.5.4.6"
OID_KEY_USAGE = "2.5.29.15"
OID_EXT_KEY_USAGE = "2.5.29.37"
OID_BASIC_CONSTRAINTS = "2.5.29.19"
OID_SERVER_AUTH = "1.3.6.1.5.5.7.3.1"

# EMSA-PKCS1-v1_5 里 SHA-256 的 DigestInfo 前缀
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")

_SMALL_PRIMES = [
    3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73,
    79, 83, 89, 97, 101, 103, 107, 109, 113, 127, 131, 137, 139, 149, 151, 157,
    163, 167, 173, 179, 181, 191, 193, 197, 199, 211, 223, 227, 229, 233, 239,
    241, 251, 257, 263, 269, 271, 277, 281, 283, 293, 307, 311, 313, 317, 331,
    337, 347, 349, 353, 359, 367, 373, 379, 383, 389, 397, 401, 409, 419, 421,
    431, 433, 439, 443, 449, 457, 461, 463, 467, 479, 487, 491, 499, 503, 509,
    521, 523, 541, 547, 557, 563, 569, 571, 577, 587, 593, 599, 601, 607, 613,
    617, 619, 631, 641, 643, 647, 653, 659, 661, 673, 677, 683, 691, 701, 709,
    719, 727, 733, 739, 743, 751, 757, 761, 769, 773, 787, 797, 809, 811, 821,
    823, 827, 829, 839, 853, 857, 859, 863, 877, 881, 883, 887, 907, 911, 919,
    929, 937, 941, 947, 953, 967, 971, 977, 983, 991, 997, 1009, 1013, 1019,
    1021, 1031, 1033, 1039, 1049, 1051, 1061, 1063, 1069, 1087, 1091, 1093,
    1097, 1103, 1109, 1117, 1123, 1129, 1151, 1153, 1163, 1171, 1181, 1187,
    1193, 1201, 1213, 1217, 1223, 1229, 1231, 1237, 1249, 1259, 1277, 1279,
    1283, 1289, 1291, 1297, 1301, 1303, 1307, 1319, 1321, 1327, 1361, 1367,
    1373, 1381, 1399, 1409, 1423, 1427, 1429, 1433, 1439, 1447, 1451, 1453,
    1459, 1471, 1481, 1483, 1487, 1489, 1493, 1499, 1511, 1523, 1531, 1543,
    1549, 1553, 1559, 1567, 1571, 1579, 1583, 1597, 1601, 1607, 1609, 1613,
    1619, 1621, 1627, 1637, 1657, 1663, 1667, 1669, 1693, 1697, 1699, 1709,
    1721, 1723, 1733, 1741, 1747, 1753, 1759, 1777, 1783, 1787, 1789, 1801,
    1811, 1823, 1831, 1847, 1861, 1867, 1871, 1873, 1877, 1879, 1889, 1901,
    1907, 1913, 1931, 1933, 1949, 1951, 1973, 1979, 1987, 1993, 1997, 1999,
]


# ---------------------------------------------------------------- RSA


def _is_probable_prime(n: int, rounds: int = 12) -> bool:
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d = n - 1
    s = 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(rounds):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _random_prime(bits: int) -> int:
    # 高 2 位置 1（保证乘积位数），最低位置 1（奇数）
    hi = 1 << (bits - 1)
    hi2 = 1 << (bits - 2)
    while True:
        cand = int.from_bytes(secrets.token_bytes(bits // 8), "big")
        cand |= hi | hi2 | 1
        cand &= (1 << bits) - 1
        cand |= hi | hi2 | 1
        if not _is_probable_prime(cand):
            continue
        # 避免 p-1 有太多小因子（影响少量安全性，纯属稳妥）
        if (cand - 1) % 65537 == 0:
            continue
        return cand


def gen_rsa(bits: int = 2048) -> dict:
    """生成 RSA 密钥参数（n, e, d, p, q, dp, dq, qinv）。"""
    e = 65537
    half = bits // 2
    while True:
        p = _random_prime(half)
        q = _random_prime(half)
        if p == q:
            continue
        if p < q:
            p, q = q, p
        n = p * q
        if n.bit_length() != bits:
            continue
        phi = (p - 1) * (q - 1)
        if phi % e == 0:
            continue
        try:
            d = pow(e, -1, phi)
        except ValueError:
            continue
        return {
            "n": n, "e": e, "d": d, "p": p, "q": q,
            "dp": d % (p - 1), "dq": d % (q - 1), "qinv": pow(q, -1, p),
            "bits": bits,
        }


def _rsa_private_der(k: dict) -> bytes:
    return _seq(
        _int(0),
        _int(k["n"]), _int(k["e"]), _int(k["d"]),
        _int(k["p"]), _int(k["q"]),
        _int(k["dp"]), _int(k["dq"]), _int(k["qinv"]),
    )


def _rsa_public_der(k: dict) -> bytes:
    return _seq(_int(k["n"]), _int(k["e"]))


def _sign_sha256(k: dict, msg: bytes) -> bytes:
    """PKCS#1 v1.5 + SHA-256 签名（签名时用 CRT 加速）。"""
    t = _SHA256_DIGEST_INFO + hashlib.sha256(msg).digest()
    size = (k["n"].bit_length() + 7) // 8
    em = b"\x00\x01" + b"\xff" * (size - len(t) - 3) + b"\x00" + t
    m = int.from_bytes(em, "big")
    m1 = pow(m, k["dp"], k["p"])
    m2 = pow(m, k["dq"], k["q"])
    h = (k["qinv"] * (m1 - m2)) % k["p"]
    s = m2 + h * k["q"]
    return s.to_bytes(size, "big")


# ---------------------------------------------------------------- X.509


def _name(cn: str, org: str = "CZXLanFile", country: str = "CN") -> bytes:
    return _seq(
        _set(_seq(_oid(OID_C), _utf8(country))),
        _set(_seq(_oid(OID_O), _utf8(org))),
        _set(_seq(_oid(OID_CN), _utf8(cn))),
    )


def build_cert(k: dict, cn: str = "CZXLanFile", days: int = 3650) -> bytes:
    """生成自签证书的 DER（v3，serverAuth）。"""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    not_before = now - timedelta(days=1)
    not_after = now + timedelta(days=days)
    alg = _seq(_oid(OID_SHA256_RSA), _null())
    spki_alg = _seq(_oid(OID_RSA), _null())      # SPKI 里必须是 rsaEncryption，不是 sha256WithRSA
    name = _name(cn)
    spki = _seq(spki_alg, _bit_string(_rsa_public_der(k)))
    # keyUsage: digitalSignature(0) + keyEncipherment(2) → 0b1010 0000
    key_usage = _tlv(0x03, b"\x05\xa0")
    extensions = _seq(
        _seq(_oid(OID_BASIC_CONSTRAINTS), _tlv(0x01, b"\xff"), _tlv(0x04, _seq())),
        _seq(_oid(OID_KEY_USAGE), _tlv(0x01, b"\xff"), _tlv(0x04, key_usage)),
        _seq(_oid(OID_EXT_KEY_USAGE), _tlv(0x04, _seq(_oid(OID_SERVER_AUTH)))),
    )
    tbs = _seq(
        _tlv(0xA0, _int(2)),              # version v3
        _int(int.from_bytes(secrets.token_bytes(16), "big") >> 1),
        alg,
        name,                              # issuer = subject（自签）
        _seq(_utctime(not_before), _utctime(not_after)),
        name,
        spki,
        _tlv(0xA3, extensions),            # [3] EXPLICIT Extensions
    )
    sig = _sign_sha256(k, tbs)
    return _seq(tbs, alg, _bit_string(sig))


# ---------------------------------------------------------------- PEM 输出


def _pem(tag: str, der: bytes) -> str:
    b64 = base64.encodebytes(der).decode("ascii").replace("\n", "")
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return "-----BEGIN {0}-----\n{1}\n-----END {0}-----\n".format(tag, "\n".join(lines))


def generate(cert_path: str, key_path: str, cn: str = "CZXLanFile",
             days: int = 3650, bits: int = 2048) -> bool:
    """生成并落盘一对证书/私钥（PEM）。成功返回 True。"""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(cert_path)), exist_ok=True)
        k = gen_rsa(bits)
        cert_pem = _pem("CERTIFICATE", build_cert(k, cn=cn, days=days))
        key_pem = _pem("RSA PRIVATE KEY", _rsa_private_der(k))
        tmp_c = cert_path + ".tmp"
        tmp_k = key_path + ".tmp"
        with open(tmp_c, "w", encoding="ascii", newline="\n") as f:
            f.write(cert_pem)
        with open(tmp_k, "w", encoding="ascii", newline="\n") as f:
            f.write(key_pem)
        try:
            os.chmod(tmp_k, 0o600)
        except Exception:
            pass
        os.replace(tmp_c, cert_path)
        os.replace(tmp_k, key_path)
        return True
    except Exception:
        for p in (cert_path + ".tmp", key_path + ".tmp"):
            try:
                os.remove(p)
            except OSError:
                pass
        return False


def self_test() -> Tuple[bool, str]:
    """自检：生成一对密钥并验证签名往返（用于诊断，不落盘）。"""
    t0 = time.time()
    try:
        k = gen_rsa(1024)
        tbs = b"self-test"
        sig = _sign_sha256(k, tbs)
        m = pow(int.from_bytes(sig, "big"), k["e"], k["n"])
        size = (k["n"].bit_length() + 7) // 8
        em = m.to_bytes(size, "big")
        want = _SHA256_DIGEST_INFO + hashlib.sha256(tbs).digest()
        ok = em.endswith(b"\x00" + want)
        return ok, f"{'ok' if ok else 'fail'} in {time.time() - t0:.2f}s"
    except Exception as ex:  # pragma: no cover
        return False, f"error: {ex}"
