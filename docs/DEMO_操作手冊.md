# AI Agent 課程 Demo｜操作手冊

這份手冊供講師照著操作。順序由下往上疊：先有一支查得到資料的 API，再讓程式呼叫它，再讓 AI 呼叫它。每一章只加一小段，前面學過的直接沿用。架構與程式分工另見《Demo 程式架構說明》。

![圖 1　第 1 到 6 章的呼叫路徑：綠色是這一章新增的角色，其餘沿用前一章](圖/手冊_六步疊加.svg)

| 章 | 主角 | 要讓學員記住 | 對應 Demo |
|---|---|---|---|
| 1 | `api_server.py` → `library.py` | 沒有 AI，資料也查得到；SQL 只寫在一個地方 | 共用基礎 |
| 2 | `api_client.py` | 程式送出查詢前，先檢查參數 | 共用基礎 |
| 3 | `agent.py` | 模型提出工具呼叫，程式負責執行 | Demo 1 |
| 4 | `mcp_server.py`、`mcp_probe.py` | 同一組查詢包成 MCP 工具，別的 AI 也能用 | Demo 2 |
| 5 | Claude Desktop | 把 `mcp_probe.py` 換成真的 AI | Demo 2 |
| 6 | `workflow.py` | 規則先分流，館員核准後才寫入 | Demo 3 |
| 7 | `rag.py` | 先找出規章的相關段落，模型再根據段落回答 | Demo 4 |

`lab.py demo 1` 到 `4` 用的是最右欄的 Demo 編號，不是章號。

## 0. 課前準備

1. 資料庫在 `C:\Users\Public\library\SQLite.db`。第一次執行時如果還沒有這個檔，程式會從專案附的 `SQLite.db` 複製過去。第 1 到 5 章只讀它，第 6 章館員核准借書時會寫入。不放 `C:\SQLite.db`，是因為 `C:\` 根目錄一般權限只能讀，寫入會失敗。學員的 SQLite MCP 也請指向這個路徑。
2. 專案內的 `.venv\Scripts\python.exe` 可用。換了電腦先依 README 重建環境。
3. 大部分示範**不需要模型金鑰**。第 3、7 章的 `agent.py --live` 和第 6 章勾選「改用模型解析」要金鑰，第 5 章要用 Claude Desktop。

開兩個 PowerShell 視窗，兩邊都先執行：

```powershell
cd "$env:USERPROFILE\Downloads\AI_agent_course"
$env:PYTHONUTF8='1'
```

**終端機 A** 放服務，整堂課保持開啟。**終端機 B** 跑各章示範，執行完就回到提示字元。

## 1. 先有一支查得到資料的 API

**主角：** `api_server.py` → `library.py`　**啟動：** 只開 `:8010`

### 1-1 啟動 `api_server.py`

終端機 A：

```powershell
.\.venv\Scripts\python.exe -m uvicorn api_server:app --app-dir library_demo --port 8010
```

看到 `Uvicorn running on http://127.0.0.1:8010` 就可以繼續。`api_server:app` 指的是 `api_server.py` 裡名叫 `app` 的 FastAPI 物件；Uvicorn 負責監聽網址，收到請求再交給它。

### 1-2 人先手動查一次

開 `http://127.0.0.1:8010/docs`。每個端點先按 **Try it out**，填完按 **Execute**。

| 呼叫 | 輸入 | 預期 |
|---|---|---|
| `GET /books` | keyword = `Python` | 兩本書，書號 2 和 23 |
| `GET /books/{book_id}/availability` | book_id = `23` | 可借 3 本，位置 A4-45 |
| 同一支庫存 API | book_id = `999` | 404，`Book not found` |

每按一次 Execute，終端機 A 就多一行 `GET`。後面幾章都靠這個畫面確認查詢真的送到了。

**講：** 這是一般後端 API，沒有 AI。資料庫不認得「《Python 程式設計：入門》還有幾本」這句話，要先找到書號，再拿書號查庫存。現在由人決定這兩步，第 3 章改由程式或模型決定。

### 1-3 往下看一層：`library.py`

```text
GET /books/23/availability
  → api_server.py   availability()　收網址裡的 23
  → library.py      dispatch("get_availability", {"book_id": 23})
  → library.py      get_availability()　執行寫死的 SQL，唯讀開啟資料庫
```

`api_server.py` 只處理網址和 HTTP 狀態碼，沒有 SQL。SQL 全在 `library.py`，參數用 `?` 帶入。

`library.py` 的 `SPECS` 是工具清單，每項有**說明、參數格式、查詢函式**三個部分。這一章只用到參數格式和函式；說明是寫給 AI 看的，第 3 章才派上用場。

**講：** 呼叫的人只能從 `SPECS` 列出的查詢裡挑，不能自己送 SQL。清單裡第五項 `search_rules` 查的是規章文件，第 7 章再講。之後不管是 `agent.py` 還是 Claude 來查，都受同樣的限制。

