"""圖書館的唯讀 REST API（:8010）。沒有 AI。Demo 1、2 都透過它查資料。"""
from fastapi import APIRouter, FastAPI, HTTPException

from library import dispatch

router = APIRouter()  # 8011 的 workflow.py 也掛同一組查詢，讀的是練習用複本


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


app = FastAPI(title="Library Lab API")
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "library-lab-api"}
