"""내 컴퓨터에서 실행: python3 app.py → http://localhost:8000"""
import functools
import http.server
import threading
import time

import build

REFRESH_SECONDS = 30 * 60


def refresh_forever():
    while True:
        try:
            build.main()
        except Exception as error:
            print("갱신 실패:", error)
        time.sleep(REFRESH_SECONDS)


if __name__ == "__main__":
    threading.Thread(target=refresh_forever, daemon=True).start()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=str(build.OUT.parent))
    print("브라우저에서 http://localhost:8000 을 여세요.")
    http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()
