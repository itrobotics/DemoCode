"""Demo 2：圖書館 MCP Server（stdio）。把 REST API 包成 MCP 工具，自己不碰資料庫。不要 print 到 stdout。"""
import json
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from api_client import call_api
from library import SPECS

ACTIVITY = Path(__file__).parent / "data" / "activity.jsonl"
SOURCE = os.getenv("LIBRARY_SOURCE", "host")  # host：外部 AI；workflow：Demo 3 自己呼叫


def call(name, args):
    result = call_api(name, args)
    if SOURCE == "host":  # 記一筆，櫃台畫面才看得到外部 AI 呼叫了什麼
        try:
            ACTIVITY.parent.mkdir(exist_ok=True)
            with ACTIVITY.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"tool": name, "args": args, "result": result}, ensure_ascii=False) + "\n")
        except OSError:
            pass  # 記錄失敗不影響查詢
    return result


mcp = FastMCP("LibraryLab")


@mcp.tool(description=SPECS["search_books"][0])
def search_books(keyword: str) -> dict:
    return call("search_books", {"keyword": keyword})


@mcp.tool(description=SPECS["get_availability"][0])
def get_availability(book_id: int) -> dict:
    return call("get_availability", {"book_id": book_id})


@mcp.tool(description=SPECS["get_member_loans"][0])
def get_member_loans(member_id: int) -> dict:
    return call("get_member_loans", {"member_id": member_id})


@mcp.tool(description=SPECS["check_borrow"][0])
def check_borrow(member_id: int, book_id: int) -> dict:
    return call("check_borrow", {"member_id": member_id, "book_id": book_id})


@mcp.tool(description=SPECS["search_rules"][0])
def search_rules(query: str) -> dict:
    return call("search_rules", {"query": query})


if __name__ == "__main__":
    mcp.run(transport="stdio")