## 2. 改由程式呼叫：`api_client.py`

**主角：** `api_client.py`　**終端機 A：** 不動

### 2-1 手動呼叫 `call_api()`

上一章是人在網頁按按鈕，這一章改用 Python 送出同樣的查詢。終端機 B：

```powershell
cd library_demo
..\.venv\Scripts\python.exe
```

出現 `>>>` 後，一行一行輸入：

```python
from api_client import call_api
call_api("search_books", {"keyword": "Python"})
call_api("get_availability", {"book_id": 23})
call_api("get_availability", {"book_id": -1})
call_api("get_availability", {"book_id": "23"})
call_api("get_availability", {"book_id": 999})
```

看完輸入 `exit()`，再執行 `cd ..` 回到課程資料夾。

`call_api()` 做三件事：用 `SPECS` 檢查參數、用 `PATHS` 把工具名稱換成網址、送出 HTTP GET。

### 2-2 兩種錯誤，擋在不同地方

| 參數 | 回傳 | 終端機 A 有沒有新的 `GET` | 原因 |
|---|---|---|---|
| `{"book_id": 23}` | 庫存資料 | 有，200 | 通過 |
| `{"book_id": -1}` | `Invalid arguments` | **沒有** | 書號須大於 0，送出前就擋下 |
| `{"book_id": "23"}` | `Invalid arguments` | **沒有** | 這是字串，不是整數 |
| `{"book_id": 999}` | `Book not found` | 有，404 | 格式正確，查了才知道沒有這本書 |

檢查規則寫在 `library.py`，由 Pydantic 執行：

```python
class BookArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    book_id: int = Field(gt=0)
```

`strict=True` 不自動轉型，`extra="forbid"` 擋多餘欄位。`library.dispatch()` 收到請求時會再檢查一次，因為別人可以不經過 `api_client.py`，直接打 API。

**講：** 模型有時會給錯參數，所以不能拿到就送。參數格式對不對由 Pydantic 檢查，書存不存在要查資料庫；能不能看別人的借閱資料是第三個問題，要靠授權。第 1 到 5 章的借閱查詢還沒有綁定登入者，第 6 章才檢查「是不是本人」。

## 3. 把呼叫交給 Agent Loop：`agent.py`

**主角：** `agent.py` → `api_client.py`　**終端機 A：** 不動

### 3-1 跑固定腳本，認識迴圈形狀

終端機 B：

```powershell
.\.venv\Scripts\python.exe library_demo\agent.py
```

預期會看到 `[MOCK]`、`[TOOL 1] search_books`、`[TOOL 2] get_availability`、`[FINAL]`。第 1 次查到書號 23，第 2 次拿 23 查到可借 3 本與位置 A4-45。

**講：** 這就是第 1 章人工做的兩步，用的是第 2 章的 `call_api()`。兩次查詢都真的打到 `:8010`，但工具順序、問題與最後一句回答寫死在 `run_mock()`，沒有問模型。它示範的是「取得結果，再用結果決定下一步」的 Agent Loop 結構。

### 3-2 選做：讓真正的模型決定工具

先在課程資料夾的 `.env` 填好一家的金鑰。欄位範例在 `.env.example`；Claude 用 `ANTHROPIC_API_KEY`，OpenAI 用 `OPENAI_API_KEY`，Gemini 用 `GEMINI_API_KEY`，自架服務需 `CUSTOM_BASE_URL` 與 `CUSTOM_MODEL`。填了多家時，用 `LLM_PROVIDER` 或 `--provider` 指定。

```powershell
.\.venv\Scripts\python.exe library_demo\agent.py --live "資料工程入門還有幾本？"
```

第一行 `[LIVE]` 會顯示本次選到的提供者與模型；後續 `[TOOL]` 由模型提出，`[FINAL]` 應與查詢結果一致。這一步會呼叫外部模型並產生費用。程式只讀專案的 `.env`，不讀其他專案的金鑰。

`--live` 後面不寫問題，就會進入終端機對話，可以一直追問：

```powershell
.\.venv\Scripts\python.exe library_demo\agent.py --live
```

畫面大致如下，回答的文字每次會不同：

```text
你 > Python 程式設計入門還有幾本？
（思考中…）
[TOOL 1] search_books {...} => {...}
[TOOL 2] get_availability {'book_id': 23} => {...}

AI > 還有 3 本可借，在 A4-45。

你 > 那本書總共有幾本？
```

第二題沒有說書名，模型仍知道「那本書」是哪一本，因為程式每次都把前面的對話一起送過去。輸入 `exit` 離開，對話就清掉。每一題會呼叫模型 1 到 6 次；聊得越久，每次送出的內容越長，費用也越高。出現 `[錯誤]` 時，那一題不會留在對話裡，可以直接再問。

