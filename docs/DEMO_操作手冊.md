# AI Agent 課程 Demo｜操作手冊

這份手冊供講師照著操作。架構與程式分工另見《Demo 程式架構說明》。本課的三個 Demo 都在同一台電腦執行；`C:\SQLite.db` 是原始資料，借書示範只修改練習複本。

| Demo | 要讓學員記住 |
|---|---|
| 1：Agent Loop | 模型提出工具呼叫，程式驗證後才查 API |
| 2：MCP | AI Host 用 MCP 找到工具；MCP 子程序把呼叫轉給既有 API |
| 3：櫃台流程 | 規則先分流與查詢，館員核准後才寫入練習資料 |

## 先把「真的 AI」和「模擬」說清楚

![圖 1　五種示範模式：只有 Agent live 與 Claude Desktop 真的使用模型選工具](圖/手冊_角色對照.svg)

| 示範 | 誰決定工具或路徑 | 模型？ | 真正查資料？ |
|---|---|---|---|
| `agent.py` 預設 | `run_mock()` 寫死先找書、再查庫存 | 無 | 有，打 `:8010` |
| `agent.py --live` | 真正的模型 | 有，會產生費用 | 有，打 `:8010` |
| `mcp_probe.py` | 固定測試腳本 | 無 | 有，經 MCP 打 `:8010` |
| Claude Desktop + `library-lab` | Claude | 有 | 有，經 MCP 打 `:8010` |
| `workflow.py`／櫃台 MCP 畫面 | 關鍵字規則 | **無** | 有，經 MCP 打 `:8011` 的複本 |

櫃台的「人工操作」另有一層 CSS 游標與逐字輸入動畫；它的查詢是真的，但沒有真正移動滑鼠，也沒有使用 MCP。櫃台 MCP 模式的格子亮燈是**查詢完成後重播 trace**，不是 AI 正在填表單。

圖中的「腳本式 MCP Client」是指**選哪個工具由程式寫死**；它仍真的用 MCP 協定和 `mcp_server.py` 溝通，再由後者呼叫 HTTP API。



## 0. 課前準備與啟動

### 先確認三件事

1. `C:\SQLite.db` 存在。Demo 1、2 會唯讀查它；Demo 3 啟動時會複製它。
2. 專案內的 `.venv\Scripts\python.exe` 可用。若換了電腦，先依 README 重建環境。
3. 預設三個 Demo **不需要模型金鑰**。只有 `agent.py --live`、Claude Desktop 這兩段才需要可用的模型；通用 SQLite MCP 對照步驟另需 `uvx`。

![圖 2　先開終端機 A 的兩個服務；再從終端機 B、Claude 或瀏覽器進入](圖/圖7_啟動與程序.svg)

**終端機 A：開服務，整堂課保持開啟。**

```powershell
cd "$env:USERPROFILE\Downloads\AI_agent_course"
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe library_demo\lab.py serve
```

看到以下訊息才繼續：

```text
READY: http://127.0.0.1:8011/ (API: :8010/docs, :8011/docs)
```

`lab.py serve` 啟動兩個**常駐 HTTP 服務**：`:8010` 的唯讀圖書館 API 與 `:8011` 的櫃台流程。它不會先啟動 `mcp_server.py`；需要 MCP 的用戶端稍後才會各自啟動它。

**終端機 B：執行個別示範。**

```powershell
cd "$env:USERPROFILE\Downloads\AI_agent_course"
$env:PYTHONUTF8='1'
```

終端機 B 的指令會執行完就回到提示字元。瀏覽器使用 `http://127.0.0.1:8010/docs` 或 `http://127.0.0.1:8011/`。如果只想快速跑完固定腳本，可在終端機 B 執行 `.\.venv\Scripts\python.exe library_demo\lab.py demo all`。

> **資料隔離：** `:8010` 查 `C:\SQLite.db`；`:8011` 查 `library_demo\data\library_lab.db`。後者每次啟動或執行 `POST /reset` 都還原。兩個網址都只監聽本機 `127.0.0.1`。



