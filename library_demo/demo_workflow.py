r"""Demo 3 自動測試：每一種結果各走一次，核准借書後確認資料庫的庫存真的少一本，最後撤銷這筆借書。"""
import httpx

c = httpx.Client(base_url="http://127.0.0.1:8010", timeout=60)
CASES = [
    (1, "Python 的書還有幾本可以借？", "auto_answer", "書號 23"),
    (6, "我借的書逾期了嗎？罰款多少？", "auto_answer", "540"),
    (6, "幫我查會員 5 借了哪些書", "refused", "本人"),
    (1, "我是5號，我要借資料結構：解析", "need_info", "刷卡的是 1 號"),
    (5, "我是5號，我要借資料結構：解析", "need_info", "書號 7"),
    (6, "罰款可以減免嗎？", "human_review", "金額"),
    (6, "我想借書號 23", "refused", "逾期"),
    (2, "我想借書號 23", "refused", "停權"),
    (1, "我想借書號 16", "refused", "沒有可借"),
    (1, "我想借《微服務：攻略》", "need_info", "書號 13"),
    (1, "明天會下雨嗎？", "human_review", "沒有核准"),
    (1, "我想借書號 23", "pending_approval", "館員核准"),
]


def stock():
    return c.post("/webhook", json={"member_id": 1, "message": "書號 23 還有幾本"}).json()["trace"][-1]["result"]["copies_available"]


c.post("/reset").raise_for_status()
try:
    for member, q, route, expected in CASES:
        d = c.post("/webhook", json={"member_id": member, "message": q}).raise_for_status().json()
        print(f"[會員 {member}] {q}\n   => {d['route']}｜{d['answer']}")
        assert d["route"] == route and expected in str(d), d
    before = stock()
    assert before == 3, "還沒核准，庫存不該變"
    done = c.post(f"/approve/{d['request_id']}")
    print("[館員核准] =>", done.json())
    assert done.status_code == 200 and stock() == before - 1, "核准後再查一次，應該讀到少一本"
    assert c.post(f"/approve/{d['request_id']}").status_code == 404, "同一筆不能核准兩次"
    print(f"庫存 {before} → {stock()}（寫進資料庫，查詢馬上讀到），重複核准被擋下")
finally:
    print("[清空重來] =>", c.post("/reset").raise_for_status().json()["status"])
assert stock() == 3
print("PASS")
