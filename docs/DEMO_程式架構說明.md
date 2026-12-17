# AI Agent 課程 Demo｜程式架構說明

這份文件回答三個問題：**誰啟動程式、資料在哪裡、哪一段真的用了 AI 模型？** 三個 Demo 都在同一台 Windows 電腦示範。「伺服端」與「用戶端」說的是**程式職責**，不代表一定是兩台電腦。實際操作順序請看《Demo 操作手冊》：手冊第 1、2 章先教共用的 API 與 `api_client.py`，第 3 章是 Demo 1，第 4、5 章是 Demo 2，第 6 章是 Demo 3。

## 1. 先看全貌：兩條資料路徑

![圖 1　Demo 1、2 查原始資料；Demo 3 查練習複本，核准後才寫入](圖/圖1_整體架構.svg)

| 路徑 | 入口 | 查詢服務 | 資料庫 | 能否寫入 |
|---|---|---|---|---|
| Demo 1、2 | 本機 Agent、MCP Client 或 Claude Desktop | `:8010` 的 `api_server.py` | `C:\SQLite.db` | API 沒有寫入端點；`library.py` 用唯讀模式開啟 |
| Demo 3 | 瀏覽器、`demo_workflow.py` 或 `POST /webhook` | `:8011` 的 `workflow.py`，內含同一組查詢路由 | `library_demo\data\library_lab.db` | 只有 `POST /approve/{request_id}` 會寫入複本 |

`workflow.py` 啟動時從 `C:\SQLite.db` 複製練習資料庫，並讓**自己的服務程序**中的 `library.py` 改讀複本。Demo 3 啟動的 MCP 子程序會把 API 網址設為 `:8011`；Claude Desktop 和一般 `mcp_probe.py` 則預設連 `:8010`。因此兩邊的庫存可能不同。

> **關鍵邊界：** AI 模型和 MCP 工具只取得名稱、說明與參數，不取得任意 SQL。查詢工具最後都經過 `library.py` 的參數驗證與固定 SQL。Demo 3 的寫入 SQL 在 `workflow.py`，沒有包成 MCP 工具。

## 2. 誰是伺服端、誰是 AI Agent

![圖 2　終端機 A 啟動兩個常駐服務；其他程式按示範需要才啟動](圖/圖7_啟動與程序.svg)

**`api_client.py` 和 `api_server.py` 是一對：** 前者送出請求，後者接收請求。`agent.py` 和 `mcp_server.py` 都不自己寫 HTTP 呼叫，而是共用 `api_client.py` 的 `call_api()`。所以 `mcp_server.py` 對 Claude 來說是提供工具的伺服端，對 API 來說卻是用戶端。

**「AI Agent」在這份教材有三種不同意思。** `agent.py --live` 是真的模型選工具，`agent.py` 預設模式只是固定腳本重現 Agent Loop。Claude Desktop 若連上 `library-lab`，由 Claude 扮演 Agent，`mcp_server.py` 只提供工具。Demo 3 的 `workflow.py` 扮演「櫃台助理」，但由規則決定分流，沒有呼叫模型。

