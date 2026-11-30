#!/usr/bin/env python3
"""
doha-star-board 로컬 시험 서버

- 앱 파일(index.html 등)을 같은 출처에서 서빙한다 (정적 파일)
- 운영 Worker(doha-star-sync)와 같은 규칙의 동기화 API를 흉내 낸다
    GET  /api/board/<key>            -> {ok, version, updatedAt, state}
    PUT  /api/board/<key>            -> baseVersion 이 현재와 같으면 저장(version+1),
                                        다르면 200 + {ok:false, conflict:true, version, state}
- 시험용 제어 창구
    POST /admin/reset                       모든 보드 초기화 + 지연 0
    POST /admin/delay?get=1.2&put=2.0       (초) 다음 요청부터 응답 지연
    GET  /admin/state?key=xxx               보드 상태 확인
    POST /admin/seed?key=xxx&version=n      본문 state 로 보드 상태를 직접 넣는다
    POST /admin/fail?mode=put&count=1       해당 종류 요청을 HTTP 500 으로 실패시킨다

ThreadingHTTPServer 라서 지연 중에도 다른 요청이 동시에 들어올 수 있다.
"""
import argparse
import json
import os
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

MAX_BODY = 220 * 1024


class Board:
    __slots__ = ("version", "state", "updated_at")

    def __init__(self, version=0, state=None, updated_at=None):
        self.version = version
        self.state = state
        self.updated_at = updated_at


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.boards = {}
        self.delay = {"get": 0.0, "put": 0.0}
        self.fail = {"get": 0, "put": 0}
        self.log = []

    def board(self, key):
        with self.lock:
            b = self.boards.get(key)
            if b is None:
                b = Board()
                self.boards[key] = b
            return b

    def reset(self):
        with self.lock:
            self.boards = {}
            self.delay = {"get": 0.0, "put": 0.0}
            self.fail = {"get": 0, "put": 0}
            self.log = []


STORE = Store()


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass  # 조용히

    # ---------- 공통 ----------
    def _send(self, body, status=200):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(raw)))
        self.send_header("cache-control", "no-store")
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-methods", "GET, PUT, POST, OPTIONS")
        self.send_header("access-control-allow-headers", "content-type")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        length = int(self.headers.get("content-length") or 0)
        if length <= 0:
            return b""
        return self.rfile.read(min(length, MAX_BODY))

    # ---------- 라우팅 ----------
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-methods", "GET, PUT, POST, OPTIONS")
        self.send_header("access-control-allow-headers", "content-type")
        self.send_header("access-control-max-age", "86400")
        self.send_header("content-length", "0")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/board/"):
            return self.handle_board(u, "GET")
        if u.path == "/admin/state":
            q = parse_qs(u.query)
            key = (q.get("key") or [""])[0]
            b = STORE.board(key)
            return self._send({"ok": True, "version": b.version, "state": b.state, "log": STORE.log[-40:]})
        if u.path == "/health":
            return self._send({"ok": True})
        return super().do_GET()

    def do_PUT(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/board/"):
            return self.handle_board(u, "PUT")
        self._send({"ok": False, "error": "not_found"}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/admin/reset":
            self._body()
            STORE.reset()
            return self._send({"ok": True})
        if u.path == "/admin/delay":
            self._body()
            STORE.delay["get"] = float((q.get("get") or [0])[0] or 0)
            STORE.delay["put"] = float((q.get("put") or [0])[0] or 0)
            return self._send({"ok": True, "delay": STORE.delay})
        if u.path == "/admin/fail":
            self._body()
            mode = (q.get("mode") or ["put"])[0]
            n = int((q.get("count") or [1])[0] or 1)
            if mode in STORE.fail:
                STORE.fail[mode] = n
            return self._send({"ok": True, "fail": STORE.fail})
        if u.path == "/admin/seed":
            raw = self._body()
            key = (q.get("key") or [""])[0]
            version = int((q.get("version") or [0])[0] or 0)
            payload = json.loads(raw.decode("utf-8"))
            b = STORE.board(key)
            with STORE.lock:
                b.version = version
                b.state = payload.get("state", payload)
                b.updated_at = "2026-11-30T00:00:00.000Z"
            return self._send({"ok": True, "version": b.version})
        if u.path == "/admin/log":
            self._body()
            return self._send({"ok": True, "log": STORE.log[-100:]})
        self._send({"ok": False, "error": "not_found"}, 404)

    # ---------- 보드 API ----------
    def handle_board(self, u, method):
        key = u.path[len("/api/board/"):]
        kind = "get" if method == "GET" else "put"

        with STORE.lock:
            wait = STORE.delay[kind]
            failing = STORE.fail[kind] > 0
            if failing:
                STORE.fail[kind] -= 1
        if wait:
            time.sleep(wait)
        if failing:
            return self._send({"ok": False, "error": "server_error_test"}, 500)

        if method == "GET":
            b = STORE.board(key)
            with STORE.lock:
                STORE.log.append({"t": time.time(), "m": "GET", "key": key[:6], "v": b.version})
                if b.version == 0 or b.state is None:
                    return self._send({"ok": True, "version": 0, "updatedAt": None, "state": None})
                return self._send({"ok": True, "version": b.version, "updatedAt": b.updated_at, "state": b.state})

        raw = self._body()
        if len(raw) > MAX_BODY:
            return self._send({"ok": False, "error": "payload_too_large"}, 413)
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return self._send({"ok": False, "error": "bad_json"}, 400)
        base_version = body.get("baseVersion")
        state = body.get("state")
        if not isinstance(base_version, int) or base_version < 0:
            return self._send({"ok": False, "error": "bad_base_version"}, 400)
        if not isinstance(state, dict):
            return self._send({"ok": False, "error": "bad_state"}, 400)

        b = STORE.board(key)
        with STORE.lock:
            current = b.version
            if base_version != current:
                STORE.log.append({"t": time.time(), "m": "PUT-CONFLICT", "key": key[:6], "v": current, "base": base_version})
                return self._send({
                    "ok": False, "conflict": True, "error": "version_conflict",
                    "version": current, "updatedAt": b.updated_at, "state": b.state
                }, 200)
            b.version = current + 1
            b.state = state
            b.updated_at = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
            STORE.log.append({"t": time.time(), "m": "PUT", "key": key[:6], "v": b.version,
                              "stars": state.get("stars"), "lifetime": state.get("lifetime"),
                              "days": {k: sorted(v.get("m", {}).keys()) for k, v in (state.get("days") or {}).items()}})
            return self._send({"ok": True, "version": b.version, "updatedAt": b.updated_at}, 200)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--port", type=int, default=8801)
    args = ap.parse_args()
    os.chdir(args.root)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    srv.daemon_threads = True
    print(f"serving {args.root} on http://127.0.0.1:{args.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
