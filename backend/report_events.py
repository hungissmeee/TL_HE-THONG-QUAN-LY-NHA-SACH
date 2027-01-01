"""Signal invalidation to visible dashboards and reports on this API worker."""

import asyncio


class ReportEvents:
    def __init__(self):
        self._change = asyncio.Event()

    def publish(self):
        # Called on the ASGI loop. Wake every reader, coalescing bursts without
        # retaining transaction details or a queue per client.
        self._change.set()
        self._change = asyncio.Event()

    async def stream(self):
        changed = self._change
        yield "retry: 2000\ndata: sync\n\n"
        while True:
            try:
                await asyncio.wait_for(changed.wait(), timeout=20)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
            else:
                changed = self._change
                yield "data: sync\n\n"


def changes_reports(request):
    """Match registered route templates after a successful response."""
    if request.method == "GET":
        return getattr(request.state, "payment_processed", False)
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return False
    path = getattr(request.scope.get("route"), "path", "").removeprefix("/api/v1/")
    group, _, action = path.partition("/")
    if group in {"invoice-drafts", "import-drafts", "issue-drafts", "product-drafts"}:
        return action.endswith("/save")
    if group == "storefront":
        return action in {"orders", "orders/{order_code}/cancel", "orders/{order_code}/complete",
                          "shipping/ghn/webhook", "auth/register", "auth/profile"}
    if group == "invoices":
        return not action or action.endswith("/cancel")
    if action.endswith(("preview", "/label")) or "/images" in action:
        return False
    return group in {"returns", "imports", "stock-issues", "online-orders", "products",
                     "shifts", "customers", "promotions"}
