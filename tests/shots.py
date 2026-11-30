#!/usr/bin/env python3
"""
v1.3 화면 검증 스크린샷
  downloads/2026-11-30/doha_star_board_*.png
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "http://127.0.0.1:8801"
OUT = "/workspace/downloads/2026-11-30"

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
COUPONS = [
    {"id": "c1", "rid": "r3", "emoji": "🎲", "title": "아빠랑 보드게임 한 판", "cost": 8,
     "code": "DH-261129-02", "issuedAt": "2026-11-29T10:12:00.000Z", "used": True, "usedAt": "2026-11-29T12:00:00.000Z"},
    {"id": "c2", "rid": "r4", "emoji": "🎮", "title": "자유 게임 30분 추가", "cost": 10,
     "code": "DH-261130-01", "issuedAt": "2026-11-30T08:30:00.000Z", "used": False, "usedAt": None},
]


def demo_state(lifetime=22, stars=12):
    return {
        "v": 2, "stars": stars, "lifetime": lifetime, "muted": False, "pin": "1234",
        "goalRewardId": "r1", "lastBackupAt": "2026-11-29T22:10:00.000Z",
        "missions": {"weekday": WEEKDAY, "weekend": WEEKEND}, "rewards": REWARDS,
        "days": {
            "2026-11-24": {"m": {"m1": True, "m2": True, "m3": True, "m4": True, "m5": True}, "earn": 7},
            "2026-11-25": {"m": {"m1": True, "m2": True, "m3": True, "m4": True}, "earn": 5},
            "2026-11-26": {"m": {"m1": True, "m2": True, "m3": True}, "earn": 4},
            "2026-11-27": {"m": {"m1": True, "m3": True}, "earn": 2},
            "2026-11-28": {"m": {"w1": True, "w2": True, "w3": True, "w4": True, "w5": True}, "earn": 7},
            "2026-11-30": {"m": {"m1": True, "m3": True}, "earn": 2},
        },
        "log": [], "coupons": COUPONS, "weekBadges": ["2026-11-24"],
        "configUpdatedAt": "2026-11-29T22:10:00.000Z", "landings": [1],
    }


def overflow(page):
    return page.evaluate("({w: innerWidth, sw: document.documentElement.scrollWidth, "
                         "over: document.documentElement.scrollWidth - innerWidth})")


def main():
    os.makedirs(OUT, exist_ok=True)
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "tests", "fake_sync_server.py"), "--port", "8801"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    time.sleep(0.8)
    checks = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ---------- 아이폰 세로 ----------
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      is_mobile=True, has_touch=True, timezone_id="Asia/Seoul", locale="ko-KR")
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: print("PAGEERROR", e))
            pg.add_init_script("localStorage.setItem('doha-star-board-v2', %s);"
                               % json.dumps(json.dumps(demo_state())))
            pg.goto(BASE + "/index.html")
            pg.wait_for_timeout(1200)
            pg.screenshot(path=OUT + "/doha_star_board_iphone_mission.png")
            checks.append(("390 미션 화면 가로 넘침", overflow(pg)))
            pg.screenshot(path=OUT + "/doha_star_board_iphone_mission_full.png", full_page=True)

            # 별이 날아가는 순간
            pg.click('.mission[data-id="m2"]')
            pg.wait_for_timeout(230)
            pg.screenshot(path=OUT + "/doha_star_board_iphone_flystar.png")
            pg.wait_for_timeout(1500)

            # 항로 맵
            pg.click("#tabExplore")
            pg.wait_for_timeout(900)
            pg.locator("#planetMap").scroll_into_view_if_needed()
            pg.wait_for_timeout(400)
            pg.screenshot(path=OUT + "/doha_star_board_iphone_planetmap.png")
            checks.append(("390 탐험 화면 가로 넘침", overflow(pg)))
            pg.screenshot(path=OUT + "/doha_star_board_iphone_explore_full.png", full_page=True)

            # 부모 모드 (관제실) — 390
            pg.click("#tabMissions")
            pg.wait_for_timeout(300)
            box = pg.query_selector("#lockBtn").bounding_box()
            pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            pg.mouse.down(); pg.wait_for_timeout(3300); pg.mouse.up()
            pg.wait_for_timeout(400)
            for k in "1234":
                pg.click('#pinPad button[data-k="%s"]' % k); pg.wait_for_timeout(100)
            pg.wait_for_timeout(800)
            pg.screenshot(path=OUT + "/doha_star_board_iphone_parent.png")
            ctx.close()

            # ---------- 아이패드 가로 ----------
            ctx2 = browser.new_context(viewport={"width": 1024, "height": 768}, device_scale_factor=2,
                                       timezone_id="Asia/Seoul", locale="ko-KR")
            pg2 = ctx2.new_page()
            pg2.add_init_script("localStorage.setItem('doha-star-board-v2', %s);"
                                % json.dumps(json.dumps(demo_state())))
            pg2.goto(BASE + "/index.html")
            pg2.wait_for_timeout(1200)
            pg2.screenshot(path=OUT + "/doha_star_board_ipad_mission.png")
            checks.append(("1024 미션 화면 가로 넘침", overflow(pg2)))
            pg2.click("#tabExplore")
            pg2.wait_for_timeout(900)
            pg2.screenshot(path=OUT + "/doha_star_board_ipad_planetmap.png")
            # 부모 관제실
            box = pg2.query_selector("#lockBtn").bounding_box()
            pg2.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            pg2.mouse.down(); pg2.wait_for_timeout(3300); pg2.mouse.up()
            pg2.wait_for_timeout(400)
            for k in "1234":
                pg2.click('#pinPad button[data-k="%s"]' % k); pg2.wait_for_timeout(100)
            pg2.wait_for_timeout(800)
            pg2.click("#tabMissions")
            pg2.wait_for_timeout(500)
            pg2.screenshot(path=OUT + "/doha_star_board_ipad_parent.png")
            checks.append(("1024 관제실 가로 넘침", overflow(pg2)))
            ctx2.close()

            # ---------- 착륙 연출 ----------
            ctx3 = browser.new_context(viewport={"width": 1024, "height": 768}, device_scale_factor=2,
                                       timezone_id="Asia/Seoul", locale="ko-KR")
            pg3 = ctx3.new_page()
            s = demo_state(lifetime=29, stars=29)
            s["days"] = {}
            s["landings"] = []
            pg3.add_init_script("localStorage.setItem('doha-star-board-v2', %s);" % json.dumps(json.dumps(s)))
            pg3.goto(BASE + "/index.html")
            pg3.wait_for_timeout(900)
            pg3.click('.mission[data-id="m1"]')
            pg3.wait_for_timeout(700)
            pg3.screenshot(path=OUT + "/doha_star_board_landing.png")
            ctx3.close()

            # ---------- 낮은 가로 화면(아이폰 가로) ----------
            ctx4 = browser.new_context(viewport={"width": 844, "height": 390}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, timezone_id="Asia/Seoul", locale="ko-KR")
            pg4 = ctx4.new_page()
            pg4.add_init_script("localStorage.setItem('doha-star-board-v2', %s);"
                                % json.dumps(json.dumps(demo_state())))
            pg4.goto(BASE + "/index.html")
            pg4.wait_for_timeout(1000)
            pg4.screenshot(path=OUT + "/doha_star_board_iphone_landscape.png")
            shell = pg4.evaluate("getComputedStyle(document.querySelector('.top-shell')).position")
            checks.append(("844×390 상단바 sticky 해제", {"position": shell}))
            checks.append(("844×390 가로 넘침", overflow(pg4)))
            ctx4.close()
            browser.close()
    finally:
        srv.terminate()

    for name, val in checks:
        print(name, ":", val)
    print("saved to", OUT)
    for f in sorted(os.listdir(OUT)):
        if f.startswith("doha_star_board_"):
            print(" ", f, os.path.getsize(os.path.join(OUT, f)) // 1024, "KB")


if __name__ == "__main__":
    main()