| 程式 | 執行位置與生命週期 | 職責 | 模型參與 |
|---|---|---|---|
| `lab.py serve` | 終端機 A；持續執行 | 啟動 `:8010` 和 `:8011` 兩個 HTTP 服務 | 無 |
| `api_server.py` | 本機常駐服務，`:8010` | 對原始資料庫提供四個唯讀查詢路由 | 無 |
| `workflow.py` | 本機常駐服務，`:8011` | 收 HTTP 請求；處理 `/webhook` 時也當 MCP Client，另有待核准與核准寫入 | **無；用關鍵字規則模擬助理判斷** |
| `agent.py` | 終端機 B，執行完即結束；`--live` 不帶問題時，輸入 `exit` 才結束 | 自己寫的 Agent Loop：送問題、執行工具、回填結果 | 預設 mock 無模型；`--live` 才呼叫模型 |
| `llm.py` | 由 `agent.py --live` 載入 | Claude／OpenAI 格式轉接器；模型服務在電腦外部或自架服務 | 有 |
| `api_client.py` | 不單獨執行；由 `agent.py` 或 `mcp_server.py` 載入，在它們的程序裡執行 | **HTTP 用戶端**：檢查參數格式、對照 API 路徑、送 GET 給 `:8010` 或 `:8011` | 無 |
| `mcp_server.py` | **本機子程序**；由 Claude Desktop、`mcp_probe.py` 或 `workflow.py` 啟動 | 透過 stdio 接 MCP 呼叫，交給 `api_client.py` 打 HTTP API | 無；名稱叫 Server，但不是常駐 HTTP 服務 |
| `library.py` | 不單獨執行；`api_server.py`、`workflow.py` 載入它查資料庫，用戶端載入它只拿工具說明與參數格式 | 工具規格 `SPECS`、固定 SQL、唯讀開啟 SQLite | 無 |
| `mcp_probe.py` | 終端機 B，執行完即結束 | 固定腳本的 MCP Client，列工具並呼叫工具 | 無 |
| `demo_workflow.py` | 終端機 B，執行完即結束 | 對 `:8011` 送十種測試訊息 | 無 |
| `ui.html` | 本機瀏覽器，由 `:8011` 提供 | 顯示櫃台畫面；人工操作和 MCP 過程的視覺示範 | 無 |

## 3. 啟動順序與程序關係

以下是三個 Demo 全開的情形。手冊第 1 到 5 章只用到 `:8010`，所以先單獨啟動 `api_server.py`，第 6 章才改用 `lab.py serve`。

1. 終端機 A 執行 `lab.py serve`。它用 Uvicorn 啟動 `api_server:app`（8010）和 `workflow:app`（8011），兩者只監聽 `127.0.0.1`。
2. `:8011` 啟動時複製資料庫，清掉前一次的練習資料和畫面活動紀錄。終端機 A 出現 `READY`，才開始用終端機 B 跑 Demo。
3. Demo 1 的 `agent.py` 直接經 `api_client.py` 連 `:8010`。它**不會**啟動 MCP Server。
4. Demo 2 的 `mcp_probe.py` 或 Claude Desktop 會各自啟動一個 `mcp_server.py` 子程序。子程序連 `:8010`；它不會替你啟動 API。
5. Demo 3 的 `workflow.py` 已是 `:8011` 的 HTTP 服務。收到需要查詢的 `/webhook` 時，它又當 MCP Client，另啟動 `mcp_server.py` 子程序；子程序用 `LIBRARY_API=http://127.0.0.1:8011` 連回**同一個服務**的查詢路由。瀏覽器直接連 `:8011`。

| 連線 | 發起者 → 接收者 | 傳什麼 |
|---|---|---|
| HTTP | `agent.py`／`api_client.py` → `:8010` | 工具參數與查詢結果 |
| stdio | Claude Desktop／`mcp_probe.py`／`workflow.py` → 它啟動的 `mcp_server.py` | MCP 的 `tools/list`、`tools/call` |
| HTTP | `mcp_server.py`／`api_client.py` → `:8010` 或 `:8011` | 對應的 REST 查詢 |
| SQLite | `library.py` → 原始資料或練習複本 | 固定、參數化的唯讀 SQL |
| SQLite 寫入 | `:8011` 的 `/approve` → 練習複本 | 重查資格、扣庫存、新增借閱紀錄 |

表中的 `stdio` 指父程序與它啟動的 MCP 子程序之間的 stdin／stdout 管線；終端機只是用來啟動與顯示 `mcp_probe.py` 的輸出。

<!-- 分頁 -->

## 4. Demo 1：自己寫的 Agent Loop

讀者問《Python 程式設計：入門》還有幾本。模型或固定腳本先呼叫 `search_books` 找到書號 23，再呼叫 `get_availability` 查庫存。

![圖 3　第 2 次查詢的書號來自第 1 次查詢結果](圖/圖2_Agent_Loop時序.svg)