**講：** 模型看到 `library.py` 的 `SPECS` 提供的工具說明與參數格式；`agent.py` 收到呼叫後，交給 `api_client.py` 驗證並打 HTTP API。模型沒有資料庫連線，也不自己執行 SQL。換模型時，`llm.py` 轉換各家的訊息格式，Agent Loop 不需改。

> 上課前請先用自己的金鑰測試要示範的提供者與模型。原專案紀錄 Claude 曾實測；其他提供者先前只用假的模型服務測過。

## 4. 把工具開放給別的 AI：`mcp_server.py` 與 `mcp_probe.py`

**主角：** `mcp_server.py`、`mcp_probe.py`　**終端機 A：** 不動

### 4-1 先分清楚誰是誰

`agent.py` 的工具只有它自己能用。想讓 Claude 也能查圖書館，就要用 Claude 看得懂的方式提供工具，這就是 MCP。

| 程式 | 站在誰的位置 | 做什麼 |
|---|---|---|
| `mcp_server.py` | 工具提供者 | 等別人來問「有哪些工具」，收到呼叫就轉給 `api_client.py` |
| `mcp_probe.py` | **Claude 的位置** | 啟動 `mcp_server.py`、問工具清單、呼叫工具；順序寫死，沒有模型 |

**模擬 Claude 的是 `mcp_probe.py`。** `mcp_server.py` 單獨執行只會停在那裡等訊息，沒有畫面可看，所以兩支要一起示範。

### 4-2 看 `mcp_server.py` 的程式

```python
@mcp.tool(description=SPECS["get_availability"][0])
def get_availability(book_id: int) -> dict:
    return call("get_availability", {"book_id": book_id})
```

五個工具都是這個形狀：說明取自 `SPECS`，`call()` 再交給第 2 章的 `call_api()`。這裡沒有 SQL，也不開資料庫。

| MCP 工具 | 回傳內容 |
|---|---|
| `search_books` | 依書名或作者找書號 |
| `get_availability` | 可借本數與位置 |
| `get_member_loans` | 未還的書、到期日與罰款；不含姓名、電話 |
| `check_borrow` | 是否符合借閱條件；不寫入 |
| `search_rules` | 規章裡相關的段落與出處（第 7 章） |

### 4-3 用 `mcp_probe.py` 跑一次

終端機 B：

```powershell
.\.venv\Scripts\python.exe library_demo\mcp_probe.py
```

先出現五行 `[tools/list]`，再出現四行 `[tools/call]`，終端機 A 同時多四行 `GET`。`tools/list` 不會產生 `GET`，因為它是向 **MCP Server** 問清單，不是向 REST API 問。

```text
mcp_probe.py ─MCP / stdio→ mcp_server.py
mcp_server.py ─api_client.call_api() / HTTP→ api_server.py (:8010)
api_server.py ─dispatch()→ library.py ─唯讀→ C:\Users\Public\library\SQLite.db
```

查規章的 `search_rules` 只有最後一段不同：`library.py` 把它交給 `rag.py`，讀的是 `rules\*.md`。

`stdio` 是兩個程序間的 stdin／stdout **管線**：`mcp_probe.py` 寫入子程序的 stdin，從它的 stdout 讀回 MCP 回應。PowerShell 上看到的是 `mcp_probe.py` 自己 `print(...)` 的內容。

**講：** `mcp_server.py` 由使用它的程式啟動，用完就結束，所以不必先開它。要先開的是終端機 A 的 API。AI 能做什麼，由 Server 提供的工具決定；這裡五個工具都只能查詢。

## 5. 換成真的 AI：Claude Desktop

**主角：** Claude Desktop　**終端機 A：** 不動

### 5-1 設定並發問

上一章 `mcp_probe.py` 站的位置，現在換成 Claude。`mcp_server.py` 一行都不用改。它仍是本機的工具子程序，不是 Claude 模型。

1. 備份 `%APPDATA%\Claude\claude_desktop_config.json`。在 Claude Desktop 的設定中找到開發人員／MCP 設定，打開這個檔案。
2. 在 `"mcpServers"` 物件內加入下列項目；依現有 JSON 項目處理逗號。換電腦時把兩個絕對路徑改成該電腦的位置，JSON 裡的反斜線需寫成兩個。

```json
"library-lab": {
  "command": "C:\\Users\\joseph\\Downloads\\AI_agent_course\\.venv\\Scripts\\python.exe",
  "args": ["C:\\Users\\joseph\\Downloads\\AI_agent_course\\library_demo\\mcp_server.py"]
}
```

3. 完全結束 Claude Desktop，再重新開啟。只關視窗可能讓背景程序仍在執行。
4. 確認終端機 A 的 8010 還開著；在 Claude 的 MCP 設定確認 `library-lab` 已啟動。
5. 在 Claude 問：「**用 library-lab 查 Python 的書，哪一本可以借、放在哪裡？**」或「**用 library-lab 查會員 6 有哪些書逾期，罰款共多少？**」。第二題的原始資料答案是 2 本、540 元。

