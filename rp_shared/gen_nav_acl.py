"""產生 rp-nav.js 的「誰看得到哪站」對照表（2026-12-02）。

讀 Cloudflare Access 每個門禁站的放行信箱 → 每站放「信箱雜湊」清單 →
改寫 rp-nav.js 裡 /*ACL-BEGIN*/ 與 /*ACL-END*/ 之間那一行。只存雜湊、不存明文。

雜湊規則（瀏覽器端 rp-nav.js 的 whoHash() 必須一模一樣）：
  sha256( SALT + email.strip().lower() ) 的十六進位前 16 碼，UTF-8。

門禁一改（加人／刪人／新站）就重跑：
  python gen_nav_acl.py          # 改寫 rp-nav.js
  python gen_nav_acl.py --check  # 只比對，表過期回傳 1
注意：這只決定「選單裡看不看得到連結」，真正擋人的仍是 Cloudflare Access。
"""
import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

SALT = "rp-nav-acl-v1:"
HERE = Path(__file__).resolve().parent
NAV = HERE / "rp-nav.js"
DOMAIN = "getrealpha.com"
# 選單裡沒掛門禁的站（誰都看得到）；新站不在這裡也沒有門禁 → 產生器報錯，逼人決定
PUBLIC = {"tube", "books", "blog"}
MARK = re.compile(r"/\*ACL-BEGIN\*/.*?/\*ACL-END\*/", re.S)


def who_hash(email):
    return hashlib.sha256((SALT + email.strip().lower()).encode("utf-8")).hexdigest()[:16]


def load_env():
    for line in (Path.home() / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def call(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"]})
    return json.load(urllib.request.urlopen(req, timeout=30))["result"]


def site_key(domain):
    """門禁網域 → 選單站代號；有路徑的子規則（/api、/_dash）回 None 略過。"""
    host, _, path = domain.partition("/")
    if host == DOMAIN:
        return "hub" if path == "hub" else None
    if path or not host.endswith("." + DOMAIN):
        return None
    return host[: -len(DOMAIN) - 1]


def build_acl():
    load_env()
    base = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CLOUDFLARE_ACCOUNT_ID']}/access/apps"
    acl = {}
    for app in call(base + "?per_page=100"):
        key = site_key(app.get("domain") or "")
        if not key:
            continue
        hashes = set()
        for p in call(f"{base}/{app['id']}/policies"):
            if p.get("decision") != "allow":
                continue
            for inc in p.get("include", []):
                if "email" in inc:
                    hashes.add(who_hash(inc["email"]["email"]))
        acl[key] = sorted(hashes)
    return acl


def nav_hosts(text):
    return set(re.findall(r"host:\s*'([a-z0-9-]+)'", text))


def render(acl):
    return "/*ACL-BEGIN*/var ACL = " + json.dumps(acl, sort_keys=True, separators=(",", ":")) + ";/*ACL-END*/"


def main():
    text = NAV.read_text(encoding="utf-8")
    acl = build_acl()
    missing = sorted(h for h in nav_hosts(text) if h not in acl and h not in PUBLIC)
    if missing:
        sys.exit("選單裡這些站沒有門禁、也不在 PUBLIC 清單，請先決定：" + ", ".join(missing))
    leaked = sorted(h for h in PUBLIC if h in acl)
    if leaked:
        sys.exit("PUBLIC 清單裡的站其實有門禁，請從 PUBLIC 拿掉：" + ", ".join(leaked))
    # 只留選單用得到的站＋總入口，其他門禁站（receipt、takt…）不進檔
    acl = {k: v for k, v in acl.items() if k in nav_hosts(text) or k == "hub"}
    new_block = render(acl)
    if not MARK.search(text):
        sys.exit("rp-nav.js 找不到 /*ACL-BEGIN*/…/*ACL-END*/ 標記")
    new_text = MARK.sub(lambda _m: new_block, text, count=1)
    if "--check" in sys.argv:
        stale = new_text != text
        print("對照表過期" if stale else "對照表是最新的")
        sys.exit(1 if stale else 0)
    if new_text == text:
        print(f"沒有變動（{len(acl)} 個門禁站）")
        return
    tmp = NAV.with_suffix(".js.tmp")
    tmp.write_bytes(new_text.encode("utf-8"))
    if tmp.read_text(encoding="utf-8") != new_text:
        sys.exit("暫存檔讀回不一致，未覆寫")
    os.replace(tmp, NAV)
    print(f"已更新 rp-nav.js（{len(acl)} 個門禁站）")


if __name__ == "__main__":
    main()