**預設 `agent.py`：** `run_mock()` 把兩次工具呼叫寫死。資料庫查詢是真的；工具選擇與最後一句回答不是模型產生。這適合講解迴圈形狀，但不能用來證明 AI 會選工具。

**`agent.py --live`：** `agent.py` 把問題與四個工具的說明、參數格式交給 `llm.py`；模型回工具名稱與參數；`api_client.py` 驗證後打 `:8010`；結果加回模型對話，每一題最多 6 輪。模型只提出呼叫要求，不執行 SQL。`--live` 後面有問題時，`run_live()` 問一題就結束；沒有問題時，`run_chat()` 讓人在終端機連續追問。兩者都用 `answer()` 跑 Agent Loop，差別在 `run_chat()` 一直沿用同一份對話紀錄。

![圖 4　llm.py 把不同模型的訊息格式轉成同一個 Agent Loop 介面](圖/圖3_LLM轉接器.svg)

| 檔案 | 在這條路徑做什麼 |
|---|---|
| `agent.py` | 控制問模型、執行工具、回填結果；mock 與 live 共用查詢 API |
| `llm.py` | 讀專案的 `.env`；處理 Claude 或 OpenAI 相容格式 |
| `api_client.py` | 對照 `PATHS`、驗證參數、送 HTTP GET |
| `api_server.py` | 將四個 REST 路由交給 `library.dispatch()` |
| `library.py` | 以 Pydantic 驗證參數，執行固定 SQL，唯讀開啟 SQLite |



## 5. Demo 2：MCP 把現有 API 包成工具

![圖 5　兩種 MCP 開放的能力不同：通用 SQL 與四個限定工具](圖/圖4_兩種MCP.svg)

`mcp_server.py` 宣告 `search_books`、`get_availability`、`get_member_loans`、`check_borrow` 四個工具。MCP Host 先用 `tools/list` 取得清單，再用 `tools/call` 呼叫。每個工具都透過 `api_client.py` 轉到 REST API；MCP 子程序本身不連資料庫。

`mcp_probe.py` 的 `session_scope()` 會啟動 `mcp_server.py`；`s.list_tools()` 與 `call(s, ...)` 先走 stdio 上的 MCP 訊息。**真正送 HTTP GET 給 `:8010` 的是 `mcp_server.py` 呼叫的 `api_client.py`**。這段的「固定腳本」只指工具選擇不是模型做的，不代表省略 MCP。

| 誰在主持對話 | 怎麼選工具 | 有沒有模型 | MCP 用途 |
|---|---|---|---|
| `mcp_probe.py` | 程式寫死呼叫順序 | 無 | 驗證工具清單與資料流 |
| Claude Desktop | Claude 判斷 | 有 | 真正的 AI Host 示範 |
| `workflow.py` | 關鍵字規則判斷 | 無 | Demo 3 以 MCP 查練習資料 |

`mcp_probe.py --generic` 是**另一個對照實驗**：它用 `uvx` 啟動通用 SQLite MCP，連暫存的資料庫複本，可執行任意讀寫 SQL。它不使用本專案的 `mcp_server.py`，也不會修改 `C:\SQLite.db`。

**MCP 的「Server」是協定角色，不是部署位置。** 本專案採 stdio；Host 在自己的電腦啟動子程序並與它傳訊息。長時間在背景等 HTTP 的服務仍是 `:8010` 與 `:8011`。若要改成遠端 MCP，才需要重新設計部署與傳輸方式。

<!-- 分頁 -->

## 6. Demo 3：規則模擬助理，館員核准才借出

`POST /webhook` 收到會員編號與讀者訊息後，`workflow.py` 依序套用關鍵字規則：高風險請求交館員、查別人的借閱拒絕、查自己的借閱或庫存可自動回答、借書先檢查資格，沒有核准路徑的問題交館員。需要查資料時，這支 HTTP 服務**同時扮演 MCP Client**：它啟動 MCP 子程序，子程序再以 HTTP 回呼 `:8011` 已掛載的唯讀查詢路由，因此讀的是練習複本。這一圈是為課堂示範 MCP；若只要完成查詢，`workflow.py` 可以直接呼叫 `library.dispatch()`。