若使用 Claude Code，也可在 PowerShell 設定後開新對話：

```powershell
claude mcp add library-lab --scope user -- "C:\Users\joseph\Downloads\AI_agent_course\.venv\Scripts\python.exe" "C:\Users\joseph\Downloads\AI_agent_course\library_demo\mcp_server.py"
```

**講：** Claude 主持對話並挑工具；它啟動的 `mcp_server.py` 透過 HTTP 查 `:8010`。把 Claude 和終端機 A 並排，呼叫工具時終端機 A 會出現對應的 `GET`。Claude 和第 6 章查的是同一份資料庫，第 6 章核准借出的書，Claude 馬上查得到。

> 原專案記錄 2026-12-17 在 Claude Desktop 的 Code 分頁測過；其他介面請在授課前確認。若 Claude 回「連不上 API」，先查終端機 A；MCP 子程序不會替你啟動 HTTP 服務。

### 5-2 `agent.py` 和 Claude Desktop 差在哪裡

`agent.py --live` 自己主持對話，也自己透過 `api_client.py` 呼叫工具。Claude Desktop 已有對話迴圈，需要的是一個用 MCP 溝通的工具子程序。兩者最後都查同一套 `:8010` API。

到這裡，五種示範可以放在一起比較：

![圖 2　只有 agent.py --live 與 Claude Desktop 真的使用模型選工具](圖/手冊_角色對照.svg)

| 示範 | 誰決定工具或路徑 | 模型？ | 真正查資料？ |
|---|---|---|---|
| `agent.py` 預設 | `run_mock()` 寫死先找書、再查庫存 | 無 | 有，打 `:8010` |
| `agent.py --live` | 真正的模型 | 有，會產生費用 | 有，打 `:8010` |
| `mcp_probe.py` | 固定測試腳本 | 無 | 有，經 MCP 打 `:8010` |
| Claude Desktop | Claude | 有 | 有，經 MCP 打 `:8010` |
| `workflow.py`（第 6 章） | 預設關鍵字規則；勾選後由模型解析句子 | 預設**無**；勾選才有，會產生費用 | 有，經 MCP 打 `:8010` |

## 6. 放進業務流程：規則分流與借書核准

**主角：** `workflow.py`　**啟動：** 不用另外開，終端機 A 的 `:8010` 已經包含它

### 6-1 櫃台服務已經在 `:8010` 上

前五章的圖書館工具都只查詢。這一章才有借書寫入。櫃台流程（`/webhook`、`/approve`、`/reset`、櫃台畫面）和查詢 API 掛在同一個 `:8010` 服務上，終端機 A 不用重開。

![圖 3　終端機 A 只開 :8010；終端機 B、Claude 或瀏覽器再各自連線](圖/圖7_啟動與程序.svg)

> **寫入真正的資料庫：** 館員核准後直接寫進 `C:\Users\Public\library\SQLite.db`，之後不論誰查（`agent.py`、Claude、櫃台畫面）都讀得到。`POST /reset` 只撤銷這個服務核准過、還沒還的借書，別的資料不動。服務只監聽本機 `127.0.0.1`。

### 6-2 先跑十二種情況

終端機 B：

```powershell
.\.venv\Scripts\python.exe library_demo\demo_workflow.py
```

最後出現 `PASS` 代表十二種路徑、核准前後庫存與重複核准檢查都通過。腳本會真的寫入一筆借書，確認庫存從 3 變 2，結束前再撤銷，所以跑完資料庫回到原狀。可挑以下幾個講：

| 讀者訊息 | 預期路徑 | 重點 |
|---|---|---|
| 會員 6：「罰款多少？」 | `auto_answer`，540 元 | 查自己的未還紀錄 |
| 會員 6：「會員 5 借了哪些書？」 | `refused` | 不能查別人的借閱 |
| 刷卡 1 號：「我是5號，我要借資料結構：解析」 | `need_info` | 自稱的身分和刷卡不符，不照訊息裡的號碼辦 |
| 刷卡 5 號：同一句話 | `need_info` | 取「借」後面的書名去查；同名書有兩本，反問書號 |
| 會員 6：「我想借書號 23」 | `refused` | 有 2 本逾期未還 |
| 會員 1：「我想借《微服務：攻略》」 | `need_info` | 同名書先反問書號 |
| 會員 6：「罰款可以減免嗎？」 | `human_review` | 牽涉金額，交館員 |

**講：** 會員是誰，看的是刷卡（`member_id`），不是訊息裡說的號碼；兩者不同就停下來問。`demo_workflow.py` 用的是關鍵字規則，沒有呼叫模型。它掛在 `:8010` 的 HTTP 服務上；處理 `/webhook` 時也當 MCP Client，啟動 `mcp_server.py`，由子程序以 HTTP **連回同一個 `:8010`** 的查詢路由。這一圈是為課堂展示 MCP；若只需實作查詢，`workflow.py` 可直接呼叫 `library.dispatch()`。這一章的重點是流程與寫入邊界。

