"""不用模型的 MCP Client。--generic 改連學生學過的 mcp-server-sqlite（用資料庫複本）做對照。"""
import argparse
import asyncio
import json
import os
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
'''
s.list_tools()                                  # 問有哪些工具
call(s, "search_books", {"keyword": "Python"})  # 執行：找書
call(s, "get_availability", {"book_id": ...})   # 執行：查庫存
call(s, "get_member_loans", {"member_id": 6})   # 執行：查會員 6 的借閱
'''

@asynccontextmanager
async def session_scope(params=None, api=None):
    if params is None:
        env = {**os.environ, "PYTHONUTF8": "1"}
        if api:
            env["LIBRARY_API"] = api
            env["LIBRARY_SOURCE"] = "workflow"
        params = StdioServerParameters(command=sys.executable, env=env,
                                       args=[str(Path(__file__).with_name("mcp_server.py"))])
    with open(os.devnull, "w") as quiet:
        async with stdio_client(params, errlog=quiet) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield session


async def call(session, name, args):
    result = await session.call_tool(name, args)
    if result.isError:
        raise RuntimeError(str(result.content))
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(next(x.text for x in result.content if x.type == "text"))


async def library():
    async with session_scope() as s:
        for t in (await s.list_tools()).tools:
            print("[tools/list]", t.name, list(t.inputSchema["properties"]))
        found = await call(s, "search_books", {"keyword": "微服務"})
        print("[tools/call] search_books =>", found)
        if not found.get("books"):
            return found.get("error", "找不到書")
        print("[tools/call] get_availability =>",
              await call(s, "get_availability", {"book_id": found["books"][-1]["book_id"]}))
        print("[tools/call] get_member_loans =>", await call(s, "get_member_loans", {"member_id": 6}))


async def generic():
    from workflow import copy_db
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = Path(tmp) / "copy.db"
        copy_db(db)
        params = StdioServerParameters(command="uvx", env=dict(os.environ), args=[
            "--python", "3.12", "--with", "mcp==1.6.0", "--with", "pydantic==2.11.7",
            "mcp-server-sqlite", "--db-path", str(db)])
        async with session_scope(params) as s:
            for t in (await s.list_tools()).tools:
                print("[tools/list]", t.name, list(t.inputSchema.get("properties", {})))
            for tool, sql in (("read_query", "SELECT name, email, phone FROM members LIMIT 2"),
                              ("write_query", "UPDATE borrow_records SET fine_amount = 0")):
                r = await s.call_tool(tool, {"query": sql})
                print(f"[tools/call] {tool}: {sql}\n   =>", r.content[0].text)
    print("以上在複本執行，C:\\SQLite.db 沒有被改到")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--generic", action="store_true")
    error = asyncio.run(generic() if p.parse_args().generic else library())
    if error:
        raise SystemExit(error)