## 1. Demo 1：API 與 Agent Loop

### 1-1 人先手動查一次

開 `http://127.0.0.1:8010/docs`。每個端點先按 **Try it out**，填完按 **Execute**。

| 呼叫 | 輸入 | 預期 |
|---|---|---|
| `GET /books` | keyword = `Python` | 兩本書，書號 2 和 23 |
| `GET /books/{book_id}/availability` | book_id = `23` | 可借 3 本，位置 A4-45 |
| 同一支庫存 API | book_id = `999` | 404，`Book not found` |

**講：** 這是一般後端 API，尚未使用 AI。資料庫不認得「《Python 程式設計：入門》還有幾本」這句話；要先找到書號，再查庫存。

### 1-2 跑固定腳本，認識迴圈形狀

終端機 B：

```powershell
.\.venv\Scripts\python.exe library_demo\agent.py
```

預期會看到 `[MOCK]`、`[TOOL 1] search_books`、`[TOOL 2] get_availability`、`[FINAL]`。第 1 次查到書號 23，第 2 次拿 23 查到可借 3 本與位置 A4-45。

**講：** 這裡兩次查詢都真的打到 `:8010`，但工具順序、問題與最後一句回答寫死在 `run_mock()`，沒有問模型。它示範的是「取得結果，再用結果決定下一步」的 Agent Loop 結構。

### 1-3 選做：讓真正的模型決定工具

先在課程資料夾的 `.env` 填好一家的金鑰。欄位範例在 `.env.example`；Claude 用 `ANTHROPIC_API_KEY`，OpenAI 用 `OPENAI_API_KEY`，Gemini 用 `GEMINI_API_KEY`，自架服務需 `CUSTOM_BASE_URL` 與 `CUSTOM_MODEL`。填了多家時，用 `LLM_PROVIDER` 或 `--provider` 指定。

```powershell
.\.venv\Scripts\python.exe library_demo\agent.py --live "資料工程入門還有幾本？"
```

第一行 `[LIVE]` 會顯示本次選到的提供者與模型；後續 `[TOOL]` 由模型提出，`[FINAL]` 應與查詢結果一致。這一步會呼叫外部模型並產生費用。程式只讀專案的 `.env`，不讀其他專案的金鑰。

**講：** 模型看到 `library.py` 的 `SPECS` 提供的工具說明與參數格式；`agent.py` 收到呼叫後，交給 `api_client.py` 驗證並打 HTTP API。模型沒有資料庫連線，也不自己執行 SQL。換模型時，`llm.py` 轉換各家的訊息格式，Agent Loop 不需改。

> 上課前請先用自己的金鑰測試要示範的提供者與模型。原專案紀錄 Claude 曾實測；其他提供者先前只用假的模型服務測過。



## 2. Demo 2：MCP 與 AI Host

### 2-1 先用固定腳本檢查 MCP

終端機 B：

```powershell
.\.venv\Scripts\python.exe library_demo\mcp_probe.py
```

`mcp_probe.py` 是**沒有模型的 MCP Client**。它啟動本機 `mcp_server.py` 子程序，先送 `tools/list`，再送固定的 `tools/call`。`s.list_tools()` 和 `call(s, ...)` 都是在呼叫 MCP Session；`mcp_probe.py` 本身沒有發 HTTP 到 `api_server.py`。會列出四個工具並查到真實資料：

這裡的 `stdio` 是兩個程序間的 stdin／stdout **管線**：`mcp_probe.py` 寫入子程序的 stdin，從它的 stdout 讀回 MCP 回應。PowerShell 只顯示 `mcp_probe.py` 的 `print(...)`，不是 MCP 訊息的傳送通道。

| MCP 工具 | 回傳內容 |
|---|---|
| `search_books` | 依書名或作者找書號 |
| `get_availability` | 可借本數與位置 |
| `get_member_loans` | 未還的書、到期日與罰款；不含姓名、電話 |
| `check_borrow` | 是否符合借閱條件；不寫入 |

