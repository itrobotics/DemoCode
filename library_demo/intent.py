"""Demo 3 的第一步：把讀者的一句話拆成固定格式的 Intent。

兩種做法，輸出一樣：
  parse_rules(q) → 寫死的關鍵字與正規表示式，不花錢，換個說法就可能失效
  parse_llm(q)   → 交給 llm.py 的模型，用一個工具 report_intent 回報結果，會產生費用

意圖 rules（問規定）：問借期、續借、罰款算法、開館時間這類規章，workflow.py 會用 search_rules 查規章原文。

模型只負責「讀懂這句話」。身分核對、查資料、能不能借、館員核准，仍由 workflow.py 的程式決定。
"""
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from llm import LLMError, connect


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: Literal["borrow", "stock", "my_loans", "rules", "risk", "other"]
    claimed_member_id: Optional[int] = Field(None, gt=0)  # 讀者自稱的會員編號
    other_member_id: Optional[int] = Field(None, gt=0)  # 想查別人的會員編號
    title: str = Field("", max_length=80)  # 書名或關鍵字
    book_id: Optional[int] = Field(None, gt=0)


# ---- 規則 ----
RISK = ("減免", "免罰", "申訴", "遺失", "弄丟", "賠償", "復權", "刪除", "修改")
BORROW = ("要借", "想借", "幫我借")
RULES = ("規定", "規則", "規章", "怎麼算", "怎麼辦", "續借", "借期", "借多久", "可以借幾本", "最多借",
         "開館", "閉館", "開門", "關門", "幾點", "假日", "會員等級", "金卡", "學生會員", "一般會員", "年費",
         "預約", "自修室", "影印", "列印", "飲食", "吃東西", "還書箱", "繳款", "停權", "掛失", "破損", "弄濕")
MINE = ("我借", "我的借閱", "逾期", "罰款", "到期")
STOCK = ("幾本", "可以借", "在哪", "哪裡", "有沒有", "還有")
SELF = re.compile(r"我是\s*(?:會員)?\s*(\d+)\s*號?")
OTHER = re.compile(r"會員\s*(\d+)")
BOOK_ID = re.compile(r"(?:書號|編號)\s*(\d+)")
TITLE = re.compile(r"《(.+?)》")
WANT = re.compile(r"(?:借|找|查)\s*([^，,。？?！!\s]{2,})")  # 「我要借資料結構：解析」→ 資料結構：解析


def parse_rules(q):
    claim = SELF.search(q)
    other = OTHER.search(q)
    book = BOOK_ID.search(q)
    title = TITLE.search(q)
    want = None if title or book else WANT.search(q)
    if any(x in q for x in RISK):
        kind = "risk"
    elif any(x in q for x in BORROW):
        kind = "borrow"
    elif any(x in q for x in RULES) and not re.search(r"我(?:借|的)", q):  # 「我的罰款多少」是查自己，「罰款怎麼算」是問規定
        kind = "rules"
    elif any(x in q for x in MINE):
        kind = "my_loans"
    elif any(x in q for x in STOCK):
        kind = "stock"
    else:
        kind = "other"
    return Intent(intent=kind,
                  claimed_member_id=int(claim.group(1)) if claim else None,
                  other_member_id=int(other.group(1)) if other and not claim else None,
                  title=title.group(1)[:80] if title else
                  want.group(1)[:80] if want and kind in ("borrow", "stock") else "",
                  book_id=int(book.group(1)) if book else None)


# ---- 模型 ----
SYSTEM = """你是圖書館櫃台的訊息解析器。讀者會說一句話，你只做一件事：呼叫 report_intent 回報解析結果，不要回答讀者。
intent 只能選一個：
- borrow：想借書
- stock：問某本書還有幾本、在哪裡、能不能借（還沒說要借）
- my_loans：問自己借了什麼、有沒有逾期、罰款多少
- rules：問圖書館的規定，例如借期多久、續借幾次、罰款怎麼算、幾點開館、會員等級差在哪、自修室與影印
- risk：牽涉金額或資料異動，例如減免罰款、申訴、遺失賠償、修改或刪除資料
- other：以上都不是
claimed_member_id：讀者自稱是幾號會員（例如「我是5號」→5），沒說就留空。
other_member_id：讀者想查「別人」的會員編號，查自己就留空。
title：讀者提到的書名或關鍵字，照原文抄，不要翻譯或補字；沒提到就空字串。
book_id：讀者明確說了書號才填。"""

TOOL = ("report_intent", "回報這句話的解析結果。", {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["borrow", "stock", "my_loans", "rules", "risk", "other"]},
        "claimed_member_id": {"type": ["integer", "null"]},
        "other_member_id": {"type": ["integer", "null"]},
        "title": {"type": "string"},
        "book_id": {"type": ["integer", "null"]},
    },
    "required": ["intent", "title"],
    "additionalProperties": False,
})


def parse_llm(q):
    """回傳 (Intent, 模型名稱)。模型出錯或格式不對時丟 LLMError。"""
    name, llm = connect(SYSTEM, [TOOL])
    llm.add_question(q)
    _, calls = llm.ask()
    args = next((a for _, n, a in calls if n == "report_intent"), None)
    if args is None:
        raise LLMError(f"{name} 沒有呼叫 report_intent")
    try:
        return Intent.model_validate(args), name
    except ValidationError:
        raise LLMError(f"{name} 回報的格式不對：{str(args)[:200]}") from None
