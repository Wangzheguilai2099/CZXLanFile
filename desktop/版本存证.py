# -*- coding: utf-8 -*-
r"""版本存证：给发布物算 SHA-256，留一份带日期的记录。

用法（Windows 双击 版本存证.bat 也行）：
    python 版本存证.py                              # 自动找 dist\CZXLanFile + 本目录的 zip/rar/7z/apk/exe
    python 版本存证.py dist\CZXLanFile               # 指定目录（“目录指纹”：逐文件哈希后对清单再哈希）
    python 版本存证.py CZXLanFile绿色免安装包V1.0.6.rar   # 指定发布物（你要发出去的那个压缩包）

产物（脚本旁边的 存证 文件夹）：
    存证记录.txt                    每次追加一行，长期台账
    存证-YYYYmmdd-HHMMSS.txt          这一版的存证单，直接当邮件正文发给自己/朋友
    发布校验\<文件名>.sha256.txt      标准 sha256sum 格式，可跟压缩包一起上传网盘
"""
import hashlib
import os
import sys
import time

TARGET_NAMES = ("dist\\CZXLanFile",)
RELEASE_EXT = (".zip", ".rar", ".7z", ".apk", ".exe", ".msi", ".tar.gz")


def sha256_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_dir(path: str):
    """目录指纹：按相对路径排序，逐文件 sha256 拼成清单，再对清单整体 sha256。"""
    rows, total, count = [], 0, 0
    for base, dirs, files in os.walk(path):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(base, name)
            rel = os.path.relpath(full, path).replace(os.sep, "/")
            d = sha256_file(full)
            size = os.path.getsize(full)
            total += size
            count += 1
            rows.append("%s  %s" % (d, rel))
    manifest = "\n".join(rows) + "\n"
    return hashlib.sha256(manifest.encode("utf-8")).hexdigest(), count, total, rows


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%.1f %s" % (n, unit) if unit != "B" else "%d B" % n
        n /= 1024.0


def main() -> int:
    args = sys.argv[1:]
    here = os.path.dirname(os.path.abspath(__file__))
    targets = list(args)
    if not targets:
        # 顺序：先目录（内容身份），再发布物（文件身份）
        seen = set()
        for name in TARGET_NAMES:
            p = os.path.normpath(os.path.join(here, name))
            if os.path.isdir(p) and p not in seen:
                seen.add(p)
                targets.append(p)
        for name in sorted(os.listdir(here)):
            low = name.lower()
            p = os.path.join(here, name)
            if low.endswith(RELEASE_EXT) and os.path.isfile(p):
                key = os.path.normpath(p)
                if key not in seen:          # Windows 上 dist\X 和 dist/X 会指同一个目录，别记两遍
                    seen.add(key)
                    targets.append(p)
    if not targets:
        print("没找到可存证的东西：把 zip / apk / dist 目录名写在参数里，或把本脚本放到它们旁边。")
        return 1

    now = time.localtime()
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", now)
    tag = time.strftime("%Y%m%d-%H%M%S", now)
    lines, detail, sidecars = [], [], []
    for t in targets:
        p = t if os.path.isabs(t) else os.path.join(here, t)
        p = os.path.normpath(p)
        if not os.path.exists(p):
            print("跳过（不存在）：%s" % t)
            continue
        if os.path.isdir(p):
            fp, count, total, rows = sha256_dir(p)
            size_desc = "%d 个文件 / %s" % (count, human(total))
            lines.append("%s | %s | %s | SHA256(目录指纹): %s"
                         % (stamp, os.path.basename(p) + "/", size_desc, fp))
            detail.append("【目录】%s\n  文件数 %d，合计 %s\n  SHA-256: %s\n  含：%s%s"
                          % (os.path.basename(p), count, human(total), fp,
                             ", ".join(r.split("  ", 1)[1] for r in rows[:6]),
                             " 等" if len(rows) > 6 else ""))
        else:
            d = sha256_file(p)
            lines.append("%s | %s | %s | SHA256: %s"
                         % (stamp, os.path.basename(p), human(os.path.getsize(p)), d))
            detail.append("【文件】%s\n  大小 %s\n  SHA-256: %s"
                          % (os.path.basename(p), human(os.path.getsize(p)), d))
            sidecars.append((p, d))

    out_dir = os.path.join(here, "存证")
    os.makedirs(out_dir, exist_ok=True)
    ledger = os.path.join(out_dir, "存证记录.txt")
    with open(ledger, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    sheet = os.path.join(out_dir, "存证-%s.txt" % tag)
    with open(sheet, "w", encoding="utf-8") as f:
        f.write("成长虾局域网文件管家 · 版本存证单\n")
        f.write("时间：%s（本机时间）\n" % stamp)
        f.write("=" * 56 + "\n\n")
        f.write("\n\n".join(detail) + "\n\n")
        f.write("=" * 56 + "\n")
        f.write("说明：以上 SHA-256 是发布物的完整指纹。任何改动（哪怕 1 个字节）都会让哈希完全不同，\n")
        f.write("      因此这串哈希 + 上面的时间，可以证明“我手里这一版是这个样子”。\n")
        f.write("加强（免费）：把本文件作为邮件正文发给自己，再抄送一个朋友/第二个邮箱；\n")
        f.write("            或提交到一个 GitHub 公开仓库（第三方时间戳，事后改不了）。\n")
        f.write("最硬（几块钱）：把本文件与发布物一起提交可信时间戳服务（如联合信任 TSA），拿到 .tsa 证书。\n")

    if sidecars:
        vdir = os.path.join(out_dir, "发布校验")
        os.makedirs(vdir, exist_ok=True)
        for src, d in sidecars:
            name = os.path.basename(src)
            with open(os.path.join(vdir, name + ".sha256.txt"), "w", encoding="utf-8") as f:
                f.write("%s  %s\n" % (d, name))
        print("发布校验文件：%s（可跟压缩包一起上传网盘，别人 sha256sum -c 就能核对）" % vdir)

    print("已写入：%s" % ledger)
    print("存证单：%s" % sheet)
    print("")
    for ln in lines:
        print("  " + ln)
    print("")
    print("下一步：把 存证\\%s 当邮件正文发出去（附上发布物更好）。" % os.path.basename(sheet))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