```text
mcp_probe.py ─MCP / stdio→ mcp_server.py
mcp_server.py ─api_client.call_api() / HTTP→ api_server.py (:8010)
api_server.py ─dispatch()→ library.py ─唯讀→ C:\SQLite.db
```

**講：** MCP Server 是 Claude 或測試程式在**本機啟動的工具子程序**。它自己不開資料庫、不開 `:8010`，只把 MCP 呼叫轉給現有 API。終端機 A 必須保持開啟。

### 2-2 對照通用 SQLite MCP（選做）

這一步需要 `uvx`；程式會先複製一份資料庫到暫存目錄，所有 SQL 都在複本上跑。

```powershell
.\.venv\Scripts\python.exe library_demo\mcp_probe.py --generic
```

預期 `read_query` 能讀到會員姓名、Email、電話，`write_query` 能把複本的 36 筆罰款改成 0。這個測試使用**另一個** `mcp-server-sqlite`，與本專案的四個工具不同，且不改 `C:\SQLite.db`。

**講：** MCP 協定本身不決定權限；能做什麼由 Server 提供的工具決定。通用 SQL 工具適合在自己的測試資料上探索。圖書館版只提供明確的查詢能力。

### 2-3 用櫃台網頁展示「人工操作」和「MCP」

開 `http://127.0.0.1:8011/`，按 **1 播放：人工操作**，再按 **2 播放：改用 MCP**。

| 看到的畫面 | 真正發生的事 | 對學員要說明 |
|---|---|---|
| 游標移動、逐字輸入 | 網頁 CSS 與 JavaScript 動畫；查詢按鈕透過 `/ui/call` 直接查複本 | 不是控制真滑鼠；不經 MCP |
| 格子依序亮綠框 | `/webhook` 已經依規則透過 MCP 查完複本；網頁才慢慢重播 `trace` | 沒有模型，也沒有 AI 在填表 |
| 「館員核准」 | 網頁呼叫 `/approve`，庫存從 3 變 2 | 寫入只在核准之後發生 |

**講：** 兩種畫面的查詢都是真的。差別在人工模式經網頁按鈕直接查，MCP 模式透過工具協定查；畫面上的亮燈只是讓看不見的呼叫變得可見。



### 2-4 選做：讓 Claude Desktop 真正選工具

這一步才由 Claude 扮演 AI Agent。`mcp_server.py` 仍是本機工具子程序，並非 Claude 模型本身。

1. 備份 `%APPDATA%\Claude\claude_desktop_config.json`。在 Claude Desktop 的設定中找到開發人員／MCP 設定，打開這個檔案。
2. 在 `"mcpServers"` 物件內加入下列項目；依現有 JSON 項目處理逗號。換電腦時把兩個絕對路徑改成該電腦的位置，JSON 裡的反斜線需寫成兩個。

```json
"library-lab": {
  "command": "C:\\Users\\joseph\\Downloads\\AI_agent_course\\.venv\\Scripts\\python.exe",
  "args": ["C:\\Users\\joseph\\Downloads\\AI_agent_course\\library_demo\\mcp_server.py"]
}
```

3. 完全結束 Claude Desktop，再重新開啟。只關視窗可能讓背景程序仍在執行。
4. 確認終端機 A 顯示 `READY`；在 Claude 的 MCP 設定確認 `library-lab` 已啟動。
5. 在 Claude 問：「**用 library-lab 查 Python 的書，哪一本可以借、放在哪裡？**」或「**用 library-lab 查會員 6 有哪些書逾期，罰款共多少？**」。第二題的原始資料答案是 2 本、540 元。

若使用 Claude Code，也可在 PowerShell 設定後開新對話：

```powershell
claude mcp add library-lab --scope user -- "C:\Users\joseph\Downloads\AI_agent_course\.venv\Scripts\python.exe" "C:\Users\joseph\Downloads\AI_agent_course\library_demo\mcp_server.py"
```

**講：** Claude 主持對話並挑工具；它啟動的 `mcp_server.py` 透過 HTTP 查 `:8010`。把 Claude 和終端機 A 並排，呼叫工具時終端機 A 會出現對應的 `GET`。若櫃台頁面開著，也會從 `activity.jsonl` 顯示外部 MCP 呼叫；但 Claude 查的是**原始資料**，不是櫃台借書的複本。

