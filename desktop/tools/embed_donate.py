"""把赞赏码图片内嵌成 Python 模块（lanfile/donate.py）。

为什么内嵌：png 文件放在 assets 里，任何人都能直接换成自己的收款码（二道贩子最常见的做法）。
内嵌成 base85 + 校验和后，“替换文件”这条路失效，必须改代码才行（改代码当然拦不住，
但门槛从“会复制文件”抬到“会改 Python / 反编译 pyc”）。

用法：python3 tools/embed_donate.py <微信图> <支付宝图>
"""
import base64, hashlib, io, os, sys

MAX_EDGE = 640


def prep(path: str) -> bytes:
    from PIL import Image
    im = Image.open(path)
    im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
    w, h = im.size
    scale = min(1.0, MAX_EDGE / max(w, h))
    if scale < 1.0:
        im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    # 64 色调色板 PNG：肉眼看不出差别，体积只有真彩的 1/3（二维码本身是纯黑白，不受影响）
    im = im.convert("RGB").quantize(colors=64, method=Image.MEDIANCUT)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def wrap(b85: str, width: int = 96) -> str:
    return "\n".join('    "%s"' % b85[i:i + width] for i in range(0, len(b85), width))


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    out = ["# -*- coding: utf-8 -*-",
           '"""赞赏码（内嵌）。本文件由 tools/embed_donate.py 生成，请勿手改。',
           "",
           "为什么不用 assets/*.png：图片文件谁都能直接换掉，换成自己的收款码。",
           "内嵌 + 校验和之后，替换图片这条路不通，得改代码（可挡掉绝大部分二道贩子）。",
           '"""',
           "",
           "import base64",
           "import hashlib",
           "",
           "_DATA = {"]
    for key, path in (("wechat", sys.argv[1]), ("alipay", sys.argv[2])):
        raw = prep(path)
        digest = hashlib.sha256(raw).hexdigest()
        b85 = base64.b85encode(raw).decode("ascii")
        out.append('    "%s": (' % key)
        out.append('        "%s",' % digest)
        out.append(wrap(b85))
        out.append("    ),")
        print(key, "png", len(raw), "bytes -> b85", len(b85), "sha256", digest[:16])
    out += ["}", "",
            "",
            "def donation_png(kind: str):",
            '    """返回赞赏码的 PNG 字节；校验和不符（被改过）时返回 None。"""',
            "    item = _DATA.get(kind)",
            "    if not item:",
            "        return None",
            "    digest, b85 = item",
            "    raw = base64.b85decode(b85.encode('ascii'))",
            "    if hashlib.sha256(raw).hexdigest() != digest:",
            "        return None",
            "    return raw",
            ""]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dst = os.path.join(root, "lanfile", "donate.py")
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("写出", dst, os.path.getsize(dst), "bytes")

    # 同一份 PNG 再写一份给安卓端（DonateData.java），保证两端展示的是同一张码
    jav = os.path.join(root, "..", "android", "src", "com", "lanfile", "app", "DonateData.java")
    if os.path.isdir(os.path.dirname(jav)):
        jl = ["package com.lanfile.app;", "",
              "/** 赞赏码（内嵌 base85 PNG，由 tools/embed_donate.py 生成，请勿手改）。",
              " *  和电脑端 lanfile/donate.py 是同一批字节；带 SHA-256，解码后校验，被改过就拒绝显示。",
              " */",
              "final class DonateData {", "",
              "    private DonateData() {", "    }", ""]
        for key, path in (("WECHAT", sys.argv[1]), ("ALIPAY", sys.argv[2])):
            raw = prep(path)
            digest = hashlib.sha256(raw).hexdigest()
            b85 = base64.b85encode(raw).decode("ascii")
            jl.append("    static final String %s_SHA256 = \"%s\";" % (key, digest))
            jl.append("    static final int %s_LEN = %d;" % (key, len(raw)))
            jl.append("")
            jl.append("    static final String %s_B85 =" % key)
            chunks = [b85[i:i + 2000] for i in range(0, len(b85), 2000)]
            for i, ch in enumerate(chunks):
                jl.append("            \"%s\"%s" % (ch, ";" if i == len(chunks) - 1 else " +"))
            jl.append("")
        jl += ["    static int len(String kind) {",
               "        return \"wechat\".equals(kind) ? WECHAT_LEN : ALIPAY_LEN;",
               "    }", "",
               "    static String b85(String kind) {",
               "        return \"wechat\".equals(kind) ? WECHAT_B85 : ALIPAY_B85;",
               "    }", "",
               "    static String sha(String kind) {",
               "        return \"wechat\".equals(kind) ? WECHAT_SHA256 : ALIPAY_SHA256;",
               "    }", "}", ""]
        with open(jav, "w", encoding="utf-8") as f:
            f.write("\n".join(jl))
        print("写出", jav, os.path.getsize(jav), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
