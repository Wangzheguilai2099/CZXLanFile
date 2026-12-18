# -*- coding: utf-8 -*-
"""v1.0.2 新增 HTTP 路由冒烟：heartbeat / 上传目录规范化 / phone_share/remove / 越权拦截。"""
import json, os, sys, shutil, urllib.error, urllib.parse, urllib.request

BASE = "/home/user/Doubao/chats/38458179701503746/LanFile/desktop"
sys.path.insert(0, BASE)
from lanfile.server import ServerController
from lanfile.config import DATA_DIR

shutil.rmtree(os.path.join(DATA_DIR, "phone_shares"), ignore_errors=True)
ctrl = ServerController()
port = ctrl.start(8812)
HOST = f"http://127.0.0.1:{port}"
TOKEN = None
PASS = FAIL = 0

def req(path, method="GET", body=None, data=None, auth=True):
    h = {}
    if auth and TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    payload = None
    if body is not None:
        payload = json.dumps(body).encode(); h["Content-Type"] = "application/json"
    elif data is not None:
        payload = data
    r = urllib.request.Request(HOST + path, data=payload, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"{}")
        except Exception:
            return e.code, {}

def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1; print(f"  ✓ {name}")
    else:
        FAIL += 1; print(f"  ✗ {name}  {extra}")

code = ctrl.pairs.code
s, d = req("/api/pair", "POST", {"code": code, "device": "冒烟手机"}, auth=False)
TOKEN = d.get("token")
check("配对拿令牌", s == 200 and TOKEN, d)

# 1. 心跳
s, d = req("/api/heartbeat")
check("heartbeat 200 且返回 ts", s == 200 and isinstance(d.get("ts"), int), d)

# 2. 设备列表带 online
s, d = req("/api/devices")
devs = d.get("devices", [])
check("devices 含 online 字段", s == 200 and devs and "online" in devs[0], devs)
dev = devs[0]
safe = f"{dev['name']}_{dev['ip']}"
print("    当前授权设备:", safe, "online=", dev.get("online"))

# 3. 上传到“错误的旧设备段”，服务端应规范化到当前设备目录
wrong = os.path.join(DATA_DIR, "phone_shares", "旧电脑_192.168.52.1", "旅行照片")
qdir = urllib.parse.quote(wrong, safe="")
s, d = req(f"/api/upload?dir={qdir}&name=a.txt", "POST", data=b"hello-v102")
check("上传 200", s == 200 and d.get("ok"), (s, d))
expect_file = os.path.join(DATA_DIR, "phone_shares", safe, "旅行照片", "a.txt")
check("规范化到 当前设备/旅行照片/a.txt", os.path.isfile(expect_file), expect_file)
check("未创建错误设备目录", not os.path.exists(os.path.join(DATA_DIR, "phone_shares", "旧电脑_192.168.52.1")))

# 4. 移除共享
s, d = req("/api/phone_share/remove", "POST", {"rel": "旅行照片"})
check("remove 200 且 existed", s == 200 and d.get("existed") is True, (s, d))
check("共享目录已删除", not os.path.exists(os.path.join(DATA_DIR, "phone_shares", safe, "旅行照片")))

# 4b. 删除兼容「设备目录前缀」：手机端 deleteRemote() 传的是 设备目录/共享目录/文件
bfile = os.path.join(DATA_DIR, "phone_shares", safe, "旅行照片", "b.txt")
os.makedirs(os.path.dirname(bfile), exist_ok=True)
with open(bfile, "w", encoding="utf-8") as f:
    f.write("x")
s, d = req("/api/phone_share/delete", "POST", {"rel": f"{safe}/旅行照片/b.txt"})
check("带设备前缀的 delete 生效", s == 200 and d.get("existed") is True and not os.path.exists(bfile), (s, d))
os.makedirs(os.path.dirname(bfile), exist_ok=True)
with open(bfile, "w", encoding="utf-8") as f:
    f.write("x")
s, d = req("/api/phone_share/delete", "POST", {"rel": "旅行照片/b.txt"})
check("不带前缀的 delete 同样生效", s == 200 and d.get("existed") is True and not os.path.exists(bfile), (s, d))

# 5. 越权：路径逃逸 / 删设备根
s, d = req("/api/phone_share/remove", "POST", {"rel": "../../config.json"})
check("逃逸路径被拒 403", s == 403, (s, d))
s, d = req("/api/phone_share/remove", "POST", {"rel": "."})
check("删除设备根被拒 403", s == 403, (s, d))
s, d = req("/api/phone_share/remove", "POST", {"rel": ""})
check("空 rel 被拒", s in (400, 403), (s, d))

print(f"\n结果：{PASS} 通过 / {FAIL} 失败")
try:
    ctrl.stop()
except Exception:
    pass
os._exit(0 if FAIL == 0 else 1)