> 原專案記錄 2026-12-17 在 Claude Desktop 的 Code 分頁測過；其他介面請在授課前確認。若 Claude 回「連不上 API」，先查終端機 A；MCP 子程序不會替你啟動 HTTP 服務。

### 2-5 用一句話說清 `agent.py` 與 MCP

`agent.py --live` 自己主持對話，也自己透過 `api_client.py` 呼叫工具。Claude Desktop 已有對話迴圈，需要的是一個它會說話的 MCP 工具子程序。兩者最後都查同一套 `:8010` API。MCP 的 `tools/list` 是向 **MCP Server** 問工具清單，不是向 REST API 問。



## 3. Demo 3：規則分流與借書核准

### 3-1 先跑十種情況

終端機 B：

```powershell
.\.venv\Scripts\python.exe library_demo\demo_workflow.py
```

最後出現 `PASS` 代表十種路徑、核准前後庫存與重複核准檢查都通過。可挑以下幾個講：

| 讀者訊息 | 預期路徑 | 重點 |
|---|---|---|
| 會員 6：「罰款多少？」 | `auto_answer`，540 元 | 查自己的未還紀錄 |
| 會員 6：「會員 5 借了哪些書？」 | `refused` | 不能查別人的借閱 |
| 會員 6：「我想借書號 23」 | `refused` | 有 2 本逾期未還 |
| 會員 1：「我想借《微服務：攻略》」 | `need_info` | 同名書先反問書號 |
| 會員 6：「罰款可以減免嗎？」 | `human_review` | 牽涉金額，交館員 |

**講：** `workflow.py` 用關鍵字判斷意圖，沒有呼叫模型。它已是 `:8011` 的 HTTP 服務；處理 `/webhook` 時也當 MCP Client，啟動 `mcp_server.py`，由子程序以 HTTP **連回同一個 `:8011`** 的查詢路由，最後讀練習複本。這一圈是為課堂展示 MCP；若只需實作查詢，`workflow.py` 可直接呼叫 `library.dispatch()`。這個 Demo 的重點是流程與寫入邊界。

### 3-2 現場申請、核准、重查

開 `http://127.0.0.1:8011/docs`，依序操作：

1. **申請：** 在 `POST /webhook` 送 `{"member_id":1,"message":"我想借書號 23"}`。預期 `route = pending_approval`；複製回應中的 `request_id`。
2. **核准前重查：** 再送 `{"member_id":1,"message":"書號 23 還有幾本"}`。仍是 3 本。
3. **館員核准：** 用 `POST /approve/{request_id}` 送出剛才的編號。回應有借閱編號與到期日。
4. **核准後重查：** 重複第 2 步，變成 2 本。
5. **防止重複：** 同一個 `request_id` 再核准，回 404。
6. **還原：** 用 `POST /reset`，庫存回到 3 本。

![圖 3　符合資格只產生待核准申請；核准時再檢查並寫入練習複本](圖/圖6_借書核准.svg)

**講：** 查詢與借閱資格檢查都不扣庫存。核准後的程式會在交易中重新檢查會員與庫存，再扣 1 本並新增借閱紀錄。寫入只發生在 `library_lab.db`，原始的 `C:\SQLite.db` 不變。

**務必說明限制：** 教材假設通路已知道會員是誰，但 `member_id` 實際由呼叫方填；`/approve` 也沒有驗證館員身分。正式系統要加入身分驗證與授權，不能直接公開這個示範端點。

### 3-3 讓學員試規則的邊界

改用自己的說法，例如「這個月有什麼新書？」。如果沒有關鍵字規則，結果是 `human_review`。**講：** 換模型判斷意圖可以理解更多說法，但後端的參數檢查、資料授權與核准流程仍需保留。



## 4. 技術補充：工具參數怎麼擋錯

`library.py` 的 `SPECS` 每項包含說明、參數格式和查詢函式。以 `get_availability` 為例：

