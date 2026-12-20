"""Admin quản lý cuộc bình chọn. Chỉ phiên khách hàng Shop mới được bỏ phiếu."""
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.book_series import BOOK_SERIES
from backend.book_vote import read_game
from backend.ghn_orders import transaction
from backend.routes.common import require_page
from backend.routes.storefront import (
    _require_customer_code, get_online_db, get_store_session, require_store_mutation,
)


def _private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


Code = Annotated[str, Field(min_length=1, max_length=20)]
Number = Annotated[int, Field(gt=0, le=2147483647)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class NewGame(Input):
    title: str = Field(min_length=1, max_length=120)
    books: list[Code] = Field(min_length=2)
    automatic: bool = True

    @field_validator("title")
    @classmethod
    def valid_title(cls, title):
        if not title.isprintable() or len(title.encode("utf-16-le")) > 240:
            raise ValueError("Tên cuộc bình chọn không hợp lệ.")
        return title

    @field_validator("books")
    @classmethod
    def valid_books(cls, books):
        if len(books) % 2 or len(set(code.casefold() for code in books)) != len(books):
            raise ValueError("Vui lòng chọn số chẵn tựa sách khác nhau.")
        return books


class Round(Input):
    game_id: Number
    round: Number


class Ballot(Round):
    slot: Number
    book: Code


def _write(db, sql, *args):
    with transaction(db) as cursor:
        cursor.execute(sql, *args)
        result = cursor.fetchone()[0]
        if result == "account":
            raise HTTPException(403, "Tài khoản không còn hoạt động.")
        if result != "ok":
            reason = {
                "active": "Đang có một cuộc bình chọn. Hãy chốt chung kết trước khi mở cuộc mới.",
                "invalid": "Danh sách hoặc cặp sách không hợp lệ. Hãy tải lại và kiểm tra.",
                "voted": "Bạn đã bình chọn cho cặp sách này.",
                "stale": "Vòng bình chọn đã thay đổi. Hãy xem kết quả mới nhất.",
            }.get(result, "Không thể cập nhật cuộc bình chọn.")
            raise HTTPException(409, reason)
    return {"ok": True}


def eligible_books(keyword: str, offset: int, db):
    term = keyword.strip()
    with transaction(db) as cursor:
        cursor.execute(f"""
            WITH {BOOK_SERIES}, Matches AS (
                SELECT DISTINCT COALESCE(B.BIA, S.MASP) AS MA, B.TEN_BO, B.SO_TAP
                FROM dbo.vw_SachBinhChon S
                LEFT JOIN BookSeries B ON B.MASP = S.MASP
                WHERE S.DANG_BAN=1 AND (?=N'' OR CHARINDEX(?,S.MASP)>0
                    OR CHARINDEX(?,S.TENSP COLLATE Vietnamese_CI_AI)>0
                    OR CHARINDEX(?,S.TAC_GIA COLLATE Vietnamese_CI_AI)>0)
            )
            SELECT S.MASP, COALESCE(M.TEN_BO, S.TENSP) AS TEN, S.TAC_GIA, M.SO_TAP
            FROM Matches M JOIN dbo.vw_SachBinhChon S ON S.MASP = M.MA
            ORDER BY TEN, S.MASP OFFSET ? ROWS FETCH NEXT 21 ROWS ONLY;
        """, term, term, term, term, offset)
        rows = cursor.fetchall()
    return {"more": len(rows) > 20, "items": [
        {"code": code, "name": name, "author": author, "volume_count": count}
        for code, name, author, count in rows[:20]
    ]}


def start(payload: NewGame, db):
    # Không cho gửi mã tập khác để đưa cùng bộ vào hai vị trí, kể cả khi danh mục vừa đổi.
    return _write(db, f"""
        DECLARE @books nvarchar(max) = ?, @invalid int;
        WITH {BOOK_SERIES}
        SELECT @invalid = COUNT(*) FROM OPENJSON(@books) J JOIN BookSeries B ON B.MASP = J.value
        WHERE B.MASP <> B.BIA;
        IF @invalid > 0 SELECT 'invalid';
        ELSE EXEC dbo.sp_MoBinhChonSach ?, @books, ?;
    """, json.dumps(payload.books, ensure_ascii=False), payload.title, payload.automatic)


def next_round(payload: Round, db):
    return _write(db, "EXEC dbo.sp_ChuyenVongBinhChon ?,?", payload.game_id, payload.round)


def vote(payload: Ballot, session: dict, db):
    customer = _require_customer_code(session)
    return _write(db, "EXEC dbo.sp_BinhChonSach ?,?,?,?,?", payload.game_id, payload.round,
                  payload.slot, customer, payload.book)


def create_router(authenticate):
    router = APIRouter(prefix="/api/v1", tags=["book-vote"], dependencies=[Depends(_private)])

    def manager_db(context=Depends(authenticate)):
        require_page(context, "book_vote")
        return context.db.get_connection()

    @router.get("/book-vote/books")
    def catalog(keyword: str = Query("", max_length=150), offset: int = Query(0, ge=0, le=2147483647),
                db=Depends(manager_db)):
        return eligible_books(keyword, offset, db)

    @router.get("/book-vote")
    def dashboard(db=Depends(manager_db)):
        return {"game": read_game(db)}

    @router.post("/book-vote", status_code=201)
    def open_game(payload: NewGame, db=Depends(manager_db)):
        return start(payload, db)

    @router.post("/book-vote/next")
    def advance(payload: Round, db=Depends(manager_db)):
        return next_round(payload, db)

    @router.get("/storefront/book-vote")
    def storefront(session: dict = Depends(get_store_session), db=Depends(get_online_db)):
        return {"game": read_game(db, session.get("customer_code"))}

    @router.post("/storefront/book-vote")
    def cast_ballot(payload: Ballot, session: dict = Depends(require_store_mutation), db=Depends(get_online_db)):
        return vote(payload, session, db)

    return router
