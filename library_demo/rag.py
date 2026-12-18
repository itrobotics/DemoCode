"""RAG 的檢索：從 rules/*.md 找出和問題最相關的幾段。不用模型，也不呼叫任何付費 API。

直接執行，看一個問題怎麼變成提示：python rag.py "逾期罰款怎麼算？"
"""
import math
import re
import sys
from collections import Counter
from pathlib import Path

RULES = Path(__file__).parent / "rules"
K1, B = 1.5, 0.75  # BM25 常用的預設值：K1 管「重複出現加多少分」，B 管「長段落扣多少分」


def load_chunks():
    """切段：每個「## 標題」一段，記下出處。每次查詢都重讀，改了 .md 馬上生效。"""
    chunks = []
    for f in sorted(RULES.glob("*.md")):
        for part in f.read_text(encoding="utf-8").split("\n## ")[1:]:
            title, body = part.split("\n", 1)
            chunks.append({"source": f"{f.name} › {title.strip()}", "text": body.strip()})
    return chunks


def words(text):
    """切詞：中文兩個字一組（逾期罰款 → 逾期、期罰、罰款），英文和數字整個算一個詞。"""
    out = []
    # \u4e00-\u9fff 是 Unicode 的中文字範圍（一 到 U+9FFF）；寫成跳脫碼，編輯器才不會顯示成怪字
    for run in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower()):
        chinese = run[0] >= "\u4e00" and len(run) > 1
        out += [run[i:i + 2] for i in range(len(run) - 1)] if chinese else [run]
    return out


def search(question, top=3):
    """BM25：每段算一個分數，由高到低取前幾段。完全沒有相同的詞就不回傳。"""
    chunks = load_chunks()
    docs = [Counter(words(c["source"].replace(".md", "") + " " + c["text"])) for c in chunks]
    average = sum(d.total() for d in docs) / len(docs)
    for c, d in zip(chunks, docs):
        c["hits"] = {}
        for w in set(words(question)) & set(d):
            found_in = sum(w in x for x in docs)  # 幾段有這個詞
            rare = math.log(1 + (len(docs) - found_in + 0.5) / (found_in + 0.5))  # 越少見，分數越高
            times = d[w] * (K1 + 1) / (d[w] + K1 * (1 - B + B * d.total() / average))  # 出現次數，依段落長度調整
            c["hits"][w] = round(rare * times, 2)
        c["score"] = round(sum(c["hits"].values()), 2)
    return sorted((c for c in chunks if c["hits"]), key=lambda c: -c["score"])[:top]


def search_rules(query):
    """給 AI 用的工具：只回段落和出處，不回分數。"""
    return {"passages": [{"source": c["source"], "text": c["text"]} for c in search(query)]}


def build_prompt(question, chunks):
    """把找到的段落和問題組在一起，就是 RAG 送給模型的內容。"""
    material = "\n\n".join(f"【{c['source']}】\n{c['text']}" for c in chunks) or "（沒有找到相關段落）"
    return (f"只根據下面的資料回答，並註明出處。資料裡沒有答案，就說查不到。\n\n"
            f"{material}\n\n問題：{question}")


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else "逾期罰款怎麼算？"
    found = search(q)
    print(f"[問題] {q}\n[切詞] {'、'.join(words(q))}\n[檢索] 共 {len(load_chunks())} 段，取前 {len(found)} 段")
    for n, c in enumerate(found, 1):
        detail = " + ".join(f"{w} {s}" for w, s in sorted(c["hits"].items(), key=lambda x: -x[1]))
        print(f"  {n}. {c['score']:.2f} 分　{c['source']}\n     {detail}")
    print("\n[送給模型的提示]（這支程式到這裡為止，沒有呼叫模型）\n" + "-" * 40)
    print(build_prompt(q, found))
