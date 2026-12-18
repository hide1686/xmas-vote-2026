"""聖誕寶貝票選 自動抓票程式（不使用 Claude）。

  python vote.py --login   第一次用：開一個專用 Chrome 視窗，請自己登入 Facebook，登入後關掉視窗
  python vote.py           抓一次票數，寫入 data.json 並上傳到 GitHub（data 分支）

Windows 工作排程器每 5 分鐘執行一次 run.vbs（無視窗）來呼叫這支程式。
"""
import json, sys, time, datetime, subprocess, pathlib, os

HERE = pathlib.Path(__file__).resolve().parent
PROFILE = HERE / "chrome-profile"
DATA = HERE / "data.json"
HISTORY = HERE / "history.json"
LOG = HERE / "log.txt"
START_URL = "https://www.facebook.com/photo/?fbid=1833251508806546&set=pcb.1833257425472621"
END = datetime.datetime(2026, 12, 24, 18, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
CLOUD = bool(os.environ.get("GITHUB_ACTIONS"))
TZ = datetime.timezone(datetime.timedelta(hours=8))


def log(msg):
    line = f"{datetime.datetime.now(TZ):%m/%d %H:%M:%S} {msg}"
    print(line)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def login():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(PROFILE), channel="chrome", headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com/")
        print("請在打開的 Chrome 視窗登入 Facebook，登入完成後關掉那個視窗。")
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:
            pass
        ctx.close()


def scrape():
    from playwright.sync_api import sync_playwright
    js = (HERE / "scrape.js").read_text(encoding="utf-8")
    js = js[js.index("() =>"):]
    with sync_playwright() as p:
        opts = dict(viewport={"width": 1280, "height": 900}, locale="zh-TW")
        if CLOUD:  # GitHub 雲端：不登入 FB，用內建 Chromium
            ctx = p.chromium.launch(headless=True).new_context(**opts)
        else:
            ctx = p.chromium.launch_persistent_context(str(PROFILE), channel="chrome", headless=True, **opts)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(START_URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            page.evaluate(js)
            for _ in range(90):
                page.wait_for_timeout(2000)
                if page.evaluate("window.__fin === true"):
                    break
            return page.evaluate("window.__res")
        finally:
            ctx.close()


def merge(res):
    old = json.loads(DATA.read_text(encoding="utf-8"))
    by_id = {b["id"]: b for b in old["babies"]}
    new = {}
    for r in res:
        t = str(r.get("total") or "").replace(",", "")
        if r.get("id") in by_id and t.isdigit():
            new[r["id"]] = int(t)
    if len(new) < 25:
        raise RuntimeError(f"只讀到 {len(new)} 位寶寶的票數（FB 頁面可能暫時讀不到）")

    now = datetime.datetime.now(TZ).replace(microsecond=0)
    hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    # 一小時前的票數，用來算「近 1 小時 +N」
    base = next((h for h in hist if datetime.datetime.fromisoformat(h["t"]) >= now - datetime.timedelta(minutes=65)), None)
    base_totals = base["v"] if base else {}

    babies = []
    for b in old["babies"]:
        total = new.get(b["id"], b["total"])
        if total < b["total"] - 5:  # 讀錯的保護：票數不會大幅減少
            total = b["total"]
        delta = total - base_totals.get(b["id"], total)
        babies.append({"id": b["id"], "name": b["name"], "total": total, "delta": max(delta, 0)})

    hist.append({"t": now.isoformat(), "v": {b["id"]: b["total"] for b in babies}})
    hist = [h for h in hist if datetime.datetime.fromisoformat(h["t"]) >= now - datetime.timedelta(hours=3)]
    HISTORY.write_text(json.dumps(hist), encoding="utf-8")
    DATA.write_text(json.dumps({"updatedAt": now.isoformat(), "babies": babies}, ensure_ascii=False, indent=0), encoding="utf-8")
    top = sorted(babies, key=lambda b: -b["total"])[:3]
    return f"{len(new)} 位已更新，前三名：" + "、".join(f'{b["name"]} {b["total"]}' for b in top)


def git(*args, inp=None):
    return subprocess.run(["git", *args], cwd=HERE, input=inp, env={**os.environ, "GH_CONFIG_DIR": str(HERE / ".gh")}, capture_output=True, text=True, check=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()


def push():
    # 只把 data.json 放進 data 分支（單一 commit 覆蓋），不觸發網頁重建
    entries = ""
    for name in ("data.json", "history.json"):
        if (HERE / name).exists():
            entries += f"100644 blob {git('hash-object', '-w', name)}\t{name}\0"
    tree = git("mktree", "-z", inp=entries)
    commit = git("commit-tree", tree, "-m", "update votes")
    git("push", "-f", "origin", f"{commit}:refs/heads/data")


def run_once():
    try:
        msg = merge(scrape())
        push()
        log("OK " + msg)
    except Exception as e:
        log(f"失敗：{e}")


def main():
    if "--login" in sys.argv:
        return login()
    if datetime.datetime.now(TZ) > END:
        return
    if "--loop" not in sys.argv:
        return run_once()
    # 常駐模式：只允許一個在跑（用本機 port 當鎖），每 5 分鐘更新一次
    import socket
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47613))
    except OSError:
        return  # 已經有一個在背景跑了
    log("背景更新程式啟動")
    while datetime.datetime.now(TZ) <= END:
        start = time.time()
        run_once()
        time.sleep(max(30, 300 - (time.time() - start)))
    log("已到 12/24 18:00，停止更新。")


if __name__ == "__main__":
    main()
