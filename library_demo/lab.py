"""serve：開 8010；demo：依序執行四個 Demo。"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
ENV = {**os.environ, "PYTHONUTF8": "1"}
SERVICES = [(8010, "api_server:app", "library-lab-api")]


def ready(port, marker):
    try:
        return httpx.get(f"http://127.0.0.1:{port}/health", timeout=1, trust_env=False).json().get("service") == marker
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def serve():
    procs = []
    try:
        for port, app, marker in SERVICES:
            if ready(port, marker):
                print(marker, "已經在執行")
                continue
            p = subprocess.Popen([sys.executable, "-m", "uvicorn", app, "--host", "127.0.0.1", "--port", str(port)],
                                 cwd=ROOT, env=ENV)
            procs.append(p)
            for _ in range(100):
                if p.poll() is not None:
                    raise SystemExit(f"{marker} 啟動失敗，請看上面的錯誤")
                if ready(port, marker):
                    break
                time.sleep(.2)
            else:
                raise SystemExit(f"{marker} 等太久沒有回應")
        print("READY: http://127.0.0.1:8010/ (API: :8010/docs)", flush=True)
        while procs and all(p.poll() is None for p in procs):
            time.sleep(.5)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()


def demo(which):
    if not ready(*SERVICES[0][::2]):
        raise SystemExit("請先在另一個終端機執行 lab.py serve")
    for i, f in (("1", "agent.py"), ("2", "mcp_probe.py"), ("3", "demo_workflow.py"), ("4", "rag.py")):
        if which in (i, "all"):
            print(f"=== DEMO {i} ===", flush=True)
            subprocess.run([sys.executable, str(ROOT / f)], cwd=ROOT, env=ENV, check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["serve", "demo"])
    p.add_argument("which", nargs="?", choices=["1", "2", "3", "4", "all"], default="all")
    a = p.parse_args()
    serve() if a.action == "serve" else demo(a.which)
