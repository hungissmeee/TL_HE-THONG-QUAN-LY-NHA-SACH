"""Đọc bảng đấu và chuyển vòng theo đồng hồ của SQL Server."""
import json
import logging
import os
from contextlib import closing

from backend.product_groups import VOTE_GROUPS
from backend.ghn_orders import transaction
from backend.online_database import connect_online_database
from backend.online_time import as_vietnam_time
from backend.product_urls import build_product_url

logger = logging.getLogger("bookstore.book_vote")
_CLOSURES = {"DONG": "closed", "HUY": "cancelled"}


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


def game_history(db, before=None, *, manager=False):
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_LichSuBinhChonSach ?, ?", before, manager)
        rows = cursor.fetchall()
    return {"more": len(rows) > 10, "items": [
        {"id": game_id, "title": title, "started": as_vietnam_time(started),
         "finished": as_vietnam_time(finished), "round_count": rounds, "closure": _CLOSURES.get(closure)}
        for game_id, title, started, finished, rounds, closure in rows[:10]
    ]}


def read_game(db, customer=None, *, game_id=None, manager=False):
    # Chỉ kiểm tra hạn khi xem cuộc mới nhất. Xem lịch sử không làm chuyển vòng.
    if game_id is None:
        advance_due(db)
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_XemBinhChonSach ?, ?, ?", customer, game_id, manager)
        header = cursor.fetchone()
        if not header:
            return None
        game_id, title, current, deadline, finished, now, closure = header
        cursor.nextset()
        rounds = {}
        starts = {}
        rows = cursor.fetchall()
        codes = {row[3] for row in rows}
        titles = {}
        if codes:
            # Giữ tên riêng nếu bảng đấu đã có nhiều sách của cùng một nhóm.
            cursor.execute(f"""
                WITH {VOTE_GROUPS}
                SELECT B.DAI_DIEN, MAX(B.TENNHOM)
                FROM ProductGroups B JOIN OPENJSON(?) J ON J.value = B.MASP
                GROUP BY B.DAI_DIEN HAVING COUNT(*) = 1 AND MAX(B.MASP) = B.DAI_DIEN;
            """, json.dumps(sorted(codes), ensure_ascii=False))
            titles = dict(cursor.fetchall())
        for number, slot, winner, code, name, author, image, active, count, chosen, started in rows:
            name = titles.get(code, name)
            starts[number] = started
            matches = rounds.setdefault(number, {})
            match = matches.setdefault(slot, {"slot": slot, "winner": winner, "books": []})
            match["books"].append({
                "code": code, "name": name, "author": author, "image": image,
                "url": build_product_url(code, name) if active else None,
                "votes": count, "chosen": bool(chosen),
            })
    return {
        "id": game_id, "title": title, "current": current, "deadline": as_vietnam_time(deadline),
        "finished": as_vietnam_time(finished), "now": as_vietnam_time(now), "closure": _CLOSURES.get(closure),
        "round_starts": [as_vietnam_time(starts[number]) for number in rounds],
        "rounds": [list(matches.values()) for matches in rounds.values()],
    }