### 6-3 現場申請、核准、重查

開 `http://127.0.0.1:8010/docs`，依序操作：

1. **申請：** 在 `POST /webhook` 送 `{"member_id":1,"message":"我想借書號 23"}`。預期 `route = pending_approval`；複製回應中的 `request_id`。
2. **核准前重查：** 再送 `{"member_id":1,"message":"書號 23 還有幾本"}`。仍是 3 本。
3. **館員核准：** 用 `POST /approve/{request_id}` 送出剛才的編號。回應有借閱編號與到期日。
4. **核准後重查：** 重複第 2 步，變成 2 本。
5. **防止重複：** 同一個 `request_id` 再核准，回 404。
6. **撤銷示範借書：** 用 `POST /reset`，剛才那筆借閱紀錄刪掉，庫存回到 3 本。不執行的話，這筆借書會一直留在資料庫。

![圖 4　符合資格只產生待核准申請；核准時再檢查並寫入資料庫](圖/圖6_借書核准.svg)

**講：** 查詢與借閱資格檢查都不扣庫存。核准後的程式會在交易中重新檢查會員與庫存，再扣 1 本並新增借閱紀錄。寫入的是真正的資料庫，所以核准後第 4 步的查詢馬上讀到 2 本。

**務必說明限制：** 教材假設通路已知道會員是誰，但 `member_id` 實際由呼叫方填；`/approve` 也沒有驗證館員身分。正式系統要加入身分驗證與授權，不能直接公開這個示範端點。

### 6-4 用櫃台網頁展示「人工操作」和「MCP」

開 `http://127.0.0.1:8010/`，畫面由上而下是三塊：**讀者來櫃台**（輸入讀者的話）、**館員手動查詢**（①～④四格）、**查詢結果明細**；右側是 MCP 呼叫紀錄和動手次數。

先按右上角「示範播放」的 **看館員手動操作**，再按 **看 AI 透過 MCP 處理**。也可以在「讀者來櫃台」填**刷卡會員編號**、輸入一句話按 **送出**；輸入框下方的「試試看」範例句點一下就會填好。回覆上方的色塊標出處理結果：已自動回答、需要讀者補充、不能辦理、轉給館員處理。

| 看到的畫面 | 真正發生的事 | 對學員要說明 |
|---|---|---|
| 游標移動、逐字輸入 | 網頁 CSS 與 JavaScript 動畫；查詢按鈕透過 `/ui/call` 直接查資料庫 | 不是控制真滑鼠；不經 MCP |
| 格子依序亮綠框 | `/webhook` 已經依規則透過 MCP 查完資料；網頁才慢慢重播 `trace` | 沒有模型，也沒有 AI 在填表 |
| 「館員核准」 | 網頁呼叫 `/approve`，庫存從 3 變 2，寫進資料庫 | 寫入只在核准之後發生；按「清空重來」才撤銷 |
| 下方「查詢結果明細」 | 讀者的話送出後是 `/webhook` 回應裡的 `detail`；在①～④手動查詢時，網頁另呼叫 `/ui/member`、`/ui/books` 補上同樣的表。由櫃台系統直接查資料庫：會員姓名、Email、電話、地址、等級，未還借閱（書名、作者、借出日、到期日、罰款），這次查到的書（作者、出版社、庫存、位置） | 給館員看的；MCP 工具不回這些個人資料，AI 看不到 |

**講：** 兩種畫面的查詢都是真的。差別在人工模式經網頁按鈕直接查，MCP 模式透過工具協定查；畫面上的亮燈只是讓看不見的呼叫變得可見。

`ui.html` 是 HTML、CSS、JavaScript；`workflow.py` 是 FastAPI。人工模式逐字填值並呼叫 `/ui/call`；MCP 模式先收到 `/webhook` 的完整 `trace`，再以約 0.7 秒的間隔逐格顯示。外部 Claude 呼叫 MCP 時，`mcp_server.py` 會把活動寫到 `library_demo\data\activity.jsonl`，網頁輪詢 `/activity` 後顯示；想示範這一段，先開著櫃台頁面，再到 Claude 問一次。網頁上的亮燈不表示查詢那一刻才發生。

### 6-5 規則和模型，誰來讀懂這句話

改用自己的說法，例如「5 號會員想借那本資料結構的解析」。不勾「用模型解析」時，關鍵字規則抓不到自稱的號碼；勾選後，`intent.py` 把這句話交給 `llm.py` 的模型（`.env` 設定的那一家），模型只能呼叫一個工具 `report_intent`，回報意圖、自稱幾號、書名或書號。畫面上的「解析：」那一行會顯示是規則還是哪個模型解析的、拆出了什麼。

| | 規則（預設） | 模型（勾選） |
|---|---|---|
| 換個說法 | 容易失效 | 多半讀得懂 |
| 費用、速度 | 免費、立即 | 每句呼叫一次模型，要等幾秒，會產生費用 |
| 出錯時 | 歸到「其他」，交館員 | 格式不對就擋下，交館員 |

