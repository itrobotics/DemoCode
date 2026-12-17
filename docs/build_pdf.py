r"""把 docs 裡的 .md 做成 output/pdf 裡的 PDF（艾鍗 CIS 版面）。改完 .md 或 圖\*.svg 後執行：

    py -3.12 docs\build_pdf.py          兩份都做，並合併成一份
    py -3.12 docs\build_pdf.py 操作手冊   只做檔名含「操作手冊」的

需要 pip install markdown pypdf，以及 Windows 內建的 Edge。
.md 裡的 <!-- 分頁 --> 代表下一個標題換新頁；圖片說明以「圖 1　」開頭的會印在圖下方。
"""
import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown
from pypdf import PdfReader, PdfWriter

DOCS = Path(__file__).resolve().parent
OUTPUT = DOCS.parent / "output" / "pdf"
LOGO = DOCS.parent / "library_demo" / "logo.png"
CSS = """
@page{size:A4;margin:15mm 15mm 19mm;@bottom-right{content:counter(page);font-family:'Microsoft JhengHei',sans-serif;font-size:8pt;color:#5C6679}}
body{font-family:'Microsoft JhengHei',sans-serif;color:#040F26;font-size:10.5pt;line-height:1.7;max-width:780px;margin:0 auto}
header{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:1px solid #D9DEE7;padding-bottom:8px;margin-bottom:12px}
header img{height:30px}
header .tag{font-size:9pt;color:#5C6679}
h1{font-size:20pt;margin:6px 0 2px;line-height:1.3}
h2{font-size:14pt;color:#0C3680;border-left:3px solid #55A933;padding-left:8px;margin:20px 0 8px;break-after:avoid}
h3{font-size:11.5pt;color:#1D4A9C;margin:14px 0 4px;break-after:avoid}
p{margin:5px 0;orphans:3;widows:3}
p:has(+pre),p:has(+ul){break-after:avoid}
table{border-collapse:collapse;width:100%;margin:8px 0;font-size:9.4pt;break-inside:avoid}
th{background:#0C3680;color:#fff;text-align:left;padding:5px 8px;font-weight:600}
td{border-bottom:1px solid #D9DEE7;padding:5px 8px;vertical-align:top}
tr:nth-child(even) td{background:#F4F6F9}
pre{background:#ECEFF4;border:1px solid #D9DEE7;border-radius:4px;padding:8px 10px;font-size:8.6pt;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere;break-inside:avoid;margin:6px 0}
code{font-family:Consolas,'Microsoft JhengHei',monospace}
p code,td code,li code{background:#E7EDF7;color:#0C3680;padding:0 3px;border-radius:2px;font-size:9.2pt}
.fig{margin:8px 0 4px;break-inside:avoid}
.fig svg{width:100%;height:auto;display:block}
.cap{font-size:9pt;color:#5C6679;text-align:center;margin:2px 0 8px}
ul{margin:4px 0;padding-left:20px}
li{margin:2px 0}
li{orphans:2;widows:2}
.pb{break-before:page}
h1+p{color:#4A5568;margin:0 0 6px}
blockquote{margin:8px 0;padding:7px 12px;background:#E7EDF7;border-radius:4px;break-inside:avoid}
blockquote p{margin:0}
blockquote code{font-size:9.2pt}
a{color:#1D4A9C;text-decoration:none}
th code{background:none;color:#fff}
"""


def find_edge():
    for key in ("ProgramFiles(x86)", "ProgramFiles"):
        exe = Path(os.environ.get(key, "")) / "Microsoft/Edge/Application/msedge.exe"
        if exe.exists():
            return exe
    raise SystemExit("找不到 Edge")


def figure(match):
    """把 SVG 直接放進網頁，圖裡的文字才能在 PDF 裡搜尋和複製。"""
    alt, src = match.groups()
    svg = (DOCS / src).read_text(encoding="utf-8")
    caption = f'<p class="cap">{alt}</p>' if re.match(r"圖 \d", alt) else ""
    return f'<div class="fig">{svg}</div>{caption}'


def to_html(md_file):
    title, text = md_file.read_text(encoding="utf-8").split("\n", 1)
    title = title.lstrip("# ")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"]).replace("<hr />", "")
    body = re.sub(r'<p><img alt="(.*?)" src="(.*?)" /></p>', figure, body)
    body = re.sub(r"<!-- 分頁 -->\s*<(h[23])>", r'<\1 class="pb">', body)
    body = body.replace("<td>✕", '<td><b style="color:#B42318">✕</b>')
    body = re.sub(r"<(t[hd])>([^<]{1,8})</", r'<\1 style="white-space:nowrap">\2</', body)  # 短的格子不換行
    logo = base64.b64encode(LOGO.read_bytes()).decode()
    return (f'<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><title>{title}</title>'
            f'<style>{CSS}</style></head><body><header><img src="data:image/png;base64,{logo}" alt="艾鍗學院">'
            f'<span class="tag">AI Agent 課程｜講師用</span></header><h1>{title}</h1>{body}</body></html>')


def build(md_file):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pdf = OUTPUT / (md_file.stem + ".pdf")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page, out = Path(tmp) / "page.html", Path(tmp) / "out.pdf"
        page.write_text(to_html(md_file), encoding="utf-8")
        subprocess.run([str(find_edge()), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={tmp}/edge", f"--print-to-pdf={out}", page.as_uri()],
                       check=True, stderr=subprocess.DEVNULL, timeout=120)
        if not out.exists():
            raise SystemExit(f"{md_file.name}：Edge 沒有產生 PDF")
        try:
            shutil.copyfile(out, pdf)
        except PermissionError:
            raise SystemExit(f"{pdf.name} 正開著，請先關掉再執行一次")
    print("完成", pdf.name)


if __name__ == "__main__":
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    files = [f for f in sorted(DOCS.glob("*.md")) if word in f.name]
    if not files:
        raise SystemExit(f"docs 裡沒有檔名含「{word}」的 .md")
    for f in files:
        build(f)
    if not word:
        combined = OUTPUT / "AI_Agent_課程文件_合併版.pdf"
        writer = PdfWriter()
        for label, filename in (("程式架構說明", "DEMO_程式架構說明.pdf"),
                                ("操作手冊", "DEMO_操作手冊.pdf")):
            reader = PdfReader(OUTPUT / filename)
            start = len(writer.pages)
            for page in reader.pages:
                writer.add_page(page)
            writer.add_outline_item(label, start)
        with combined.open("wb") as f:
            writer.write(f)
        print("完成", combined.name)
