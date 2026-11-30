#!/usr/bin/env python3
"""간단 스모크: 페이지 로드 · 콘솔 오류 · 스크린샷"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "http://127.0.0.1:8801"
WORKER = "https://doha-star-sync.kimyeongu.workers.dev"


def route_local(page):
    # 앱이 window.__dohaSyncUrl 을 읽는다(로컬 시험용). 가로채지 않고 같은 출처로 보낸다.
    page.add_init_script("window.__dohaSyncUrl = %s;" % json.dumps(BASE))


def main():
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "tests", "fake_sync_server.py"), "--port", "8801"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(0.8)
    errors = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            route_local(page)
            page.on("console", lambda m: errors.append(m.type + ": " + m.text) if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
            page.goto(BASE + "/index.html", wait_until="load")
            page.wait_for_timeout(1200)
            print("title:", page.title())
            print("mini route:", page.inner_text("#miniRoute").replace("\n", " | "))
            print("sync:", page.inner_text("#syncChip").replace("\n", " "))
            page.screenshot(path="/workspace/doha-smoke-390.png", full_page=True)
            # explore
            page.click("#tabExplore")
            page.wait_for_timeout(600)
            page.screenshot(path="/workspace/doha-smoke-explore.png", full_page=True)
            # 1024x768
            page.set_viewport_size({"width": 1024, "height": 768})
            page.wait_for_timeout(500)
            page.screenshot(path="/workspace/doha-smoke-1024.png")
            b.close()
    finally:
        srv.terminate()
    print("ERRORS:", json.dumps(errors, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
