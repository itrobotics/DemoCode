"""呼叫圖書館 REST API。Demo 1 的 agent.py 和 Demo 2 的 mcp_server.py 共用。"""
import os

import httpx

from library import SPECS  # 只拿工具說明和參數格式，這裡不碰資料庫

BASE = os.getenv("LIBRARY_API") or "http://127.0.0.1:8010"
PATHS = {"search_books": "/books", "get_availability": "/books/{book_id}/availability",
         "get_member_loans": "/members/{member_id}/loans",
         "check_borrow": "/members/{member_id}/borrow-check/{book_id}",
         "search_rules": "/rules"}


def call_api(name, args):
    """先驗證參數，再打 API。出錯時回 {"error": 原因}。"""
    if name not in PATHS:
        return {"error": "Unknown tool"}
    try:
        data = SPECS[name][1].model_validate(args).model_dump()
    except ValueError:
        return {"error": "Invalid arguments"}
    try:
        r = httpx.get(BASE + PATHS[name].format(**data), timeout=10, trust_env=False,
                      params=None if "{" in PATHS[name] else data)  # 網址沒有 {} 的，參數放在 ? 後面
        body = r.json()
    except httpx.RequestError:
        return {"error": f"連不上 API（{BASE}），請先執行 lab.py serve"}
    except ValueError:
        return {"error": f"HTTP {r.status_code}"}
    return body if r.is_success else {"error": str(body.get("detail", f"HTTP {r.status_code}"))}
