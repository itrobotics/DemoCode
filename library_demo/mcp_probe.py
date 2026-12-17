"""不用模型的 MCP Client：啟動 mcp_server.py，列出工具，再依固定順序呼叫。"""
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
'''
s.list_tools()                                  # 問有哪些工具
call(s, "search_books", {"keyword": "Python"})  # 執行：找書
call(s, "get_availability", {"book_id": ...})   # 執行：查庫存
call(s, "get_member_loans", {"member_id": 6})   # 執行：查會員 6 的借閱
call(s, "search_rules", {"query": "逾期罰款"})    # 執行：查規章（RAG 檢索）
'''

@asynccontextmanager
async def session_scope(api=None, source=None):
    """source="workflow"：Demo 3 自己呼叫，不寫進櫃台畫面的「外部 AI」活動紀錄。"""
    env = {**os.environ, "PYTHONUTF8": "1"}
    if api:
        env["LIBRARY_API"] = api
    if source:
        env["LIBRARY_SOURCE"] = source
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
        print("[tools/call] search_rules =>", await call(s, "search_rules", {"query": "逾期罰款怎麼算"}))


if __name__ == "__main__":
    error = asyncio.run(library())
    if error:
        raise SystemExit(error)
