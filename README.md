# AI Agent 課程｜圖書館版 Demo

四個 Demo 分別示範 Agent Loop、MCP 工具、借書核准流程和 RAG。前三個用同一份資料庫 `C:\Users\Public\library\SQLite.db`，RAG 讀 `library_demo\rules\` 的規章文件。**所有程式可在同一台 Windows 電腦執行；「伺服端」與「用戶端」是程式分工。**

## 先看文件

| 文件 | 用途 |
|---|---|
| [程式架構說明](docs/DEMO_程式架構說明.md) | 先弄清楚誰啟動誰、8010 的資料路徑，以及哪些環節真的用了模型 |
| [操作手冊](docs/DEMO_操作手冊.md) | 七章課堂步驟：API → `api_client.py` → Agent Loop → MCP → Claude Desktop → 借書核准 → RAG，附預期結果、講解要點與排錯 |
| `output\pdf\` | 上面兩份和合併版的 PDF，只在本機，沒有放上 GitHub |
| `slide\` | 三份課堂簡報，只在本機，沒有放上 GitHub |

`docs\圖\` 是 Markdown 與 PDF 共用的 SVG 圖。修改文件或圖後，執行 `py -3.12 docs\build_pdf.py`，在 `output\pdf\` 重新產生三份 PDF；需有 Python 的 `markdown`、`pypdf` 套件及 Microsoft Edge。
請使用 `output\pdf\` 的修訂版；`docs\` 根目錄原有的同名 PDF 不再作為交付版本。

## 程式角色速覽

| 類型 | 程式 | 說明 |
|---|---|---|
| 常駐 HTTP 服務 | `api_server.py`（:8010），`workflow.py` 掛在同一個服務上 | 由 `lab.py serve` 啟動；查詢唯讀，只有館員核准借書會寫入 |
| 本機 Agent／測試用戶端 | `agent.py`、`mcp_probe.py`、`demo_workflow.py` | 終端機啟動，執行完結束 |
| MCP 工具子程序 | `mcp_server.py` | 由 Claude Desktop、`mcp_probe.py` 或 `workflow.py` 啟動；不常駐監聽 HTTP |
| 共用查詢 | `api_client.py`、`library.py` | API 呼叫、工具參數驗證與固定 SQL |
| 規章檢索 | `rag.py`、`rules\*.md` | 用 BM25 找出相關段落；不用模型，可單獨執行 |
| 模型轉接 | `llm.py` | `agent.py --live` 使用；Demo 3 勾選「用模型解析」時，`intent.py` 也用它 |
| 櫃台畫面 | `ui.html` | 由 :8010 提供；人工游標與 MCP 查詢重播是視覺示範 |

**模型使用：** `agent.py` 預設 mock、`mcp_probe.py`、`rag.py` 沒有呼叫模型；`workflow.py` 預設用關鍵字規則，櫃台畫面勾選「用模型解析」才呼叫模型（會產生費用）。`agent.py --live` 和連接 `library-lab` 的 Claude Desktop 由模型選工具。

## 快速執行（Windows）

需要 Windows 10／11 和 Python 3.12（`py -3.12 --version` 有版本號就可以）。**不用 `.env` 也能跑**，只有用到真模型的部分要金鑰。

**第一次：下載並安裝套件。** 用 git：

```powershell
cd "$env:USERPROFILE\Downloads"
git clone https://github.com/itrobotics/DemoCode.git AI_agent_course
cd AI_agent_course
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

沒有 git 的話，在 GitHub 頁面按 **Code → Download ZIP**，解壓縮後把資料夾 `DemoCode-main` 改名為 `AI_agent_course` 放到「下載」，再從 `cd AI_agent_course` 那一行做起。

**每次上課：** 開兩個 PowerShell 視窗，兩邊都先切到課程資料夾。

```powershell
cd "$env:USERPROFILE\Downloads\AI_agent_course"
$env:PYTHONUTF8='1'
```

終端機 A，保持開啟：

```powershell
.\.venv\Scripts\python.exe library_demo\lab.py serve
```

看到 `READY` 後，在終端機 B 執行固定腳本：

```powershell
.\.venv\Scripts\python.exe library_demo\lab.py demo all
```

櫃台畫面：`http://127.0.0.1:8010/`；API 文件：`http://127.0.0.1:8010/docs`。出現 `10048` 錯誤表示 8010 已經有一個服務在跑，先把它關掉。

**沒有 `.env` 時：** 規則解析、MCP 查詢、館員核准、`demo all` 都正常；櫃台畫面勾「改用模型解析」會提示沒有金鑰，`agent.py --live` 不能用。要用真模型，照 `.env.example` 在專案根目錄建 `.env` 填金鑰，會產生費用，不要分享這個檔。

虛擬環境損壞時，刪掉 `.venv` 資料夾，重做上面 `py -3.12 -m venv .venv` 和 `pip install` 兩行。

## 另一種方式：GitHub Codespaces（不用在電腦上安裝）

1. 在 GitHub 這個 repo 按 **Code → Codespaces → Create codespace on main**。
2. 等它裝好套件（第一次約 2～3 分鐘），終端機會自動執行 `lab.py serve`，出現 `READY` 後，8010 的櫃台畫面會在預覽分頁打開；沒自動開的話，到「連接埠」分頁點 8010 的地球圖示。
3. 要跑完整測試，另開一個終端機：`cd library_demo && python lab.py demo all`。

限制：
- **沒有 `.env`，所以不能用模型。** 櫃台畫面的「改用模型解析」勾了會提示沒有金鑰；`agent.py --live` 也不能用。其他功能（規則解析、MCP 查詢、館員核准）都和本機一樣。
- 資料庫是 repo 裡 `SQLite.db` 的複本，放在 `library_demo/data/SQLite.db`，每個 Codespace 各一份，核准借書只改這一份。
- 用量算在開 Codespace 的人的 GitHub 帳號上（個人帳號每月有免費額度），用完記得停止。
- Claude Desktop 那一段（第 5 章）要在自己的 Windows 電腦上做。上課以上面的 Windows 方式為主。

## 資料與示範限制

- 專案附了一份 `SQLite.db`，會員姓名、Email、電話、地址都是虛構的。程式讀 `C:\Users\Public\library\SQLite.db`；第一次執行還沒有這個檔時，會從專案附的那份複製過去。也可以用環境變數 `LIBRARY_DB` 指定別的路徑。
- 不放 `C:\SQLite.db`：`C:\` 根目錄一般權限只能讀，SQLite 寫入時又要在同一個資料夾建暫存檔，核准借書會失敗。學員的 SQLite MCP 也請指向 Public 這份，兩邊才看得到同一筆資料。
- 館員核准借書會直接寫進這份資料庫，之後的查詢馬上讀得到。`POST /reset`（櫃台畫面的「清空重來」）只撤銷這個服務核准過、還沒還的借書。
- Demo 3 以關鍵字分流，`member_id` 由呼叫方提供，`/approve` 沒有館員身分驗證。這些是教學簡化，不能直接當正式系統的授權設計。
- `rules\` 的圖書館規章是虛構的，借期 14 天、每天罰 5 元與資料庫的紀錄一致。
- 罰款是資料庫快照的數字，算到 2025-08-18；書號 3、16 的館藏與未還筆數不一致。
- 真模型操作需在專案 `.env` 填金鑰，會產生費用。格式見 `.env.example`，操作見手冊。不要分享 `.env`。
