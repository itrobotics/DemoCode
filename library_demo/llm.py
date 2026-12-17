"""LLM 轉接器：Agent Loop 不綁特定一家。要用哪家，由 .env 決定。

每個轉接器都提供同樣三個方法：
  add_question(text)   → 把使用者的一句話加進對話
  ask()                → (文字, [(呼叫編號, 工具名稱, 參數), ...])
  add_results(results) → 把 [(呼叫編號, 結果), ...] 加回對話
"""
import json
from pathlib import Path

from dotenv import dotenv_values

ENV = Path(__file__).resolve().parents[1] / ".env"
# 代號: (名稱, 金鑰欄位, 模型欄位, 預設模型, 網址)
PROVIDERS = {
    "claude": ("Claude", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "claude-opus-5-5", "https://api.anthropic.com"),
    "gemini": ("Gemini", "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.5-flash-lite",
               "https://generativelanguage.googleapis.com/v1beta/openai/"),
    "openai": ("OpenAI", "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-6-luna", "https://api.openai.com/v1"),
    "custom": ("自架或其他相容服務", "CUSTOM_API_KEY", "CUSTOM_MODEL", "", ""),  # 網址填 CUSTOM_BASE_URL
}


class LLMError(Exception):
    pass


def explain(e):
    """把兩家 SDK 的錯誤換成看得懂的話。401 不印原文，避免帶出金鑰片段。"""
    code = getattr(e, "status_code", None)
    hint = {401: "金鑰無效，檢查 .env 有沒有貼錯", 403: "這把金鑰沒有權限", 404: "找不到模型或網址，檢查 .env 的模型名稱",
            429: "額度用完或呼叫太頻繁"}.get(code)
    return LLMError(f"模型服務錯誤{f' {code}' if code else ''}：{hint or str(e)[:300]}")


class OpenAIAdapter:
    """OpenAI 的 Chat Completions 格式。Gemini、vLLM、Ollama 也接受。"""

    def __init__(self, key, model, url, system, tools):
        from openai import OpenAI
        self.client = OpenAI(api_key=key, base_url=url, timeout=60, max_retries=0)
        self.messages = [{"role": "system", "content": system}]
        self.args = {"model": model, "tools": [{"type": "function", "function": {
            "name": n, "description": d, "parameters": s}} for n, d, s in tools]}
        if model.startswith("gpt-6"):  # 這一代在 Chat Completions 用工具，必須關掉推理
            self.args["reasoning_effort"] = "none"

    def add_question(self, text):
        self.messages.append({"role": "user", "content": text})

    def ask(self):
        from openai import APIError
        try:
            msg = self.client.chat.completions.create(messages=self.messages, **self.args).choices[0].message
        except APIError as e:
            raise explain(e) from None
        # tool_calls 整包送回，Gemini 附在裡面的簽章才不會掉
        self.messages.append(msg.model_dump(exclude_none=True, include={"role", "content", "tool_calls"}))
        calls = []
        for c in msg.tool_calls or []:
            try:
                args = json.loads(c.function.arguments or "{}")
            except ValueError:
                args = None  # 模型給的不是 JSON，交給 call_api 擋
            calls.append((c.id, c.function.name, args))
        return msg.content or "", calls

    def add_results(self, results):
        self.messages += [{"role": "tool", "tool_call_id": i, "content": json.dumps(r, ensure_ascii=False)}
                          for i, r in results]


class ClaudeAdapter:
    """Anthropic 官方 SDK 的 Messages API。"""

    def __init__(self, key, model, url, system, tools):
        from anthropic import Anthropic
        self.client = Anthropic(api_key=key, base_url=url, timeout=60, max_retries=0)
        self.messages = []
        self.args = {"model": model, "max_tokens": 16000, "system": system,
                     "tools": [{"name": n, "description": d, "input_schema": s} for n, d, s in tools]}

    def add_question(self, text):
        self.messages.append({"role": "user", "content": text})

    def ask(self):
        from anthropic import APIError
        try:
            msg = self.client.messages.create(messages=self.messages, **self.args)
        except APIError as e:
            raise explain(e) from None
        if msg.stop_reason in ("refusal", "max_tokens"):
            raise LLMError(f"Claude 沒有答完：{msg.stop_reason}")
        self.messages.append({"role": "assistant", "content": msg.content})  # 整包送回，含思考區塊
        return ("".join(b.text for b in msg.content if b.type == "text"),
                [(b.id, b.name, b.input) for b in msg.content if b.type == "tool_use"])

    def add_results(self, results):
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": i, "content": json.dumps(r, ensure_ascii=False),
             "is_error": "error" in r} for i, r in results]})


def connect(system, tools, provider=None):
    """依 .env 選一家，回傳 (說明文字, 轉接器)。只讀 .env，不讀系統環境變數，免得用到別的專案的金鑰。"""
    env = {k: (v or "").strip() for k, v in dotenv_values(ENV, encoding="utf-8-sig").items()}
    ready = [p for p, v in PROVIDERS.items() if env.get("CUSTOM_BASE_URL" if p == "custom" else v[1])]
    provider = (provider or env.get("LLM_PROVIDER") or "").lower()
    if not provider:
        if len(ready) != 1:
            raise LLMError("請在 .env 填一家的金鑰" if not ready else
                           f".env 填了 {'、'.join(ready)}，請用 LLM_PROVIDER 或 --provider 指定一家")
        provider = ready[0]
    if provider not in PROVIDERS:
        raise LLMError(f"不認識 {provider}，可用：{'、'.join(PROVIDERS)}")
    name, key_field, model_field, default, url = PROVIDERS[provider]
    if provider not in ready:
        raise LLMError(f"選了 {name}，但 .env 的 {'CUSTOM_BASE_URL' if provider == 'custom' else key_field} 是空的")
    model = env.get(model_field) or default
    if not model:
        raise LLMError(f"請在 .env 填 {model_field}")
    adapter = ClaudeAdapter if provider == "claude" else OpenAIAdapter
    # 自架服務多半不檢查金鑰，但 SDK 不接受空值
    return f"{name} / {model}", adapter(env.get(key_field) or "none", model, url or env["CUSTOM_BASE_URL"],
                                        system, tools)
