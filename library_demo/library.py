"""唯一的出口：所有對 SQLite 的讀取都在這裡。API 和 MCP 都只呼叫 dispatch()。規章文件的檢索在 rag.py。

查詢一律以唯讀開啟，SQL 寫死、參數用 ? 帶入，模型碰不到 SQL。唯一的寫入在 workflow.py 的 /approve。
"""
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from rag import search_rules

# 順序：環境變數 LIBRARY_DB → C:\Users\Public\library\SQLite.db。
# C:\ 根目錄一般權限寫不進去，Demo 3 核准借書要寫入，所以放在 Public。
# 第一次執行還沒有這個檔時，從專案附的 SQLite.db 複製一份過去。
# Windows 放公用資料夾（Claude Desktop 的 sqlite MCP 也指這裡）；Linux／Codespaces 放 library_demo/data/（不進 git）
DEFAULT_DB = (Path(r"C:\Users\Public\library\SQLite.db") if os.name == "nt"
              else Path(__file__).resolve().parent / "data" / "SQLite.db")
DB = os.getenv("LIBRARY_DB") or str(DEFAULT_DB)
if not os.getenv("LIBRARY_DB") and not DEFAULT_DB.exists():
    DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).resolve().parent.parent / "SQLite.db", DEFAULT_DB)
# 資料庫是 2025-08-18 產生的快照，罰款金額也算到那一天為止
FINES_AS_OF = "2025-08-18"


def query(sql, params=()):
    uri = Path(DB).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, params)]


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    keyword: str = Field(max_length=80)


class RulesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=1, max_length=200)


class BookArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    book_id: int = Field(gt=0)


class MemberArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    member_id: int = Field(gt=0)


class CheckArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    member_id: int = Field(gt=0)
    book_id: int = Field(gt=0)


def search_books(keyword):
    # instr 是單純的文字比對，使用者輸入 % 或 _ 也不會變成萬用字元
    return {"books": query(
        "SELECT book_id, title, author FROM books "
        "WHERE instr(lower(title), lower(?)) > 0 OR instr(lower(author), lower(?)) > 0 "
        "ORDER BY book_id", (keyword, keyword))}


def get_availability(book_id):
    rows = query("SELECT book_id, title, copies_total, copies_available, location "
                 "FROM books WHERE book_id = ?", (book_id,))
    return rows[0] if rows else {"error": "Book not found"}


def get_member_loans(member_id):
    # 只回借閱資料，不回姓名、Email、電話、地址
    member = query("SELECT member_id, status, tier FROM members WHERE member_id = ?", (member_id,))
    if not member:
        return {"error": "Member not found"}
    loans = query(
        "SELECT r.borrow_id, b.book_id, b.title, r.due_date, r.status, r.fine_amount "
        "FROM borrow_records r JOIN books b USING (book_id) "
        "WHERE r.member_id = ? AND r.return_date IS NULL ORDER BY r.due_date", (member_id,))
    return {**member[0], "loans": loans, "total_fine": sum(x["fine_amount"] for x in loans),
            "fines_as_of": FINES_AS_OF}


def check_borrow(member_id, book_id):
    """只判斷能不能借，不寫入任何資料。"""
    member = get_member_loans(member_id)
    book = get_availability(book_id)
    for x in (member, book):
        if "error" in x:
            return x
    reasons = []
    if member["status"] != "active":
        reasons.append("會員目前停權")
    overdue = [x for x in member["loans"] if x["status"] == "overdue"]
    if overdue:
        reasons.append(f"有 {len(overdue)} 本逾期未還")
    if any(x["book_id"] == book_id for x in member["loans"]):
        reasons.append("這本書已經在借")
    if book["copies_available"] < 1:
        reasons.append("目前沒有可借的館藏")
    return {"allowed": not reasons, "reasons": reasons, "book_id": book_id, "title": book["title"]}


# ---- 給館員看的明細：不是 MCP 工具，AI 拿不到這些個人資料 ----
def member_profile(member_id):
    """會員完整資料＋未還借閱（含書名、作者、借出日）。只給櫃台畫面顯示。"""
    rows = query("SELECT member_id, name, email, phone, address, joined_date, status, tier "
                 "FROM members WHERE member_id = ?", (member_id,))
    if not rows:
        return None
    loans = query(
        "SELECT r.borrow_id, b.book_id, b.title, b.author, r.borrow_date, r.due_date, r.status, r.fine_amount "
        "FROM borrow_records r JOIN books b USING (book_id) "
        "WHERE r.member_id = ? AND r.return_date IS NULL ORDER BY r.due_date", (member_id,))
    return {**rows[0], "loans": loans, "total_fine": sum(x["fine_amount"] for x in loans), "fines_as_of": FINES_AS_OF}


def book_details(book_ids):
    """書號 → 書名、作者、出版社、庫存、位置。只給櫃台畫面顯示。"""
    if not book_ids:
        return []
    marks = ",".join("?" * len(book_ids))
    return query(f"SELECT book_id, title, author, publisher, category, copies_total, copies_available, location "
                 f"FROM books WHERE book_id IN ({marks}) ORDER BY book_id", tuple(book_ids))


# 工具清單：名稱 → (說明, 參數格式, 函式)。不在這裡的一律拒絕
SPECS = {
    "search_books": ("依書名或作者關鍵字找書，回傳書號。不含可借本數。", SearchArgs, search_books),
    "get_availability": ("依書號查可借本數與館藏位置。", BookArgs, get_availability),
    "get_member_loans": ("依會員編號查未還的書、到期日與罰款。", MemberArgs, get_member_loans),
    "check_borrow": ("檢查會員能不能借某本書，只檢查不寫入。", CheckArgs, check_borrow),
    "search_rules": ("查圖書館規章：借期、續借、罰款算法、遺失賠償、開館時間、空間設備、會員等級。"
                     "query 用規章會寫的詞，例如「逾期 罰款」。回傳最相關的段落與出處；"
                     "只根據段落回答並註明 source，段落裡沒有答案就說查不到。", RulesArgs, search_rules),
}


def dispatch(name, args):
    if name not in SPECS:
        return {"error": "Unknown tool"}
    _, schema, func = SPECS[name]
    try:
        return func(**schema.model_validate(args).model_dump())
    except ValidationError:
        return {"error": "Invalid arguments"}
    except sqlite3.Error as e:
        return {"error": f"Database error: {type(e).__name__}"}
