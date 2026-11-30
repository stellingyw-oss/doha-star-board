#!/usr/bin/env python3
"""
도하의 별 모으기 v1.3 — 가족 동기화 회귀 시험

클로드가 지적한 5가지 동기화 버그를 실제 브라우저 두 대(기기 A/B)와
로컬 가짜 동기화 서버로 재현·검증한다.

  1. 동시 완료 — 두 기기가 서로 다른 미션을 동시에 완료해도 별이 합산(3⭐)되고 기록이 남는다
  2. 동시 되돌리기 — 두 기기가 같은 미션을 동시에 되돌려도 별이 한 번만 차감(1⭐)된다
  3. 업로드 중 추가 완료 — 업로드가 끝나기 전에 완료한 기록이 사라지지 않는다
  4. 불러오기 중 완료 — 불러오는 동안(다른 기기가 올린 사이) 완료한 기록이 사라지지 않는다
  5. 첫 연결 병합 — 이미 기록이 있는 기기를 가족 링크로 연결하면 확인 후 병합된다

실행:
    LD_LIBRARY_PATH=/workspace/deps/flat python3 tests/sync_regression.py
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8801
BASE = "http://127.0.0.1:%d" % PORT
WORKER = "https://doha-star-sync.kimyeongu.workers.dev"

WEEKDAY = [
    {"id": "m1", "emoji": "📚", "title": "책 20분 읽기", "stars": 1, "hint": "좋아하는 책을 골라 20분 동안 읽어요"},
    {"id": "m2", "emoji": "✏️", "title": "숙제 끝내기", "stars": 2, "hint": "오늘 해야 할 숙제를 마지막 장까지 해요"},
    {"id": "m3", "emoji": "🧹", "title": "내 방 정리하기", "stars": 1, "hint": "책상 위와 바닥의 물건을 제자리에 놓아요"},
    {"id": "m4", "emoji": "🪥", "title": "밤 양치 꼼꼼히", "stars": 1, "hint": "잠들기 전 위아래·안쪽까지 3분 양치해요"},
    {"id": "m5", "emoji": "🏃", "title": "줄넘기 100개", "stars": 2, "hint": "나눠서 해도 괜찮아요, 모두 100개!"},
    {"id": "m6", "emoji": "🎒", "title": "내일 준비물 챙기기", "stars": 1, "hint": "시간표와 가방을 보고 미리 싸 둬요"},
]
WEEKEND = [
    {"id": "w1", "emoji": "📚", "title": "책 20분 읽기", "stars": 1, "hint": "좋아하는 책을 골라 20분 동안 읽어요"},
    {"id": "w2", "emoji": "📝", "title": "스스로 할 일 정하기", "stars": 2, "hint": "오늘 할 일 3가지를 직접 정하고 해내요"},
    {"id": "w3", "emoji": "🧹", "title": "내 방 정리하기", "stars": 1, "hint": "책상 위와 바닥의 물건을 제자리에 놓아요"},
    {"id": "w4", "emoji": "🪥", "title": "밤 양치 꼼꼼히", "stars": 1, "hint": "잠들기 전 위아래·안쪽까지 3분 양치해요"},
    {"id": "w5", "emoji": "🚴", "title": "신체 활동 30분", "stars": 2, "hint": "자전거·축구·놀이터에서 30분 몸을 움직여요"},
    {"id": "w6", "emoji": "🤝", "title": "가족 일손 돕기", "stars": 1, "hint": "설거지·빨래 정리 등 가족 일을 하나 도와요"},
]
REWARDS = [
    {"id": "r4", "emoji": "🎮", "title": "자유 게임 30분 추가", "cost": 10, "perWeek": 2, "sub": "주말에 30분 더!"},
    {"id": "r3", "emoji": "🎲", "title": "아빠랑 보드게임 한 판", "cost": 8, "perWeek": 1, "sub": "이기는 사람이 간식 선택!"},
    {"id": "r1", "emoji": "🍗", "title": "60계 크크크치킨 파티", "cost": 25, "perWeek": None, "sub": "주말에 온 가족이 함께!"},
    {"id": "r2", "emoji": "🎭", "title": "주말 공연·영화 나들이", "cost": 60, "perWeek": None, "sub": "보고 싶은 걸 골라요"},
]


def state(stars=0, lifetime=None, days=None, coupons=None, landings=None, config_at=None):
    return {
        "v": 2, "stars": stars, "lifetime": stars if lifetime is None else lifetime,
        "muted": False, "pin": "1234", "goalRewardId": None, "lastBackupAt": None,
        "missions": {"weekday": WEEKDAY, "weekend": WEEKEND},
        "rewards": REWARDS,
        "days": days or {}, "log": [], "coupons": coupons or [], "weekBadges": [],
        "configUpdatedAt": config_at, "landings": landings or [],
    }


class Server:
    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "tests", "fake_sync_server.py"), "--port", str(PORT)],
            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        for _ in range(50):
            try:
                urllib.request.urlopen(BASE + "/health", timeout=0.5).read()
                return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("server did not start")

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()

    def post(self, path, body=None):
        data = json.dumps(body or {}).encode()
        req = urllib.request.Request(BASE + path, data=data, method="POST",
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode())

    def board(self, key):
        with urllib.request.urlopen(BASE + "/admin/state?key=" + key, timeout=5) as r:
            return json.loads(r.read().decode())

    def reset(self):
        self.post("/admin/reset")


def route_local(page):
    # 이제 앱이 window.__dohaSyncUrl 을 읽으므로 가로채지 않는다(같은 출처 = CORS 없음)
    page.add_init_script("window.__dohaSyncUrl = %s;" % json.dumps(BASE))


class Check:
    def __init__(self):
        self.results = []

    def ok(self, name, cond, detail=""):
        self.results.append((name, bool(cond), detail))
        print(("  PASS " if cond else "  FAIL ") + name + (("  · " + detail) if detail else ""), flush=True)
        return bool(cond)

    def summary(self):
        bad = [r for r in self.results if not r[1]]
        print("\n=== %d/%d PASS ===" % (len(self.results) - len(bad), len(self.results)), flush=True)
        for name, _, detail in bad:
            print("FAILED:", name, detail, flush=True)
        return len(bad) == 0


def device(browser, policy=None, local_state=None, base_state=None, version=None):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, timezone_id="Asia/Seoul",
                              locale="ko-KR")
    page = ctx.new_page()
    route_local(page)
    page.on("pageerror", lambda e: print("   [pageerror]", e, flush=True))
    if policy:
        page.add_init_script("window.__dohaSyncPolicy = %s;" % json.dumps(policy))
    if local_state is not None:
        page.add_init_script(
            "localStorage.setItem('doha-star-board-v2', %s);" % json.dumps(json.dumps(local_state)))
    if base_state is not None:
        page.add_init_script("localStorage.setItem('doha-star-sync-base', %s);" % json.dumps(json.dumps(
            {"version": version or 0, "at": 1, "state": base_state})))
    return ctx, page


def open_url(page, key=None):
    page.goto(BASE + "/index.html", wait_until="load")
    if key:
        # 해시만 바꾸면 같은 문서라 다시 부팅하지 않는다. 링크를 새로 여는 것처럼 새로고침한다.
        page.goto(BASE + "/index.html#sync=" + key, wait_until="load")
        page.reload(wait_until="load")
    page.wait_for_timeout(300)


def pull(page):
    page.evaluate("window.__dohaSync.flush()")
    page.wait_for_timeout(250)


def info(page):
    return page.evaluate("window.__dohaSync.info()")


def startsync(page):
    return page.evaluate("JSON.parse(localStorage.getItem('doha-star-board-v2') || '{}')")


def wait_synced(page, version=None, timeout=8000):
    end = time.time() + timeout / 1000.0
    while time.time() < end:
        i = info(page)
        if i["status"] == "synced" and not i["dirty"] and (version is None or i["version"] >= version):
            return i
        page.wait_for_timeout(120)
    return info(page)


def wait_server(server, key, cond, timeout=9000):
    end = time.time() + timeout / 1000.0
    last = None
    while time.time() < end:
        last = server.board(key)["state"]
        if last and cond(last):
            return last
        time.sleep(0.15)
    return last


def click_mission(page, mid, confirm=False):
    page.click('.mission[data-id="%s"]' % mid)
    page.wait_for_timeout(120)
    if confirm:
        page.click("#confirmOk")
        page.wait_for_timeout(150)


def undo_mission(page, mid):
    page.click('.mission[data-id="%s"] .undo' % mid, force=True)
    page.wait_for_timeout(150)
    page.click("#confirmOk")
    page.wait_for_timeout(200)


def today(page):
    return page.evaluate("(() => { const d = new Date(); const p = n => String(n).padStart(2,'0'); return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate()); })()")


def case1(browser, server, chk):
    print("\n[1] 동시 완료 — 3별 유지", flush=True)
    server.reset()
    key = "k" * 19 + "01"
    server.post("/admin/seed?key=%s&version=3" % key, {"state": state()})
    a_ctx, a = device(browser)
    b_ctx, b = device(browser)
    open_url(a, key); wait_synced(a, 3)
    open_url(b, key); wait_synced(b, 3)
    chk.ok("두 기기가 v3 에서 출발", info(a)["version"] == 3 and info(b)["version"] == 3,
           "A=%s B=%s" % (info(a)["version"], info(b)["version"]))
    server.post("/admin/delay?put=0.7")
    click_mission(a, "m2")          # 2⭐
    click_mission(b, "m1")          # 1⭐
    day = today(a)
    st = wait_server(server, key, lambda s: len(s["days"].get(day, {}).get("m", {})) >= 2)
    server.post("/admin/delay?put=0")
    wait_synced(a, 4); wait_synced(b, 4)
    pull(a); pull(b)
    wait_synced(a, 5); wait_synced(b, 5)
    ids = sorted((st or {}).get("days", {}).get(day, {}).get("m", {}).keys())
    chk.ok("서버에 두 완료 기록이 모두 남음", ids == ["m1", "m2"], str(ids))
    chk.ok("서버 별 합계 3⭐", (st or {}).get("stars") == 3, "stars=%s" % (st or {}).get("stars"))
    chk.ok("A 화면 별 3개", a.inner_text("#starCount") == "3", a.inner_text("#starCount"))
    chk.ok("B 화면 별 3개", b.inner_text("#starCount") == "3", b.inner_text("#starCount"))
    chk.ok("A 화면 두 카드 완료", a.evaluate("document.querySelectorAll('.mission.done').length") == 2)
    chk.ok("B 화면 두 카드 완료", b.evaluate("document.querySelectorAll('.mission.done').length") == 2)
    a_ctx.close(); b_ctx.close()


def case2(browser, server, chk):
    print("\n[2] 동시 되돌리기 — 1별 유지", flush=True)
    server.reset()
    key = "k" * 19 + "02"
    probe_ctx, probe = device(browser)
    open_url(probe)
    day = today(probe)
    probe_ctx.close()
    start = state(stars=1, days={day: {"m": {"m1": True}, "earn": 1}})
    server.post("/admin/seed?key=%s&version=5" % key, {"state": start})
    a_ctx, a = device(browser)
    b_ctx, b = device(browser)
    open_url(a, key); wait_synced(a, 5)
    open_url(b, key); wait_synced(b, 5)
    server.post("/admin/delay?put=0.7")
    undo_mission(a, "m1")
    undo_mission(b, "m1")
    st = wait_server(server, key, lambda s: s["stars"] == 0)
    server.post("/admin/delay?put=0")
    wait_synced(a, 6); wait_synced(b, 6)
    pull(a); pull(b)
    wait_synced(a, 6); wait_synced(b, 6)
    ids = sorted((st or {}).get("days", {}).get(day, {}).get("m", {}).keys())
    chk.ok("서버에 완료 기록이 사라짐(음수 아님)", (st or {}).get("stars") == 0, "stars=%s" % (st or {}).get("stars"))
    chk.ok("서버 days 비어 있음", ids == [], str(ids))
    chk.ok("누적 별도 0", (st or {}).get("lifetime") == 0, "lifetime=%s" % (st or {}).get("lifetime"))
    chk.ok("A 화면 별 0", a.inner_text("#starCount") == "0", a.inner_text("#starCount"))
    chk.ok("B 화면 별 0", b.inner_text("#starCount") == "0", b.inner_text("#starCount"))
    a_ctx.close(); b_ctx.close()


def case3(browser, server, chk):
    print("\n[3] 업로드 중 추가 완료 — 유실 없음", flush=True)
    server.reset()
    key = "k" * 19 + "03"
    server.post("/admin/seed?key=%s&version=2" % key, {"state": state()})
    a_ctx, a = device(browser)
    open_url(a, key); wait_synced(a, 2)
    day = today(a)
    server.post("/admin/delay?put=1.6")
    click_mission(a, "m2")               # 2⭐ → 0.9초 뒤 업로드 시작
    a.wait_for_timeout(1200)             # 업로드가 서버에서 대기 중
    in_flight = info(a)
    click_mission(a, "m5")               # 업로드 중에 2⭐ 더
    st = wait_server(server, key, lambda s: len(s["days"].get(day, {}).get("m", {})) >= 2, timeout=12000)
    server.post("/admin/delay?put=0")
    wait_synced(a, 4)
    ids = sorted((st or {}).get("days", {}).get(day, {}).get("m", {}).keys())
    chk.ok("업로드가 실제로 진행 중이었음", in_flight.get("busy") is True or in_flight.get("status") == "syncing",
           str(in_flight))
    chk.ok("서버에 두 완료 기록", ids == ["m2", "m5"], str(ids))
    chk.ok("서버 별 4⭐", (st or {}).get("stars") == 4, "stars=%s" % (st or {}).get("stars"))
    chk.ok("기기 화면 별 4개", a.inner_text("#starCount") == "4", a.inner_text("#starCount"))
    a_ctx.close()


def case4(browser, server, chk):
    print("\n[4] 불러오기 중 완료 — 유실 없음", flush=True)
    server.reset()
    key = "k" * 19 + "04"
    server.post("/admin/seed?key=%s&version=7" % key, {"state": state()})
    a_ctx, a = device(browser)
    b_ctx, b = device(browser)
    open_url(a, key); wait_synced(a, 7)
    open_url(b, key); wait_synced(b, 7)
    day = today(a)
    server.post("/admin/delay?get=1.6")
    a.evaluate("window.__dohaSync.flush()")     # A 가 느린 GET 을 시작
    a.wait_for_timeout(200)
    click_mission(a, "m6")                      # 그 사이 A 가 1⭐ 완료
    server.post("/admin/delay?get=0")
    click_mission(b, "m2")                      # B 는 2⭐ 완료 후 업로드
    st = wait_server(server, key, lambda s: len(s["days"].get(day, {}).get("m", {})) >= 2, timeout=12000)
    wait_synced(a, 9); wait_synced(b, 9)
    pull(a); pull(b)
    wait_synced(a, 9); wait_synced(b, 9)
    ids = sorted((st or {}).get("days", {}).get(day, {}).get("m", {}).keys())
    chk.ok("서버에 A·B 완료 모두 남음", ids == ["m2", "m6"], str(ids))
    chk.ok("서버 별 3⭐", (st or {}).get("stars") == 3, "stars=%s" % (st or {}).get("stars"))
    chk.ok("A 화면 별 3개", a.inner_text("#starCount") == "3", a.inner_text("#starCount"))
    chk.ok("B 화면 별 3개", b.inner_text("#starCount") == "3", b.inner_text("#starCount"))
    a_ctx.close(); b_ctx.close()


def case5(browser, server, chk):
    print("\n[5] 기존 기록 기기 — 링크 연결 병합", flush=True)
    # (a) 확인창이 뜨는지
    server.reset()
    key = "k" * 19 + "05"
    probe_ctx, probe = device(browser)
    open_url(probe)
    day = today(probe)
    probe_ctx.close()
    server.post("/admin/seed?key=%s&version=4" % key,
                {"state": state(stars=2, days={day: {"m": {"m1": True}, "earn": 1}})})
    local = state(stars=3, days={day: {"m": {"m2": True}, "earn": 2}})
    a_ctx, a = device(browser, local_state=local)
    open_url(a)
    a.wait_for_timeout(600)
    a.evaluate("window.__dohaSync.setTestPolicy(null)")
    a.goto(BASE + "/index.html#sync=" + key, wait_until="load")
    a.reload(wait_until="load")
    a.wait_for_timeout(1800)
    dlg = a.is_visible("#confirmModal")
    chk.ok("첫 연결에서 확인창이 뜸", dlg, "" if dlg else "no dialog")
    if dlg:
        chk.ok("확인창에 양쪽 별 개수가 나옴", "⭐ 3" in a.inner_text("#confirmDesc") and "⭐ 2" in a.inner_text("#confirmDesc"),
               a.inner_text("#confirmDesc")[:80])
    a_ctx.close()

    # (b) 합치기 정책으로 실제 병합
    b_ctx, b = device(browser, policy={"firstLink": "merge"}, local_state=local)
    open_url(b, key)
    st = wait_server(server, key, lambda s: len(s["days"].get(day, {}).get("m", {})) >= 2, timeout=10000)
    wait_synced(b)
    ids = sorted((st or {}).get("days", {}).get(day, {}).get("m", {}).keys())
    chk.ok("병합 후 두 완료 기록", ids == ["m1", "m2"], str(ids))
    chk.ok("별은 더 많은 쪽(3⭐) 기준", (st or {}).get("stars") == 3, "stars=%s" % (st or {}).get("stars"))
    chk.ok("기기 화면 별 3개", b.inner_text("#starCount") == "3", b.inner_text("#starCount"))
    chk.ok("기기 화면 두 카드 완료", b.evaluate("document.querySelectorAll('.mission.done').length") == 2)
    b_ctx.close()


def case6(browser, server, chk):
    print("\n[6] 다른 키 링크 — 확인 후 교체", flush=True)
    server.reset()
    k1 = "k" * 19 + "06"
    k2 = "j" * 19 + "06"
    server.post("/admin/seed?key=%s&version=3" % k1, {"state": state()})
    server.post("/admin/seed?key=%s&version=6" % k2, {"state": state(stars=9)})
    a_ctx, a = device(browser)
    open_url(a, k1); wait_synced(a, 3)
    a.goto(BASE + "/index.html#sync=" + k2, wait_until="load")
    a.reload(wait_until="load")
    a.wait_for_timeout(1000)
    dlg = a.is_visible("#confirmModal")
    chk.ok("다른 키 링크에서 확인창이 뜸", dlg)
    if dlg:
        a.click("#confirmCancel"); a.wait_for_timeout(600)
        chk.ok("취소하면 기존 키 유지", info(a)["version"] == 3 and a.evaluate("localStorage.getItem('doha-star-sync-key')") == k1,
               str(info(a)))
        a.evaluate("window.__dohaSync.setTestPolicy({keySwitch:'replace'})")
        a.add_init_script("window.__dohaSyncPolicy = {keySwitch:'replace'};")
        a.goto(BASE + "/index.html#sync=" + k2, wait_until="load")
        a.reload(wait_until="load")
        wait_synced(a, 6)
        a.wait_for_timeout(700)   # 별 숫자 애니메이션(380ms)이 끝난 뒤에 읽는다
        chk.ok("바꾸면 새 보드 기록을 받음", a.inner_text("#starCount") == "9", a.inner_text("#starCount"))
    a_ctx.close()


def case7(browser, server, chk):
    print("\n[7] 타임아웃 · busy 풀림 · 재전송", flush=True)
    server.reset()
    key = "k" * 19 + "07"
    server.post("/admin/seed?key=%s&version=1" % key, {"state": state()})
    a_ctx, a = device(browser)
    open_url(a, key); wait_synced(a, 1)
    server.post("/admin/delay?put=12")          # 8초 타임아웃보다 길게
    click_mission(a, "m3")
    a.wait_for_timeout(10200)                   # 업로드 시작(0.9초) + 타임아웃 8초 뒤
    i = info(a)
    chk.ok("8초 뒤 요청이 끊기고 busy 가 풀림", i["busy"] is False, str(i))
    chk.ok("실패해도 다시 보낼 상태로 남음", i["dirty"] is True and i["status"] in ("error", "syncing"), str(i))
    server.post("/admin/delay?put=0")
    click_mission(a, "m4")                      # 다음 변경이 재전송을 트리거
    day = today(a)
    st = wait_server(server, key, lambda s: len(s["days"].get(day, {}).get("m", {})) >= 2, timeout=12000)
    ids = sorted((st or {}).get("days", {}).get(day, {}).get("m", {}).keys())
    chk.ok("끊긴 기록도 다시 올라감", ids == ["m3", "m4"], str(ids))
    a_ctx.close()


def main():
    server = Server()
    chk = Check()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            case1(browser, server, chk)
            case2(browser, server, chk)
            case3(browser, server, chk)
            case4(browser, server, chk)
            case5(browser, server, chk)
            case6(browser, server, chk)
            case7(browser, server, chk)
            browser.close()
    finally:
        server.stop()
    ok = chk.summary()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
