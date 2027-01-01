"""Unit tests for the scheduled online-order expiry transaction."""

import unittest

from backend.online_order_expiry import (
    complete_delivered_online_orders,
    expire_unpaid_vnpay_orders,
)


class FakeCursor:
    def __init__(self, orders):
        self.orders = orders
        self.statements = []
        self.closed = False
        self.rowcount = 1

    def execute(self, statement, *params):
        self.statements.append((statement, params))
        return self

    def fetchone(self):
        return (len(self.orders),) if "SELECT @expected" in self.statements[-1][0] else (0,)

    def fetchall(self):
        return list(self.orders)

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, orders):
        self.fake_cursor = FakeCursor(orders)
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class OnlineOrderExpiryTests(unittest.TestCase):
    def test_expiry_sweep_updates_all_related_rows_in_one_transaction(self):
        connection = FakeConnection([("DH-EXPIRED", "CHO_XAC_NHAN")])
        expired = expire_unpaid_vnpay_orders(lambda: connection, batch_size=900)

        self.assertEqual(expired, 1)
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertTrue(connection.closed)
        self.assertTrue(connection.fake_cursor.closed)

        statements = "\\n".join(sql for sql, _ in connection.fake_cursor.statements)
        self.assertIn("BookHubOnline:StockReservation", statements)
        self.assertIn("P.PHUONG_THUC = 'VNPAY'", statements)
        self.assertIn("P.TRANGTHAI = 'CHO_THANH_TOAN'", statements)
        self.assertIn("D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME())", statements)
        self.assertIn("TRANGTHAI = 'HET_HAN'", statements)
        self.assertIn("ELSE 'DA_GIAI_PHONG'", statements)
        self.assertIn("TRANGTHAI_THANH_TOAN = 'HET_HAN'", statements)
        self.assertIn("LICH_SU_DON_HANG", statements)
        self.assertEqual(connection.fake_cursor.statements[1][1], (500,))

    def test_batch_size_does_not_multiply_round_trips(self):
        connection = FakeConnection([(str(i), "CHO_XAC_NHAN") for i in range(100)])
        self.assertEqual(expire_unpaid_vnpay_orders(lambda: connection), 100)
        self.assertEqual(len(connection.fake_cursor.statements), 2)

    def test_expiry_sweep_returns_zero_when_no_orders_are_due(self):
        connection = FakeConnection([])
        self.assertEqual(expire_unpaid_vnpay_orders(lambda: connection), 0)
        self.assertTrue(connection.committed)
        self.assertTrue(connection.closed)


    def test_delivered_order_is_completed_after_24_hours_and_audit_is_written(self):
        connection = FakeConnection([("DH-DELIVERED",)])

        completed = complete_delivered_online_orders(lambda: connection, batch_size=900)

        self.assertEqual(completed, 1)
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertTrue(connection.closed)
        self.assertTrue(connection.fake_cursor.closed)
        statements = "\\n".join(sql for sql, _ in connection.fake_cursor.statements)
        self.assertIn("BookHubOnline:OrderCompletion", statements)
        self.assertEqual(connection.fake_cursor.statements[0][1], ("Exclusive",))
        self.assertIn("D.TRANGTHAI = 'DA_GIAO'", statements)
        self.assertIn("V.TRANGTHAI = 'GIAO_THANH_CONG'", statements)
        self.assertIn("DATEADD(hour, -24, DATEADD(HOUR, 7, SYSUTCDATETIME()))", statements)
        self.assertIn("SET TRANGTHAI = 'DA_HOAN_TAT'", statements)
        self.assertIn("BOOKHUB_AUTO_COMPLETE", statements)
        self.assertIn("sau 24 giờ", statements)
        self.assertEqual(connection.fake_cursor.statements[1][1], (500,))

    def test_completion_uses_only_updated_orders_for_history_in_one_batch(self):
        connection = FakeConnection([(str(i),) for i in range(100)])
        self.assertEqual(complete_delivered_online_orders(lambda: connection), 100)
        self.assertEqual(len(connection.fake_cursor.statements), 2)
        batch, args = connection.fake_cursor.statements[1]
        self.assertIn("OUTPUT INSERTED.MADH INTO @completed", batch)
        self.assertIn("FROM @completed", batch)
        self.assertIn("FROM dbo.DON_HANG_ONLINE AS Orders", batch)
        self.assertIn("ORDER BY D.NGAYCAPNHAT, D.MADH", batch)
        self.assertIn("vw_TrangThaiTraOnline", batch)
        self.assertEqual(args, (100,))

    def test_auto_completion_returns_zero_when_no_delivered_orders_are_due(self):
        connection = FakeConnection([])

        self.assertEqual(complete_delivered_online_orders(lambda: connection), 0)
        self.assertTrue(connection.committed)
        self.assertTrue(connection.closed)
        self.assertEqual(len(connection.fake_cursor.statements), 2)

    def test_auto_completion_rolls_back_when_application_lock_is_unavailable(self):
        connection = FakeConnection([])
        connection.fake_cursor.fetchone = lambda: (-1,)

        with self.assertRaisesRegex(RuntimeError, "khóa hoàn tất đơn hàng"):
            complete_delivered_online_orders(lambda: connection)

        self.assertTrue(connection.rolled_back)
        self.assertFalse(connection.committed)
        self.assertTrue(connection.closed)

    def test_expiry_sweep_rolls_back_when_application_lock_is_unavailable(self):
        connection = FakeConnection([])
        connection.fake_cursor.fetchone = lambda: (-1,)

        with self.assertRaisesRegex(RuntimeError, "khóa xử lý giữ hàng"):
            expire_unpaid_vnpay_orders(lambda: connection)

        self.assertTrue(connection.rolled_back)
        self.assertFalse(connection.committed)
        self.assertTrue(connection.closed)


if __name__ == "__main__":
    unittest.main()
