"""Admin quản lý cuộc bình chọn. Chỉ phiên khách hàng Shop mới được bỏ phiếu."""
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.product_groups import VOTE_GROUPS
from backend.book_vote import game_history, read_game
from backend.ghn_orders import transaction
from backend.routes.common import require_page
from backend.routes.storefront import (
    _require_customer_code, get_online_db, get_store_session, require_store_mutation,
)


def _private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


Code = Annotated[str, Field(min_length=1, max_length=20)]
Number = Annotated[int, Field(gt=0, le=2147483647)]
GameId = Annotated[int, Path(gt=0, le=2147483647)]
Before = Annotated[int | None, Query(gt=0, le=2147483647)]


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
        if len(books).bit_count() != 1:
            raise ValueError("phải có 2, 4, 8, 16, 32… cuốn để mỗi sách đều có đối thủ ngay từ vòng đầu.")
        if len(set(code.casefold() for code in books)) != len(books):
            raise ValueError("không được có tựa sách trùng nhau.")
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


def eligible_books(keyword: str, offset: int, db, limit: int = 30):
    term = keyword.strip()
    with transaction(db) as cursor:
        cursor.execute(f"""
            WITH {VOTE_GROUPS}, Matches AS (
                SELECT DISTINCT COALESCE(B.DAI_DIEN, S.MASP) AS MA, B.TENNHOM, B.SO_SP
                FROM dbo.vw_SachBinhChon S
                LEFT JOIN ProductGroups B ON B.MASP = S.MASP
                WHERE S.DANG_BAN=1 AND (?=N'' OR CHARINDEX(?,S.MASP)>0
                    OR CHARINDEX(?,CONCAT(S.TENSP, N' ', B.TENNHOM) COLLATE Vietnamese_CI_AI)>0
                    OR CHARINDEX(?,S.TAC_GIA COLLATE Vietnamese_CI_AI)>0)
            )
            SELECT S.MASP, COALESCE(M.TENNHOM, S.TENSP) AS TEN, S.TAC_GIA, M.SO_SP, COUNT_BIG(*) OVER ()
            FROM Matches M JOIN dbo.vw_SachBinhChon S ON S.MASP = M.MA
            ORDER BY dbo.fn_KhoaSapXepTuNhien(COALESCE(M.TENNHOM, S.TENSP)) COLLATE Vietnamese_CI_AS,
                     S.MASP OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """, term, term, term, term, offset, limit)
        rows = cursor.fetchall()
    total = rows[0][-1] if rows else 0
    return {"total": total, "more": offset + len(rows) < total, "items": [
        {"code": code, "name": name, "author": author, "group_size": count}
        for code, name, author, count, _ in rows
    ]}


def start(payload: NewGame, db):
    # Chỉ chấp nhận mã đại diện hiện tại của mỗi nhóm trong cuộc mới.
    return _write(db, f"""
        DECLARE @books nvarchar(max) = ?, @invalid int;
        WITH {VOTE_GROUPS}
        SELECT @invalid = COUNT(*) FROM OPENJSON(@books) J JOIN ProductGroups B ON B.MASP = J.value
        WHERE B.MASP <> B.DAI_DIEN;
        IF @invalid > 0 SELECT 'invalid';
        ELSE EXEC dbo.sp_MoBinhChonSach ?, @books, ?;
    """, json.dumps(payload.books, ensure_ascii=False), payload.title, payload.automatic)


def next_round(payload: Round, db):
    return _write(db, "EXEC dbo.sp_ChuyenVongBinhChon ?,?", payload.game_id, payload.round)


def close_game(payload: Round, db, *, cancel: bool):
    return _write(db, "EXEC dbo.sp_DongBinhChonSach ?,?,?", payload.game_id, payload.round, cancel)


def finished_game(db, game_id, customer=None, *, manager=False):
    game = read_game(db, customer, game_id=game_id, manager=manager)
    if not game:
        raise HTTPException(404, "Không tìm thấy cuộc bình chọn đã kết thúc.")
    return {"game": game}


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
                limit: int = Query(30, ge=1, le=100), db=Depends(manager_db)):
        return eligible_books(keyword, offset, db, limit)

    @router.get("/book-vote")
    def dashboard(db=Depends(manager_db)):
        return {"game": read_game(db)}

    @router.get("/book-vote/history")
    def history(before: Before = None, db=Depends(manager_db)):
        return game_history(db, before, manager=True)

    @router.get("/book-vote/history/{game_id}")
    def result(game_id: GameId, db=Depends(manager_db)):
        return finished_game(db, game_id, manager=True)

    @router.post("/book-vote", status_code=201)
    def open_game(payload: NewGame, db=Depends(manager_db)):
        return start(payload, db)

    @router.post("/book-vote/next")
    def advance(payload: Round, db=Depends(manager_db)):
        return next_round(payload, db)

    @router.post("/book-vote/cancel")
    def cancel_poll(payload: Round, db=Depends(manager_db)):
        return close_game(payload, db, cancel=True)

    @router.post("/book-vote/close")
    def close_poll(payload: Round, db=Depends(manager_db)):
        return close_game(payload, db, cancel=False)

    @router.get("/storefront/book-vote")
    def storefront(session: dict = Depends(get_store_session), db=Depends(get_online_db)):
        return {"game": read_game(db, session.get("customer_code"))}

    @router.get("/storefront/book-vote/history", dependencies=[Depends(get_store_session)])
    def shop_history(before: Before = None, db=Depends(get_online_db)):
        return game_history(db, before)

    @router.get("/storefront/book-vote/history/{game_id}")
    def shop_result(game_id: GameId, session: dict = Depends(get_store_session), db=Depends(get_online_db)):
        return finished_game(db, game_id, session.get("customer_code"))

    @router.post("/storefront/book-vote")
    def cast_ballot(payload: Ballot, session: dict = Depends(require_store_mutation), db=Depends(get_online_db)):
        return vote(payload, session, db)

    return router