**講：** 模型只負責「讀懂這句話」。核對刷卡身分、透過 MCP 查資料、判斷能不能借、館員核准，仍是 `workflow.py` 的程式在做，模型說什麼都跳不過。2026-12-17 實測 Claude `claude-opus-5-5` 三句話都拆對；但模型照原文抄書名（「資料結構的解析」），所以搜尋整段找不到時，程式會拆成「資料結構」「解析」分別查，再取都符合的書。

### 第 6 章延伸作業

- **逾期催還：** 從逾期未還資料產生提醒信草稿，由館員檢查後才寄出。
- **資料檢查：** 書號 3、16 各只有 1 本館藏，卻各有 2 筆未還紀錄。找出並提出修正建議，讓人決定是否修改。

## 7. 讓 AI 讀規章：RAG

**主角：** `rag.py`、`rules\` 資料夾　**終端機 A：** 不動

### 7-1 資料庫答不出來的問題

前六章查的都是資料表：哪本書、幾本、誰借的。「續借可以續幾次？」「週日開到幾點？」這類問題，答案寫在規章的文字裡，資料表沒有這種欄位。

**RAG（檢索增強生成）分兩步：先從文件找出相關的段落，再把段落和問題一起交給模型回答。** 模型沒有讀過這間圖書館的規章，它是看著我們給的段落回答。

![圖 5　上排是檢索，由程式完成；下排是回答，由模型完成](圖/圖8_RAG資料流.svg)

規章放在 `library_demo\rules\`，共 6 個 `.md` 檔，內容是虛構的。程式在每個 `## 標題` 切開，得到 22 段，每段記下「檔名 › 標題」當出處。

### 7-2 一題從頭走到尾：`rag.py`

用「續借可以續幾次？」這一題，看檢索的每一步。終端機 B：

```powershell
.\.venv\Scripts\python.exe library_demo\rag.py "續借可以續幾次？"
```

這支程式不呼叫模型，也不需要終端機 A。

**第 1 步，切詞。** 中文沒有空格，所以每兩個字切成一組：

```text
續借可以續幾次 → 續借、借可、可以、以續、續幾、幾次
```

「借可」「續幾」「幾次」在規章裡都沒有出現，不會得分。真正有用的是「續借」「以續」「可以」。

**第 2 步，替 22 段各算一個分數，取前 3 段：**

```text
  1. 7.77 分　借閱規則.md › 續借
     續借 4.34 + 以續 2.51 + 可以 0.92
  2. 1.37 分　會員等級.md › 一般會員
     可以 1.37
  3. 1.20 分　會員等級.md › 金卡會員
     可以 1.2
```

第 1 名就是答案所在的段落。第 2、3 名講的是預約，只因為也有「可以」兩個字才入選，分數差很多。

**第 3 步，把段落和問題組成提示。** 這就是 RAG 真正送給模型的內容：

```text
只根據下面的資料回答，並註明出處。資料裡沒有答案，就說查不到。

【借閱規則.md › 續借】
到期日前可以續借 1 次，延長 14 天。請帶會員卡到櫃台辦理。書已經逾期，或有其他讀者預約，就不能續借。

【會員等級.md › 一般會員】
免年費，可以預約 2 本書。

【會員等級.md › 金卡會員】
可以預約 5 本書，館內講座優先報名。年費 600 元。

問題：續借可以續幾次？
```

`rag.py` 到這裡為止。模型收到這段提示，應該回答「可以續借 1 次，延長 14 天」，並註明出自〈借閱規則.md › 續借〉。答案就在資料裡，模型不需要事先知道這間圖書館的規定。

### 7-3 分數怎麼算：BM25

BM25 是搜尋引擎常用的算分公式，用來排出哪一段和問題最相關，不需要模型。問題裡的每個詞各算一個分數，加起來就是這一段的總分。

> 一個詞的分數 ＝ 稀有度 × 調整後的出現次數

| 評分因素 | 看什麼 | 怎麼影響分數 |
|---|---|---|
| 稀有度（IDF） | 22 段裡有幾段出現這個詞 | 越少段有，分數越高 |
| 出現次數（TF） | 這個詞在這一段出現幾次 | 越多越高，但加分遞減 |
| 段落長度 | 這一段比平均長還是短（平均約 34 個詞） | 段落越長，分數越低 |

把上一節的分數拆開來看：

| 段落 | 詞 | 幾段有這個詞 | 稀有度 | 這一段出現幾次 | 段落長度 | 調整後的次數 | 分數 |
|---|---|---|---|---|---|---|---|
| 續借 | 續借 | 1 段 | 2.73 | 3 次 | 40 個詞 | 1.59 | **4.34** |
| 續借 | 以續 | 1 段 | 2.73 | 1 次 | 40 個詞 | 0.92 | **2.51** |
| 續借 | 可以 | 8 段 | 1.00 | 1 次 | 40 個詞 | 0.92 | **0.92** |
| 一般會員 | 可以 | 8 段 | 1.00 | 1 次 | 13 個詞 | 1.38 | **1.37** |

