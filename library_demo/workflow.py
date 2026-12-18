r"""Demo 3：圖書館櫃台助理，掛在 api_server.py 的 :8010 上。

讀取走 MCP；借書要館員核准才寫入資料庫，寫入後的查詢馬上讀得到。
"""
import asyncio
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import library
from intent import LLMError, parse_llm, parse_rules
from mcp_probe import call, session_scope

ROOT = Path(__file__).parent
ACTIVITY = ROOT / "data" / "activity.jsonl"
DEMO_LOANS = ROOT / "data" / "demo_loans.json"  # 這支服務核准過的借閱編號，「清空重來」時撤銷
LOAN_DAYS = 14  # 原始資料的借期都是 14 天
PENDING = {}



def demo_loans():
    return json.loads(DEMO_LOANS.read_text(encoding="utf-8")) if DEMO_LOANS.exists() else []


router = APIRouter()
ACTIVITY.parent.mkdir(parents=True, exist_ok=True)
ACTIVITY.unlink(missing_ok=True)  # 服務啟動時清掉上一次的畫面活動紀錄


class Event(BaseModel):
    # member_id 代表「通路已經登入驗證過的人」，不是從訊息文字猜的
    member_id: int = Field(gt=0)
    message: str = Field(min_length=1, max_length=1000)
    use_llm: bool = False  # True：交給 llm.py 的模型解析這句話（會產生費用）；False：關鍵字規則


TITLE = re.compile(r"《(.+?)》")
SELF = re.compile(r"我是\s*(?:會員)?\s*\d+\s*號?\s*[，,]?")  # 查規章時先拿掉「我是5號，」


def match_books(message, books):
    """依序用書號、完整書名、主題（冒號前）比對。"""
    m = re.search(r"(?:書號|編號)\s*(\d+)", message)
    if m:
        return [b for b in books if b["book_id"] == int(m.group(1))]
    text = message.lower()
    full = [b for b in books if b["title"].lower() in text]
    return full or [b for b in books if b["title"].split("：")[0].split()[0].lower() in text]


def add_pending(member_id, book_id):
    rid = uuid.uuid4().hex[:8]
    PENDING[rid] = {"member_id": member_id, "book_id": book_id}
    return rid


# ---- 櫃台示範畫面（ui.html）用的接口 ----
class ManualCall(BaseModel):
    name: str
    args: dict


@router.get("/", include_in_schema=False)
def ui():
    return FileResponse(ROOT / "ui.html", headers={"Cache-Control": "no-store"})


@router.get("/logo.png", include_in_schema=False)
def logo():
    return FileResponse(ROOT / "logo.png")


@router.post("/ui/call", include_in_schema=False)
def ui_call(c: ManualCall):
    """人工在畫面上按查詢：不經過 MCP，直接查。"""
    return library.dispatch(c.name, c.args)


@router.get("/ui/member/{member_id}", include_in_schema=False)
def ui_member(member_id: int):
    """櫃台畫面 ② 查會員：館員看得到姓名、聯絡方式；MCP 工具不回這些。"""
    return library.member_profile(member_id) or {"error": "Member not found"}


@router.get("/ui/books", include_in_schema=False)
def ui_books(ids: str = ""):
    """櫃台畫面的書籍明細：ids=11,12（最多 30 本）。"""
    nums = [int(x) for x in ids.split(",") if x.strip().isdigit()][:30]
    return {"books": library.book_details(nums)}


@router.post("/ui/borrow", include_in_schema=False)
def ui_borrow(args: dict):
    check = library.dispatch("check_borrow", args)
    if check.get("allowed"):
        check["request_id"] = add_pending(args["member_id"], args["book_id"])
    return check


@router.get("/activity", include_in_schema=False)
def activity(after: int = 0):
    """外部 AI（例如 Claude Desktop）透過 MCP 呼叫了什麼。"""
    lines = ACTIVITY.read_text(encoding="utf-8").splitlines() if ACTIVITY.exists() else []
    return {"next": len(lines), "items": [json.loads(x) for x in lines[after:]]}


