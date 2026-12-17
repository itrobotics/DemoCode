r"""Demo 3：圖書館櫃台助理，掛在 api_server.py 的 :8010 上。

讀取走 MCP；借書要館員核准才寫入資料庫，寫入後的查詢馬上讀得到。
"""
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
from mcp_probe import call, session_scope

ROOT = Path(__file__).parent
ACTIVITY = ROOT / "data" / "activity.jsonl"
DEMO_LOANS = ROOT / "data" / "demo_loans.json"  # 這支服務核准過的借閱編號，「清空重來」時撤銷
LOAN_DAYS = 14  # 原始資料的借期都是 14 天
PENDING = {}

RISK = ("減免", "免罰", "申訴", "遺失", "弄丟", "賠償", "復權", "刪除", "修改")
BORROW = ("要借", "想借", "幫我借")
MINE = ("我借", "我的借閱", "逾期", "罰款", "到期")
STOCK = ("幾本", "可以借", "在哪", "哪裡", "有沒有", "還有")
SELF = re.compile(r"我是\s*(?:會員)?\s*(\d+)\s*號?")  # 讀者自稱的會員編號
WANT = re.compile(r"(?:借|找|查)\s*([^，,。？?！!\s]{2,})")  # 「我要借資料結構：解析」→ 資料結構：解析


def demo_loans():
    return json.loads(DEMO_LOANS.read_text(encoding="utf-8")) if DEMO_LOANS.exists() else []


router = APIRouter()
ACTIVITY.parent.mkdir(parents=True, exist_ok=True)
ACTIVITY.unlink(missing_ok=True)  # 服務啟動時清掉上一次的畫面活動紀錄


class Event(BaseModel):
    # member_id 代表「通路已經登入驗證過的人」，不是從訊息文字猜的
    member_id: int = Field(gt=0)
    message: str = Field(min_length=1, max_length=1000)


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

    def reply(route, answer, **extra):
        # 館員看的明細：會員完整資料、未還借閱、這次查到的書（不經過 MCP，AI 拿不到）
        books = set(picked) | {x["result"]["book_id"] for x in trace if "book_id" in x["result"]}
        detail = {"member": library.member_profile(me), "books": library.book_details(sorted(books))}
        return {"route": route, "answer": answer, **extra, "detail": detail, "trace": trace}

    claim = SELF.search(q)
    if claim and int(claim.group(1)) != me:
        return reply("need_info", f"讀者說自己是 {claim.group(1)} 號，但刷卡的是 {me} 號。請用本人的會員卡辦理。",
                     reason="AuthN：自稱的身分和刷卡不符")
    if any(x in q for x in RISK):
        return reply("human_review", "已轉館員處理。", reason="牽涉金額、權益或資料異動")
    other = re.search(r"會員\s*(\d+)", q)
    if other and int(other.group(1)) != me:
        return reply("refused", "只能查詢自己的借閱資料。", reason="AuthZ：不是本人")

    async with session_scope(source="workflow") as s:
        async def tool(name, args):
            result = await call(s, name, args)
            trace.append({"tool": name, "args": args, "result": result})
            return result

        mine = await tool("get_member_loans", {"member_id": me})
        if "error" in mine:
            return reply("refused", "查無此會員。", reason=mine["error"])

        wants_borrow = any(x in q for x in BORROW)
        if not wants_borrow and any(x in q for x in MINE):
            if not mine["loans"]:
                return reply("auto_answer", "你目前沒有未還的書。")
            items = "；".join(f"《{x['title']}》{x['due_date']} 到期、罰款 {x['fine_amount']:.0f} 元" for x in mine["loans"])
            return reply("auto_answer", f"未還 {len(mine['loans'])} 本：{items}。"
                         f"罰款合計 {mine['total_fine']:.0f} 元（算到 {mine['fines_as_of']}）。")

        if not wants_borrow and not any(x in q for x in STOCK):
            return reply("human_review", "已轉館員處理。", reason="沒有核准的自動路徑")

        # 先用書名號；沒有就取「借／找／查」後面那段當關鍵字；都找不到才取全部書目來比對
        title = re.search(r"《(.+?)》", q)
        want = None if title or re.search(r"(?:書號|編號)\s*\d+", q) else WANT.search(q)
        keyword = title.group(1) if title else want.group(1) if want else ""
        books = (await tool("search_books", {"keyword": keyword}))["books"] if keyword else []
        if not books and not title:
            books = match_books(q, (await tool("search_books", {"keyword": ""}))["books"])
        picked += [b["book_id"] for b in books]
        if not books:
            return reply("need_info", "找不到這本書，請提供書名或書號。")

        if wants_borrow:
            if len(books) > 1:
                options = "、".join(f"書號 {b['book_id']}《{b['title']}》{b['author']}" for b in books)
                return reply("need_info", f"找到 {len(books)} 本，請告訴我書號：{options}")
            check = await tool("check_borrow", {"member_id": me, "book_id": books[0]["book_id"]})
            if not check["allowed"]:
                return reply("refused", f"《{check['title']}》目前不能借：{'、'.join(check['reasons'])}。")
            rid = add_pending(me, check["book_id"])
            return reply("pending_approval", f"《{check['title']}》符合借閱條件，等館員核准。", request_id=rid)

        rows = [await tool("get_availability", {"book_id": b["book_id"]}) for b in books]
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