兩列兩列比，就看得出每個因素的作用：

- **稀有度：** 比第 2、3 列。同一段、都出現 1 次，「以續」只有 1 段有，「可以」有 8 段有，所以 2.51 比 0.92 高。
- **出現次數：** 比第 1、2 列。「續借」出現 3 次，「以續」1 次，分數是 4.34 比 2.51，沒有變成 3 倍。這就是加分遞減，重複寫很多次也沒有用。
- **段落長度：** 比第 3、4 列。同樣是「可以」出現 1 次，〈一般會員〉只有 13 個詞，〈續借〉有 40 個，短的得分高。

表中數字四捨五入到小數第 2 位，直接相乘會差 0.01 左右。公式裡還有兩個調整值，`rag.py` 用的是常見的預設值：`K1 = 1.5` 決定重複出現的加分多快到頂，`B = 0.75` 決定長段落扣多少分。

### 7-4 BM25 找不到什麼

換一個說法再問一次罰款：

```powershell
.\.venv\Scripts\python.exe library_demo\rag.py "晚還書要付多少錢？"
```

```text
[切詞] 晚還、還書、書要、要付、付多、多少、少錢
  1. 1.87 分　借閱規則.md › 歸還方式
     還書 1.87
  2. 1.69 分　逾期與罰款.md › 繳款方式
     還書 1.69
  3. 1.59 分　開館時間.md › 閉館前
     還書 1.59
```

答案在〈逾期與罰款.md › 罰款怎麼算〉：「每本書每逾期 1 天，罰款 5 元」。前 3 名沒有它，只找到有「還書」兩個字的段落。讀者說「晚還」「付錢」，規章寫「逾期」「罰款」，意思相同，字不同。**BM25 比對的是字，不是意思。**

改問「逾期罰款怎麼算？」，這一段就以 9.54 分排第一。改善的方法有兩種：

| 改善方法 | 怎麼做 | 代價 |
|---|---|---|
| 讓模型改寫查詢詞 | 工具說明請模型用規章的用詞查，例如「逾期 罰款」（下一節的做法） | 要呼叫模型 |
| 向量檢索 | 用 embedding 模型把文字轉成數字，比對意思的遠近 | 要下載本機模型，或呼叫付費 API；本教材沒有做 |

再試 `"明天會下雨嗎？"`，一段都找不到。`"可以帶寵物進去嗎？"` 則會找到 3 段不相干的，因為都有「可以」。所以**有找到段落，不代表有答案**，提示裡一定要寫「資料裡沒有答案，就說查不到」。

### 7-5 選做：交給 AI 使用

檢索已經包成第五個工具 `search_rules`，走的是和查書相同的路。模型自己判斷這一題要查資料庫、查規章，還是兩邊都查。這一步會呼叫模型並產生費用：

```powershell
.\.venv\Scripts\python.exe library_demo\agent.py --live "會員 6 欠多少罰款？是怎麼算的？"
```

這一題需要兩個工具：`get_member_loans` 查到 540 元，`search_rules` 查到每本每天 5 元。算到 2025-08-18，兩本書各逾期 75 天和 33 天，(75 ＋ 33) × 5 ＝ 540，兩邊對得起來。

模型通常在同一輪一次叫這兩個工具，這時畫面上兩行都是 `[TOOL 1]`，不是 1 和 2。方括號裡的數字是第幾輪，不是第幾個工具。

接著問「可以帶寵物進去嗎？」，規章沒有寫，模型應該回答查不到。它通常不會查一次就放棄，會換幾組關鍵字再查，畫面上會看到 `[TOOL 1]`、`[TOOL 2]`、`[TOOL 3]` 連續幾行 `search_rules`，有幾次回傳空的 `passages`，也可能找到不相關的段落，最後才回答規章沒有寫。每次換的關鍵字和查的次數不一定相同。

在 Claude Desktop 也可以問「用 library-lab 查續借的規定」，要先完全結束再重開，才看得到新工具。

**講：** RAG 沒有改變 Agent Loop，它就是一個回傳文字的工具。檢索決定模型看得到什麼，段落找錯，模型再強也答不對。所以回答有問題時，先執行 `rag.py` 看找到哪幾段，再考慮換模型。

### 7-6 櫃台也會查規章

第 6 章的櫃台網頁也接上了 `search_rules`。在「讀者說的話」輸入規章類的問題，例如範例句「續借可以續幾次？」，按「送出」：

- 「解析：」那一行顯示 **意圖：問規定**。關鍵字規則看到「續借、怎麼算、開館、自修室」這類字就判成問規定；勾「改用模型解析」時由模型判斷，多一個選項 `rules`。
- 右側 MCP 呼叫紀錄只有一行 `search_rules`，不查會員、不查書。
- 結果標成 **找到規章段落**，回答是分數最高那一段的原文，下面列出找到的三段和出處。沒有找到任何段落時轉給館員。