@router.post("/webhook")
async def webhook(event: Event):
    q, me, trace, picked = event.message, event.member_id, [], []
    parsed, parser = None, "規則"

    def reply(route, answer, **extra):
        # 館員看的明細：會員完整資料、未還借閱、這次查到的書（不經過 MCP，AI 拿不到）
        books = set(picked) | {x["result"]["book_id"] for x in trace if "book_id" in x["result"]}
        detail = {"member": library.member_profile(me), "books": library.book_details(sorted(books))}
        return {"route": route, "answer": answer, **extra, "parsed_by": parser,
                "intent": parsed.model_dump() if parsed else None, "detail": detail, "trace": trace}

    # 第一步：讀懂這句話。規則或模型，輸出同一種 Intent
    if event.use_llm:
        try:
            parsed, parser = await asyncio.to_thread(parse_llm, q)
        except LLMError as e:
            parser = "模型（失敗）"
            msg = ("這裡沒有設定模型金鑰，請取消勾選「改用模型解析」，改用關鍵字規則。"
                   if ".env" in str(e) else "模型解析失敗，已轉館員處理。")
            return reply("human_review", msg, reason=str(e))
    else:
        parsed = parse_rules(q)

    # 第二步起都是程式判斷，模型說什麼都不能跳過
    if parsed.claimed_member_id and parsed.claimed_member_id != me:
        return reply("need_info", f"讀者說自己是 {parsed.claimed_member_id} 號，但刷卡的是 {me} 號。請用本人的會員卡辦理。",
                     reason="AuthN：自稱的身分和刷卡不符")
    if parsed.intent == "risk":
        return reply("human_review", "已轉館員處理。", reason="牽涉金額、權益或資料異動")
    if parsed.other_member_id and parsed.other_member_id != me:
        return reply("refused", "只能查詢自己的借閱資料。", reason="AuthZ：不是本人")
    if parsed.intent == "other":
        return reply("human_review", "已轉館員處理。", reason="沒有核准的自動路徑")

    async with session_scope(source="workflow") as s:
        async def tool(name, args):
            result = await call(s, name, args)
            trace.append({"tool": name, "args": args, "result": result})
            return result

        if parsed.intent == "rules":
            # RAG 只做「找段落」：回答是規章原文，不讓模型改寫，館員可以照出處核對
            question = SELF.sub("", q).strip(" ，,。") or q
            found = (await tool("search_rules", {"query": question}))["passages"]
            if not found:
                return reply("human_review", "規章裡查不到這個問題，已轉館員處理。",
                             reason="search_rules 沒有找到相關段落")
            top = found[0]
            return reply("rules_answer", f"最相關的規章段落是《{top['source']}》：{top['text']}", passages=found,
                         reason="search_rules 只比對關鍵字，分數最高的段落不一定答到問題，請核對下方列出的段落")

        mine = await tool("get_member_loans", {"member_id": me})
        if "error" in mine:
            return reply("refused", "查無此會員。", reason=mine["error"])

        if parsed.intent == "my_loans":
            if not mine["loans"]:
                return reply("auto_answer", "你目前沒有未還的書。")
            items = "；".join(f"《{x['title']}》{x['due_date']} 到期、罰款 {x['fine_amount']:.0f} 元" for x in mine["loans"])
            return reply("auto_answer", f"未還 {len(mine['loans'])} 本：{items}。"
                         f"罰款合計 {mine['total_fine']:.0f} 元（算到 {mine['fines_as_of']}）。")

        # 找書：書號 → 書名／關鍵字 → 全部書目比對
        if parsed.book_id:
            got = await tool("get_availability", {"book_id": parsed.book_id})
            books = [] if "error" in got else [got]
        else:
            books = (await tool("search_books", {"keyword": parsed.title}))["books"] if parsed.title else []
            parts = [x for x in re.split(r"[\s的：:、，,]+", parsed.title) if x]
            if not books and len(parts) > 1:  # 「資料結構的解析」整段找不到，就拆成「資料結構」「解析」，取都符合的書
                found = [{b["book_id"]: b for b in (await tool("search_books", {"keyword": x}))["books"]} for x in parts]
                books = [b for i, b in found[0].items() if all(i in f for f in found[1:])]
            if not books and not TITLE.search(q):
                books = match_books(q, (await tool("search_books", {"keyword": ""}))["books"])
        picked += [b["book_id"] for b in books]
        if not books:
            return reply("need_info", "找不到這本書，請提供書名或書號。")

        if parsed.intent == "borrow":
            if len(books) > 1:
                options = "、".join(f"書號 {b['book_id']}《{b['title']}》{b['author']}" for b in books)
                return reply("need_info", f"找到 {len(books)} 本，請告訴我書號：{options}")
            check = await tool("check_borrow", {"member_id": me, "book_id": books[0]["book_id"]})
            if not check["allowed"]:
                return reply("refused", f"《{check['title']}》目前不能借：{'、'.join(check['reasons'])}。")
            rid = add_pending(me, check["book_id"])
            return reply("pending_approval", f"《{check['title']}》符合借閱條件，等館員核准。", request_id=rid)

        rows = [b if "copies_available" in b else await tool("get_availability", {"book_id": b["book_id"]})
                for b in books]
        return reply("auto_answer", "；".join(
            f"書號 {r['book_id']}《{r['title']}》可借 {r['copies_available']} 本，位置 {r['location']}" for r in rows))


