"""Demo 1：Agent Loop，透過 REST API 讀 SQLite。預設 mock，加 --live 才呼叫模型。"""
import argparse

from api_client import PATHS, call_api
from library import SPECS
from llm import LLMError, PROVIDERS, connect

SYSTEM = "你是圖書館查詢助理。必須用工具取得資料，不要捏造。以繁體中文回答。"
QUESTION = "《Python 程式設計：入門》還有幾本可以借？放在哪裡？"


def tool_schema(model):
    """只留各家都支援的欄位。數字範圍、字數上限由 call_api 檢查。"""
    s = model.model_json_schema()
    return {"type": "object", "required": s["required"],
            "properties": {k: {"type": v["type"]} for k, v in s["properties"].items()}}


TOOLS = [(n, SPECS[n][0], tool_schema(SPECS[n][1])) for n in PATHS]


def run_live(question, provider=None):
    name, llm = connect(SYSTEM, question, TOOLS, provider)
    print(f"[LIVE] {name}：{question}")
    for step in range(6):  # 煞車：最多 6 輪
        text, calls = llm.ask()
        if not calls:
            print("[FINAL]", text)
            return
        results = []
        for call_id, tool, args in calls:
            result = call_api(tool, args)
            print(f"[TOOL {step + 1}]", tool, args, "=>", result)
            results.append((call_id, result))
        llm.add_results(results)
    raise LLMError("超過 6 輪，停止")


def run_mock():
    print("[MOCK]", QUESTION)
    found = call_api("search_books", {"keyword": "Python 程式設計：入門"})
    print("[TOOL 1] search_books =>", found)
    if not found.get("books"):
        raise SystemExit(found.get("error", "找不到這本書"))
    book = call_api("get_availability", {"book_id": found["books"][0]["book_id"]})
    print("[TOOL 2] get_availability =>", book)
    print(f"[FINAL] 《{book['title']}》可借 {book['copies_available']} 本，位置 {book['location']}。")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true", help="呼叫真的模型，會產生費用")
    p.add_argument("--provider", choices=PROVIDERS, help="臨時換一家，不改 .env")
    p.add_argument("question", nargs="?", default=QUESTION)
    a = p.parse_args()
    if not a.live:
        run_mock()
    else:
        try:
            run_live(a.question, a.provider)
        except LLMError as e:
            raise SystemExit(str(e))
