# -*- coding: utf-8 -*-
"""端到端接口自测：覆盖授权、路径沙箱、读写、Range、回收站。"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "/home/user/Doubao/chats/38458179701503746/LanFile/desktop"
sys.path.insert(0, BASE)

from lanfile.server import ServerController  # noqa: E402
from lanfile.config import APP_NAME  # noqa: E402

ROOT = "/home/user/Doubao/chats/38458179701503746/testdata"
import shutil
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT + "/sub", exist_ok=True)
with open(ROOT + "/hello.txt", "w", encoding="utf-8") as f:
    f.write("你好，这是一个中文测试文件。\nline2\n")
with open(ROOT + "/big.bin", "wb") as f:
    f.write(os.urandom(3 * 1024 * 1024))

ctrl = ServerController()
# 默认共享已改为「电脑共享」目录（不再全盘），自测要把测试目录显式加进共享
ctrl.store.update(shares=[ROOT], shares_v2=True)
port = ctrl.start(8811)
HOST = f"http://127.0.0.1:{port}"
TOKEN = None
PASS = FAIL = 0


def req(path, method="GET", body=None, data=None, auth=True, headers=None, raw=False):
    url = HOST + path
    h = dict(headers or {})
    if auth and TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    payload = None
    if body is not None:
        payload = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    elif data is not None:
        payload = data
    r = urllib.request.Request(url, data=payload, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw_data = resp.read()
            return resp.status, resp.headers, raw_data if raw else json.loads(raw_data or b"{}")
    except urllib.error.HTTPError as e:
        raw_data = e.read()
        try:
            return e.code, e.headers, json.loads(raw_data or b"{}")
        except Exception:
            return e.code, e.headers, raw_data


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  {extra}")


print(f"server on {HOST}, code={ctrl.pairs.code}")

# 1. ping 免认证
s, _, d = req("/api/ping", auth=False)
check("ping 免认证可访问", s == 200 and d.get("app") == APP_NAME, d)

# 2. 未授权访问被拦
s, _, d = req("/api/list?path=" + urllib.parse.quote(ROOT), auth=False)
check("未带令牌返回 401", s == 401, s)

# 3. 错配对码
s, _, d = req("/api/pair", "POST", {"code": "000000", "device": "test"}, auth=False)
check("错误配对码被拒绝", s == 403 and d.get("code") == "bad_code", d)

# 4. 正确配对
code = ctrl.pairs.code
s, _, d = req("/api/pair", "POST", {"code": code, "device": "Pixel 8"}, auth=False)
TOKEN = d.get("token")
check("配对成功拿到令牌", s == 200 and TOKEN, d.get("error"))
check("配对码一次性作废", ctrl.pairs.code != code, ctrl.pairs.code)

# 5. 列表
s, _, d = req("/api/list?path=" + urllib.parse.quote(ROOT))
names = [i["name"] for i in d.get("items", [])]
check("目录列表返回条目", s == 200 and "hello.txt" in names and "sub" in names, names)
check("子项带类型与大小", any(i["kind"] == "text" for i in d["items"]), d["items"][:1])

# 6. 沙箱
s, _, d = req("/api/list?path=" + urllib.parse.quote("/root"))
check("越界路径返回 403", s == 403, (s, d))
s, _, d = req("/api/list?path=" + urllib.parse.quote(ROOT + "/../../../../../etc"))
check("路径穿越被拦截", s == 403, (s, d))

# 7. 文本
s, _, d = req("/api/text?path=" + urllib.parse.quote(ROOT + "/hello.txt"))
check("中文文本读取正确", s == 200 and "中文测试" in d.get("text", ""), d.get("encoding"))

# 8. 下载 + Range
s, h, d = req("/api/raw?path=" + urllib.parse.quote(ROOT + "/big.bin"), raw=True)
check("整文件下载长度正确", s == 200 and len(d) == 3 * 1024 * 1024, (s, len(d) if d else 0))
s, h, d = req("/api/raw?path=" + urllib.parse.quote(ROOT + "/big.bin"),
              headers={"Range": "bytes=0-99"}, raw=True)
check("Range 请求返回 206", s == 206 and len(d) == 100, (s, len(d) if d else 0))
check("Content-Range 正确", h.get("Content-Range") == "bytes 0-99/3145728", h.get("Content-Range"))

# 9. 上传
payload = b"upload-body-content" * 1000
s, _, d = req("/api/upload?dir=" + urllib.parse.quote(ROOT) + "&name=up1.txt",
              "POST", data=payload)
check("上传成功写入文件", s == 200 and os.path.getsize(ROOT + "/up1.txt") == len(payload), d)

# 10. 新建文件夹
s, _, d = req("/api/mkdir", "POST", {"path": ROOT, "name": "newdir"})
check("新建文件夹", s == 200 and os.path.isdir(ROOT + "/newdir"), d)

# 11. 重命名
s, _, d = req("/api/rename", "POST", {"path": ROOT + "/up1.txt", "new_name": "up2.txt"})
check("重命名生效", s == 200 and os.path.exists(ROOT + "/up2.txt"), d)

# 12. 非法名称
with open(ROOT + "/bad.txt", "w") as f:
    f.write("x")
s, _, d = req("/api/rename", "POST", {"path": ROOT + "/bad.txt", "new_name": "../evil.txt"})
check("非法文件名被清洗/拒绝", s in (200, 400) and not os.path.exists(ROOT + "/../evil.txt"), d)
for p in (ROOT + "/bad.txt", ROOT + "/_evil.txt"):
    if os.path.exists(p):
        os.remove(p)

# 13. 软删除到回收站
s, _, d = req("/api/delete", "POST", {"paths": [ROOT + "/up2.txt"]})
check("删除后原文件消失", s == 200 and not os.path.exists(ROOT + "/up2.txt"), d)
trashed = d["results"][0].get("trashed_to", "")
check("已移入回收站", bool(trashed) and os.path.exists(trashed), trashed)

# 14. 搜索
s, _, d = req("/api/search?path=" + urllib.parse.quote(ROOT) + "&q=hel")
check("搜索命中文件", s == 200 and any(i["name"] == "hello.txt" for i in d.get("items", [])), d.get("total"))

# 15. 权限开关
req("/api/settings", "POST", {"allow_write": False, "allow_delete": False})
s, _, d = req("/api/mkdir", "POST", {"path": ROOT, "name": "should_fail"})
check("只读模式下写入被拒", s == 403, d)
s, _, d = req("/api/delete", "POST", {"paths": [ROOT + "/hello.txt"]})
check("只读模式下删除被拒", s == 403, d)
req("/api/settings", "POST", {"allow_write": True, "allow_delete": True})

# 16. 撤销
s, _, d = req("/api/devices")
check("设备列表不泄露令牌", s == 200 and all("token" not in x for x in d.get("devices", [])), d)
req("/api/revoke", "POST", {"all": True})
s, _, d = req("/api/list?path=" + urllib.parse.quote(ROOT))
check("撤销后令牌失效", s == 401, s)

# 17. 授权期限：临时到期 / 黑名单 / 永久
tok_t = ctrl.devices.add("临时机", "10.0.0.9", "temp", 1)
dev_t = ctrl.devices._devices[-1]
dev_t["expires"] = int(time.time()) - 5
check("临时授权到期后令牌失效", ctrl.devices.check(tok_t)[1] == "expired", None)

ctrl.devices.set_blocked(dev_t["id"], True)
check("黑名单设备被拒", ctrl.devices.check(tok_t)[1] == "blocked", None)

ctrl.devices.set_mode(dev_t["id"], "perm", 0)
check("改为永久授权后恢复访问", ctrl.devices.check(tok_t)[0] is not None, None)

ctrl.devices.set_blocked(dev_t["id"], True)
check("黑名单能覆盖永久授权", ctrl.devices.check(tok_t)[1] == "blocked", None)
ctrl.devices.set_blocked(dev_t["id"], False)

tok_p = ctrl.devices.add("永久机", "10.0.0.10", "perm", 0)
check("永久授权一直有效", ctrl.devices.check(tok_p)[0] is not None, None)
ctrl.devices.add("临时机2", "10.0.0.11", "temp", 30)
check("设备列表区分授权方式",
      {x.get("state") for x in ctrl.devices.list()} >= {"perm", "temp"}, None)

print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
ctrl.stop()
sys.exit(1 if FAIL else 0)