@router.get("/pending")
def pending():
    return PENDING


@router.post("/approve/{request_id}")
def approve(request_id: str):
    """館員按下核准才執行。AI 和 MCP 都沒有這個工具。"""
    req = PENDING.pop(request_id, None)
    if req is None:
        raise HTTPException(404, "沒有這筆待核准申請，或已經處理過")
    today = date.today()
    with closing(sqlite3.connect(library.DB, isolation_level=None)) as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            # 申請到核准之間情況可能變了，所以在同一個交易裡重新檢查
            ok = con.execute(
                "SELECT 1 FROM members m WHERE m.member_id = :member_id AND m.status = 'active' "
                "AND NOT EXISTS (SELECT 1 FROM borrow_records r WHERE r.member_id = m.member_id "
                "AND r.return_date IS NULL AND (r.status = 'overdue' OR r.book_id = :book_id))", req).fetchone()
            took = ok and con.execute("UPDATE books SET copies_available = copies_available - 1 "
                                      "WHERE book_id = :book_id AND copies_available > 0", req).rowcount
            if not took:
                raise HTTPException(409, "條件已改變，不能借出")
            cur = con.execute("INSERT INTO borrow_records (member_id, book_id, borrow_date, due_date, status) "
                              "VALUES (?, ?, ?, ?, 'borrowed')", (req["member_id"], req["book_id"], today.isoformat(),
                                                                  (today + timedelta(days=LOAN_DAYS)).isoformat()))
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
    DEMO_LOANS.write_text(json.dumps(demo_loans() + [cur.lastrowid]), encoding="utf-8")
    return {"borrow_id": cur.lastrowid, **req, "due_date": (today + timedelta(days=LOAN_DAYS)).isoformat()}


@router.post("/reset")
def reset():
    """清空待核准單，並撤銷這支服務核准過、還沒還的借書：刪掉借閱紀錄、庫存加回去。"""
    PENDING.clear()
    undone = []
    with closing(sqlite3.connect(library.DB, isolation_level=None)) as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            for bid in demo_loans():
                row = con.execute("SELECT book_id FROM borrow_records WHERE borrow_id = ? AND return_date IS NULL",
                                  (bid,)).fetchone()
                if row:
                    con.execute("DELETE FROM borrow_records WHERE borrow_id = ?", (bid,))
                    con.execute("UPDATE books SET copies_available = copies_available + 1 WHERE book_id = ?", row)
                    undone.append(bid)
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
    DEMO_LOANS.unlink(missing_ok=True)
    return {"status": f"已撤銷 {len(undone)} 筆示範借書", "borrow_ids": undone}