櫃台不讓模型把段落改寫成答案。原文照錄，館員可以照出處核對，也不會有模型自己編出來的規定。代價是分數最高的那段不一定答到問題：輸入「幾點開館？」，排第一的是〈歸還方式〉，因為那段出現兩次「開館」，真正寫開館時間的〈平日與週末〉連前三段都沒進。原因和 7-4 一樣。

「罰款可以減免嗎？」仍然轉館員，因為「減免」牽涉金額，風險判斷排在問規定之前。「我的罰款多少」查的是自己的借閱，「罰款怎麼算」才是問規定。

### 7-7 換成自己的文件

把自己的 `.md` 放進 `rules\`，用 `## 標題` 分段就可以。每次查詢都會重新讀檔，存檔後馬上生效，不用重開服務。文件換了主題時，要一起改 `library.py` 裡 `search_rules` 的說明，模型才知道什麼時候該用它。

- **一段只講一件事。** 標題也會算進比對，用讀者會問的詞來寫。
- **會被 AI 讀到的文件，等於公開給所有能提問的人。** 不要放個資或內部文件。

## 8. 改程式後，怎麼重新啟動

「重開終端機 A」是指按 **Ctrl+C** 停止，再執行第 1 章的 `uvicorn` 指令，或改用 `lab.py serve`，兩者開的是同一個 `:8010` 服務。

| 改動 | 需要做的事 |
|---|---|
| `library.py`、`rag.py` | 重開終端機 A；Claude Desktop 也要完全結束再開 |
| `api_server.py`、`workflow.py` | 重開終端機 A |
| `mcp_probe.py` | 下次執行就是新的；第 6 章的 `workflow.py` 也用到它，要重開終端機 A |
| `mcp_server.py`、`api_client.py` | `mcp_probe.py` 下次執行會用新程式；Claude Desktop 要完全結束再開 |
| `agent.py`、`llm.py`、`.env` | 下次執行 `agent.py` 會讀新內容 |
| `ui.html` | 重新整理瀏覽器頁面 |
| `rules\*.md` | 不用做任何事，下次查詢就讀新內容 |

執行 `lab.py serve` 時看到「已經在執行」，代表舊的服務仍在跑，沒有載入新程式。重啟服務不會清掉核准過的借書；要撤銷，執行 `POST /reset`。

想一次跑完四個固定腳本，先開 `lab.py serve`，再到終端機 B 執行 `.\.venv\Scripts\python.exe library_demo\lab.py demo all`。

## 9. 出問題時

| 狀況 | 檢查 |
|---|---|
| 「連不上 API」，並提示執行 lab.py serve | 終端機 A 是否還開著，`:8010` 能不能開 |
| `search_rules` 回 `Not Found` 或 Claude 看不到它 | 服務或 Claude Desktop 還在用舊程式，依第 8 章重開 |
| AI 說規章查不到，但規章明明有寫 | 用同一句話執行 `rag.py`，看有沒有找到那一段；沒有的話，在標題或內文補上讀者會用的詞 |
| 「請先在另一個終端機執行 lab.py serve」 | 這是 `lab.py demo` 的訊息，照著執行即可 |
| 第 2 章出現 `No module named 'api_client'` | 先 `cd library_demo` 再開 Python |
| 核准時出現 `attempt to write a readonly database` | 資料庫放在一般權限寫不進去的地方（例如 `C:\`）。改用 `C:\Users\Public\library\SQLite.db`，或用 `LIBRARY_DB` 指到可寫的資料夾 |
| Claude 看不到 `library-lab` | 設定檔 JSON 逗號與反斜線、路徑是否正確；完全結束 Claude 再開 |
| Claude 用了其他 SQLite 工具 | 問題明說「用 library-lab」；必要時先停用其他 SQLite MCP |
| 改程式後結果未變 | 依第 8 章重新啟動相應程序 |
| `--live` 說金鑰或模型錯誤 | 檢查 `.env` 的金鑰、`_MODEL`、`LLM_PROVIDER` |
| Git Bash 顯示 Python 指令找不到 | 這份手冊的 `.\...` 指令是 PowerShell 語法，改用 PowerShell |
| 中文亂碼 | 在終端機先設 `$env:PYTHONUTF8='1'` |
| 庫存數字與手冊不同 | 先前核准的借書還在資料庫裡。在 `:8010/docs` 執行 `POST /reset` 撤銷；別的程式（例如學員的 SQLite MCP）改過的資料不會被撤銷 |
| port 8010 被占用 | 用 `Get-NetTCPConnection -LocalPort 8010 -State Listen` 查程序；確認後再處理 |

罰款是原始資料庫快照的數字，算到 2025-08-18，不會隨今天日期增加。
