"""Đọc bảng đấu và chuyển vòng theo đồng hồ của SQL Server."""
import json
import logging
import os
from contextlib import closing

from backend.book_series import BOOK_SERIES
from backend.ghn_orders import transaction
from backend.online_database import connect_online_database
from backend.online_time import as_utc
from backend.product_urls import build_product_url

logger = logging.getLogger("bookstore.book_vote")


def advance_due(db):
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_ChuyenVongBinhChon")
        return cursor.fetchone()[0]


def run_vote_worker(stop):
    if not os.getenv("BOOKSTORE_ONLINE_SQL_USER") or not os.getenv("BOOKSTORE_ONLINE_SQL_PASSWORD"):
        return
    while not stop.is_set():
        try:
            with closing(connect_online_database()) as db:
                advance_due(db)
        except Exception:
            logger.exception("Không thể kiểm tra hạn bình chọn sách")
        stop.wait(30)


def read_game(db, customer=None):
    # Cũng xử lý vòng đến hạn sau khi khởi động lại hoặc khi chạy trực tiếp bằng Uvicorn.
    advance_due(db)
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_XemBinhChonSach ?", customer)
        header = cursor.fetchone()
        if not header:
            return None
        game_id, title, current, deadline, finished, now = header
        cursor.nextset()
        rounds = {}
        rows = cursor.fetchall()
        codes = {row[3] for row in rows if "tập" in row[4].lower()}
        titles = {}
        if codes:
            # Giữ tên từng tập cho bảng đấu cũ đã có nhiều tập của cùng bộ.
            cursor.execute(f"""
                WITH {BOOK_SERIES}
                SELECT B.BIA, MAX(B.TEN_BO)
                FROM BookSeries B JOIN OPENJSON(?) J ON J.value = B.MASP
                GROUP BY B.BIA HAVING COUNT(*) = 1 AND MAX(B.MASP) = B.BIA;
            """, json.dumps(sorted(codes), ensure_ascii=False))
            titles = dict(cursor.fetchall())
        for number, slot, winner, code, name, author, image, active, count, chosen in rows:
            name = titles.get(code, name)
            matches = rounds.setdefault(number, {})
            match = matches.setdefault(slot, {"slot": slot, "winner": winner, "books": []})
            match["books"].append({
                "code": code, "name": name, "author": author, "image": image,
                "url": build_product_url(code, name) if active else None,
                "votes": count, "chosen": bool(chosen),
            })
    return {
        "id": game_id, "title": title, "current": current, "deadline": as_utc(deadline),
        "finished": as_utc(finished), "now": as_utc(now),
        "rounds": [list(matches.values()) for matches in rounds.values()],
    }
