#!/usr/bin/env python3
"""
v1.3 사용성·안전·화면 동작 점검
  · 되돌리기 버튼 터치 영역 44px 이상 + 확인창
  · 오늘 진행 중 표시 '도전 중 🚀'
  · 행성 첫 도착 착륙 연출 1회 재생(저장으로 재생 방지)
  · ?sync= (예전 링크) 하위 호환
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
BASE = "http://127.0.0.1:8801"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shots  # demo_state 재사용

results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("  PASS " if cond else "  FAIL ") + name + (("  · " + detail) if detail else ""))


def post(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"content-type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=5).read())


def main():
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "tests", "fake_sync_server.py"), "--port", "8801"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    time.sleep(0.8)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, timezone_id="Asia/Seoul", locale="ko-KR")
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: print("PAGEERROR", e))
            s = shots.demo_state(22, 12)
            pg.add_init_script("window.__dohaSyncUrl = %s; localStorage.setItem('doha-star-board-v2', %s);"
                               % (json.dumps(BASE), json.dumps(json.dumps(s))))
            pg.goto(BASE + "/index.html")
            pg.wait_for_timeout(900)

            # 1) 되돌리기 터치 영역
            undo = pg.locator('.mission[data-id="m1"] .undo')
            h = undo.bounding_box()["height"]
            ok("되돌리기 버튼 높이 ≥ 44px", h >= 44, "%.1fpx" % h)

            # 2) 되돌리기 확인창
            before = pg.inner_text("#starCount")
            undo.click()
            pg.wait_for_timeout(300)
            ok("되돌리기 전에 확인창", pg.is_visible("#confirmModal"), pg.inner_text("#confirmTitle"))
            pg.click("#confirmCancel")
            pg.wait_for_timeout(400)
            ok("취소하면 별 그대로", pg.inner_text("#starCount") == before, before + " → " + pg.inner_text("#starCount"))
            undo.click(); pg.wait_for_timeout(300)
            pg.click("#confirmOk"); pg.wait_for_timeout(600)
            ok("확인하면 별 −1", int(pg.inner_text("#starCount")) == int(before) - 1,
               before + " → " + pg.inner_text("#starCount"))

            # 3) 오늘 진행 중 표시
            pg.click("#tabExplore")
            pg.wait_for_timeout(700)
            today_cell = pg.evaluate("""() => {
              const d = new Date(); const p = n => String(n).padStart(2,'0');
              const key = d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate());
              const cells = Array.from(document.querySelectorAll('.ws-day'));
              const labels = ['월','화','수','목','금','토','일'];
              const idx = (d.getDay()===0?6:d.getDay()-1);
              return cells[idx] ? cells[idx].innerText : '';
            }""")
            ok("오늘 칸이 '도전 중 🚀'", "도전 중" in today_cell and "🚀" in today_cell, today_cell.replace("\n", " "))

            # 4) 착륙 연출 1회
            ctx2 = b.new_context(viewport={"width": 1024, "height": 768}, timezone_id="Asia/Seoul", locale="ko-KR")
            pg2 = ctx2.new_page()
            s2 = shots.demo_state(29, 29)
            s2["days"] = {}
            s2["landings"] = []
            pg2.add_init_script("localStorage.setItem('doha-star-board-v2', %s);" % json.dumps(json.dumps(s2)))
            pg2.goto(BASE + "/index.html")
            pg2.wait_for_timeout(800)
            pg2.click('.mission[data-id="m1"]')
            pg2.wait_for_timeout(600)
            shown = pg2.is_visible("#landingOverlay")
            ok("행성 첫 도착에 착륙 연출", shown, pg2.inner_text("#landingName") if shown else "no overlay")
            pg2.wait_for_timeout(3200)
            ok("3초 뒤 자동으로 닫힘", not pg2.is_visible("#landingOverlay"))
            stored = pg2.evaluate("JSON.parse(localStorage.getItem('doha-star-board-v2')).landings")
            ok("착륙 단계가 저장됨", stored == [1], str(stored))
            ctx2.close()

            # 이미 본 단계가 저장된 기기: 같은 행성을 다시 넘겨도 재생하지 않는다
            ctx2b = b.new_context(viewport={"width": 1024, "height": 768}, timezone_id="Asia/Seoul", locale="ko-KR")
            pg2b = ctx2b.new_page()
            s2b = shots.demo_state(29, 29)
            s2b["days"] = {}
            s2b["landings"] = [1]
            pg2b.add_init_script("localStorage.setItem('doha-star-board-v2', %s);" % json.dumps(json.dumps(s2b)))
            pg2b.goto(BASE + "/index.html")
            pg2b.wait_for_timeout(800)
            pg2b.click('.mission[data-id="m1"]')
            pg2b.wait_for_timeout(800)
            ok("같은 행성은 다시 재생하지 않음", not pg2b.is_visible("#landingOverlay"),
               pg2b.inner_text("#starCount"))
            ctx2b.close()

            # 5) ?sync= 예전 링크 하위 호환
            post("/admin/reset")
            key = "m" * 19 + "09"
            post("/admin/seed?key=%s&version=4" % key, {"state": shots.demo_state(40, 40)})
            ctx3 = b.new_context(viewport={"width": 390, "height": 844}, timezone_id="Asia/Seoul", locale="ko-KR")
            pg3 = ctx3.new_page()
            pg3.add_init_script("window.__dohaSyncUrl = %s;" % json.dumps(BASE))
            pg3.goto(BASE + "/index.html?sync=" + key, wait_until="load")
            pg3.wait_for_timeout(1500)
            info = pg3.evaluate("window.__dohaSync.info()")
            ok("?sync= 링크로 연결됨", info["hasKey"] and info["version"] == 4, str(info))
            ok("주소에서 키가 지워짐", "sync=" not in pg3.url, pg3.url)
            ctx3.close()

            # 6) #sync= 새 링크
            ctx4 = b.new_context(viewport={"width": 390, "height": 844}, timezone_id="Asia/Seoul", locale="ko-KR")
            pg4 = ctx4.new_page()
            pg4.add_init_script("window.__dohaSyncUrl = %s;" % json.dumps(BASE))
            pg4.goto(BASE + "/index.html#sync=" + key, wait_until="load")
            pg4.wait_for_timeout(1400)
            info4 = pg4.evaluate("window.__dohaSync.info()")
            ok("#sync= 링크로 연결됨", info4["hasKey"] and info4["version"] == 4, str(info4))
            chip = pg4.evaluate("(() => { document.body.classList.add('parent'); return document.querySelector('#syncChip').innerText; })()")
            ok("칩이 '이 기기에 저장됨 → 가족' 흐름", "이 기기에 저장됨" in chip and ("가족" in chip), chip.replace("\n", " "))
            ctx4.close()

            # 7) 앱을 다시 열었을 때 안 보낸 변경(dirty) 복원
            post("/admin/reset")
            key2 = "n" * 19 + "10"
            post("/admin/seed?key=%s&version=3" % key2, {"state": shots.demo_state(0, 0)})
            local = shots.demo_state(2, 2)
            ctx5 = b.new_context(viewport={"width": 390, "height": 844}, timezone_id="Asia/Seoul", locale="ko-KR")
            pg5 = ctx5.new_page()
            pg5.on("pageerror", lambda e: print("PAGEERROR", e))
            pg5.add_init_script("window.__dohaSyncUrl = %s;" % json.dumps(BASE))
            pg5.add_init_script("localStorage.setItem('doha-star-board-v2', %s);" % json.dumps(json.dumps(local)))
            pg5.add_init_script("localStorage.setItem('doha-star-sync-key', %s);" % json.dumps(key2))
            pg5.add_init_script("localStorage.setItem('doha-star-sync-base', %s);" % json.dumps(json.dumps(
                {"version": 3, "at": 1, "state": shots.demo_state(0, 0)})))
            pg5.goto(BASE + "/index.html")
            pg5.wait_for_timeout(2500)
            board = json.loads(urllib.request.urlopen(BASE + "/admin/state?key=" + key2).read())
            ok("다시 열면 안 보낸 변경을 복원해 올림", board["state"]["stars"] == 2 and board["version"] == 4,
               "stars=%s v=%s" % (board["state"]["stars"], board["version"]))
            ctx5.close()
            b.close()
    finally:
        srv.terminate()
    bad = [r for r in results if not r[1]]
    print("\n=== %d/%d PASS ===" % (len(results) - len(bad), len(results)))
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
