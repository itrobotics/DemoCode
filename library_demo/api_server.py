"""圖書館服務（:8010）。查詢 API 沒有 AI，Demo 1、2 透過它查資料；Demo 3 的櫃台流程也掛在這裡。"""
from fastapi import APIRouter, FastAPI, HTTPException

from library import dispatch

router = APIRouter()


def run(name, args):
    result = dispatch(name, args)
    if "error" in result:
        code = 404 if "not found" in result["error"] else 400 if "Invalid" in result["error"] else 500
        raise HTTPException(code, result["error"])
    return result


@router.get("/books")
def search_books(keyword: str = ""):
    return run("search_books", {"keyword": keyword})


@router.get("/books/{book_id}/availability")
def availability(book_id: int):
    return run("get_availability", {"book_id": book_id})


@router.get("/members/{member_id}/loans")
def loans(member_id: int):
    return run("get_member_loans", {"member_id": member_id})


@router.get("/members/{member_id}/borrow-check/{book_id}")
def borrow_check(member_id: int, book_id: int):
    """只檢查能不能借，不寫入。"""
    return run("check_borrow", {"member_id": member_id, "book_id": book_id})


@router.get("/rules")
def rules(query: str):
    """RAG：找出規章裡最相關的幾段，不產生答案。"""
    return run("search_rules", {"query": query})


app = FastAPI(title="Library Lab API")
app.include_router(router)

import workflow  # noqa: E402  Demo 3：/webhook、/approve、/reset、櫃台畫面

app.include_router(workflow.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "library-lab-api"}