```python
class BookArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    book_id: int = Field(gt=0)
```

| 模型或用戶端送來的參數 | 結果 |
|---|---|
| `{"book_id":23}` | 通過，去查資料庫 |
| `{"book_id":-1}` | 擋下，書號須大於 0 |
| `{"book_id":"23"}` | 擋下，字串不是整數 |
| `{"book_id":999}` | 格式通過；查詢後才知道沒有此書 |

`strict=True` 不替使用者自動轉型；`extra="forbid"` 擋多餘欄位。參數格式由 Pydantic 檢查；書是否存在要查資料庫；能否看別人的借閱資料是另一層授權問題。Demo 3 在 `workflow.py` 檢查「本人」，而 Demo 1、2 的直接借閱查詢尚未把會員身分綁到登入者。

### 櫃台畫面實作補充

`ui.html` 是 HTML、CSS、JavaScript；`workflow.py` 是 FastAPI。人工模式逐字填值並呼叫 `/ui/call`；MCP 模式先收到 `/webhook` 的完整 `trace`，再以約 0.7 秒的間隔逐格顯示。外部 Claude 呼叫 MCP 時，`mcp_server.py` 會把活動寫到 `library_demo\data\activity.jsonl`，網頁輪詢 `/activity` 後顯示。網頁上的亮燈不表示查詢那一刻才發生。

### 給學員的延伸作業

- **逾期催還：** 從逾期未還資料產生提醒信草稿，由館員檢查後才寄出。
- **資料檢查：** 書號 3、16 各只有 1 本館藏，卻各有 2 筆未還紀錄。找出並提出修正建議，讓人決定是否修改。

## 5. 改程式後，怎麼重新啟動

| 改動 | 需要做的事 |
|---|---|
| `library.py`、`api_server.py`、`workflow.py`、`mcp_probe.py` | 到終端機 A 按 **Ctrl+C** 停止，再執行 `lab.py serve` |
| `mcp_server.py`、`api_client.py` 或 MCP 工具清單 | `mcp_probe.py` 下次執行會用新程式；Claude Desktop 要完全結束再開 |
| `agent.py`、`llm.py`、`.env` | 下次執行 `agent.py` 會讀新內容 |
| `ui.html` | 重新整理瀏覽器頁面 |

只再執行一次 `lab.py serve`，若看到「已經在執行」，代表舊的服務仍在跑，沒有載入新程式。重啟 `:8011` 時會重新複製練習資料，先前核准借出的紀錄會消失。

## 6. 出問題時

| 狀況 | 檢查 |
|---|---|
| 「請先在另一個終端機執行 lab.py serve」或「連不上 API」 | 終端機 A 是否顯示 `READY`；`:8010`、`:8011` 是否可開 |
| Claude 看不到 `library-lab` | 設定檔 JSON 逗號與反斜線、路徑是否正確；完全結束 Claude 再開 |
| Claude 用了其他 SQLite 工具 | 問題明說「用 library-lab」；必要時先停用其他 SQLite MCP |
| 改程式後結果未變 | 依上一節重新啟動相應程序 |
| `--live` 說金鑰或模型錯誤 | 檢查 `.env` 的金鑰、`_MODEL`、`LLM_PROVIDER` |
| Git Bash 顯示 Python 指令找不到 | 這份手冊的 `.\...` 指令是 PowerShell 語法，改用 PowerShell |
| 中文亂碼 | 在終端機先設 `$env:PYTHONUTF8='1'` |
| `--generic` 找不到 `uvx` | 安裝並確認 uv 可在 PowerShell 使用；此步可略過 |
| 庫存數字與手冊不同 | 在 `:8011/docs` 執行 `POST /reset`；Claude 用 `:8010`，本來就不會看到複本借出的書 |
| port 8010 或 8011 被占用 | 用 `Get-NetTCPConnection -LocalPort 8010 -State Listen` 查程序；確認後再處理 |

罰款是原始資料庫快照的數字，算到 2025-08-18，不會隨今天日期增加。