![圖 6　workflow.py 的分流是固定規則，不是模型意圖判斷](圖/圖5_分流流程.svg)

![圖 7　借書申請只產生待核准單；寫入發生在 /approve](圖/圖6_借書核准.svg)

`check_borrow` 只讀取會員、借閱紀錄與庫存。符合條件時，`workflow.py` 把 `request_id` 暫存在記憶體；此刻庫存不變。示範流程由館員呼叫 `POST /approve/{request_id}`，它在同一筆資料庫交易中重新確認資格、扣庫存、新增借閱紀錄。服務重開或 `POST /reset` 會還原複本並清空待核准單。

**這裡的人工核准是教學流程，還不是身分保護。** `member_id` 由呼叫方填入，`/approve` 沒有館員登入或授權驗證；正式系統必須在兩處補上驗證，不能只靠「MCP 沒有核准工具」當安全邊界。

### 櫃台網頁到底在演什麼

| 畫面模式 | 真正在做的事 | 只是視覺效果的部分 |
|---|---|---|
| 「人工操作」 | `ui.html` 呼叫 `/ui/call`、`/ui/borrow`，直接查複本與建立待核准單；**不經 MCP** | CSS 游標與逐字輸入；沒有控制真正的滑鼠 |
| 「改用 MCP」 | 網頁送 `/webhook`；`workflow.py` 以規則判斷，透過 MCP 呼叫真實查詢 | 查完後才逐格亮燈重播 `trace`；沒有模型參與 |
| Claude Desktop 呼叫 MCP | Claude 真的選工具；本機 MCP 子程序查 `:8010` 的原始資料 | 網頁輪詢 `activity.jsonl`，把工具活動顯示出來 |



## 7. 資料與權限落在哪一層

| 關卡 | 程式 | 作用與限制 |
|---|---|---|
| 工具清單 | `library.py` 的 `SPECS`、`mcp_server.py` 的四個 `@mcp.tool` | 只列出允許的查詢。新增工具需同步更新 API、Client、MCP |
| 參數格式 | `api_client.py` 與 `library.dispatch()` | Pydantic 擋負數、錯型別、多餘欄位；有沒有該書仍需查庫 |
| SQL | `library.py` | SQL 固定、輸入用參數帶入，資料庫連線 `mode=ro` |
| 回傳欄位 | `library.py` | 借閱工具不回姓名、Email、電話、地址 |
| 個人借閱授權 | `workflow.py` | Demo 3 依傳入的 `member_id` 擋查別人；Demo 1、2 的 `get_member_loans` **沒有登入身分綁定** |
| 寫入 | `workflow.py` 的 `/approve` | 僅寫練習複本，交易內重查資格；示範版沒有館員身分驗證 |

原始資料有 `members` 14 筆、`books` 24 筆、`borrow_records` 36 筆。罰款是資料庫快照中的數字，計算到 2025-08-18。書號 3 和 16 的館藏總數與未還紀錄不一致，這是原始資料問題，教材保留作為資料品質練習。

## 8. 換成自己的專題，依哪個順序改

1. **定義可給 AI 的動作。** 在 `library.py` 寫工具說明、Pydantic 參數與固定查詢；先決定哪些資料不能回傳。
2. **提供 HTTP 查詢。** 在 `api_server.py` 加路由，並在 `api_client.py` 的 `PATHS` 加對應。用 `LIBRARY_DB` 指向自己的資料庫時，確認資料表與欄位也已改好。
3. **提供 MCP 工具。** 在 `mcp_server.py` 加 `@mcp.tool`。它應轉交既有 API，不要在這裡複製資料規則。
4. **設計業務流程。** 在 `workflow.py` 改分流與核准條件。需要寫入、寄信或牽涉金額的動作，明確設計身分驗證與人工核准。
5. **再決定是否用模型。** 固定規則足以示範資料流；若換成模型判斷意圖，也要保留後端參數、權限與寫入檢查。

課堂指令、預期結果、錯誤排除與選做的 Claude Desktop 設定，請接著看《Demo 操作手冊》。
