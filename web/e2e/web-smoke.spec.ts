import { expect, test } from "@playwright/test";
import { BinaryBitmap, DecodeHintType, HybridBinarizer, QRCodeReader, RGBLuminanceSource } from "@zxing/library";

const manager = {
  authenticated: true,
  user: {
    username: "QL001",
    employee_code: "QL001",
    employee_name: "Quản lý thử nghiệm",
    role: "Quản lý",
    phone: null,
  },
  permissions: [
    "home", "products", "product_groups", "suppliers", "imports", "stock_issues", "invoices", "returns",
    "promotions", "authors", "genres", "publishers", "brands",
    "employees", "shifts", "report_center", "online_orders", "chat",
  ],
  csrf_cookie_name: "bookstore_csrf",
};

const reportGroups = {
  groups: [
    {
      title: "BÁO CÁO BÁN HÀNG",
      items: [
        { key: "daily_sales", title: "Báo cáo cuối ngày", search: true, today_only: true },
        { key: "sales_time", title: "Bán hàng theo thời gian", period: true },
      ],
    },
    {
      title: "BÁO CÁO HÀNG HÓA / KHO",
      items: [
        { key: "current_inventory", title: "Tồn kho hiện tại", no_date: true, search: true, stock_filter: true },
        { key: "stock_movement", title: "Báo cáo nhập xuất tồn", search: true },
      ],
    },
  ],
};

const dailySales = {
  key: "daily_sales",
  start_date: "2026-12-01", end_date: "2026-12-01",
  caption: "01/12/2026 · Giờ Việt Nam",
  totals: { 2: 2, 3: 200, 4: 0, 5: 200, 6: 0, 7: 200, 14: 0, 15: 200 },
  title: "BÁO CÁO CUỐI NGÀY BÁN HÀNG",
  headers: [
    "Mã chứng từ", "Thời gian", "SL sản phẩm", "Doanh thu", "Giảm giá",
    "Thực thu", "Tiền hoàn", "Doanh thu sau hoàn", "Nhân viên", "Ca",
    "Trạng thái", "Loại chứng từ", "Hình thức thanh toán", "Mã VNPAY", "Thu tiền mặt", "Thu chuyển khoản",
  ],
  rows: [
    ["HD000001", "2026-12-01T10:00:00", 2, 200, 0, 200, 0, 200, "NV001", "Ca 1", "Hợp lệ", "Bán hàng", "Chuyển khoản · VNPAY", "001234", 0, 200],
    ["HD000002", "2026-12-01T10:30:00", 1, 100, 0, 0, 0, 0, "NV001", "Ca 1", "Đã hủy", "Bán hàng", "Tiền mặt", null, 0, 0],
  ],
  money_cols: [3, 4, 5, 6, 7, 14, 15],
  number_cols: [2],
  date_cols: [1],
  percent_cols: [],
  sum_cols: [2, 3, 4, 5, 6, 7, 14, 15],
  period: false,
  period_value: "day",
  no_date: false,
};

const datePresetLabels = ["Tháng này", "Hôm nay", "Hôm qua", "7 ngày qua", "30 ngày qua", "Tuần này",
  "Tháng trước", "Quý này", "Quý trước", "Quý 1", "Quý 2", "Quý 3", "Quý 4", "Năm nay", "Toàn bộ", "Tùy chọn"];

const salesOverview = {
  updated_at: "2026-12-12T15:32:00+07:00", today: "2026-12-12",
  totals: {
    day: {start:"2026-12-12",amount:8490000,counter:5210000,shop:3280000,orders:42,delivered:12},
    month: {start:"2026-12-01",amount:81320000,counter:51020000,shop:30300000,orders:384,delivered:142},
    quarter: {start:"2026-10-01",amount:396780000,counter:240560000,shop:156220000,orders:1837,delivered:689},
  },
  daily: [606,575,709,460,690,740,510,750,975,568,700,849]
    .map((amount,i) => ({date:"2026-12-" + String(i+1).padStart(2,"0"), amount:amount * 10000})),
  monthly: [{date:"2026-10",amount:145720000},{date:"2026-11",amount:169740000},{date:"2026-12",amount:81320000}],
};

const bestOverview = {
  start: "2026-12-01", end: "2026-12-12",
  groups: ["Thám tử lừng danh Conan","Bút bi Thiên Long","Tập học sinh","Doraemon","Bút màu","Sổ tay"]
    .map((name, i) => {
      const counter = [138,150,89,64,53,35][i], shop = [96,47,62,59,32,18][i];
      return {code: String(i+1), name, counter, shop, total:counter+shop};
    }),
  products: [{code:"SP08",name:"Bút bi",counter:48,shop:22,total:70,available:0},{code:"SP01",name:"Bút bi",counter:23,shop:10,total:33,available:4}],
};

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/system/time", route => route.fulfill({ json: { server_time: new Date().toISOString() } }));
  await page.route("**/api/v1/overview/sales", route => route.fulfill({json:salesOverview}));
  await page.route("**/api/v1/overview/stock-alerts?*",route=>route.fulfill({json:{
    start:"2026-11-12",end:"2026-12-11",items:[],sales_series:[],
  }}));
  await page.route("**/api/v1/overview/best-sellers?*", route => route.fulfill({json:bestOverview}));
  await page.route("**/api/v1/products/images/revision",route=>route.fulfill({json:{files:"a",catalog:"a"}}));
  await page.route("**/api/v1/chat/events", route => route.fulfill({ status: 204 }));
  await page.route("**/api/v1/chat/conversations?*", route => route.fulfill({ json: { items: [], pending: 0, total: 0 } }));
});

async function mockManagerSession(page: import("@playwright/test").Page) {
  await page.route("**/api/v1/online-orders/settings/internal-shipping", route =>
    route.fulfill({ json: { available: false } }));
  await page.route("**/api/v1/overview/orders", route =>
    route.fulfill({ json: { counts: {}, unpaid: 0, work: { group: "confirm", confirm: 0, ongoing: 0, items: [] } } }));
  await page.route("**/api/v1/overview/stock?*", route =>
    route.fulfill({ json: { items: [], low: 0, out: 0, threshold: 5 } }));
  await page.addInitScript(() => {
    document.cookie = "bookstore_csrf=e2e-csrf-token; path=/; SameSite=Lax";
  });
  await page.route("**/api/v1/auth/me", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(manager),
  }));
}

async function mockProductNavigation(page: import("@playwright/test").Page) {
  await page.route(url => url.pathname === "/api/v1/products", route =>
    route.fulfill({ json: { items: [], keyword: "" } }));
  await page.route("**/api/v1/products/permissions", route =>
    route.fulfill({ json: { can_add: true, can_edit: true, can_delete: true, can_edit_sale_price: true } }));
}

test("admin uses the store brand and only searches authorized functions", async ({ page }) => {
  await mockManagerSession(page);
  await mockProductNavigation(page);
  await page.goto("/");
  await expect(page.locator("body")).toHaveCSS("font-size","17.5px");
  await expect(page.locator(".admin-actions > button").first()).toHaveCSS("font-size","16.25px");
  await expect(page.locator(".admin-header .shop-brand-mark")).toHaveText("LV");
  await expect(page.getByRole("heading", { name: "Tổng quan" })).toBeVisible();
  const search = page.getByRole("searchbox", { name: "Tìm chức năng" });
  await search.fill("nhan vien");
  await expect(page.getByRole("navigation").getByRole("button")).toHaveText(["Nhân viên"]);
  await search.fill("binh chon sach");
  await expect(page.getByText("Không tìm thấy chức năng.")).toBeVisible();
  await search.fill("don hang");
  await expect(page.getByRole("navigation").getByRole("button")).toHaveText(["Đơn hàng online"]);
  await search.fill("san pham");
  await search.press("Enter");
  await expect(page.getByRole("heading", { name: "Sản phẩm" })).toBeVisible();
  await expect(search).toHaveValue("");
  await page.getByRole("button", { name: "Nhà sách Lạc Việt – Trang quản trị" }).click();
  await expect(page.getByRole("heading", { name: "Tổng quan" })).toBeVisible();
});

test("staff clock uses SQL time, rolls over at Vietnam midnight and recovers after a failed sync", async ({ page }) => {
  await mockManagerSession(page);
  await page.clock.install({ time: new Date("2030-01-01T12:00:00Z") });
  await page.clock.pauseAt(new Date("2030-01-01T12:00:01Z"));
  let requests = 0;
  await page.route("**/api/v1/system/time", route => {
    requests++;
    if (requests === 2) return route.fulfill({ status: 503, json: {} });
    return route.fulfill({ json: { server_time: requests === 1 ? "2026-12-31T23:59:59+07:00" : "2027-01-01T06:07:08+00:00" } });
  });
  await page.goto("/");
  const strip = page.locator(".admin-strip");
  const clock = strip.getByRole("timer");
  await expect(strip).toContainText("Giờ hệ thống");
  await page.clock.runFor(1);
  await expect(clock).toHaveText("31/12/2026 23:59:59");
  await page.clock.runFor(1000);
  await expect(clock).toHaveText("01/01/2027 00:00:00");
  expect(requests).toBe(1);
  await page.clock.fastForward(59000);
  await expect(clock).toHaveText("Chưa đồng bộ");
  await page.clock.fastForward(10000);
  await expect(clock).toHaveText("01/01/2027 13:07:08");
  for (const width of [1280, 851, 641, 390, 320]) {
    await page.setViewportSize({width, height: 800});
    await expect(clock).toBeInViewport({ ratio: 1 });
    expect(await strip.evaluate(el => el.scrollWidth <= el.clientWidth)).toBeTruthy();
  }
});

test("staff sign-in uses the store branding and fits small screens", async ({ page }) => {
  await page.route("**/api/v1/auth/me", route => route.fulfill({status:401, json:{}}));
  await page.setViewportSize({width:320, height:640});
  await page.goto("/");
  await expect(page.locator(".login-card .shop-brand-mark")).toHaveText("LV");
  await expect(page.getByRole("button", { name: "Đăng nhập" })).toBeDisabled();
  await expect(page.getByLabel("Tài khoản")).toBeVisible();
  const password = page.getByLabel("Mật khẩu");
  await password.fill("Example_123!");
  await expect(password).toHaveAttribute("type", "password");
  await page.getByRole("button", {name:"Hiện mật khẩu"}).click();
  await expect(password).toHaveAttribute("type", "text");
  await expect(password).toHaveValue("Example_123!");
  await page.getByRole("button", {name:"Ẩn mật khẩu"}).press("Enter");
  await expect(password).toHaveAttribute("type", "password");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});

test("restores the last active module after browser reload", async ({ page }) => {
  await mockManagerSession(page);
  await mockProductNavigation(page);
  await page.goto("/");

  await page.getByRole("button", { name: "Sản phẩm", exact: true }).click();
  await expect(page.locator(".topbar-page-title")).toHaveText("Sản phẩm");
  await expect.poll(() => page.evaluate(() => localStorage.getItem("bookhub.activePage"))).toBe("products");

  await page.reload();
  await expect(page.locator(".topbar-page-title")).toHaveText("Sản phẩm");
  await expect(page.getByRole("button", { name: "Sản phẩm", exact: true })).toHaveClass(/nav-item-active/);
});

test("reports page loads report rows, totals and downloads XLSX", async ({ page }) => {
  await mockManagerSession(page);
  await mockProductNavigation(page);
  await page.route("**/api/v1/reports", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(reportGroups),
  }));
  await page.route(url => new URL(url).pathname === "/api/v1/reports/daily_sales/export.xlsx", route => route.fulfill({
    status: 200,
    contentType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    headers: { "Content-Disposition": 'attachment; filename="bookstore_daily_sales.xlsx"' },
    body: Buffer.from("e2e-xlsx-file"),
  }));
  await page.route(url => {
    const pathname = new URL(url).pathname;
    return ["/api/v1/reports/daily_sales", "/api/v1/reports/current_inventory", "/api/v1/reports/stock_movement"].includes(pathname);
  }, route => {
    const pathname = new URL(route.request().url()).pathname;
    const isInventory = pathname.endsWith("/current_inventory");
    const isStockMovement = pathname.endsWith("/stock_movement");
    const payload = isInventory ? {
      ...dailySales,
      key: "current_inventory",
      title: "BÁO CÁO TỒN KHO HIỆN TẠI",
      headers: ["STT", "Mã hàng", "Tên hàng hóa", "ĐVT", "Số lượng tồn", "Giá trị tồn"],
      rows: [[1, "SP000001", "Sách thử nghiệm", "Quyển", 12, 180000]],
      money_cols: [5], number_cols: [0, 4], date_cols: [], percent_cols: [], sum_cols: [4, 5],
      no_date: true, search: true, stock_filter: true, group_headers: [],
    } : isStockMovement ? {
      ...dailySales,
      key: "stock_movement",
      title: "BÁO CÁO NHẬP – XUẤT – TỒN KHO",
      headers: ["Mã hàng", "Tên hàng", "ĐVT", "Số lượng", "Giá trị*", "Số lượng", "Giá trị", "Số lượng", "Giá trị*", "Số lượng", "Giá trị*"],
      rows: [["SP000001", "Sách thử nghiệm", "Quyển", 1, 10000, 3, 30000, 2, 20000, 2, 20000]],
      money_cols: [4, 6, 8, 10], number_cols: [3, 5, 7, 9], date_cols: [], percent_cols: [], sum_cols: [3,4,5,6,7,8,9,10],
      no_date: false, search: true, group_headers: [
        { start: 0, end: 2, label: "Thông tin hàng hóa" },
        { start: 3, end: 4, label: "Tồn đầu kỳ" },
        { start: 5, end: 6, label: "Nhập trong kỳ" },
        { start: 7, end: 8, label: "Xuất trong kỳ" },
        { start: 9, end: 10, label: "Tồn cuối kỳ" },
      ],
    } : dailySales;
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(payload) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "BÁO CÁO" }).click();
  await page.getByRole("button", { name: "Trung tâm báo cáo" }).click();
  await page.getByRole("button",{name:"Bộ lọc",exact:true}).click();
  await expect(page.getByLabel("Lọc nhanh")).toHaveCount(0);
  await expect(page.locator(".report-filters input[type=date]")).toHaveCount(0);
  await expect(page.getByLabel("Tổng hợp")).toHaveCount(0);
  await expect(page.getByLabel("Từ khóa")).toBeVisible();
  await expect(page.locator(".report-heading")).toContainText("Hôm nay · 01/12/2026");
  await expect(page.locator(".report-table")).toHaveCount(0);
  await expect(page.locator(".chart-time .time-hit")).toHaveCount(24);
  await expect(page.locator(".chart-time .time-gap")).toHaveCount(23);
  await expect(page.locator(".chart-readout")).toBeHidden();
  await page.locator(".chart-time .time-hit").nth(10).hover();
  await expect(page.locator(".chart-readout")).toHaveText("10:00200 đ");
  await page.locator(".chart-title").hover();
  await expect(page.locator(".chart-readout")).toBeHidden();
  await expect(page.locator(".chart-readout")).toHaveCSS("justify-content", /^(?:flex|flow)-start$/);
  await expect(page.locator(".chart-readout + .chart-title + .chart-axes .chart-plot")).toBeVisible();
  await expect(page.locator(".chart-findings")).toContainText("Đã loại 1 chứng từ không hợp lệ");
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  await expect(page.locator(".report-table tfoot td").nth(5)).toHaveText("200 đ");
  await expect(page.getByText("HD000001")).toBeVisible();
  await expect(page.getByText("HD000002")).toBeVisible();
  await expect(page.locator(".report-summary dt").nth(1)).toHaveText("Thu chuyển khoản");
  await expect(page.locator(".report-summary dd").nth(1)).toHaveText("200 đ");
  await expect(page.locator(".report-table tbody tr").first().locator("td").nth(2)).toHaveText("Chuyển khoản · VNPAY");
  await expect(page.getByRole("cell", {name:"001234"})).toBeVisible();
  await expect(page.getByRole("cell", { name: "TỔNG CỘNG" })).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  const request = page.waitForRequest(url => url.url().includes("/daily_sales/export.xlsx"));
  await page.getByRole("button", { name: "Xuất Excel" }).click();
  expect(new URL((await request).url()).search).toBe("?start_date=2026-12-01&end_date=2026-12-01");
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("bookstore_daily_sales.xlsx");

  const reportType = page.getByLabel("Loại báo cáo");
  await expect(reportType.locator("option")).toHaveCount(2);
  await expect(reportType.locator("option").nth(0)).toHaveText("Báo cáo cuối ngày");
  await expect(reportType.locator("option").nth(1)).toHaveText("Bán hàng theo thời gian");
  await page.getByLabel("Nhóm báo cáo").selectOption("BÁO CÁO HÀNG HÓA / KHO");
  await expect(reportType.locator("option")).toHaveCount(2);
  await expect(reportType.locator("option").nth(0)).toHaveText("Tồn kho hiện tại");
  await expect(reportType.locator("option").nth(1)).toHaveText("Báo cáo nhập xuất tồn");
  await expect(page.getByText("SP000001")).toBeVisible();
  await expect(page.getByLabel("Lọc nhanh")).toHaveCount(0);
  await expect(page.getByLabel("Tình trạng kho")).toBeVisible();
  await reportType.selectOption("stock_movement");
  await expect(page.getByLabel("Lọc nhanh")).toHaveValue("this_month");
  await expect(page.getByText("Thông tin hàng hóa")).toBeVisible();
  const yesterday=page.waitForRequest(req=>req.url().includes("/reports/stock_movement?"));
  await page.getByLabel("Lọc nhanh").selectOption("yesterday");
  const query=new URL((await yesterday).url()).searchParams;
  expect(query.get("start_date")).toEqual(query.get("end_date"));
  await expect(page.getByLabel("Đến ngày")).not.toHaveValue("");
  await expect(page.getByRole("button", { name: "Xuất Excel" })).toBeEnabled();
  await expect(page.getByText("Tồn đầu kỳ",{exact:true})).toBeVisible();
  await expect(page.getByText("Nhập trong kỳ",{exact:true})).toBeVisible();
  const stockTable = page.locator(".report-table-stock-movement");
  await expect(stockTable.locator("thead tr")).toHaveCount(2);
  await expect(stockTable.locator("thead tr").first().locator("th")).toHaveCount(5);
  await expect(stockTable.locator("thead tr").nth(1).locator("th")).toHaveCount(8);
  await expect(stockTable.locator("thead tr").first().locator("th").first()).toHaveAttribute("colspan", "3");
  await expect(stockTable.locator("thead tr").first().locator("th").first()).toHaveAttribute("rowspan", "2");
  await expect(stockTable.locator("thead tr").first()).toContainText("Thông tin hàng hóa");
  await expect(stockTable.locator("thead tr").first()).toContainText("Tồn đầu kỳ");
  await expect(stockTable.locator("thead tr").first()).toContainText("Nhập trong kỳ");
  await expect(stockTable.locator("thead tr").first()).toContainText("Xuất trong kỳ");
  await expect(stockTable.locator("thead tr").first()).toContainText("Tồn cuối kỳ");
  await expect(stockTable.locator("tbody tr").first().locator("td").nth(4)).toHaveText("10.000 đ");
  await expect(stockTable.locator("tfoot tr td").first()).toHaveText("TỔNG CỘNG");

  await expect(page.getByLabel("Lọc nhanh")).toHaveValue("yesterday");
  await page.getByRole("button", { name: "Sản phẩm", exact: true }).click();
  await expect(page.locator(".topbar-page-title")).toHaveText("Sản phẩm");
  await page.getByRole("button", { name: "Trung tâm báo cáo", exact: true }).click();
  await expect(page.getByLabel("Loại báo cáo")).toHaveValue("stock_movement");
  await expect(page.getByLabel("Lọc nhanh")).toHaveValue("yesterday");

  await page.reload();
  await expect(page.locator(".topbar-page-title")).toHaveText("Trung tâm báo cáo");
  await expect(page.getByLabel("Loại báo cáo")).toHaveValue("stock_movement");
  await expect(page.getByLabel("Lọc nhanh")).toHaveValue("yesterday");
});

test("password dialog validates confirmation and submits current SQL password change", async ({ page }) => {
  await mockManagerSession(page);
  let submitted: Record<string, string> | null = null;
  await page.route("**/api/v1/auth/change-password", async route => {
    submitted = route.request().postDataJSON() as Record<string, string>;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ changed: true, message: "Đổi mật khẩu thành công." }),
    });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Đổi mật khẩu" }).click();
  const dialog = page.getByRole("dialog", { name: "Đổi mật khẩu" });
  await dialog.getByLabel("Mật khẩu hiện tại").fill("old-password");
  await dialog.getByLabel("Mật khẩu mới", { exact: true }).fill("new-password");
  await dialog.getByLabel("Xác nhận mật khẩu mới").fill("different-password");
  await dialog.getByRole("button", {name:"Hiện mật khẩu"}).nth(1).click();
  await expect(dialog.getByLabel("Mật khẩu mới", {exact:true})).toHaveAttribute("type", "text");
  await expect(dialog.locator('input[type="password"]')).toHaveCount(2);
  await expect(dialog.getByRole("alert")).toHaveCount(0);
  await dialog.getByRole("button", { name: "Đổi mật khẩu" }).click();
  await expect(dialog.getByText("Mật khẩu mới xác nhận không khớp.")).toBeVisible();
  expect(submitted).toBeNull();

  await dialog.getByLabel("Xác nhận mật khẩu mới").fill("new-password");
  await dialog.getByRole("button", { name: "Đổi mật khẩu" }).click();
  await expect(page.getByText("Đổi mật khẩu thành công.")).toBeVisible();
  expect(submitted).toEqual({
    current_password: "old-password",
    new_password: "new-password",
    confirm_password: "new-password",
  });
});

test("mobile sidebar collapses into a drawer and main content uses full width", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockManagerSession(page);
  await page.route(url => new URL(url).pathname === "/api/v1/reports", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(reportGroups),
  }));
  await page.route(url => new URL(url).pathname === "/api/v1/reports/daily_sales", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(dailySales),
  }));

  await page.goto("/");
  const sidebar = page.locator(".app-shell > .sidebar");
  const main = page.locator(".app-shell > .main-area");
  await expect(sidebar).toBeVisible();
  await expect(page.getByRole("button", { name: "Mở menu" })).toBeVisible();

  const closedLayout = await page.evaluate(() => {
    const side = document.querySelector(".app-shell > .sidebar")!.getBoundingClientRect();
    const content = document.querySelector(".app-shell > .main-area")!.getBoundingClientRect();
    return { sideRight: side.right, mainLeft: content.left, mainWidth: content.width, viewportWidth: window.innerWidth };
  });
  expect(closedLayout.sideRight).toBeLessThanOrEqual(0);
  expect(closedLayout.mainLeft).toBe(0);
  expect(closedLayout.mainWidth).toBeGreaterThanOrEqual(closedLayout.viewportWidth * 0.99);

  await page.getByRole("button", { name: "Mở menu" }).click();
  await expect(sidebar).toHaveClass(/sidebar-open/);
  await expect(page.locator(".app-shell > .sidebar-backdrop")).toBeVisible();
  await expect.poll(async () => {
    const rect = await sidebar.evaluate(element => element.getBoundingClientRect());
    return Math.abs(rect.left) < 1 && rect.width > 0 && rect.right <= 330;
  }, { timeout: 1500 }).toBe(true);

  await page.locator(".app-shell > .sidebar-backdrop").click({ position: { x: 380, y: 100 } });
  await expect.poll(async () => {
    return await sidebar.evaluate(element => element.getBoundingClientRect().right <= 0);
  }, { timeout: 1500 }).toBe(true);

  await page.getByRole("button", { name: "Mở menu" }).click();
  await expect(sidebar).toHaveClass(/sidebar-open/);
  await page.getByRole("button", { name: "BÁO CÁO", exact: true }).click();
  await page.getByRole("button", { name: "Trung tâm báo cáo", exact: true }).click();
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  await expect(page.getByText("HD000001")).toBeVisible();
  await page.getByRole("button",{name:"Bộ lọc",exact:true}).click();
  const mobileButtonLayout = await page.evaluate(() => {
    const groups = [
      document.querySelector(".report-toolbar .toolbar-actions"),
      document.querySelector(".report-filters"),
    ].filter((element): element is HTMLElement => Boolean(element));
    const issues: string[] = [];
    for (const group of groups) {
      const groupRect = group.getBoundingClientRect();
      if (group.scrollWidth > group.clientWidth + 1) issues.push("horizontal overflow: " + group.className);
      const controls = Array.from(group.children).filter((element): element is HTMLElement => {
        const rect = element.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
      });
      for (let i = 0; i < controls.length; i += 1) {
        const a = controls[i].getBoundingClientRect();
        if (a.left < groupRect.left - 1 || a.right > groupRect.right + 1) {
          issues.push("control outside group: " + controls[i].className);
        }
        for (let j = i + 1; j < controls.length; j += 1) {
          const b = controls[j].getBoundingClientRect();
          const overlaps = a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1;
          if (overlaps) issues.push("overlapping controls: " + group.className);
        }
      }
    }
    return issues;
  });
  expect(mobileButtonLayout).toEqual([]);
  const canScrollHorizontally = await page.locator(".report-table-scroll").evaluate(
    element => element.scrollWidth > element.clientWidth,
  );
  expect(canScrollHorizontally).toBeTruthy();

  for (const width of [320, 360, 390, 430, 560, 768]) {
    await page.setViewportSize({ width, height: 844 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const filterLayout = await page.locator(".report-filters").evaluate(element => {
      const bounds = element.getBoundingClientRect();
      const controls = Array.from(element.querySelectorAll("label, button")).filter(node => {
        const rect = node.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
      });
      return controls.map(node => {
        const rect = node.getBoundingClientRect();
        return { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, within: rect.left >= bounds.left - 1 && rect.right <= bounds.right + 1 };
      });
    });
    expect(filterLayout.every(item => item.within)).toBeTruthy();
    for (let a = 0; a < filterLayout.length; a += 1) {
      for (let b = a + 1; b < filterLayout.length; b += 1) {
        const first = filterLayout[a], second = filterLayout[b];
        const overlap = first.left < second.right - 1 && first.right > second.left + 1
          && first.top < second.bottom - 1 && first.bottom > second.top + 1;
        expect(overlap, `overlapping report controls at viewport width ${width}`).toBeFalsy();
      }
    }
  }
});

async function printVoucher(page: import("@playwright/test").Page, heading: string, creator: string) {
  const paper = page.locator("body > .voucher-print");
  await expect(paper).toBeHidden();
  await page.evaluate(() => { window.print = () => { document.title = "Đang in"; }; });
  const open = page.getByRole("dialog").getByRole("button",{name:/^Xem trước phiếu/});
  const preview = page.getByRole("dialog",{name:/^Xem trước phiếu/});
  await open.click();
  await expect(preview).toBeVisible();
  await expect(preview.locator("h1")).toHaveText(heading);
  await expect(preview.getByRole("button",{name:"Trang trước"})).toBeDisabled();
  await expect(page).not.toHaveTitle("Đang in");
  await page.keyboard.press("Escape");
  await expect(preview).toHaveCount(0);
  await open.click();
  const selector = preview.getByLabel("Trang xem trước");
  const count = await selector.locator("option").count();
  const next = preview.getByRole("button",{name:"Trang sau"});
  if (heading === "PHIẾU NHẬP KHO") {
    expect(count).toBeGreaterThan(1);
    await expect(preview.locator(".voucher-signatures")).toHaveCount(0);
    await next.click();
    await expect(selector).toHaveValue("1");
    await preview.getByRole("button",{name:"Trang trước"}).click();
    await expect(selector).toHaveValue("0");
    await selector.selectOption(String(count - 1));
    await expect(preview.locator("tbody tr").last()).toContainText("SP80");
    const folio = await preview.locator(".voucher-folio").boundingBox();
    const table = await preview.locator("table").boundingBox();
    expect(folio!.y + folio!.height).toBeLessThanOrEqual(table!.y + 1);
  }
  await expect(next).toBeDisabled();
  await expect(preview.locator(".voucher-signatures strong")).toHaveText(creator);
  await preview.getByLabel("Thu phóng").selectOption("1.25");
  await preview.getByRole("button",{name:/^In phiếu/}).click();
  await expect(page).toHaveTitle("Đang in");
  // Print media emulation alone cannot detect Chrome splitting a preview
  // sheet into several physical pages. Exercise the actual PDF renderer.
  for (const paperSize of [{format:"A4", scale:1}, {format:"A2", scale:2}] as const) {
    const pdf = await page.pdf({...paperSize, displayHeaderFooter:true});
    const pages = pdf.toString("latin1").match(/\/Type\s*\/Page\b/g) ?? [];
    expect(pages.length, heading + " " + paperSize.format).toBe(count);
  }
  await page.emulateMedia({media:"print"});
  await expect(preview).toBeHidden();
  await expect(paper.locator("thead")).toHaveCount(count);
  const tableWidth = await paper.locator("table").first().evaluate(el => el.offsetWidth);
  expect(tableWidth).toBeCloseTo(189 * 96 / 25.4, 0);
  await expect(page.locator("#root")).toBeHidden();
  await expect(paper.locator("h1")).toHaveText(heading);
  await expect(paper.locator("h1")).toBeVisible();
  await expect(paper.locator(".voucher-signatures b")).toHaveText(
    ["Người lập chứng từ","Thủ kho","Người giao","Người nhận","Thủ trưởng đơn vị"]);
  await expect(paper.locator(".voucher-signatures strong")).toHaveCount(1);
  await expect(paper.locator(".voucher-signatures > div:first-child strong")).toHaveText(creator);
  await expect(paper.locator("button, img, .modal-actions")).toHaveCount(0);
  return paper;
}

test("import voucher prints the original creator, VAT-inclusive amounts and all rows on A4",async ({page})=>{
  await mockManagerSession(page);
  const header = {mapn:"PN000307",ngaynhap:"2026-10-15T09:00:00",manv:"NV07",tennv:"Nguyễn Minh An",
    mancc:"NCC19",tenncc:"Nhà cung cấp mẫu",diachi:"Huế",loai:"Nhập mua",shdncc:"HD-307",status:1,total:"888000.00"};
  const items = Array.from({length:80},(_,i)=>({masp:"SP"+(i+1),tensp:"Vở bài tập",dvt:"Cuốn",quantity:1,
    price:i<40 ? "11000.00" : "11200.00", vat:i<40 ? 10 : 0}));
  await page.route("**/api/v1/imports/lookups",r=>r.fulfill({json:{employee:{},suppliers:[],products:[],import_types:[]}}));
  await page.route("**/api/v1/imports?*",r=>r.fulfill({json:{items:[header]}}));
  await page.route("**/api/v1/imports/PN000307",r=>r.fulfill({json:{
    header:{...header,status:true},items,permissions:{has_later_stock_movement:true},
  }}));
  await page.goto("/");
  await page.getByRole("button",{name:"Phiếu nhập",exact:true}).click();
  await page.getByRole("button",{name:header.mapn}).click();
  await expect(page.getByRole("dialog").getByText("Có hiệu lực")).toBeVisible();
  const paper = await printVoucher(page,"PHIẾU NHẬP KHO",header.tennv);
  await expect(paper).not.toContainText("PHIẾU ĐÃ HỦY");
  await expect(paper).toContainText("Ngày 15 tháng 10 năm 2026");
  await expect(paper.locator("tbody tr")).toHaveCount(80);
  await expect(paper.locator("tbody tr").last()).toContainText("SP80");
  await expect(paper.locator(".voucher-totals dd")).toHaveText(["848,000","40,000","888,000"]);
  await expect(paper.locator("footer em")).toHaveText("Tám trăm tám mươi tám nghìn đồng.");
  expect(await paper.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await page.emulateMedia({media:"screen"});
  await expect(paper).toBeHidden();
  await page.getByRole("button",{name:"Quay lại",exact:true}).click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("import list opens detail with one click and keeps the original supplier locked until changed", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockManagerSession(page);
  const queries: string[] = [];
  await page.route("**/api/v1/scan-links/**", route => route.fulfill({ status: 503, json: {} }));
  await page.route("**/api/v1/imports/lookups", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      employee: { manv: "QL001", tennv: "Quản lý thử nghiệm", vaitro: "Quản lý" },
      suppliers: [{ code: "NCC000002", name: "Đông Á" }],
      products: [],
      import_types: ["Nhập mua", "Nhập bổ sung", "Nhập khác"],
    }),
  }));
  await page.route(url => new URL(url).pathname === "/api/v1/imports", route => {
    queries.push(new URL(route.request().url()).search);
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [{
          mapn: "PN000001",
          ngaynhap: "2026-12-01T09:00:00",
          manv: "QL001",
          tennv: "Quản lý thử nghiệm",
          mancc: "NCC000001",
          tenncc: "Nhà cung cấp thử nghiệm",
          loai: "Nhập mua",
          shdncc: "HD-NCC-001",
          total: 150000,
          status: 1,
        }],
      }),
    });
  });
  await page.route("**/api/v1/imports/PN000001", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      header: {
        mapn: "PN000001",
        ngaynhap: "2026-12-01T09:00:00",
        loai: "Nhập mua",
        shdncc: "HD-NCC-001",
        total: 150000,
        manv: "QL001",
        tennv: "Quản lý thử nghiệm",
        mancc: "NCC000001",
        tenncc: "Nhà cung cấp thử nghiệm",
        status: 1,
        has_later_stock_movement: false,
        history_check_incomplete: false,
      },
      items: [{
        masp: "SP000001", tensp: "Sách thử nghiệm", dvt: "Quyển",
        quantity: 10, price: 15000, vat: 0, has_later_movement: false,
      }],
      permissions: {
        can_edit_header: true, can_edit_details: true, can_cancel: true,
        has_later_stock_movement: false, history_check_incomplete: false,
      },
    }),
  }));

  await page.goto("/");
  await page.getByRole("button", { name: "Mở menu" }).click();
  await page.getByRole("button", { name: "Phiếu nhập", exact: true }).click();
  const quickFilter = page.getByLabel("Lọc nhanh");
  await expect(quickFilter).toHaveValue("this_month");
  await quickFilter.selectOption("yesterday");
  await expect.poll(() => queries.some(query => query.includes("start_date=") && query.includes("end_date="))).toBeTruthy();
  await expect(page.getByRole("columnheader")).toHaveCount(8);
  await expect(page.getByRole("columnheader", { name: "Thao tác" })).toHaveCount(0);
  await page.getByRole("row", { name: /PN000001/ }).getByText("Nhập mua").click();
  await expect(page.getByText("Chi tiết phiếu nhập PN000001")).toBeVisible();

  // A past supplier can be absent from the active catalog. Preserve it, but don't offer it for reselection.
  let header: unknown;
  await page.route("**/api/v1/imports/PN000001/header", route => {
    header = route.request().postDataJSON();
    return route.fulfill({ json: { updated: true } });
  });
  await page.getByRole("button", { name: "Chỉnh sửa" }).click();
  const field = page.getByRole("combobox", { name: "Nhà cung cấp", exact: true });
  const save = page.getByRole("button", { name: "Lưu thông tin chung" });
  await expect(field).toHaveValue(/NCC000001/);
  await expect(field).not.toBeEditable();
  await page.getByRole("button", { name: "Mở khóa nhà cung cấp" }).click();
  await expect(field).toBeFocused();
  await expect(save).toBeDisabled();
  await expect(page.getByRole("listbox", { name: "Nhà cung cấp" }).getByRole("option")).toHaveCount(1);
  await field.fill("dong a");
  await field.press("Enter");
  await expect(field).not.toBeEditable();
  await save.click();
  await expect(page.getByText(/Đã lưu thông tin chung/)).toBeVisible();
  expect(header).toEqual({ supplier_code: "NCC000002", supplier_invoice: "HD-NCC-001" });
});



async function checkQuantityControls(workspace: import("@playwright/test").Locator, label: string, min: number) {
  const input = workspace.getByRole("spinbutton", { name: label, exact: true });
  const name = label.charAt(0).toLowerCase() + label.slice(1);
  const minus = workspace.getByRole("button", { name: "Giảm " + name });
  const plus = workspace.getByRole("button", { name: "Tăng " + name });
  await expect(minus).toBeDisabled();
  await plus.click();
  await expect(input).toHaveValue(String(min + 1));
  await minus.click();
  await expect(input).toHaveValue(String(min));
  await input.fill("2");
  await expect(input).toHaveValue("2");
  await input.fill(String(min));
  await input.blur();
  const scroll = workspace.locator(".pos-cart-card .table-scroll");
  if (await scroll.count()) {
    expect(await scroll.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  }
}

// Count completed Web Audio tones without replacing actual sound generation.
async function listenForBeeps(page:import("@playwright/test").Page) {
  await page.evaluate(()=>{
    const create=AudioContext.prototype.createOscillator;
    AudioContext.prototype.createOscillator=function(){
      const tone=create.call(this);
      tone.addEventListener("ended",()=>performance.mark("scan-tone"));
      return tone;
    };
  });
  return ()=>page.evaluate(()=>performance.getEntriesByName("scan-tone").length);
}

const bookLabels = {
  barcode:"10100011010011001001001101111010100011011000101010101000010001001001000111010011100101001110101", // SP01, 0012345678905
  isbn:"10101110110001001010011101111010100111010111101010101110011100101010000110011010011101000100101", // SP01, 9780306406157
  secondIsbn:"10101110110001001000010100011010011101001100101010110110010001001000010111010010011101001110101", // SP04, 9786041273955
};

async function useIsbnCamera(page:import("@playwright/test").Page) {
  await page.evaluate(bars=>{
    navigator.mediaDevices.getUserMedia=async ()=>{
      const canvas=document.createElement("canvas");
      canvas.width=1280;
      canvas.height=720;
      const stream=canvas.captureStream(15),ctx=canvas.getContext("2d")!;
      function draw(bits:string){
        ctx.fillStyle="white";
        ctx.fillRect(0,0,1280,720);
        ctx.fillStyle="black";
        [...bits].forEach((bit,i)=>{if(bit==="1")ctx.fillRect(450+4*i,265,4,190);});
      }
      draw(bars);
      window.addEventListener("show-label",event=>draw((event as CustomEvent<string>).detail));
      Object.assign(window,{testStream:stream});
      return stream;
    };
  },bookLabels.isbn);
}

async function showBookLabel(page:import("@playwright/test").Page, label:keyof typeof bookLabels) {
  await page.evaluate(detail=>window.dispatchEvent(new CustomEvent("show-label",{detail})),bookLabels[label]);
}

test("purchase receipt scans out-of-stock products and recovers a local draft without changing prices", async ({page})=>{
  const product={masp:"SP01",tensp:"Sách nhập",stock:0,price:100,vat:8,dvt:"Cuốn",
    barcode:"0012345678905",isbn:"978-0-306-40615-7"};
  const lookups={employee:{manv:"QL001",tennv:"Quản lý",vaitro:"Quản lý"},
    suppliers:[{code:"NCC1",name:"Nhà sách"}],import_types:["Nhập mua","Nhập bổ sung"],
    products:[product,{...product,masp:"SP02",isbn:null,barcode:"DUP"},{...product,masp:"SP03",isbn:null,barcode:"DUP"}]};
  let submitted:unknown=null;
  await mockManagerSession(page);
  await page.route("**/api/v1/scan-links/**",route=>route.fulfill({status:503,json:{}}));
  await page.route("**/api/v1/import-drafts",route=>route.request().method()==="POST"
    ?route.fulfill({status:429,json:{}}):route.fulfill({json:{items:[]}}));
  await page.route("**/api/v1/imports**",route=>{
    if(route.request().url().endsWith("/lookups"))return route.fulfill({json:lookups});
    if(route.request().method()==="POST")submitted=route.request().postDataJSON();
    return route.fulfill({json:{items:[]}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Phiếu nhập",exact:true}).click();
  await page.getByRole("button",{name:"Lập phiếu nhập"}).click();
  const pos=page.locator(".import-pos-page");
  await expect(pos.getByLabel("Tìm sản phẩm")).toBeVisible();
  await page.keyboard.press("F2");
  const input=pos.getByLabel("Quét mã vạch");
  await input.fill("DUP"); await input.press("Enter");
  await expect(pos.getByRole("alert")).toContainText("nhiều sản phẩm");
  await input.fill(product.barcode); await input.press("Tab");
  await expect(input).toBeFocused();
  await pos.getByLabel("Đơn giá SP01").fill("5000");
  await pos.getByLabel("VAT SP01").fill("5");
  await useIsbnCamera(page);
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("2");
  await showBookLabel(page,"barcode");
  await page.waitForTimeout(400);
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("2");
  // An unknown label next to the book must not unlock the previous success.
  await showBookLabel(page,"secondIsbn");
  await expect(pos.getByRole("alert")).toContainText("Không tìm thấy sản phẩm");
  await showBookLabel(page,"isbn");
  await page.waitForTimeout(400);
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("2");
  await expect(pos.locator("video")).toBeVisible();
  await expect(pos.getByRole("button",{name:"Quét tiếp"})).toHaveCount(0);
  await expect(pos.locator(".import-cart-table tbody tr")).toHaveCount(1);
  const supplier = pos.getByRole("combobox", { name: "Nhà cung cấp", exact: true });
  await supplier.fill("ncc1");
  await supplier.press("Enter");
  await pos.getByLabel("Loại phiếu nhập").selectOption("Nhập bổ sung");
  await pos.getByLabel("Số hóa đơn nhà cung cấp").fill("TEST-001");
  expect(submitted).toBeNull();
  await page.reload();
  await page.getByRole("button",{name:"Bản nháp"}).click();
  await page.getByRole("button",{name:"Mở lại"}).click();
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("2");
  await expect(supplier).toHaveValue(/NCC1.*Nhà sách/);
  await expect(pos.getByLabel("Đơn giá SP01")).toHaveValue("5.000 đ");
  await expect(supplier).not.toBeEditable();
  await pos.getByRole("button",{name:"Lập phiếu nhập"}).click();
  await expect(pos).toHaveCount(0);
  expect(submitted).toMatchObject({supplier_code:"NCC1",supplier_invoice:"TEST-001",import_type:"Nhập bổ sung",
    items:[{product_code:"SP01",quantity:2,price:"5000",vat:"5"}]});
  await page.getByRole("button",{name:"Bản nháp"}).click();
  await expect(page.getByText(/Chưa có bản nháp/)).toBeVisible();
});

test("paired receipt opens both full forms, scans, edits fields and saves from the phone",async ({page,browser,baseURL})=>{
  const phone = await browser.newPage({baseURL});
  const lookups = {employee:{manv:"QL001",tennv:"Quản lý"},
    suppliers:[{code:"NCC1",name:"Đông Á"}],import_types:["Nhập mua","Nhập bổ sung"],
    products:[{masp:"SP01",tensp:"Sách",dvt:"Cuốn",stock:0,price:100,vat:8,barcode:"0012345678905"}]};
  const contents = {supplier_code:"",supplier_search:"",supplier_invoice:"",import_type:"Nhập mua",product:"",
    items:[] as {product_code:string;quantity:number;price:string;vat:string}[]};
  const draft = {version:0,contents,paired:false,accepting:true,slot:1,saving:false,mapn:""};
  let saves = 0;
  try {
    for (const p of [page,phone]) {
      const handle = p === phone ? "phone" : "pc";
      await mockManagerSession(p);
      await p.route("**/api/v1/imports**",route=>route.fulfill({json:route.request().url().endsWith("/lookups")?lookups:{items:[]}}));
      await p.addInitScript(()=>{
        window.EventSource = class extends EventTarget {
          static OPEN = 1;
          readyState = 1;
          onmessage?: (e:MessageEvent)=>void;
          notify = (event:Event)=>this.onmessage?.(new MessageEvent("message",{data:(event as CustomEvent).detail}));
          constructor(url:string) {
            super();
            if (url.includes("/import-drafts/")) window.addEventListener("receipt-revision",this.notify);
          }
          close(){window.removeEventListener("receipt-revision",this.notify);}
        } as unknown as typeof EventSource;
      });
      await p.route("**/api/v1/import-drafts**",async route=>{
        const request=route.request(),path=new URL(request.url()).pathname;
        if(request.method()==="GET")return route.fulfill({json:draft});
        if(path.endsWith("/import-drafts"))return route.fulfill({json:{handle,lookups,draft}});
        const edit=request.postDataJSON();
        if(path.endsWith("/join"))Object.assign(draft,{paired:true,accepting:false});
        else if(path.endsWith("/change")){
          const item=contents.items[0];
          if(edit.action==="add"){
            if(item)item.quantity++;
            else contents.items.push({product_code:edit.code,quantity:1,price:"100",vat:"8"});
          }else if(edit.action==="supplier"){
            contents.supplier_code=edit.code;
            contents.supplier_search=edit.search;
          }else if(edit.action==="quantity")item.quantity=edit.quantity;
          else if(edit.action==="price"||edit.action==="vat")Object.assign(item,{[edit.action]:edit.value});
          else Object.assign(contents,{[edit.action]:edit.value});
        }else if(path.endsWith("/phone/save")){
          expect(edit).toEqual({version:draft.version});
          draft.mapn="PN009";
          saves++;
        }else throw new Error("Unexpected request "+path);
        draft.version++;
        await route.fulfill({json:path.endsWith("/join")?{handle,draft,lookups}:draft});
        await Promise.all([page,phone].map(client=>client.evaluate(version=>
          window.dispatchEvent(new CustomEvent("receipt-revision",{detail:version})),draft.version)));
      });
      await p.goto("/");
      await p.getByRole("button",{name:"Phiếu nhập",exact:true}).click();
    }
    await page.getByRole("button",{name:"Lập phiếu nhập"}).click();
    const desk=page.locator(".import-pos-page"),mobile=phone.locator(".import-pos-page");
    await desk.getByLabel("Tìm sản phẩm").fill("SP01");
    await desk.getByLabel("Tìm sản phẩm").press("Enter");
    await expect(desk.getByLabel("Đơn giá SP01")).toHaveValue("100 đ");
    await phone.setViewportSize({width:375,height:812});
    await phone.getByRole("button",{name:"Ghép thiết bị",exact:true}).click();
    for(const form of [desk,mobile])await expect(form.getByText("Đã ghép hai thiết bị")).toBeVisible();
    await expect(phone.getByRole("dialog")).toHaveCount(0);
    await mobile.getByRole("button",{name:/Máy quét/}).click();
    await mobile.getByLabel("Quét mã vạch").fill("0012345678905");
    await mobile.getByLabel("Quét mã vạch").press("Enter");
    await expect(desk.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("2");
    await desk.getByLabel("Tăng số lượng SP01").click();
    await expect(mobile.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("3");
    await mobile.getByLabel("Đơn giá SP01").fill("15000");
    await desk.getByLabel("VAT SP01").fill("5");
    await expect(desk.getByLabel("Đơn giá SP01")).toHaveValue("15.000 đ");
    await expect(mobile.getByLabel("VAT SP01")).toHaveValue("5");
    const supplier=mobile.getByRole("combobox",{name:"Nhà cung cấp",exact:true});
    await supplier.fill("NCC1");
    await supplier.press("Enter");
    await expect(desk.getByRole("combobox",{name:"Nhà cung cấp",exact:true})).toHaveValue(/Đông Á/);
    await desk.getByLabel("Loại phiếu nhập").selectOption("Nhập bổ sung");
    await desk.getByLabel("Số hóa đơn nhà cung cấp").fill("NCC-123");
    await expect(mobile.getByLabel("Số hóa đơn nhà cung cấp")).toHaveValue("NCC-123");
    await expect(mobile.getByLabel("Loại phiếu nhập")).toHaveValue("Nhập bổ sung");
    await expect(mobile.locator(".pos-import-total")).toContainText("45.000");
    await mobile.getByRole("button",{name:"Lập phiếu nhập"}).click();
    for(const p of [page,phone])await expect(p.getByText("Đã lập phiếu nhập PN009.")).toBeVisible();
    expect(saves).toBe(1);
  } finally {
    await phone.close();
  }
});

test("paired receipt camera sends consecutive barcodes and stops when the phone leaves",async ({page})=>{
  await page.setViewportSize({width:375,height:812});
  await mockManagerSession(page);
  await page.route("**/api/v1/imports**",route=>route.fulfill({json:{items:[],products:[],suppliers:[]}}));
  await page.route("**/api/v1/import-drafts/join",route=>route.fulfill({status:404,json:{detail:"Không có phiên chờ ghép."}}));
  const sent:string[]=[];
  await page.route("**/api/v1/scan-links/imports/**",route=>{
    const path=new URL(route.request().url()).pathname;
    if(path.endsWith("/join"))return route.fulfill({json:{handle:"phone",slot:1,target:"receipt"}});
    if(path.endsWith("/scan")){
      const code=route.request().postDataJSON().code;
      sent.push(code);
      const aliases=code==="9780306406157"?["SP01","0012345678905","978-0-306-40615-7","9780306406157"]:undefined;
      return route.fulfill({json:{error:false,text:"Đã nhận "+code,aliases}});
    }
    return route.fulfill({json:{}});
  });
  await page.addInitScript(()=>{
    window.EventSource=class {
      onmessage?:(event:MessageEvent)=>void;
      constructor(url:string){
        if(url.includes("/scan-links/"))queueMicrotask(()=>this.onmessage?.(new MessageEvent("message",{
          data:JSON.stringify({paired:true}),
        })));
      }
      close(){}
    } as unknown as typeof EventSource;
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Mở menu"}).click();
  await page.getByRole("button",{name:"Phiếu nhập",exact:true}).click();
  await page.getByRole("button",{name:"Ghép thiết bị",exact:true}).click();
  await page.getByRole("button",{name:"Chỉ quét mã"}).click();
  const dialog=page.getByRole("dialog",{name:"Phiếu nhập · Phiên 1"});
  const beeps=await listenForBeeps(page);
  await useIsbnCamera(page);
  await dialog.getByRole("button",{name:"Camera",exact:true}).click();
  await expect(dialog.getByText("Đã nhận 9780306406157")).toBeVisible();
  await showBookLabel(page,"barcode");
  await page.waitForTimeout(400);
  expect(sent).toEqual(["9780306406157"]);
  await showBookLabel(page,"secondIsbn");
  await expect(dialog.getByText("Đã nhận 9786041273955")).toBeVisible();
  await expect.poll(beeps).toBe(2);
  expect(sent).toEqual(["9780306406157","9786041273955"]);
  await dialog.getByRole("button",{name:"Quay lại"}).click();
  await expect.poll(()=>page.evaluate(()=>(window as Window & {testStream?:MediaStream}).testStream?.active)).toBe(false);
});

test("purchase receipt draft requires a fresh selection when a supplier disappears", async ({ page }) => {
  await mockManagerSession(page);
  const lookups = {
    employee: { manv: "QL001", tennv: "Quản lý", vaitro: "Quản lý" },
    suppliers: [{ code: "NCC1", name: "Đông Á" }, { code: "NCC2", name: "Kim Đồng" }],
    import_types: ["Nhập mua"],
    products: [{ masp: "SP01", tensp: "Sách", stock: 0, price: 5000, vat: 5, dvt: "Cuốn" }],
  };
  const contents = {
    items: [{ product_code: "SP01", quantity: 1, price: "5000", vat: "5" }], product: "Sách",
    supplier_code: "NCC0", supplier_search: "Đông Á (NCC0)", supplier_invoice: "HD1", import_type: "Nhập mua",
  };
  let saved: unknown;
  await page.route("**/api/v1/scan-links/**", route => route.fulfill({ status: 503, json: {} }));
  await page.route("**/api/v1/imports**", route =>
    route.fulfill({ json: route.request().url().endsWith("/lookups") ? lookups : { items: [] } }));
  await page.route("**/api/v1/import-drafts", route => route.fulfill({ json: {
    items: [{ id: "old", product: "Sách", quantity: 1, updated_at: new Date().toISOString() }],
  } }));
  await page.route("**/api/v1/import-drafts/old/resume", route =>
    route.fulfill({ json: { lookups, contents, handle: "new" } }));
  await page.route("**/api/v1/import-drafts/new/change", route => route.fulfill({ json: {} }));
  await page.route("**/api/v1/import-drafts/new/save", route => {
    saved = route.request().postDataJSON();
    return route.fulfill({ json: { created: true, mapn: "PN1" } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Phiếu nhập", exact: true }).click();
  await page.getByRole("button", { name: "Bản nháp" }).click();
  await page.getByRole("button", { name: "Mở lại" }).click();
  const supplier = page.getByRole("combobox", { name: "Nhà cung cấp", exact: true });
  const submit = page.getByRole("button", { name: "Lập phiếu nhập" });
  await expect(supplier).toHaveValue("");
  await expect(page.getByText(/NCC0 không còn trong danh sách/)).toBeVisible();
  await expect(submit).toBeDisabled();
  await supplier.fill("dong a");
  await supplier.press("Escape");
  await supplier.press("ArrowUp");
  await supplier.press("Enter");
  await expect(supplier).toHaveValue(/NCC1.*Đông Á/);
  await submit.click();
  await expect(supplier).toHaveCount(0);
  expect(saved).toMatchObject({ supplier_code: "NCC1", supplier_invoice: "HD1", items: contents.items });
});

test("purchase receipt creation uses POS cart and supplier summary layout", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockManagerSession(page);
  await page.route("**/api/v1/scan-links/**", route => route.fulfill({ status: 503, json: {} }));
  await page.route("**/api/v1/import-drafts", route => route.fulfill({ status: 503, json: {} }));
  let submitted: Record<string, unknown> | null = null;
  const product = {
    masp: "SP000009", tensp: "Sách nhập thử", dvt: "Quyển",
    price: 12000, stock: 20, vat: 0, barcode: "8930000000009", isbn: null,
  };
  await page.route("**/api/v1/imports**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/imports/lookups" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        employee: { manv: "QL001", tennv: "Quản lý thử nghiệm", vaitro: "Quản lý" },
        suppliers: [
          { code: "NCC000007", name: "Nhà sách Đông Đô" },
          { code: "NCC000008", name: "Kim Đồng" },
          { code: "NCC000009", name: "Kim Đồng" },
        ],
        products: [product],
        import_types: ["Nhập mua", "Nhập bổ sung", "Nhập khác"],
      }) });
    }
    if (url.pathname === "/api/v1/imports" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) });
    }
    if (url.pathname === "/api/v1/imports" && request.method() === "POST") {
      submitted = request.postDataJSON() as Record<string, unknown>;
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ created: true, mapn: "PN000009" }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({
      detail: "Unexpected import API: " + request.method() + " " + url.pathname,
    }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Mở menu" }).click();
  await page.getByRole("button", { name: "Phiếu nhập", exact: true }).click();
  await page.getByRole("button", { name: "Lập phiếu nhập" }).click();
  const workspace = page.locator(".import-pos-page");
  await expect(workspace).toBeVisible();
  const importOverlayBounds = await workspace.evaluate(element => {
    const rect = element.getBoundingClientRect();
    return { left: rect.left, top: rect.top, width: rect.width, height: rect.height, zIndex: Number(getComputedStyle(element).zIndex) };
  });
  expect(importOverlayBounds.left).toBe(0);
  expect(importOverlayBounds.top).toBe(0);
  expect(importOverlayBounds.width).toBeGreaterThanOrEqual(await page.evaluate(() => window.innerWidth * 0.99));
  expect(importOverlayBounds.height).toBeGreaterThanOrEqual(await page.evaluate(() => window.innerHeight * 0.99));
  expect(importOverlayBounds.zIndex).toBeGreaterThan(100);
  await expect(workspace.locator(".pos-main")).toBeVisible();
  await expect(workspace.locator(".pos-side")).toBeVisible();
  await expect(workspace.getByRole("heading", { name: "Sản phẩm nhập kho" })).toBeVisible();
  await expect(workspace.getByRole("heading", { name: "Tổng kết phiếu nhập" })).toBeVisible();
  expect(await workspace.locator(".pos-layout").evaluate(el => getComputedStyle(el).gridTemplateColumns.split(" ").length)).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

  await workspace.getByLabel("Tìm sản phẩm").fill("SP000009");
  await workspace.getByRole("button", { name: /SP000009.*Sách nhập thử/ }).click();
  await checkQuantityControls(workspace, "Số lượng SP000009", 1);
  const supplier = workspace.getByRole("combobox", { name: "Nhà cung cấp", exact: true });
  const results = workspace.getByRole("listbox", { name: "Nhà cung cấp" });
  const submit = workspace.getByRole("button", { name: "Lập phiếu nhập" });
  await expect(workspace.getByRole("button", { name: "+ Thêm", exact: true })).toHaveCount(0);
  await expect(supplier).toHaveValue("");
  await expect(submit).toBeDisabled();
  await supplier.click();
  await expect(results.getByRole("option")).toHaveCount(3);
  await supplier.fill("dong do");
  await results.getByRole("option", { name: /NCC000007/ }).click();
  await expect(supplier).not.toBeEditable();
  await supplier.click();
  await expect(results).toBeHidden();
  await workspace.getByRole("button", { name: "Mở khóa nhà cung cấp" }).click();
  await expect(supplier).toBeFocused();
  await expect(supplier).toHaveValue("");
  await supplier.fill("NCC999");
  await expect(results).toContainText("Không tìm thấy");
  await supplier.fill("Kim Đồng");
  await supplier.press("Enter");
  await expect(results.getByRole("option")).toHaveCount(2);
  await supplier.press("Tab");
  await expect(results).toBeHidden();
  await expect(submit).toBeDisabled();
  await supplier.click();
  await supplier.press("ArrowDown");
  await supplier.press("ArrowDown");
  await supplier.press("Enter");
  await expect(supplier).toHaveValue(/NCC000009.*Kim Đồng/);
  await expect(supplier).not.toBeEditable();
  await submit.click();

  await expect(workspace).toHaveCount(0);
  await expect(page.locator(".sidebar")).toBeVisible();
  expect(submitted).toMatchObject({
    supplier_code: "NCC000009",
    import_type: "Nhập mua",
    items: [{ product_code: "SP000009", quantity: 1, price: "12000", vat: "0" }],
  });
});

for (const group of [false, true]) {
  const title = group ? "Tạo nhóm mới" : "Thêm sản phẩm mới";
  test(`${title} keeps text selections dragged onto the backdrop`, async ({ page }) => {
    await mockManagerSession(page);
    await mockProductNavigation(page);
    await page.route("**/api/v1/products/groups/catalog", route => route.fulfill({ json: { groups: [], products: [] } }));
    await page.route("**/api/v1/product-drafts", route => route.fulfill({ json: { handle: null } }));
    await page.route("**/api/v1/products/next-code", route => route.fulfill({ json: { code: "SP001" } }));
    await page.route("**/api/v1/products/lookups**", route => route.fulfill({ json: {} }));
    await page.goto("/");
    await page.getByRole("button", { name: "Sản phẩm", exact: true }).click();
    if (group) await page.getByRole("button", { name: "Nhóm sản phẩm", exact: true }).click();
    await page.getByRole("button", { name: group ? title : "Thêm sản phẩm" }).click();
    const dialog = page.getByRole("dialog", { name: title });
    const right = page.viewportSize()!.width - 2;
    const text = "Sách tham khảo lớp 12";
    for (const label of group ? ["Tên nhóm trên Shop", "Mô tả nhóm"] : ["Tên sản phẩm", "Mô tả"]) {
      const field = dialog.getByLabel(label, { exact: true });
      await field.fill(text);
      await field.hover({ position: { x: 16, y: 18 } });
      const box = (await field.boundingBox())!;
      await page.mouse.down();
      await page.mouse.move(right, box.y + 18, { steps: 8 });
      await page.mouse.up();
      await expect(dialog).toBeVisible();
      await expect(field).toHaveValue(text);
      expect(await field.evaluate((el: HTMLInputElement | HTMLTextAreaElement) =>
        el.selectionStart !== el.selectionEnd)).toBe(true);
    }

    // A drag in the opposite direction should not dismiss the dialog either.
    const heading = (await dialog.getByRole("heading", { name: title }).boundingBox())!;
    const y = heading.y + heading.height / 2;
    await page.mouse.move(right, y);
    await page.mouse.down();
    await page.mouse.move(heading.x + 10, y, { steps: 8 });
    await page.mouse.up();
    await expect(dialog).toBeVisible();
    await page.mouse.click(right, y, { button: "right" });
    await expect(dialog).toBeVisible();
    await page.mouse.down();
    await page.mouse.move(right, y + 80, { steps: 4 });
    await page.mouse.up();
    await expect(dialog).toBeVisible();
    await page.mouse.click(right, y);
    await expect(dialog).toBeHidden();
  });
}

test("product draft restores formatted copy and a private photo, then retries images without creating twice", async ({page})=>{
  await mockManagerSession(page);
  const permissions={can_add:true,can_edit:true,can_delete:true,can_edit_sale_price:true};
  const png=Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/b3sAAAAASUVORK5CYII=", "base64");
  let nextCode="SP001", parked=false, uploaded="", saved=0, updates=0, photos=0;
  let contents:Record<string,unknown>|null=null;
  await page.route("**/api/v1/products**",async route=>{
    const request=route.request(), path=new URL(request.url()).pathname;
    if(path.endsWith("/permissions"))return route.fulfill({json:permissions});
    if(path.endsWith("/lookups"))return route.fulfill({json:{publishers:[{code:"NXB1",name:"Kim Đồng"}]}});
    if(path.endsWith("/next-code"))return route.fulfill({json:{code:nextCode}});
    if(path.endsWith("/SP002/images")&&request.method()==="POST"){
      photos++;
      expect(request.postDataBuffer()?.includes(png)).toBe(true);
      return route.fulfill(photos===1?{status:503,json:{detail:"Lỗi tải ảnh"}}:{json:{}});
    }
    if(path.endsWith("/SP002")&&request.method()==="PUT"){
      updates++;
      return route.fulfill({json:{product_code:"SP002"}});
    }
    expect(request.method()).toBe("GET");
    return route.fulfill({json:{items:[],max_images:20}});
  });
  await page.route("**/api/v1/product-drafts**",async route=>{
    const request=route.request(), path=new URL(request.url()).pathname.slice("/api/v1/product-drafts".length);
    if(!path && request.method()==="GET")return route.fulfill({json:{items:parked?
      [{id:"token",updated_at:new Date().toISOString(),product:"Thêm mới · Truyện nhỏ",quantity:1}]:[]}});
    if(!path)return route.fulfill({json:{handle:"first"}});
    if(path.includes("/files/")){
      if(request.method()==="POST"){
        expect(request.postDataBuffer()?.includes(png)).toBe(true);
        uploaded=path.split("/").pop()!;
        return route.fulfill({json:{}});
      }
      expect(path).toBe("/resumed/files/"+uploaded);
      return route.fulfill({body:png,contentType:"application/octet-stream"});
    }
    if(path==="/token/resume"){
      expect(parked).toBe(true);
      parked=false;
      return route.fulfill({json:{handle:"resumed",item:null,permissions,contents,uploaded:[uploaded]}});
    }
    if(path==="/resumed/save"){
      saved++;
      expect(request.postDataJSON()).toMatchObject({tensp:"Truyện nhỏ",giaban:"99000",description:"**Chữ đậm**",manxb:"NXB1",show_online:true});
      return route.fulfill({json:{product_code:"SP002",created:true}});
    }
    if(path.endsWith("/change")||path.endsWith("/leave")){
      contents=request.postDataJSON().contents;
      if(path.endsWith("/leave"))parked=!!contents;
      return route.fulfill({json:{parked,uploaded:uploaded?[uploaded]:[]}});
    }
    throw new Error("Unexpected draft path "+path);
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Sản phẩm",exact:true}).click();
  const form=page.getByRole("dialog",{name:"Thêm sản phẩm mới"});
  const drafts=page.getByRole("button",{name:"Bản nháp",exact:true});
  await page.getByRole("button",{name:"Thêm sản phẩm"}).click();
  await expect(form.getByLabel("Mã sản phẩm")).toHaveValue("SP001");
  await form.getByRole("button",{name:"Đóng",exact:true}).click();
  await expect(form).toHaveCount(0);
  expect(parked).toBe(false);
  await page.getByRole("button",{name:"Thêm sản phẩm"}).click();
  await form.getByLabel("Tên sản phẩm").fill("Truyện nhỏ");
  await form.getByLabel("Đơn vị tính").fill("Quyển");
  await form.getByLabel("Giá bán").fill("99000");
  await form.getByRole("combobox",{name:"Nhà xuất bản"}).fill("Kim");
  await form.getByRole("option",{name:/Kim Đồng/}).click();
  await expect(form.getByLabel("Mô tả ngắn")).toHaveCount(0);
  const description=form.getByLabel("Mô tả",{exact:true});
  await description.fill("Chữ đậm");
  await description.selectText();
  await form.getByRole("button",{name:"In đậm",exact:true}).click();
  await form.getByLabel("Hiển thị sản phẩm trên cửa hàng online").check();
  await form.getByLabel("Chọn nhiều ảnh từ máy tính").setInputFiles({name:"bia.png",mimeType:"image/png",buffer:png});
  await form.getByLabel("Mô tả ảnh").fill("Ảnh bìa");
  await form.getByRole("button",{name:"Lưu nháp"}).click();
  await expect(form).toHaveCount(0);
  expect(uploaded).not.toBe("");
  expect(parked).toBe(true);
  expect(saved+photos+updates).toBe(0);
  nextCode="SP002";
  await drafts.click();
  await page.getByRole("button",{name:"Mở lại"}).click();
  await expect(form.getByLabel("Mã sản phẩm")).toHaveValue("SP002");
  await expect(form.getByLabel("Giá bán")).toHaveValue("99.000 đ");
  await expect(description).toHaveValue("**Chữ đậm**");
  await expect(form.getByLabel("Mô tả ảnh")).toHaveValue("Ảnh bìa");
  await expect(form.getByText("Ảnh đại diện",{exact:true})).toBeVisible();
  await form.getByRole("button",{name:"Thêm sản phẩm",exact:true}).click();
  await expect(form.getByRole("alert")).toContainText("Lỗi tải ảnh");
  await form.getByRole("button",{name:"Lưu thay đổi"}).click();
  await expect(form).toHaveCount(0);
  expect([saved,updates,photos]).toEqual([1,1,2]);
  await drafts.click();
  await expect(page.getByText(/Chưa có bản nháp/)).toBeVisible();
});

test("product list recovers a missing file and follows primary changes with search intact", async ({page})=>{
  await mockManagerSession(page);
  await mockProductNavigation(page);
  let added=false, primary=false;
  await page.route("**/api/v1/products/images/revision",route=>route.fulfill({json:{
    files:added?"added":"empty",catalog:primary?"new":"original",
  }}));
  await page.route(url=>url.pathname==="/api/v1/products",route=>route.fulfill({json:{items:[{
    masp:"SP502",tensp:"Komi",loai:"Sách",dvt:"Quyển",giaban:25000,slton:1,
    image_url:primary?"/assets/products/SP001.webp":null,
  }]}}));
  await page.route("**/api/v1/products/product-covers?*",route=>route.fulfill({json:{
    items:[{product_code:"SP502",image_url:primary?"/assets/products/SP001.webp":null}],
  }}));
  await page.route("**/assets/products/SP502.webp*",route=>added?route.fulfill({
    contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="40"/>',
  }):route.fulfill({status:404}));
  await page.goto("/");
  await page.getByRole("button",{name:"Sản phẩm",exact:true}).click();
  const cover=page.locator(".product-list-image");
  await expect(cover).toHaveAttribute("src",/placeholder\.svg$/);
  const search=page.locator(".business-page .search-bar input");
  await search.fill("Komi");
  added=true;
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await expect(cover).toHaveJSProperty("naturalWidth",20);
  primary=true;
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await expect(cover).toHaveAttribute("src",/SP001\.webp/);
  await expect(search).toHaveValue("Komi");
});

test("product creation completes lookup, validation and save flow", async ({ page }) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/product-drafts",route=>route.fulfill(
    route.request().method()==="GET"?{json:{items:[]}}:{status:503,json:{detail:"Tạm ngưng đồng bộ"}}
  ));
  let submitted: Record<string, unknown> | null = null;
  const edits: Record<string, unknown>[] = [];
  let created = false;
  const imageUploads: Array<{ filename: string; isPrimary: boolean }> = [];
  const imageDeletes: number[] = [];
  const savedImages: Array<{ image_id: number; image_url: string; alt: string; sort_order: number; is_primary: boolean }> = [];
  const productRecord = {
    masp: "SP000777", tensp: "Sách kiểm thử", loai: "Sách", dvt: "Quyển",
    gianhap: 0, giaban: 25000, slton: 0, vat: 0, barcode: "8930000000777",
    isbn: null, namxb: null, manxb: "NXB001",
    ngaysx: null, math: null, slug: "sach-kiem-thu",
    description: null as string | null, show_online: false, authors: [], genres: [],
    packing: null as Record<string, number | null> | null,
    selected_author_codes: [], selected_genre_codes: [], selected_book_category_codes: ["DMS001"], ten_nxb: "NXB Thử nghiệm",
  };
  const permissions = { can_add: true, can_edit: true, can_delete: true, can_edit_sale_price: true };
  await page.route("**/api/v1/products**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    if (url.pathname === "/api/v1/products/permissions" && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        can_add: true, can_edit: true, can_delete: true, can_edit_sale_price: true,
      }) });
    }
    if (url.pathname === "/api/v1/products/next-code" && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ code: "SP000777" }) });
    }
    if (url.pathname === "/api/v1/products/lookups" && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        publishers: [{ code: "NXB001", name: "NXB Thử nghiệm", is_deleted: false }],
        book_categories: [{ code: "DMS001", name: "Văn học", is_deleted: false }],
        authors: [], genres: [], brands: [],
      }) });
    }
    if (url.pathname === "/api/v1/products/SP000777/images" && method === "POST") {
      const body = request.postDataBuffer()?.toString("latin1") || "";
      const filename = body.match(/filename="([^"]+)"/)?.[1] || "";
      const isPrimary = body.includes('name="is_primary"\r\n\r\ntrue');
      imageUploads.push({ filename, isPrimary });
      if (isPrimary) savedImages.forEach(image => { image.is_primary = false; });
      const image = {
        image_id: savedImages.length + 1,
        image_url: "/api/v1/products/images/" + String(savedImages.length + 1).padStart(32, "0") + ".png",
        alt: filename,
        sort_order: savedImages.length,
        is_primary: isPrimary || savedImages.length === 0,
      };
      savedImages.push(image);
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ uploaded: true, ...image }) });
    }
    if (url.pathname === "/api/v1/products/SP000777/images" && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: savedImages, max_images: 20 }) });
    }
    if (url.pathname === "/api/v1/products/SP000777/images/1" && method === "DELETE") {
      imageDeletes.push(1);
      const index = savedImages.findIndex(image => image.image_id === 1);
      if (index >= 0) savedImages.splice(index, 1);
      if (savedImages.length && !savedImages.some(image => image.is_primary)) savedImages[0].is_primary = true;
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ deleted: true, image_id: 1 }) });
    }
    if (url.pathname === "/api/v1/products/SP000777/images/2/primary" && method === "PATCH") {
      savedImages.forEach(image => { image.is_primary = image.image_id === 2; });
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ updated: true, image_id: 2, is_primary: true }) });
    }
    if (url.pathname === "/api/v1/products/SP000777" && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ item: { ...productRecord, image_url: savedImages.find(image => image.is_primary)?.image_url || null }, permissions }) });
    }
    if (url.pathname === "/api/v1/products/SP000777/edit" && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ item: productRecord, permissions }) });
    }
    if (url.pathname === "/api/v1/products/SP000777" && method === "PUT") {
      const edit = request.postDataJSON();
      edits.push(edit);
      if ("packing" in edit) productRecord.packing = edit.packing;
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ updated: true, product_code: "SP000777" }) });
    }
    if (url.pathname === "/api/v1/products" && method === "GET") {
      const items = created ? [productRecord] : [];
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items, keyword: "" }) });
    }
    if (url.pathname === "/api/v1/products" && method === "POST") {
      const item = request.postDataJSON();
      submitted = item;
      productRecord.packing = item.packing;
      productRecord.description = item.description;
      created = true;
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ created: true, product_code: "SP000777" }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Unexpected product API: " + method + " " + url.pathname }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Sản phẩm", exact: true }).click();
  await page.getByRole("button", { name: "Thêm sản phẩm" }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm sản phẩm mới" });
  await expect(dialog.getByLabel("Mã sản phẩm")).toHaveValue("SP000777");
  const beeps=await listenForBeeps(page);
  await useIsbnCamera(page);
  const barcode=dialog.getByRole("textbox",{name:"Mã vạch",exact:true});
  await barcode.fill("00001234");
  await barcode.press("Enter");
  await dialog.getByRole("button",{name:"Quét ISBN bằng camera"}).click();
  await expect(dialog.getByRole("textbox",{name:"ISBN",exact:true})).toHaveValue("9780306406157");
  await expect(barcode).toHaveValue("00001234");
  await expect.poll(beeps).toBe(1);
  expect(submitted).toBeNull();
  expect(await page.evaluate(()=>(window as Window & {testStream?:MediaStream}).testStream?.active)).toBe(false);
  await dialog.getByLabel("Tên sản phẩm").fill("Sách kiểm thử");
  await expect(dialog.getByText("Đóng gói GHN")).toHaveCount(0);
  const weight = dialog.getByLabel("Khối lượng (g)");
  await expect(weight).toHaveValue("");
  await weight.fill("0");
  expect(await weight.evaluate(input => input.matches(":invalid"))).toBe(true);
  await weight.fill("243");
  await dialog.getByLabel("Chiều dài (mm)").fill("210");
  await dialog.getByLabel("Chiều rộng (mm)").fill("150");
  await dialog.getByLabel("Độ dày (mm)").fill("12");
  await dialog.getByLabel("Loại sản phẩm").selectOption("other");
  await expect(dialog.getByRole("button",{name:"Quét ISBN bằng camera"})).toHaveCount(0);
  await expect(dialog.getByLabel("Chiều cao (mm)")).toHaveValue("12");
  await dialog.getByLabel("Loại sản phẩm").selectOption("book");
  await dialog.getByRole("button",{name:"Quét ISBN bằng camera"}).click();
  await expect(dialog.getByRole("textbox",{name:"ISBN",exact:true})).toHaveValue("9780306406157");
  await dialog.getByLabel("Đơn vị tính").fill("Quyển");
  const salePrice = dialog.getByLabel("Giá bán");
  await expect(salePrice).toHaveCSS("text-align", "left");
  await expect(salePrice).toHaveValue("0 đ");
  await salePrice.fill("245.000 đ");
  await expect(salePrice).toHaveValue("245.000 đ");
  await expect(dialog.locator("input[name=giaban]")).toHaveValue("245000");
  await salePrice.clear();
  await salePrice.fill("25,50");
  await expect(salePrice).toHaveValue("");
  await salePrice.pressSequentially("25.,000");
  await expect(salePrice).toHaveValue("25.000 đ");
  const publisher = dialog.getByRole("combobox", { name: "Nhà xuất bản" });
  await publisher.fill("NXB Thử nghiệm");
  await dialog.getByRole("option", { name: /NXB Thử nghiệm/ }).click();
  await expect(publisher).toHaveValue("NXB Thử nghiệm");
  const categoryField = dialog.locator(".lookup-field").filter({ hasText: "Danh mục sách (có thể chọn nhiều)" });
  await categoryField.getByPlaceholder("Tìm danh mục sách (có thể chọn nhiều)...").fill("Văn học");
  await categoryField.getByRole("checkbox").check();
  await expect(categoryField.getByRole("checkbox")).toBeChecked();

  const description = dialog.getByLabel("Mô tả", {exact:true});
  await description.fill("Bản đặc biệt");
  await description.selectText();
  await dialog.getByRole("button", {name:"In đậm", exact:true}).click();
  await expect(description).toHaveValue("**Bản đặc biệt**");
  await description.press("Control+i");
  await expect(description).toHaveValue("***Bản đặc biệt***");
  await dialog.getByRole("button", {name:"Xem trước", exact:true}).click();
  const preview = dialog.getByRole("region", {name:"Xem trước mô tả"});
  await expect(preview.locator("strong em")).toHaveText("Bản đặc biệt");
  await description.press("Control+i");
  await expect(description).toHaveValue("**Bản đặc biệt**");
  await description.press("End");
  await description.press("Enter");
  await dialog.getByRole("button", {name:"Gạch chân", exact:true}).click();
  await description.pressSequentially("ISBN");
  await expect(preview.locator("u")).toHaveText("ISBN");
  const source = "**Bản đặc biệt**\n++ISBN++";
  await expect(description).toHaveValue(source);
  expect(submitted).toBeNull();

  await page.reload();
  const recover=page.getByRole("button",{name:"Bản nháp",exact:true});
  await recover.click();
  await expect(page.getByText("Thêm mới · Sách kiểm thử")).toBeVisible();
  await page.getByRole("button",{name:"Mở lại"}).click();
  await expect(description).toHaveValue(source);
  await expect(weight).toHaveValue("243");
  await expect(publisher).toHaveValue("NXB Thử nghiệm");
  await expect(categoryField.getByRole("checkbox")).toBeChecked();
  await useIsbnCamera(page);

  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/b3sAAAAASUVORK5CYII=", "base64");
  const imageInput = dialog.getByLabel("Chọn nhiều ảnh từ máy tính");
  await imageInput.setInputFiles([
    { name: "cover-front.png", mimeType: "image/png", buffer: png },
    { name: "cover-side.png", mimeType: "image/png", buffer: png },
    { name: "cover-back.png", mimeType: "image/png", buffer: png },
  ]);
  await expect(dialog.locator(".product-image-card")).toHaveCount(3);
  await dialog.locator(".product-image-card").nth(1).getByRole("button", { name: "Đặt làm đại diện" }).click();
  await dialog.locator(".product-image-card").first().getByRole("button", { name: "Bỏ ảnh" }).click();
  await expect(dialog.locator(".product-image-card")).toHaveCount(2);
  await dialog.getByRole("button", { name: "Thêm sản phẩm" }).click();

  await expect(page.getByText("Sách kiểm thử")).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Khối lượng (g)" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "243", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "210 × 150 × 12" })).toBeVisible();
  const desktop = page.viewportSize()!;
  await page.setViewportSize({width: 320, height: 740});
  await page.getByRole("combobox", {name: "Sắp xếp theo"}).selectOption("slton");
  await page.getByRole("button", {name: /Tăng dần/}).click();
  await expect(page.getByRole("button", {name: /Giảm dần/})).toBeVisible();
  const productTable = page.locator(".table-scroll:has(.product-table)");
  expect(await productTable.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  await page.setViewportSize(desktop);
  expect(submitted).toMatchObject({
    tensp: "Sách kiểm thử",
    barcode: "00001234", isbn: "9780306406157", description: source,
    packing: { weight_g: 243, length_mm: 210, width_mm: 150, height_mm: 12 },
    dvt: "Quyển",
    giaban: "25000",
    product_type: "book",
    manxb: "NXB001",
    book_categories: ["DMS001"],
    authors: [],
    genres: [],
  });
  expect(submitted).not.toHaveProperty("short_description");
  expect(imageUploads.map(item => item.filename)).toEqual(["cover-side.png", "cover-back.png"]);
  expect(imageUploads.map(item => item.isPrimary)).toEqual([true, false]);
  expect(savedImages).toHaveLength(2);
  expect(savedImages.filter(item => item.is_primary)).toHaveLength(1);
  expect(savedImages[0].alt).toBe("cover-side.png");

  await page.getByRole("button", { name: "Sách kiểm thử", exact: true }).click();
  const detailDialog = page.getByRole("dialog", { name: "Chi tiết sản phẩm" });
  await expect(detailDialog.locator(".formatted-description strong")).toHaveText("Bản đặc biệt");
  await expect(detailDialog.locator(".formatted-description u")).toHaveText("ISBN");
  await expect(detailDialog.locator(".product-detail-gallery-item")).toHaveCount(2);
  await expect(detailDialog.getByText("210 × 150 × 12")).toBeVisible();
  await detailDialog.getByRole("button", { name: "Chỉnh sửa" }).click();
  const editDialog = page.getByRole("dialog", { name: "Chỉnh sửa sản phẩm SP000777" });
  await expect(editDialog.getByLabel("Mô tả", {exact:true})).toHaveValue(source);
  await editDialog.getByRole("button",{name:"Quét mã vạch bằng camera"}).click();
  await expect(editDialog.getByRole("textbox",{name:"Mã vạch",exact:true})).toHaveValue("9780306406157");
  await expect(editDialog.getByLabel("Khối lượng (g)")).toHaveValue("243");
  await expect(editDialog.getByLabel("Chiều dài (mm)")).toHaveValue("210");
  await expect(editDialog.getByLabel("Chiều rộng (mm)")).toHaveValue("150");
  await expect(editDialog.getByLabel("Độ dày (mm)")).toHaveValue("12");
  await expect(editDialog.locator(".product-image-card")).toHaveCount(2);
  await editDialog.locator(".product-image-card").first().getByRole("button", { name: "Bỏ ảnh" }).click();
  await expect(editDialog.locator(".product-image-card")).toHaveCount(1);
  await editDialog.getByRole("button", { name: "Đóng", exact:true }).click();
  await recover.click();
  await expect(page.getByText("Sửa SP000777 · Sách kiểm thử")).toBeVisible();
  expect(edits).toHaveLength(0);
  expect(imageDeletes).toHaveLength(0);
  await page.getByRole("button",{name:"Mở lại"}).click();
  await expect(editDialog.locator(".product-image-card")).toHaveCount(1);
  await editDialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(page.getByRole("dialog", { name: "Chỉnh sửa sản phẩm SP000777" })).toHaveCount(0);
  expect(imageDeletes).toEqual([1]);
  expect(savedImages).toHaveLength(1);
  expect(savedImages[0]).toMatchObject({ image_id: 2, is_primary: true });
  expect(edits[0]).not.toHaveProperty("packing");
  expect(edits[0].barcode).toBe("9780306406157");
  expect(edits[0].description).toBe(source);

  await page.getByRole("button", { name: "Sách kiểm thử", exact: true }).click();
  await detailDialog.getByRole("button", { name: "Chỉnh sửa" }).click();
  await editDialog.getByLabel("Khối lượng (g)").clear();
  const thickness = editDialog.getByLabel("Độ dày (mm)");
  await thickness.fill("2001");
  await editDialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(thickness).toBeFocused();
  expect(edits).toHaveLength(1);
  await thickness.fill("18");
  await editDialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(page.getByRole("cell", { name: "210 × 150 × 18" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Mặc định" })).toBeVisible();
  expect(edits[1].packing).toEqual({ weight_g: null, length_mm: 210, width_mm: 150, height_mm: 18 });
});

test("supplier creation and deactivate/reactivate flow updates the list", async ({ page }) => {
  await mockManagerSession(page);
  let supplier = {
    mancc: "NCC000777", tenncc: "Nhà cung cấp kiểm thử", sdt: "0900000777",
    diachi: "Đà Nẵng", mst: null, is_deleted: false,
  };
  let saved = false;
  let statusCalls = 0;
  await page.route("**/api/v1/suppliers**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    if (url.pathname === "/api/v1/suppliers/next-code" && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ code: supplier.mancc }) });
    }
    if (url.pathname === "/api/v1/suppliers" && method === "GET") {
      const includeInactive = url.searchParams.get("show_inactive") === "true";
      const items = saved && (includeInactive || !supplier.is_deleted) ? [supplier] : [];
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        items, keyword: url.searchParams.get("keyword") || "",
        show_inactive: includeInactive, permissions: { can_manage: true },
      }) });
    }
    if (url.pathname === "/api/v1/suppliers" && method === "POST") {
      const body = request.postDataJSON() as Record<string, unknown>;
      supplier = { ...supplier, tenncc: String(body.name), sdt: body.phone ? String(body.phone) : null,
        diachi: body.address ? String(body.address) : null, mst: body.tax ? String(body.tax) : null };
      saved = true;
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ created: true, supplier_code: supplier.mancc }) });
    }
    if (url.pathname === "/api/v1/suppliers/" + supplier.mancc && method === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ item: supplier, permissions: { can_manage: true } }) });
    }
    if (url.pathname === "/api/v1/suppliers/" + supplier.mancc + "/status" && method === "PATCH") {
      const body = request.postDataJSON() as { inactive: boolean };
      supplier = { ...supplier, is_deleted: body.inactive };
      statusCalls += 1;
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ updated: true, mancc: supplier.mancc, is_deleted: supplier.is_deleted }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Unexpected supplier API: " + method + " " + url.pathname }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Nhà cung cấp" }).click();
  await page.getByRole("button", { name: "Thêm nhà cung cấp" }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm nhà cung cấp" });
  await dialog.getByLabel("Tên nhà cung cấp").fill("Nhà cung cấp kiểm thử");
  await dialog.getByLabel("Số điện thoại").fill("0900000777");
  await dialog.getByLabel("Địa chỉ").fill("Đà Nẵng");
  await dialog.getByRole("button", { name: "Thêm nhà cung cấp" }).click();
  await expect(page.getByRole("button", { name: "Nhà cung cấp kiểm thử" })).toBeVisible();

  await page.getByRole("button", { name: "Nhà cung cấp kiểm thử" }).click();
  const detail = page.getByRole("dialog", { name: "Chi tiết nhà cung cấp" });
  await detail.getByRole("button", { name: "Ngừng hoạt động" }).click();
  await page.getByRole("dialog", { name: "Xác nhận trạng thái nhà cung cấp" }).getByRole("button", { name: "Ngừng hoạt động" }).click();
  await expect(page.getByText("Không có nhà cung cấp phù hợp.")).toBeVisible();
  expect(statusCalls).toBe(1);

  await page.getByLabel("Hiện cả nhà cung cấp đã ngừng hoạt động").check();
  await expect(page.getByRole("button", { name: "Nhà cung cấp kiểm thử" })).toBeVisible();
  await page.getByRole("button", { name: "Nhà cung cấp kiểm thử" }).click();
  await page.getByRole("dialog", { name: "Chi tiết nhà cung cấp" }).getByRole("button", { name: "Kích hoạt lại" }).click();
  await page.getByRole("dialog", { name: "Xác nhận trạng thái nhà cung cấp" }).getByRole("button", { name: "Kích hoạt lại" }).click();
  expect(statusCalls).toBe(2);
});


async function openScannerInvoice(page: import("@playwright/test").Page, create = true, promoCode = "KM10") {
  await mockManagerSession(page);
  const saved: unknown[] = [];
  const product = {masp:"SP01", tensp:"Sách thử nghiệm", dvt:"Cuốn", price:40000, vat:8, stock:3,
    barcode:"0012345678905", isbn:"978-0-306-40615-7"};
  const lookups = {
    employee:{manv:"QL001",tennv:"Quản lý"}, active_shift:null, can_create:true,
    products:[product, {...product, masp:"SP02", barcode:"DUP", isbn:null},
      {...product, masp:"SP03", barcode:"DUP", isbn:null},
      {...product, masp:"SP04", tensp:"Sách thứ hai", barcode:null, isbn:"9786041273955"}],
    promotions:[{code:promoCode,name:"Ưu đãi tại quầy",discount_rate:10,minimum_subtotal:80000}],
  };
  if (create) {
    const draft = {version:0,items:{} as Record<string,number>,paired:false,accepting:true,slot:1,
      cash:"",promotion:"",saving:false,mahd:null};
    await page.route("**/api/v1/invoice-drafts**", route=>{
      const request=route.request(), path=new URL(request.url()).pathname;
      if(path.endsWith("/invoice-drafts")) return route.fulfill({json:{handle:"pc",draft,lookups}});
      if(path.endsWith("/events")) return route.fulfill({status:204});
      if(path.endsWith("/member")){
        const {details}=request.postDataJSON();
        const member=details&&(details.full_name||details.contact==="an@example.test"||details.contact==="0912311111")?
          {code:"KH01",name:"Nguyễn An",orders:2,spend:110000,tier:1}:null;
        Object.assign(draft,{member,version:draft.version+1});
        return route.fulfill({json:{member,draft}});
      }
      if(path.endsWith("/change")){
        const data = request.postDataJSON();
        if(data.action==="add") draft.items[data.code]=(draft.items[data.code]||0)+1;
        if(data.action==="cash") draft.cash=data.value;
        if(data.action==="promotion") draft.promotion=data.value;
        draft.version++;
      }
      if(path.endsWith("/save")){
        saved.push(request.postDataJSON().invoice);
        return route.fulfill({status:409,json:{detail:"Giá bán đã thay đổi."}});
      }
      return route.fulfill({json:draft});
    });
  }
  await page.route("**/api/v1/invoices**", route => {
    if (route.request().url().endsWith("/lookups")) return route.fulfill({json:lookups});
    if (route.request().url().endsWith("/member/suggestions")) return route.fulfill({json:{phones:[]}});
    if (route.request().method() === "POST") {
      saved.push(route.request().postDataJSON());
      return route.fulfill({status:409,json:{detail:"Giá bán đã thay đổi."}});
    }
    return route.fulfill({json:{items:[],permissions:{can_create:true,can_cancel:true}}});
  });
  await page.goto("/");
  if ((page.viewportSize()?.width??1280)<600) await page.getByRole("button",{name:"Mở menu"}).click();
  await page.getByRole("button",{name:"Hóa đơn",exact:true}).click();
  const pos = page.locator(".invoice-pos-page");
  if (create) {
    await page.getByRole("button",{name:"Tạo hóa đơn"}).click();
    await expect(pos.getByLabel("Tìm sản phẩm")).toBeVisible();
  }
  return {pos, saved, lookups};
}


test("money inputs group digits while typing and preserve the caret across separators", async ({page}) => {
  const {pos} = await openScannerInvoice(page);
  const cash = pos.getByLabel("Tiền khách đưa");
  await expect(cash).toHaveAttribute("inputmode", "numeric");
  await cash.pressSequentially("123");
  await cash.pressSequentially(".,e-+");
  await expect(cash).toHaveValue("123 đ");
  await cash.press("4");
  await expect(cash).toHaveValue("1.234 đ");
  await cash.pressSequentially("567");
  await expect(cash).toHaveValue("1.234.567 đ");
  await expect(cash).toHaveCSS("text-align", "left");

  await cash.press("Home");
  await cash.press("ArrowRight");
  await cash.pressSequentially("89");
  await expect(cash).toHaveValue("189.234.567 đ");
  await cash.press("Delete");
  await expect(cash).toHaveValue("18.934.567 đ");
  await cash.press("Home");
  await cash.press("ArrowRight");
  await cash.press("ArrowRight");
  await cash.press("ArrowRight");
  await cash.press("Backspace");
  await expect(cash).toHaveValue("1.934.567 đ");

  await cash.clear();
  await expect(cash).toHaveValue("");
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  for (const [text, expected] of [["12.3.456", ""], ["-2000", ""], ["1e6", ""],
    ["1,200,000", "1.200.000 đ"], ["250.000 ₫", "250.000 đ"]]) {
    await page.evaluate(value => navigator.clipboard.writeText(value), text);
    await cash.press("Control+a");
    await cash.press("Control+v");
    await expect(cash).toHaveValue(expected);
  }
});

test("money inputs keep the caret before the inline unit and round-trip copied amounts", async ({page}) => {
  const {pos} = await openScannerInvoice(page);
  const cash = pos.getByLabel("Tiền khách đưa");
  await cash.pressSequentially("245000");
  await expect(cash).toHaveValue("245.000 đ");
  const rightEdge = {x: (await cash.boundingBox())!.width - 10, y: 15};
  for (let i = 0; i < 2; i++) {
    await cash.press("End");
    await expect(cash).toHaveJSProperty("selectionStart", 7);
    await cash.click({position: rightEdge});
    await expect(cash).toHaveJSProperty("selectionStart", 7);
  }
  await cash.press("ArrowRight");
  await cash.press("Delete");
  await expect(cash).toHaveValue("245.000 đ");
  await cash.press("End");
  await cash.press("Backspace");
  await expect(cash).toHaveValue("24.500 đ");
  await cash.press("0");
  await expect(cash).toHaveValue("245.000 đ");

  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await cash.press("Control+a");
  await cash.press("Control+x");
  await expect(cash).toHaveValue("");
  await cash.press("Control+v");
  await expect(cash).toHaveValue("245.000 đ");
  await cash.press("Control+a");
  await cash.press("Control+v");
  await expect(cash).toHaveJSProperty("selectionStart", 7);
  await cash.press("Home");
  await cash.press("ArrowRight");
  await cash.press("Shift+End");
  await cash.pressSequentially("600");
  await expect(cash).toHaveValue("2.600 đ");
  for (const expected of ["260 đ", "26 đ", "2 đ", ""]) {
    await cash.press("Backspace");
    await expect(cash).toHaveValue(expected);
  }
});

test("money inputs reject malformed replacements without merging fractional cash into đồng", async ({page}) => {
  const {pos} = await openScannerInvoice(page);
  const cash = pos.getByLabel("Tiền khách đưa");
  await cash.fill("12.638,27 đ");
  await expect(cash).toHaveValue("12.638,27 đ");
  await cash.press("End");
  await cash.press("ArrowLeft");
  await cash.press("ArrowLeft");
  await cash.press("Backspace");
  await expect(cash).toHaveValue("12.638,27 đ");
  await page.keyboard.insertText("12.3.45 đ");
  await expect(cash).toHaveValue("12.638,27 đ");
  await cash.press("Control+a");
  await page.keyboard.insertText("1 250 000 VNĐ");
  await expect(cash).toHaveValue("1.250.000 đ");
  await cash.press("Control+a");
  await cash.pressSequentially("0001000");
  await expect(cash).toHaveValue("1.000 đ");
});

test("invoice transfer on a paired draft waits for verified VNPAY before showing the receipt", async ({page})=>{
  const {pos,lookups}=await openScannerInvoice(page,false);
  const reference="POS1234567890ABCDEF1234";
  const content = "TEST-ONLY-"+"1234567890".repeat(17);
  let qrCalls=0;
  await page.route("**/api/v1/invoices/payments/vnpay/"+reference+"/qr",route=>{
    expect(route.request().method()).toBe("POST");
    qrCalls++;
    return route.fulfill({json:qrCalls===1?{state:"retry"}:{state:"ready",content}});
  });
  const draft={version:0,items:{SP01:2},cash:"",promotion:"KM10",payment_method:"TIEN_MAT",
    paired:true,accepting:false,slot:1,saving:false,mahd:null,payment_ref:null as string|null};
  let sent:unknown, paid=false;
  await page.route("**/api/v1/invoice-drafts**",route=>{
    const request=route.request(), path=new URL(request.url()).pathname;
    if(path.endsWith("/invoice-drafts"))return route.fulfill({json:{handle:"pc",draft,lookups:{...lookups,vnpay_mode:"sandbox"}}});
    if(path.endsWith("/events"))return route.fulfill({status:204});
    if(path.endsWith("/change")){
      draft.payment_method=request.postDataJSON().value;
      draft.version++;
    }
    if(path.endsWith("/save")){
      sent=request.postDataJSON().invoice;
      draft.payment_ref=reference;
      draft.version++;
      return route.fulfill({json:{created:false,payment_ref:reference}});
    }
    return route.fulfill({json:draft});
  });
  const header={mahd:"HD001",ngaylap:"2026-12-01T10:00:00",cash:72000,status:1,payment_method:"CHUYEN_KHOAN",
    transaction_no:"123456",tennv:"An",maca:null,discount_rate:10};
  await page.route("**/api/v1/invoices/payments/vnpay/"+reference,route=>route.fulfill({json:{
    reference,amount:72000,status:paid?"THANH_CONG":"CHO_THANH_TOAN",mahd:paid?header.mahd:null,
    mode:"sandbox",expires_at:new Date(Date.now()+600000).toISOString(),
  }}));
  await page.route("**/api/v1/invoices/HD001",route=>route.fulfill({json:{header,
    items:[{...lookups.products[0],quantity:2}],permissions:{can_cancel:true}}}));
  await page.getByRole("button",{name:"Tạo hóa đơn"}).click();
  await pos.getByRole("button",{name:"Chuyển khoản"}).click();
  await expect(pos.getByLabel("Tiền khách đưa")).toHaveCount(0);
  await expect(pos.locator(".pos-change-row")).toHaveCount(0);
  const originalUrl=page.url();
  await pos.getByRole("button",{name:"Thanh toán qua VNPAY"}).click();
  const dialog=pos.locator(".pos-checkout-panel").getByRole("region",{name:"Thanh toán VNPAY"});
  await dialog.getByRole("button",{name:"Thử lại QR"}).click();
  const qr=dialog.getByRole("img",{name:"Mã QR thanh toán"});
  await expect(qr).toBeInViewport({ratio:0.95});
  const pixels=await qr.evaluate(async element=>{
    const image=new Image();
    image.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(new XMLSerializer().serializeToString(element));
    await image.decode();
    const canvas=document.createElement("canvas");
    canvas.width=canvas.height=420;
    const ctx=canvas.getContext("2d")!;
    ctx.drawImage(image,0,0,420,420);
    return Array.from(ctx.getImageData(0,0,420,420).data.filter((_,i)=>i%4===0));
  });
  const bitmap=new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(Uint8ClampedArray.from(pixels),420,420)));
  expect(new QRCodeReader().decode(bitmap,new Map([[DecodeHintType.PURE_BARCODE,true]])).getText()).toBe(content);
  expect(page.context().pages()).toHaveLength(1);
  expect(page.url()).toBe(originalUrl);
  await expect(dialog.getByRole("link")).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:"Đã chuyển khoản"})).toHaveCount(0);
  await dialog.getByRole("button",{name:"Kiểm tra"}).click();
  await expect(dialog).toContainText("Đang chờ VNPAY xác nhận");
  expect(qrCalls).toBe(2);
  await expect(dialog).toContainText("72.000");
  expect(sent).toMatchObject({payment_method:"CHUYEN_KHOAN",transfer_confirmed:false,expected_discount_rate:10});
  expect(sent).not.toHaveProperty("cash");
  await expect(page.getByText("Đã tạo hóa đơn HD001.")).toHaveCount(0);
  paid=true;
  await dialog.getByRole("button",{name:"Kiểm tra"}).click();
  const detail=page.getByRole("dialog",{name:"Chi tiết hóa đơn HD001"});
  await expect(detail).toContainText("Chuyển khoản · VNPAY");
  await expect(dialog).toHaveCount(0);
  await detail.getByRole("button",{name:"Xem trước hóa đơn"}).click();
  const receipt=page.locator(".invoice-print-receipt");
  await expect(receipt).toContainText("Mã VNPAY: 123456");
  await expect(receipt).not.toContainText("Tiền trả khách");
  await expect(receipt).not.toContainText("HÓA ĐƠN ĐÃ HỦY");
});

test("invoice cannot bypass unavailable QR with a manual confirmation", async ({page})=>{
  const {pos,lookups}=await openScannerInvoice(page,false);
  await page.route("**/api/v1/invoice-drafts",route=>route.fulfill({status:429,json:{}}));
  await page.route("**/api/v1/invoices/lookups",route=>route.fulfill({json:{...lookups,vnpay_mode:"disabled"}}));
  await page.getByRole("button",{name:"Tạo hóa đơn"}).click();
  await expect(pos.getByRole("button",{name:"Chuyển khoản QR"})).toBeDisabled();
  await expect(pos.getByText(/QR VNPAY chưa bật/)).toBeVisible();
  await expect(pos.getByRole("button",{name:"Tiền mặt"})).toBeEnabled();
  await expect(pos.getByRole("button",{name:"Đã chuyển khoản"})).toHaveCount(0);
});

test("staging simulated QR on mobile creates a test receipt only after confirmation", async ({page})=>{
  await page.setViewportSize({width:390,height:844});
  const {pos,lookups}=await openScannerInvoice(page,false);
  const reference="POST"+"A".repeat(19), path="**/api/v1/invoices/payments/vnpay/"+reference;
  const payment={reference,mode:"simulation",amount:40000,status:"CHO_THANH_TOAN",expires_at:new Date(Date.now()+60000).toISOString()};
  const header={mahd:"HD002",ngaylap:"2026-12-01T10:00:00",cash:40000,status:1,payment_method:"CHUYEN_KHOAN",
    transaction_no:"TEST-"+reference,tennv:"An",maca:null,discount_rate:0};
  let confirmed=0;
  await page.route("**/api/v1/invoice-drafts",route=>route.fulfill({status:429,json:{}}));
  await page.route("**/api/v1/invoices/lookups",route=>route.fulfill({json:{...lookups,vnpay_mode:"simulation"}}));
  await page.route("**/api/v1/invoices",route=>route.fulfill({json:{created:false,payment_ref:reference}}));
  await page.route(path,route=>route.fulfill({json:payment}));
  await page.route(path+"/simulate",route=>{
    expect(route.request().method()).toBe("POST");
    expect(route.request().postData()).toBeNull();
    confirmed++;
    return route.fulfill({json:{...payment,status:"THANH_CONG",mahd:header.mahd}});
  });
  await page.route("**/api/v1/invoices/HD002",route=>route.fulfill({json:{header,
    items:[{...lookups.products[0],quantity:1}],permissions:{can_cancel:true}}}));
  await page.getByRole("button",{name:"Tạo hóa đơn"}).click();
  await pos.getByLabel("Tìm sản phẩm").fill("SP01");
  await pos.getByLabel("Tìm sản phẩm").press("Enter");
  await pos.getByRole("button",{name:"Chuyển khoản QR"}).click();
  await pos.getByRole("button",{name:"Thanh toán qua VNPAY"}).click();
  await expect(pos.getByRole("img",{name:"Mã QR thanh toán"})).toBeInViewport({ratio:0.95});
  await expect(pos.getByText(/Mô phỏng, không chuyển tiền thật/)).toBeVisible();
  expect(confirmed).toBe(0);
  await pos.getByRole("button",{name:"Đã chuyển khoản"}).click();
  await expect(page.getByRole("dialog",{name:"Chi tiết hóa đơn HD002"})).toContainText("MÔ PHỎNG");
  expect(confirmed).toBe(1);
});

test("reopening an expired counter QR hides it and never offers confirmation", async ({page})=>{
  await openScannerInvoice(page,false);
  const reference="POS"+"A".repeat(20);
  const payment={reference,mode:"sandbox",username:"QL001",amount:40000,status:"CHO_THANH_TOAN",
    expires_at:"2026-12-01T10:10:00+07:00",server_now:"2026-12-01T10:09:58+07:00"};
  const path="**/api/v1/invoices/payments/vnpay/"+reference;
  await page.route("**/api/v1/invoices**",route=>route.fulfill({json:{
    items:[],permissions:{can_create:true},open_payments:[payment]}}));
  await page.route(path,route=>route.fulfill({json:payment}));
  await page.route(path+"/qr",route=>route.fulfill({json:{state:"ready",content:"TEST".repeat(45)}}));
  await page.reload();
  await page.getByRole("button",{name:"Hóa đơn",exact:true}).click();
  await page.getByRole("button",{name:/VNPAY · Chờ thanh toán/}).click();
  const dialog=page.getByRole("dialog",{name:"Thanh toán VNPAY"});
  await expect(dialog.getByRole("img",{name:"Mã QR thanh toán"})).toBeVisible();
  await expect(dialog.getByText(/QR đã hết hạn/)).toBeVisible();
  await expect(dialog.getByRole("img",{name:"Mã QR thanh toán"})).toHaveCount(0);
  payment.status="HET_HAN";
  await dialog.getByRole("button",{name:"Kiểm tra"}).click();
  await expect(dialog).toContainText("Đã hết hạn giữ hàng");
  await expect(dialog.getByRole("button",{name:"Đã chuyển khoản"})).toHaveCount(0);
});

test("invoice drafts allow removal with confirmation and restore the selected cart", async ({page}) => {
  const {pos,lookups} = await openScannerInvoice(page,false);
  const draft = {version:0,items:{SP01:2},cash:"100000",promotion:"KM10",
    paired:false,accepting:true,slot:1,saving:false,mahd:null};
  const items = [
    {id:"first",product:"Sách thử nghiệm",quantity:2,updated_at:"2026-02-03T10:00:00Z"},
    {id:"second",product:"Vở trắng",quantity:1,updated_at:"2026-02-03T09:00:00Z"},
  ];
  let discarded = 0;
  await page.route("**/api/v1/invoice-drafts**", route=>{
    const path = new URL(route.request().url()).pathname;
    if(path.endsWith("/invoice-drafts")) return route.fulfill({json:{items}});
    if(path.endsWith("/second/discard")){
      discarded++;
      return route.fulfill({json:{discarded:true}});
    }
    if(path.endsWith("/first/resume")) return route.fulfill({json:{handle:"pc",lookups,draft}});
    if(path.endsWith("/events")) return route.fulfill({status:204});
    return route.fulfill({json:draft});
  });
  await page.getByRole("button",{name:"Bản nháp",exact:true}).click();
  const dialog = page.getByRole("dialog",{name:"Bản nháp hóa đơn"});
  const discard = dialog.getByRole("button",{name:"Xóa bản nháp Vở trắng"});
  page.once("dialog",d=>d.dismiss());
  await discard.click();
  expect(discarded).toBe(0);
  page.once("dialog",d=>d.accept());
  await discard.click();
  await expect(discard).toHaveCount(0);
  expect(discarded).toBe(1);
  await expect(dialog.getByText(/2 sản phẩm/)).toBeVisible();
  await dialog.getByRole("button",{name:"Mở lại"}).click();
  await expect(dialog).toHaveCount(0);
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("2");
  await expect(pos.getByLabel("Khuyến mãi")).toHaveValue("KM10");
  await expect(pos.getByLabel("Tiền khách đưa")).toHaveValue("100.000 đ");
  await expect(pos.locator("video")).toHaveCount(0);
});

test("invoice pairing syncs edits both ways and the phone can take payment", async ({page, browser, baseURL}) => {
  const phone = await browser.newPage({baseURL});
  const lookups = {employee:{manv:"QL001",tennv:"Quản lý"},active_shift:null,promotions:[],
    products:[{masp:"SP01",tensp:"Sách thử nghiệm",dvt:"Cuốn",price:40000,vat:8,stock:3,barcode:"0012345678905"}]};
  const draft = {version:0,items:{} as Record<string,number>,paired:false,accepting:true,slot:1,
    cash:"",promotion:"",saving:false,mahd:""};
  const sales: unknown[] = [];
  try {
    for (const p of [page,phone]) {
      const handle = p === phone ? "phone" : "pc";
      // Deliver a revision to both pages after each mocked API write.
      await p.addInitScript(()=>{
        window.EventSource = class extends EventTarget {
          static OPEN = 1;
          readyState = 1;
          onmessage?: (e:MessageEvent)=>void;
          notify = (event:Event)=>this.onmessage?.(new MessageEvent("message",{data:(event as CustomEvent).detail}));
          constructor(url:string) {
            super();
            if (url.includes("/invoice-drafts/")) window.addEventListener("draft-revision",this.notify);
          }
          close(){window.removeEventListener("draft-revision",this.notify);}
        } as unknown as typeof EventSource;
      });
      await p.route("**/api/v1/invoice-drafts**",async route=>{
        const request = route.request(), path = new URL(request.url()).pathname;
        if (request.method()==="GET") return route.fulfill({json:draft});
        const data = request.postDataJSON();
        if (path.endsWith("/invoice-drafts")) {
          expect(handle).toBe("pc");
          expect(data).toEqual({items:{},promotion:"",cash:""});
          return route.fulfill({json:{handle,draft,lookups}});
        }
        if (path.endsWith("/join")) {
          expect(data).toEqual({});
          Object.assign(draft,{paired:true,accepting:false});
        } else if (path.endsWith("/change")) {
          if (data.action==="add") draft.items.SP01=(draft.items.SP01||0)+1;
          if (data.action==="quantity") draft.items.SP01=data.quantity;
          if (data.action==="cash") draft.cash=data.value;
        } else if (path.endsWith("/phone/save")) {
          sales.push(data.invoice);
          draft.mahd="HD001";
        }
        draft.version++;
        await route.fulfill({json:path.endsWith("/join")?{handle,draft,lookups}:draft});
        await Promise.all([page,phone].map(client=>client.evaluate(version=>
          window.dispatchEvent(new CustomEvent("draft-revision",{detail:version})),draft.version)));
      });
    }
    const [{pos:desk,saved},{pos:mobile,saved:standalone}] = await Promise.all([
      openScannerInvoice(page,false),openScannerInvoice(phone,false),
    ]);
    await page.getByRole("button",{name:"Tạo hóa đơn"}).click();
    for (const p of [page,phone]) await p.route("**/api/v1/invoices/HD001",route=>route.fulfill({json:{
      header:{mahd:"HD001",cash:150000,total:120000,discount_rate:0,status:1},items:[],permissions:{can_cancel:false},
    }}));
    await phone.setViewportSize({width:375,height:812});
    await desk.getByLabel("Tìm sản phẩm").fill("SP01");
    await desk.getByLabel("Tìm sản phẩm").press("Enter");
    await expect(desk.getByRole("spinbutton")).toHaveValue("1");
    await expect(desk.getByRole("button",{name:"Ghép thiết bị"})).toHaveCount(0);
    await phone.getByRole("button",{name:"Ghép thiết bị",exact:true}).click();
    await expect(mobile.getByText("Đã ghép hai thiết bị")).toBeVisible();
    await expect(phone.getByRole("dialog")).toHaveCount(0);
    await expect(desk.getByText("Đã ghép hai thiết bị")).toBeVisible();
    await expect(mobile.getByRole("spinbutton")).toHaveValue("1");
    await mobile.getByLabel("Tìm sản phẩm").fill("0012345678905");
    await mobile.getByLabel("Tìm sản phẩm").press("Enter");
    await expect(desk.getByRole("spinbutton")).toHaveValue("2");
    await desk.getByLabel("Tăng số lượng SP01").click();
    await expect(mobile.getByRole("spinbutton")).toHaveValue("3");
    await mobile.getByLabel("Tiền khách đưa").fill("150.000");
    await expect(desk.locator(".pos-change-row")).toContainText("30.000");
    await expect(desk.getByLabel("Tiền khách đưa")).toHaveValue("150.000 đ");
    expect(draft.cash).toBe("150000");
    await mobile.getByRole("button",{name:"Lưu hóa đơn"}).click();
    for (const p of [page,phone]) await expect(p.getByText("Đã tạo hóa đơn HD001.")).toBeVisible();
    expect(sales).toEqual([{cash:"150000.00",promotion_code:null,expected_discount_rate:0,
      items:[{product_code:"SP01",quantity:3,expected_price:40000,expected_vat:8}]}]);
    expect([...saved,...standalone]).toEqual([]);
  } finally {
    await phone.close();
  }
});

test("invoice pairing explains missing sessions and only offers a choice for multiple registers", async ({page}) => {
  await openScannerInvoice(page,false);
  await page.setViewportSize({width:360,height:800});
  const attempts:unknown[] = [];
  await page.route("**/api/v1/invoice-drafts/join", async route=>{
    attempts.push(route.request().postDataJSON());
    if(attempts.length===1) return route.fulfill({status:404,json:{detail:"Không tìm thấy hóa đơn chờ ghép."}});
    if(attempts.length===2) return route.fulfill({json:{choices:[
      {selection:"one",slot:1,opened_at:"2026-12-01T08:30:00Z",quantity:0,product:null},
      {selection:"two",slot:2,opened_at:"2026-12-01T08:31:00Z",quantity:3,product:"Sách thử nghiệm"},
    ]}});
    return route.fulfill({status:404,json:{detail:"Phiên đã đóng."}});
  });
  const pair = page.getByRole("button",{name:"Ghép thiết bị"});
  await pair.click();
  await expect(page.getByRole("alert")).toContainText("Không tìm thấy");
  await pair.click();
  const chooser = page.getByRole("dialog",{name:"Chọn hóa đơn"});
  await expect(chooser.getByText("Giỏ hàng trống")).toBeVisible();
  await expect(chooser.getByRole("textbox")).toHaveCount(0);
  await chooser.getByRole("button",{name:/Phiên 2.*Sách thử nghiệm/}).click();
  await expect(page.getByRole("alert")).toContainText("Phiên đã đóng");
  await expect(chooser).toHaveCount(0);
  expect(attempts).toEqual([{}, {}, {selection:"two"}]);
});

test("invoice reader scans exact codes repeatedly without submitting or exceeding stock", async ({page}) => {
  const {pos, saved} = await openScannerInvoice(page);
  const beeps=await listenForBeeps(page);
  await page.keyboard.press("F2");
  const reader = pos.getByLabel("Quét mã vạch");
  await expect(reader).toBeFocused();
  await page.keyboard.type("0012345678905");
  await page.keyboard.press("Enter");
  const quantity = pos.getByRole("spinbutton",{name:"Số lượng SP01"});
  await expect(quantity).toHaveValue("1");
  await expect(reader).toHaveValue("");
  await expect(reader).toBeFocused();
  await reader.fill("0012345");
  await reader.press("Enter");
  await expect(pos.getByRole("alert")).toContainText("Không tìm thấy");
  await reader.fill("DUP");
  await reader.press("Enter");
  await expect(pos.getByRole("alert")).toContainText("nhiều sản phẩm");
  await expect(quantity).toHaveValue("1");
  await expect.poll(beeps).toBe(1);
  await reader.fill("9780306406157");
  await reader.press("Tab");
  await expect(reader).toBeFocused();
  await expect(quantity).toHaveValue("2");
  await pos.getByLabel("Khuyến mãi").fill("km10");
  await pos.getByLabel("Tiền khách đưa").fill("120000");
  await page.keyboard.press("Enter");
  await page.keyboard.press("F2");
  await page.keyboard.type("0012345678905");
  await page.keyboard.press("Enter");
  await reader.fill("0012345678905");
  await reader.press("Enter");
  await expect(pos.getByRole("alert")).toContainText("Không đủ tồn kho");
  await expect(quantity).toHaveValue("3");
  await expect(pos.locator(".invoice-cart-table tbody tr")).toHaveCount(1);
  await expect(pos.locator(".invoice-grand-total")).toContainText("108.000");
  await expect(pos.locator(".pos-change-row")).toContainText("12.000");
  await expect.poll(beeps).toBe(3);
  expect(saved).toEqual([]);
  await pos.getByRole("button",{name:"Lưu hóa đơn"}).click();
  await expect(pos.getByText("Giá bán đã thay đổi.")).toBeVisible();
  expect(saved).toEqual([{cash:"120000.00",promotion_code:"KM10",expected_discount_rate:10,
    items:[{product_code:"SP01",quantity:3,expected_price:40000,expected_vat:8}]}]);
});

test("invoice scans still work when the browser blocks audio", async ({page})=>{
  const {pos}=await openScannerInvoice(page);
  await page.evaluate(()=>{
    Object.defineProperty(window,"AudioContext",{value:class {
      constructor(){throw new DOMException("Blocked","NotAllowedError");}
    }});
  });
  await useIsbnCamera(page);
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("1");
  await showBookLabel(page,"secondIsbn");
  await expect(pos.getByLabel("Số lượng SP04",{exact:true})).toHaveValue("1");
  await expect(pos.getByRole("alert")).toHaveCount(0);
});

test("invoice camera confirms a clear barcode within 100 ms once the preview is ready", async ({page})=>{
  const {pos}=await openScannerInvoice(page);
  await useIsbnCamera(page);
  await page.clock.install({time:new Date("2026-01-01T12:00:00Z")});
  await page.clock.pauseAt(new Date("2026-01-01T12:00:01Z"));
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  await expect(pos.locator("video")).toHaveCSS("transform","matrix(2, 0, 0, 2, 0, 0)");
  const quantity=pos.getByLabel("Số lượng SP01",{exact:true});
  await page.clock.runFor(40);
  await expect(quantity).toHaveCount(0);
  await page.clock.runFor(60);
  await expect(quantity).toHaveValue("1");
});

test("invoice camera counts a held EAN-13 once, stops on close and handles denial", async ({page}) => {
  const {pos,saved} = await openScannerInvoice(page);
  const beeps=await listenForBeeps(page);
  await page.setViewportSize({width:375,height:812});
  await page.evaluate(bars => {
    let calls = 0;
    navigator.mediaDevices.getUserMedia = async () => {
      if (++calls === 2) throw new DOMException("Denied","NotAllowedError");
      // Feed a printed ISBN pattern through the real decoder instead of mocking its result.
      const canvas = document.createElement("canvas");
      canvas.width=640;
      canvas.height=360;
      const ctx=canvas.getContext("2d")!;
      const stream=canvas.captureStream(15);
      ctx.fillStyle="white";
      ctx.fillRect(0,0,640,360);
      ctx.fillStyle="black";
      [...bars].forEach((bit,i) => { if(bit==="1") ctx.fillRect(82+5*i,80,5,200); });
      Object.assign(window,{invoiceStream:stream});
      return stream;
    };
  }, bookLabels.isbn);
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  // The wide ISBN only fits at 1×. A CSS-only zoom would read invisible bars at 2×.
  await expect(pos.getByRole("button",{name:"2×"})).toHaveAttribute("aria-pressed","true");
  await expect(pos.locator("video")).toHaveCSS("transform","matrix(2, 0, 0, 2, 0, 0)");
  await expect(pos.getByRole("button",{name:"Thủ công"})).toHaveCount(0);
  await pos.getByRole("button",{name:"1×"}).click();
  await expect(pos.getByRole("spinbutton",{name:"Số lượng SP01"})).toHaveValue("1");
  await expect(pos.getByRole("status")).toContainText("SP01");
  const trackState=()=>page.evaluate(() => (window as Window & {invoiceStream?:MediaStream})
    .invoiceStream?.getVideoTracks()[0].readyState);
  await expect(pos.locator("video")).toBeVisible();
  await expect(pos.getByRole("button",{name:"Quét tiếp"})).toHaveCount(0);
  // Hold the same printed pattern across several complete confirmation windows.
  await page.waitForTimeout(1400);
  await expect(pos.getByRole("spinbutton",{name:"Số lượng SP01"})).toHaveValue("1");
  expect(await beeps()).toBe(1);
  expect(await trackState()).toBe("live");
  await pos.getByRole("button",{name:"Đóng camera"}).click();
  await expect.poll(trackState).toBe("ended");
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  await expect(pos.getByRole("alert")).toContainText("quyền dùng camera");
  await pos.getByRole("button",{name:"Máy quét"}).click();
  await expect(pos.getByLabel("Quét mã vạch")).toBeFocused();
  expect(await pos.evaluate(el => el.scrollWidth <= el.clientWidth)).toBeTruthy();
  expect(saved).toEqual([]);
});

test("invoice camera counts adjacent barcode and ISBN once per book even when the aim alternates", async ({page})=>{
  const {pos}=await openScannerInvoice(page);
  const beeps=await listenForBeeps(page);
  const additions:string[]=[];
  await page.route("**/invoice-drafts/pc/change",route=>{
    additions.push(route.request().postDataJSON().code);
    return route.fallback();
  });
  await page.evaluate(({barcode,isbn})=>{
    navigator.mediaDevices.getUserMedia=async ()=>{
      const canvas=document.createElement("canvas");
      canvas.width=1920;canvas.height=1080;
      const stream=canvas.captureStream(15),ctx=canvas.getContext("2d")!;
      function draw(bits:string,x:number){
        [...bits].forEach((bit,i)=>{if(bit==="1")ctx.fillRect(x+3*i,460,3,160);});
      }
      function aim(at:string){
        ctx.fillStyle="white";
        ctx.fillRect(0,0,1920,1080);
        if(!at)return;
        ctx.fillStyle="black";
        const left=at==="isbn"?490:818;
        draw(barcode,left);
        draw(isbn,left+328);
      }
      aim("barcode");
      window.addEventListener("aim",event=>aim((event as CustomEvent<string>).detail));
      return stream;
    };
  },bookLabels);
  const aim=(detail:string)=>page.evaluate(detail=>window.dispatchEvent(new CustomEvent("aim",{detail})),detail);
  const quantity=pos.getByLabel("Số lượng SP01",{exact:true});
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  await expect(quantity).toHaveValue("1");
  for(const label of ["isbn","barcode","isbn"]){
    await aim(label);
    await page.waitForTimeout(400);
  }
  await expect(quantity).toHaveValue("1");
  expect(additions).toEqual(["SP01"]);
  expect(await beeps()).toBe(1);
  await aim("");
  await expect(pos.locator(".invoice-camera-actions")).toContainText("Đặt mã vạch");
  await aim("isbn");
  await expect(quantity).toHaveValue("2");
  await aim("barcode");
  await page.waitForTimeout(400);
  expect(additions).toEqual(["SP01","SP01"]);
  expect(await beeps()).toBe(2);
});

test("invoice camera accepts the next book automatically after the previous addition settles", async ({page})=>{
  const {pos,saved}=await openScannerInvoice(page);
  const beeps=await listenForBeeps(page);
  await useIsbnCamera(page);
  const changes:string[]=[];
  let release!:()=>void;
  const pending=new Promise<void>(resolve=>{release=resolve;});
  await page.route("**/invoice-drafts/pc/change",async route=>{
    changes.push(route.request().postDataJSON().code);
    if(changes.length===1)await pending;
    await route.fallback();
  });
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  await expect.poll(()=>changes.slice()).toEqual(["SP01"]);
  await expect(pos.locator(".invoice-camera-actions")).toContainText("Đang chờ xác nhận");
  await showBookLabel(page,"secondIsbn");
  await page.waitForTimeout(850);
  expect(changes).toEqual(["SP01"]);
  expect(await beeps()).toBe(0);
  release();
  await expect(pos.getByLabel("Số lượng SP04",{exact:true})).toHaveValue("1");
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("1");
  expect(changes).toEqual(["SP01","SP04"]);
  await expect.poll(beeps).toBe(2);
  await showBookLabel(page,"barcode");
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("2");
  expect(changes).toEqual(["SP01","SP04","SP01"]);
  await expect.poll(beeps).toBe(3);
  expect(saved).toEqual([]);
});

test("invoice camera rearms the same barcode after it leaves the frame, beside an ISBN and under uneven lighting", async ({page}) => {
  const {pos, saved} = await openScannerInvoice(page);
  await page.evaluate(({barcode,secondIsbn:isbn}) => {
    navigator.mediaDevices.getUserMedia = async () => {
      const canvas = document.createElement("canvas");
      // Keep both labels within the 960px-wide region visible at 2×.
      canvas.width = 1920;
      canvas.height = 1080;
      const stream = canvas.captureStream(15);
      const ctx = canvas.getContext("2d")!;
      ctx.translate(480,270);
      function gradient(start: number, end: number) {
        const fill = ctx.createLinearGradient(0, 0, 960, 0);
        fill.addColorStop(0, `rgb(${start} ${start} ${start})`);
        fill.addColorStop(1, `rgb(${end} ${end} ${end})`);
        return fill;
      }
      function draw(bits: string, x: number, size: number) {
        [...bits].forEach((bit, i) => { if (bit === "1") ctx.fillRect(x + i*size, 190, size, 160); });
      }
      function frame(scan:number){
        ctx.fillStyle = scan === 3 ? gradient(80, 254) : "white";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        if (!scan) return;
        ctx.fillStyle = scan === 3 ? gradient(12, 186) : "black";
        if (scan === 1) draw(isbn, 55, 3);
        if (scan === 2) draw(isbn, -63, 4); // Only part of the ISBN is visible.
        draw(barcode, 366, 3);
      }
      frame(1);
      window.addEventListener("scan-frame",event=>frame((event as CustomEvent<number>).detail));
      return stream;
    };
  },bookLabels);
  const quantity = pos.getByRole("spinbutton", {name:"Số lượng SP01"});
  const frame=(n:number)=>page.evaluate(detail=>window.dispatchEvent(new CustomEvent("scan-frame",{detail})),n);
  await pos.getByRole("button", {name:"Camera",exact:true}).click();
  await expect(quantity).toHaveValue("1");
  // Briefly losing focus must not unlock the label already in the cart.
  await frame(0);
  await page.waitForTimeout(250);
  await frame(1);
  await page.waitForTimeout(250);
  await expect(quantity).toHaveValue("1");
  for (const scan of [2,3]) {
    await frame(0);
    await expect(pos.locator(".invoice-camera-actions")).toContainText("Đặt mã vạch");
    await frame(scan);
    await expect(quantity).toHaveValue(String(scan));
  }
  await frame(0);
  await expect(pos.locator(".invoice-camera-actions")).toContainText("Đặt mã vạch");
  await frame(1);
  await expect(pos.getByRole("alert")).toContainText("Không đủ tồn kho");
  await expect(quantity).toHaveValue("3");
  expect(saved).toEqual([]);
});

test("invoice camera keeps native zoom during manual focus and returns to autofocus", async ({page}) => {
  const {pos,saved} = await openScannerInvoice(page);
  await page.setViewportSize({width:320,height:680});
  await page.evaluate(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const canvas = document.createElement("canvas");
      canvas.width=960;
      canvas.height=540;
      const stream = canvas.captureStream(10);
      canvas.getContext("2d")!.fillRect(0,0,960,540);
      const track = stream.getVideoTracks()[0];
      const settings = {zoom:1,focusMode:"continuous",focusDistance:2};
      Object.assign(track,{
        getCapabilities:()=>({zoom:{min:1,max:4,step:.1},focusMode:["continuous","manual"],
          focusDistance:{min:.5,max:8,step:.5}}),
        getSettings:()=>settings,
        applyConstraints:async ({advanced}:MediaTrackConstraints)=>{Object.assign(settings,advanced![0]);},
      });
      return stream;
    };
  });
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  const video=pos.locator("video");
  const settings=()=>video.evaluate(el=>(el.srcObject as MediaStream | null)?.getVideoTracks()[0].getSettings());
  await expect.poll(settings).toMatchObject({zoom:2,focusMode:"continuous"});
  await expect(video).toHaveCSS("transform","matrix(1, 0, 0, 1, 0, 0)");
  await pos.getByRole("button",{name:"Thủ công"}).click();
  const focus=pos.getByRole("slider",{name:"Lấy nét"});
  await expect(focus).toHaveValue("2");
  await focus.press("ArrowRight");
  await expect.poll(settings).toMatchObject({zoom:2,focusMode:"manual",focusDistance:2.5});
  await pos.getByRole("button",{name:"1×"}).click();
  await expect.poll(settings).toMatchObject({zoom:1,focusMode:"manual",focusDistance:2.5});
  expect(await pos.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
  await pos.getByRole("button",{name:"Tự động",exact:true}).click();
  await expect.poll(settings).toMatchObject({zoom:1,focusMode:"continuous"});
  await expect(focus).toHaveCount(0);
  await pos.getByRole("button",{name:"Đóng camera"}).click();
  expect(saved).toEqual([]);
});

test("invoice camera falls back to digital zoom and maps a tap to the visible image", async ({page}) => {
  const {pos} = await openScannerInvoice(page);
  await page.evaluate(() => {
    Object.assign(navigator.mediaDevices,{getSupportedConstraints:()=>({pointsOfInterest:true})});
    navigator.mediaDevices.getUserMedia = async () => {
      const canvas=document.createElement("canvas");
      canvas.width=960;
      canvas.height=540;
      const stream=canvas.captureStream(10);
      canvas.getContext("2d")!.fillRect(0,0,960,540);
      const settings={zoom:1,focusMode:"continuous"};
      Object.assign(stream.getVideoTracks()[0],{
        getCapabilities:()=>({zoom:{min:1,max:4},focusMode:["continuous","single-shot"]}),
        getSettings:()=>settings,
        applyConstraints:async ({advanced}:MediaTrackConstraints)=>{
          if ("zoom" in advanced![0]) throw new DOMException("Denied","NotAllowedError");
          Object.assign(settings,advanced![0]);
        },
      });
      return stream;
    };
  });
  await pos.getByRole("button",{name:"Camera",exact:true}).click();
  const video=pos.locator("video");
  await expect(video).toHaveCSS("transform","matrix(2, 0, 0, 2, 0, 0)");
  const target=pos.getByRole("button",{name:"Chạm để lấy nét"});
  const box=(await target.boundingBox())!;
  await target.click({position:{x:box.width * .75,y:box.height / 2}});
  await expect.poll(()=>video.evaluate(el=>(el.srcObject as MediaStream).getVideoTracks()[0].getSettings()))
    .toMatchObject({focusMode:"single-shot",pointsOfInterest:[{x:expect.closeTo(.625,2),y:expect.closeTo(.5,2)}]});
  await expect(pos.getByRole("alert")).toHaveCount(0);
});

test("invoice camera releases live and late streams when the cashier leaves", async ({page}) => {
  const {pos} = await openScannerInvoice(page);
  await page.evaluate(() => {
    const streams: MediaStream[] = [];
    navigator.mediaDevices.getUserMedia = async () => {
      const canvas = document.createElement("canvas");
      const stream = canvas.captureStream(10);
      canvas.getContext("2d")!.fillRect(0,0,200,100);
      streams.push(stream);
      if (streams.length === 2) await new Promise<void>(resolve => {
        window.addEventListener("grant-camera", () => resolve(), {once:true});
      });
      return stream;
    };
    Object.assign(window,{streams});
  });
  const states = () => page.evaluate(() => (window as Window & {streams?:MediaStream[]})
    .streams?.map(stream => stream.getVideoTracks()[0].readyState));
  const camera = pos.getByRole("button",{name:"Camera",exact:true});
  expect(await states()).toEqual([]);
  await camera.click();
  await expect(pos.getByText("Đang mở camera…")).toBeHidden();
  await expect.poll(states).toEqual(["live"]);
  await pos.getByRole("button",{name:"Đóng camera"}).click();
  await expect.poll(states).toEqual(["ended"]);
  await camera.click();
  await expect.poll(states).toEqual(["ended","live"]);
  await pos.getByRole("button",{name:"Quay lại"}).click();
  await expect(pos).toBeHidden();
  await page.evaluate(() => window.dispatchEvent(new Event("grant-camera")));
  await expect.poll(states).toEqual(["ended","ended"]);
});

test("invoice creation still works on one device when the draft limit is reached", async ({ page }) => {
  await page.route("**/api/v1/invoice-drafts", route => route.request().method()==="GET"
    ? route.fulfill({json:{items:[]}}) : route.fulfill({status:429,json:{detail:"Đã đủ phiên."}}));
  await page.setViewportSize({ width: 390, height: 844 });
  await mockManagerSession(page);
  let submitted: Record<string, unknown> | null = null;
  let created = false;
  const product = {
    masp: "SP000001", tensp: "Sách thử nghiệm", dvt: "Quyển",
    price: 10000, stock: 5, vat: 0, barcode: "8930000000001", isbn: "9780000000001",
  };
  await page.route("**/api/v1/invoices**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/invoices/lookups" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        employee: { manv: "QL001", tennv: "Quản lý thử nghiệm" },
        active_shift: { maca: 10, soca: 6, ngaylam: "2026-12-01", tgmo: "07:00", tgdong: "12:00" },
        products: [product], promotions: [], can_create: true,
      }) });
    }
    if (url.pathname === "/api/v1/invoices" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        items: created ? [{
          mahd: "HD000777", ngaylap: "2026-12-01T10:00:00", manv: "QL001", tennv: "Quản lý thử nghiệm",
          maca: 10, soca: 6, cash: 10000, total: 10000, status: 1,
        }] : [],
        permissions: { can_create: true, can_cancel: true },
      }) });
    }
    if (url.pathname === "/api/v1/invoices" && request.method() === "POST") {
      submitted = request.postDataJSON() as Record<string, unknown>;
      created = true;
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ created: true, mahd: "HD000777" }) });
    }
    if (url.pathname === "/api/v1/invoices/HD000777" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        header: {
          mahd: "HD000777", ngaylap: "2026-12-01T10:00:00", cash: 10000, status: 1,
          manv: "QL001", tennv: "Quản lý thử nghiệm", vaitro: "Quản lý",
          maca: 10, soca: 6, ngaylam: "2026-12-01", tgmo: "07:00", tgdong: "12:00",
          makm: null, tenkm: null, discount_rate: 0,
        },
        items: [{ masp: product.masp, tensp: product.tensp, dvt: product.dvt, barcode: product.barcode, price: 10000, quantity: 1, vat: 0 }],
        permissions: { can_cancel: true },
      }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Unexpected invoice API: " + request.method() + " " + url.pathname }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Mở menu" }).click();
  await page.getByRole("button", { name: "Hóa đơn", exact: true }).click();
  await page.getByRole("button", { name: "Tạo hóa đơn" }).click();
  const workspace = page.locator(".invoice-pos-page");
  await expect(workspace).toBeVisible();
  await expect(workspace.getByText("Chưa thể ghép thiết bị.",{exact:false})).toBeVisible();
  const invoiceOverlayBounds = await workspace.evaluate(element => {
    const rect = element.getBoundingClientRect();
    return { left: rect.left, top: rect.top, width: rect.width, height: rect.height, zIndex: Number(getComputedStyle(element).zIndex) };
  });
  expect(invoiceOverlayBounds.left).toBe(0);
  expect(invoiceOverlayBounds.top).toBe(0);
  expect(invoiceOverlayBounds.width).toBeGreaterThanOrEqual(await page.evaluate(() => window.innerWidth * 0.99));
  expect(invoiceOverlayBounds.height).toBeGreaterThanOrEqual(await page.evaluate(() => window.innerHeight * 0.99));
  expect(invoiceOverlayBounds.zIndex).toBeGreaterThan(100);
  await expect(workspace.locator(".pos-main")).toBeVisible();
  await expect(workspace.locator(".pos-side")).toBeVisible();
  await expect(workspace.getByRole("heading", { name: "Giỏ hàng" })).toBeVisible();
  await expect(workspace.getByRole("heading", { name: "Thanh toán" })).toBeVisible();
  expect(await workspace.locator(".pos-layout").evaluate(el => getComputedStyle(el).gridTemplateColumns.split(" ").length)).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await workspace.getByLabel("Tìm sản phẩm").fill("SP000001");
  await workspace.getByLabel("Tìm sản phẩm").press("Enter");
  await expect(workspace.getByText("Sách thử nghiệm")).toBeVisible();

  const cartRow = workspace.locator(".invoice-cart-table tbody tr").filter({ hasText: "SP000001" });
  await checkQuantityControls(workspace, "Số lượng SP000001", 1);
  const quantityInput = workspace.getByRole("spinbutton", { name: "Số lượng SP000001" });
  await quantityInput.fill("5");
  await expect(workspace.getByRole("button", { name: "Tăng số lượng SP000001" })).toBeDisabled();
  await expect(cartRow).toHaveCount(1);
  await quantityInput.click();
  await quantityInput.press("Control+A");
  await quantityInput.press("Backspace");
  await expect(quantityInput).toHaveValue("");
  await expect(cartRow).toHaveCount(1);
  await quantityInput.press("Delete");
  await expect(quantityInput).toHaveValue("");
  await expect(cartRow).toHaveCount(1);
  await quantityInput.fill("1");
  await quantityInput.blur();
  await expect(quantityInput).toHaveValue("1");
  await expect(cartRow).toHaveCount(1);

  await workspace.getByLabel("Tiền khách đưa").fill("9000");
  await workspace.getByRole("button", { name: "Lưu hóa đơn" }).click();
  await expect(workspace.getByText("Tiền khách đưa không hợp lệ hoặc chưa đủ thanh toán.")).toBeVisible();
  expect(submitted).toBeNull();

  await workspace.getByLabel("Tiền khách đưa").fill("10000");
  await workspace.getByRole("button",{name:"Đóng",exact:true}).click();
  await expect(page.getByText(/Đã lưu bản nháp/)).toBeVisible();
  await page.reload();
  await page.getByRole("button",{name:"Bản nháp",exact:true}).click();
  await expect(page.getByText(/Trên máy này/)).toBeVisible();
  await page.getByRole("button",{name:"Mở lại",exact:true}).click();
  await expect(quantityInput).toHaveValue("1");
  await expect(workspace.getByLabel("Tiền khách đưa")).toHaveValue("10.000 đ");
  await workspace.getByRole("button", { name: "Lưu hóa đơn" }).click();
  await expect(workspace).toHaveCount(0);
  const detail = page.getByRole("dialog", { name: "Chi tiết hóa đơn HD000777" });
  await expect(detail).toBeVisible();
  const thermalReceipt = page.locator(".invoice-print-receipt");
  await expect(thermalReceipt).toBeHidden();
  await detail.getByRole("button", { name: "Xem trước hóa đơn" }).click();
  const preview = page.getByRole("dialog", { name: "Xem trước hóa đơn" });
  await expect(preview).toBeVisible();
  await expect(thermalReceipt).toBeVisible();
  const previewWidth = await thermalReceipt.evaluate(element => element.getBoundingClientRect().width);
  expect(previewWidth).toBeGreaterThan(270);
  expect(previewWidth).toBeLessThan(290);
  await expect(thermalReceipt.getByRole("heading", { name: "NHÀ SÁCH LẠC VIỆT" })).toBeVisible();
  await expect(thermalReceipt.getByRole("heading", { name: "PHIẾU TÍNH TIỀN" })).toBeVisible();
  for (const text of ["82 Hùng Vương, Thành phố Huế", "3301042457", "nhasachlacviet.com.vn", "0931921628",
    "Nhân viên: Quản lý thử nghiệm", "Số HĐ: HD000777", "Ca: 6", "01/12/2026", "10:00:00"]) {
    await expect(thermalReceipt).toContainText(text);
  }
  await expect(thermalReceipt.locator(".receipt-items thead th")).toHaveText(["Mã hàng","Đơn giá","SL","Thành tiền"]);
  await expect(thermalReceipt.locator(".receipt-items tbody")).toHaveCount(1);
  await expect(thermalReceipt.locator(".receipt-product-name strong")).toHaveText("Sách thử nghiệm");
  await expect(thermalReceipt.locator(".receipt-items tbody tr").last().locator("td")).toHaveText(["8930000000001","10,000","1","10,000"]);
  await expect(thermalReceipt.locator(".receipt-summary")).toContainText("Tiền hàng (1 sản phẩm):");
  await expect(thermalReceipt.locator(".receipt-summary")).toContainText("Giảm giá:");
  await expect(thermalReceipt.locator(".receipt-summary .receipt-total td").last()).toHaveText("10,000");
  const previewFont = await thermalReceipt.evaluate(element => getComputedStyle(element).fontFamily);
  expect(previewFont).toContain("Tahoma");
  await page.evaluate(() => { window.print = () => { document.title = "Đang in hóa đơn"; }; });
  await preview.getByRole("button",{name:"In hóa đơn"}).click();
  await expect(page).toHaveTitle("Đang in hóa đơn");

  await page.emulateMedia({ media: "print" });
  await expect(thermalReceipt).toBeVisible();
  await expect(detail).toBeHidden();
  // Do not let the browser repeat column labels on a long thermal roll.
  await expect(thermalReceipt.locator(".receipt-items thead")).toHaveCSS("display","table-row-group");
  await expect(page.locator("html")).toHaveCSS("min-width","0px");
  await expect(preview.getByText("Tổng cộng:")).toBeVisible();
  await expect(preview.getByRole("button",{name:"In hóa đơn"})).toBeHidden();
  await expect(thermalReceipt.getByText("NHÀ SÁCH LẠC VIỆT")).toBeVisible();
  expect(await thermalReceipt.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  const printWidth = await thermalReceipt.evaluate(element => element.getBoundingClientRect().width);
  expect(printWidth).toBeGreaterThan(270);
  expect(printWidth).toBeLessThan(290);

  await page.emulateMedia({ media: "screen" });
  await expect(detail).toBeVisible();
  await expect(preview).toBeVisible();
  await preview.getByRole("button", { name: "Đóng xem trước" }).click();
  await expect(preview).toHaveCount(0);
  await expect(page.locator(".sidebar")).toBeVisible();
  expect(submitted).toMatchObject({
    items: [{ product_code: "SP000001", quantity: 1, expected_price: 10000, expected_vat: 0 }],
    promotion_code: null, expected_discount_rate: 0,
    cash: "10000.00",
  });

  await detail.getByRole("button", { name: "Hủy hóa đơn" }).click();
  const confirmation = page.getByRole("dialog", { name: "Xác nhận hủy hóa đơn" });
  await expect(confirmation).toBeVisible();
  expect(await page.locator(".confirm-overlay").evaluate(el => getComputedStyle(el).zIndex)).toBe("80");
  await confirmation.getByRole("button", { name: "Không" }).click();
  await expect(confirmation).toHaveCount(0);
  await detail.getByLabel("Đóng",{exact:true}).click();
  await page.getByRole("button",{name:"Bản nháp",exact:true}).click();
  await expect(page.getByText(/Chưa có bản nháp/)).toBeVisible();
});

test("return voucher prints exchange decisions and the recorded refund for a read-only user", async ({ page }) => {
  await mockManagerSession(page);
  const header={mapdt:"DT000777",ngay:"2026-12-02T08:00:00",mahd:"HD01",ngay_hd:"2026-12-01T11:15:00",
    tennv:"Trần Minh",manv:"NV12",reason:"Lỗi in",refund:0,quantity:1};
  const permissions={can_create:false,can_delete:false};
  await page.route("**/api/v1/returns?*",r=>r.fulfill({json:{items:[header],permissions}}));
  await page.route("**/api/v1/returns/DT000777",r=>r.fulfill({json:{header,permissions,items:[
    {masp:"SP01",tensp:"Sách mẫu",quantity:1,condition:"Đã hỏng",action:"Đổi sản phẩm cùng mã"},
  ]}}));
  await page.goto("/");
  await page.getByRole("button",{name:"Đổi trả",exact:true}).click();
  await page.getByRole("button",{name:header.mapdt}).click();
  const paper=await printVoucher(page,"PHIẾU ĐỔI TRẢ",header.tennv);
  await expect(paper).toContainText("HD01");
  await expect(paper).toContainText("Đổi sản phẩm cùng mã");
  await expect(paper.locator("footer em")).toHaveText("Không đồng.");
  await expect(paper.locator(".voucher-totals dd")).toHaveText("0");
});

test("return creation calculates preview and persists selected returned quantity", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockManagerSession(page);
  let created = false;
  let submitted: Record<string, unknown> | null = null;
  let previewCalls = 0;
  const invoiceItems = {
    invoice_code: "HD000001",
    invoice_date: "2026-12-01T09:00:00",
    discount_rate: 0,
    items: [{
      product_code: "SP000001", product_name: "Sách thử nghiệm", unit: "Quyển",
      purchased: 2, processed: 0, refunded: 0, remaining: 2, original_price: 10000,
    }],
  };
  await page.route("**/api/v1/returns**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/returns" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        items: created ? [{
          mapdt: "DT000777", ngay: "2026-12-01T11:00:00", mahd: "HD000001",
          tennv: "Quản lý thử nghiệm", reason: "Sách bị lỗi", quantity: 1, refund: 10000,
        }] : [],
        permissions: { can_create: true, can_delete: true },
      }) });
    }
    if (url.pathname === "/api/v1/returns/eligible-invoices" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        items: [{ mahd: "HD000001", ngaylap: "2026-12-01T09:00:00" }],
      }) });
    }
    if (url.pathname === "/api/v1/returns/invoice/HD000001/items" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(invoiceItems) });
    }
    if (url.pathname === "/api/v1/returns/preview" && request.method() === "POST") {
      previewCalls += 1;
      if (previewCalls > 1) await new Promise(resolve => setTimeout(resolve, 600));
      const quantity = (request.postDataJSON() as { items: Array<{ quantity: number }> }).items[0].quantity;
      const refund = quantity * 10000;
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        invoice_code: "HD000001", before_total: 20000, after_total: 20000 - refund, total_refund: refund,
        deleted_products_to_restore: [],
      }) });
    }
    if (url.pathname === "/api/v1/returns" && request.method() === "POST") {
      submitted = request.postDataJSON() as Record<string, unknown>;
      created = true;
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({
        created: true, mapdt: "DT000777", mahd: "HD000001", total_refund: 10000, restored_products: [],
      }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Unexpected return API: " + request.method() + " " + url.pathname }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Mở menu" }).click();
  await page.getByRole("button", { name: "Đổi trả", exact: true }).click();
  await page.getByRole("button", { name: "Lập phiếu đổi trả" }).click();
  const workspace = page.locator(".return-pos-page");
  await expect(workspace).toBeVisible();
  const overlayBounds = await workspace.evaluate(element => {
    const rect = element.getBoundingClientRect();
    return { left: rect.left, top: rect.top, width: rect.width, height: rect.height, zIndex: Number(getComputedStyle(element).zIndex) };
  });
  expect(overlayBounds.left).toBe(0);
  expect(overlayBounds.top).toBe(0);
  expect(overlayBounds.width).toBeGreaterThanOrEqual(await page.evaluate(() => window.innerWidth * 0.99));
  expect(overlayBounds.height).toBeGreaterThanOrEqual(await page.evaluate(() => window.innerHeight * 0.99));
  await expect(workspace.getByLabel("Hóa đơn gốc")).toHaveValue(/HD000001/);
  expect(await workspace.locator(".return-pos-layout").evaluate(el => getComputedStyle(el).gridTemplateColumns.split(" ").length)).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await checkQuantityControls(workspace, "Số lượng trả SP000001", 0);
  await workspace.getByLabel("Lý do đổi trả").fill("Sách bị lỗi");
  await workspace.getByRole("spinbutton", { name: "Số lượng trả SP000001" }).fill("1");
  await expect(workspace.getByText("Tiền hoàn dự kiến")).toBeVisible();
  const refundAmount = workspace.locator(".return-summary-values strong").nth(2);
  await expect(refundAmount).toHaveText("10.000,00 đ");

  await workspace.getByRole("spinbutton", { name: "Số lượng trả SP000001" }).fill("2");
  const saveReturn = workspace.getByRole("button", { name: "Đang tính tiền..." });
  await expect(saveReturn).toBeDisabled();
  await expect(workspace.locator(".return-summary-values")).toHaveCount(0);
  await expect(workspace.getByRole("button", { name: "Xác nhận lập phiếu" })).toBeEnabled();
  await expect(refundAmount).toHaveText("20.000,00 đ");
  await expect(workspace.getByRole("button", { name: "Xác nhận lập phiếu" })).toBeEnabled();
  await workspace.getByRole("spinbutton", { name: "Số lượng trả SP000001" }).fill("1");
  await expect(refundAmount).toHaveText("10.000,00 đ");
  await workspace.getByRole("button", { name: "Xác nhận lập phiếu" }).click();
  await expect(page.getByText("Đã lập phiếu DT000777 cho hóa đơn HD000001. Tổng tiền hoàn: 10.000,00 đ.")).toBeVisible();
  await expect(workspace).toHaveCount(0);
  expect(submitted).toMatchObject({
    invoice_code: "HD000001",
    reason: "Sách bị lỗi",
    items: [{ product_code: "SP000001", quantity: 1, condition: 1, action: 0 }],
    confirmed_restore_codes: [],
  });
  await expect(page.getByRole("row", { name: /DT000777/ })).toBeVisible();
});


test("manager opens a historical shift detail from its code link", async ({ page }) => {
  await mockManagerSession(page);
  const shift = {
    maca: 77, ngaylam: "2026-12-02", soca: 1, tgmo: "07:00:00", tgdong: "12:00:00",
    so_nhan_vien: 2, tien_dau_ca: 100000, tien_cuoi_ca: null, trang_thai: "Sắp bắt đầu",
  };
  await page.route("**/api/v1/shifts/manager**", async route => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v1/shifts/manager/summary") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        server_time: "2026-12-01T10:00:00", active_shifts: 0, active_employees: 0, today_shifts: 1,
      }) });
    }
    if (url.pathname === "/api/v1/shifts/manager/current") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) });
    }
    if (url.pathname === "/api/v1/shifts/manager/history") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [shift] }) });
    }
    if (url.pathname === "/api/v1/shifts/manager/77") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ item: shift }) });
    }
    if (url.pathname === "/api/v1/shifts/manager/77/roster") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        items: [
          { manv: "NV001", tennv: "Nhân viên 1", vaitro: "Thu ngân", sdt: null },
          { manv: "NV002", tennv: "Nhân viên 2", vaitro: "Nhân viên kho", sdt: "0900000002" },
        ],
      }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Unexpected shift API: " + url.pathname }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Ca làm việc" }).click();
  await expect(page.getByLabel("Lọc nhanh").locator("option")).toHaveText(datePresetLabels);
  const row = page.getByRole("row", { name: /77.*02\/12\/2026/ });
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "77" }).click();
  const dialog = page.getByRole("dialog", { name: "Chi tiết ca 77" });
  await expect(dialog.getByText("Nhân viên đăng ký ca (2)")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Xóa ca" })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Đăng ký ca" })).toHaveCount(0);
});

for (const entry of ["row", "code", "admin", "closed"] as const) {
  test("active shift registration is only available in the eligible manager's detail dialog - " + entry, async ({ page }) => {
    await mockManagerSession(page);
    if (entry === "admin") {
      await page.route("**/api/v1/auth/me", route => route.fulfill({ json: {
        ...manager, user: { ...manager.user, username: "admin", employee_code: "admin", role: "Quản trị hệ thống" },
      } }));
    }
    let posts = 0;
    await page.route("**/api/v1/shifts/**", async route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const shift = {
        maca: 84, ngaylam: "2026-12-01", soca: 4, tgmo: "22:00:00", tgdong: "05:30:00",
        so_nhan_vien: posts, tien_dau_ca: 0, tien_cuoi_ca: entry === "closed" ? 0 : null,
        trang_thai: "Đang diễn ra", is_registered: posts > 0,
      };
      if (path.endsWith("/manager/summary")) return route.fulfill({ json: {
        server_time: "2026-12-02T03:00:00", active_shifts: 1, active_employees: posts, today_shifts: 0,
      } });
      if (path.endsWith("/manager/current")) return route.fulfill({ json: { items: [shift] } });
      if (path.endsWith("/manager/history")) return route.fulfill({ json: { items: [] } });
      if (path.endsWith("/manager/84")) return route.fulfill({ json: { item: shift } });
      if (path.endsWith("/manager/84/roster")) return route.fulfill({ json: {
        items: posts ? [{ manv: "QL001", tennv: "Quản lý ca", vaitro: "Quản lý", sdt: null }] : [],
      } });
      if (path.endsWith("/84/register") && request.method() === "POST") {
        expect(request.postData()).toBeNull();
        posts++;
        return route.fulfill({ json: { registered: true, maca: 84 } });
      }
      return route.fulfill({ status: 404 });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Ca làm việc" }).click();
    const row = page.getByRole("row", { name: /84.*01\/12\/2026/ });
    const open = row.getByRole("button", { name: "84" });
    const dialog = page.getByRole("dialog", { name: "Chi tiết ca 84" });
    const register = { name: "Đăng ký ca", exact: true };
    await expect(row).toBeVisible();
    await expect(page.getByRole("button", register)).toHaveCount(0);
    if (entry !== "admin") await expect(row.getByText("Chưa đăng ký", { exact: true })).toBeVisible();
    if (entry === "row") await row.getByText("Chưa đăng ký", { exact: true }).click();
    else await open.click();
    await expect(dialog).toBeVisible();
    expect(posts).toBe(0);
    await expect(dialog.getByRole("button", { name: "Ghi tiền cuối ca" })).toHaveCount(0);
    if (entry === "admin" || entry === "closed") {
      await expect(dialog.getByRole("button", register)).toHaveCount(0);
      return;
    }
    page.once("dialog", confirmation => confirmation.accept());
    await dialog.getByRole("button", register).click();
    await expect(dialog).toHaveCount(0);
    await expect(row.getByText("Đã đăng ký", { exact: true })).toBeVisible();
    await expect(row.getByRole("button", register)).toHaveCount(0);
    await expect(page.getByRole("status")).toContainText("Đã đăng ký ca 4 ngày 01/12/2026");
    await open.click();
    await expect(dialog.getByText("QL001")).toBeVisible();
    await expect(dialog.getByText("Đã đăng ký", { exact: true })).toBeVisible();
    await expect(dialog.getByRole("button", register)).toHaveCount(0);
    expect(posts).toBe(1);
  });
}

for (const [username, role, allowed] of [
  ["QL001", "Quản lý", true], ["admin", "Quản trị hệ thống", true], ["KT001", "Kế toán", true],
  ["TN001", "Thu ngân", false], ["K001", "Nhân viên kho", false],
] as const) {
  test("shift closing cash: " + role, async ({ page }) => {
    await mockManagerSession(page);
    await page.route("**/api/v1/auth/me", route => route.fulfill({ json: {
      ...manager, permissions: ["home", "shifts"], user: { ...manager.user, username, role, employee_code: username },
    } }));
    const posts: unknown[] = [];
    let cash: number | null = null;
    await page.route("**/api/v1/shifts/**", async route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const shift = {
        maca: 84, ngaylam: "2026-12-01", soca: 4, tgmo: "22:00:00", tgdong: "05:30:00",
        so_nhan_vien: 1, tien_dau_ca: 0, tien_cuoi_ca: cash, is_registered: false,
        trang_thai: "Đã kết thúc", is_ended: true,
      };
      if (path.endsWith("/my")) return route.fulfill({ json: {
        server_time: "2026-12-02T05:30:00", permissions: { can_register: true, can_record_closing_cash: allowed },
        accountant_view: role === "Kế toán", items: cash == null ? [shift] : [],
      } });
      if (path.endsWith("/manager/summary")) return route.fulfill({ json: {
        server_time: "2026-12-02T05:30:00", active_shifts: 0, active_employees: 0, today_shifts: 0,
      } });
      if (path.endsWith("/manager/history")) return route.fulfill({ json: { items: [shift] } });
      if (path.endsWith("/manager/84")) return route.fulfill({ json: { item: shift } });
      if (path.endsWith("/manager/current") || path.endsWith("/84/roster")) return route.fulfill({ json: { items: [] } });
      if (path.endsWith("/84/closing-cash") && request.method() === "POST") {
        posts.push(request.postDataJSON());
        cash = 0;
        return route.fulfill({ json: { recorded: true, maca: 84, closing_cash: "0.00" } });
      }
      return route.fulfill({ status: 404 });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Ca làm việc" }).click();
    const open = page.getByRole("button", { name: "84", exact: true });
    await open.click();
    const close = page.getByRole("button", { name: "Ghi tiền cuối ca", exact: true });
    await expect(page.getByRole("dialog")).toBeVisible();
    if (!allowed) {
      await expect(close).toHaveCount(0);
      expect(posts).toHaveLength(0);
      return;
    }
    await close.click();
    const input = page.getByPlaceholder("Nhập tổng tiền mặt");
    const submit = page.getByRole("button", { name: "Xác nhận chốt ca" });
    await input.fill("-1");
    await submit.click();
    await expect(input).toBeVisible();
    expect(posts).toHaveLength(0);
    await input.fill("0");
    page.once("dialog", confirmation => confirmation.accept());
    await submit.click();
    await expect(page.getByRole("status")).toContainText("Đã ghi tiền cuối ca 84");
    expect(posts).toEqual([{ closing_cash: "0.00" }]);
    if (role === "Kế toán") await expect(open).toHaveCount(0);
    else {
      await open.click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await expect(close).toHaveCount(0);
    }
  });
}

test("cashier shift registration still uses the detail dialog", async ({ page }) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/auth/me", route => route.fulfill({ json: {
    ...manager, permissions: ["home", "shifts"], user: { ...manager.user, username: "NV001", employee_code: "NV001", role: "Thu ngân" },
  } }));
  let registered = false;
  await page.route("**/api/v1/shifts/my", route => route.fulfill({ json: {
    server_time: "2026-12-01T08:00:00", permissions: { can_register: true, can_record_closing_cash: false },
    accountant_view: false, items: [{
      maca: 85, ngaylam: "2026-12-01", soca: 1, tgmo: "07:00:00", tgdong: "12:00:00",
      so_nhan_vien: Number(registered), tien_cuoi_ca: null, is_ended: false, is_registered: registered,
    }],
  } }));
  await page.route("**/api/v1/shifts/85/register", route => {
    registered = true;
    return route.fulfill({ json: { registered, maca: 85 } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Ca làm việc" }).click();
  const row = page.getByRole("row", { name: /85.*01\/12\/2026/ });
  await expect(row.getByText("Chưa đăng ký")).toBeVisible();
  await expect(row.getByRole("button", { name: "Đăng ký ca" })).toHaveCount(0);
  await row.click();
  page.once("dialog", confirmation => confirmation.accept());
  await page.getByRole("dialog").getByRole("button", { name: "Đăng ký ca" }).click();
  await expect(row.getByText("Đã đăng ký")).toBeVisible();
});


test("promotion creation accepts a valid 20 percent discount", async ({ page }) => {
  await mockManagerSession(page);
  let submitted: Record<string, unknown> | null = null;
  let created = false;
  await page.route("**/api/v1/promotions**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/promotions" && request.method() === "GET") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        items: created ? [{
          makm: "QUAY20", tenkm: "Khuyến mãi 20 phần trăm", tylegiam: "20.00",
          ngaybd: "2026-12-01T10:00:00", ngaykt: "2026-12-31T10:00:00",
          is_deleted: false, trangthai: "Đang áp dụng",
        }] : [],
        keyword: "", show_inactive: false, permissions: { can_manage: true },
      }) });
    }
    if (url.pathname === "/api/v1/promotions/QUAY20") return route.fulfill({json:{item:{
      makm:"QUAY20",tenkm:"Khuyến mãi 20 phần trăm",tylegiam:20,scope:"pos",
      ngaybd:"2026-12-01T10:00:00",ngaykt:"2026-12-31T10:00:00",is_deleted:false,trangthai:"Đang áp dụng",
    }}});
    if (url.pathname === "/api/v1/promotions" && request.method() === "POST") {
      submitted = request.postDataJSON() as Record<string, unknown>;
      created = true;
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({
        created: true, makm: "QUAY20",
      }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({
      detail: "Unexpected promotion API: " + request.method() + " " + url.pathname,
    }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Khuyến mãi" }).click();
  const search = page.getByRole("textbox", { name: "Tìm khuyến mãi" });
  await expect(search).toBeVisible();
  for (const width of [851, 1051, 375, 1280]) {
    await page.setViewportSize({width, height: 844});
    expect(await search.evaluate(el => el.clientWidth)).toBeGreaterThan(180);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.getByRole("button", { name: "Thêm khuyến mãi" }).click();

  const dialog = page.getByRole("dialog", { name: "Thêm chương trình khuyến mãi" });
  await dialog.getByRole("button",{name:"Tạo mã phiếu giấy"}).click();
  await expect(dialog.getByLabel("Mã khuyến mãi *")).toHaveValue(/^PHIEU-[0-9A-F]{12}$/);
  await dialog.getByLabel("Mã khuyến mãi *").fill("quay20");
  await dialog.getByLabel("Tên chương trình *").fill("Khuyến mãi 20 phần trăm");
  await dialog.getByLabel("Tỷ lệ giảm (%) *").fill("20");
  await expect(dialog.getByLabel("Tỷ lệ giảm (%) *")).toHaveValue("20");
  await dialog.getByLabel("Ngày bắt đầu").fill("2026-12-29");
  await dialog.getByLabel("Ngày kết thúc").fill("2026-12-31");
  const start = dialog.getByLabel("Giờ bắt đầu");
  const end = dialog.getByLabel("Giờ kết thúc");
  await start.fill("00:00:00");
  await end.fill("24:00:00");
  await dialog.getByRole("button", { name: "Tạo khuyến mãi" }).click();
  await expect(end).toBeFocused();
  expect(submitted).toBeNull();
  await end.fill("");
  await end.pressSequentially("235959");
  await expect(end).toHaveValue("23:59:59");
  await dialog.getByRole("button", { name: "Tạo khuyến mãi" }).click();

  await expect(page.getByText("Đã tạo chương trình khuyến mãi.")).toBeVisible();
  await expect(page.getByRole("row", { name: /QUAY20.*Khuyến mãi 20 phần trăm.*20,00%/ })).toBeVisible();
  expect(submitted).toMatchObject({
    voucher_code: "QUAY20", name: "Khuyến mãi 20 phần trăm",
    discount_rate: "20.00", start_at: "2026-12-29T00:00:00", end_at: "2026-12-31T23:59:59",
  });
  await page.getByRole("button",{name:"QUAY20",exact:true}).click();
  const barcode=page.getByRole("img",{name:"Mã vạch QUAY20"});
  await expect(barcode).toBeVisible();
  const png=await barcode.getAttribute("src");
  expect(png).toMatch(/^data:image\/png/);
  const {pos,saved}=await openScannerInvoice(page,true,"QUAY20");
  await page.evaluate(async src=>{
    const img=new Image();
    img.src=src!;
    await img.decode();
    navigator.mediaDevices.getUserMedia=async()=>{
      const frame=document.createElement("canvas");
      frame.width=1280; frame.height=720;
      const ctx=frame.getContext("2d")!;
      const stream=frame.captureStream(15);
      setInterval(()=>{
        ctx.fillStyle="white";ctx.fillRect(0,0,1280,720);
        ctx.drawImage(img,(1280-img.width)/2,240);
      },60);
      return stream;
    };
  },png);
  await pos.getByRole("button",{name:/Quét mã vạch voucher/}).click();
  await expect(pos.getByLabel("Khuyến mãi")).toHaveValue("QUAY20");
  await expect(pos.getByText(/Cần thêm 80.000/)).toBeVisible();
  expect(saved).toEqual([]);
});


test("a promotion can be scheduled to the second with the 24-hour picker", async ({ page }) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/promotions**", route => route.fulfill({ json: {items: [], permissions: {can_manage:true}} }));
  await page.goto("/");
  await page.getByRole("button", { name: "Khuyến mãi", exact: true }).click();
  await page.getByRole("button", { name: "Thêm khuyến mãi" }).click();
  const dialog = page.getByRole("dialog");
  const start = dialog.getByLabel("Giờ bắt đầu", {exact:true});
  await start.click();
  const picker = dialog.getByRole("group", {name: "Chọn giờ bắt đầu"});
  await expect(picker.getByRole("radiogroup")).toHaveCount(3);
  await expect(picker.getByRole("radiogroup", {name:"Giờ"}).getByRole("radio")).toHaveCount(24);
  // Scrolling a long form must not dismiss the picker while its field is visible.
  await start.evaluate(async input => {
    input.scrollIntoView({block: "center"});
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  await expect(picker).toBeInViewport({ratio:1});
  for (const [part, value] of [["Giờ","23"], ["Phút","59"], ["Giây","58"]]) {
    await picker.getByRole("radiogroup", {name:part}).getByRole("radio", {name:value}).click();
  }
  await picker.getByRole("button", {name:"Xong"}).click();
  await expect(start).toHaveValue("23:59:58");
  await page.setViewportSize({width:320, height:640});
  await dialog.getByRole("button", {name:"Chọn giờ bắt đầu"}).click();
  await expect(picker).toBeInViewport({ratio:1});
  await expect(picker.getByRole("radio", {checked:true, name:"58"})).toBeInViewport();
  await page.keyboard.press("Escape");
  await expect(picker).toBeHidden();
  await expect(start).toHaveValue("23:59:58");
  const end = dialog.getByLabel("Giờ kết thúc", {exact:true});
  await end.fill("");
  await end.click();
  await dialog.getByRole("button", {name:"Xong"}).click();
  await expect(end).toHaveValue("00:00:00");
});

test("shift creation accepts a custom overnight schedule", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-12-31T17:01:00Z"));
  await mockManagerSession(page);
  let submitted: Record<string, unknown> | null = null;
  await page.route("**/api/v1/shifts/manager**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/v1/shifts/manager/next") {
      return route.fulfill({json: {soca: url.searchParams.get("work_date")==="2099-01-02" ? 1 : 5}});
    }
    if (url.pathname === "/api/v1/shifts/manager/summary") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
        server_time: "2026-12-01T10:00:00", active_shifts: 0, active_employees: 0, today_shifts: 0,
      }) });
    }
    if (url.pathname === "/api/v1/shifts/manager/current") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) });
    }
    if (url.pathname === "/api/v1/shifts/manager/history") {
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [] }) });
    }
    if (url.pathname === "/api/v1/shifts/manager" && request.method() === "POST") {
      submitted = request.postDataJSON() as Record<string, unknown>;
      if (submitted.start_time === "20:30") {
        return route.fulfill({ status: 409, json: { detail: "Khung giờ này trùng với một ca đã có." } });
      }
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ maca: 78, soca: 6 }) });
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({
      detail: "Unexpected shift API: " + request.method() + " " + url.pathname,
    }) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Ca làm việc" }).click();
  await page.getByRole("button", { name: "Thêm ca" }).click();
  const dialog = page.getByRole("dialog", { name: "Tạo ca làm việc" });
  await expect(dialog.getByRole("combobox")).toHaveCount(0);
  await expect(dialog).toContainText("Dự kiến ca 5");
  await expect(dialog.getByLabel("Ngày làm *")).toHaveValue("2027-01-01");
  await expect(dialog.getByLabel("Ngày làm *")).toHaveAttribute("min", "2027-01-01");
  await dialog.getByLabel("Ngày làm *").fill("2099-01-02");
  await expect(dialog).toContainText("Dự kiến ca 1");
  await dialog.getByLabel("Ngày làm *").fill("2099-01-03");
  await expect(dialog).toContainText("Dự kiến ca 5");
  await dialog.getByLabel("Giờ bắt đầu *").fill("23:60");
  await dialog.getByRole("button", { name: "Tạo ca" }).click();
  await expect(dialog.getByLabel("Giờ bắt đầu *")).toBeFocused();
  expect(submitted).toBeNull();
  await dialog.getByRole("button", {name:"Chọn giờ bắt đầu"}).click();
  await expect(dialog.getByRole("radiogroup")).toHaveCount(2);
  await dialog.getByRole("radiogroup", {name:"Giờ"}).getByRole("radio", {name:"20"}).click();
  await dialog.getByRole("radiogroup", {name:"Phút"}).getByRole("radio", {name:"30"}).click();
  await dialog.getByRole("button", {name:"Xong"}).click();
  await expect(dialog.getByLabel("Giờ bắt đầu *")).toHaveValue("20:30");
  await dialog.getByLabel("Giờ kết thúc *").fill("05:30");
  const opening = dialog.getByLabel("Tiền đầu ca (VNĐ) *");
  await opening.press("Home");
  await opening.pressSequentially("200000");
  await expect(opening).toHaveValue("200.000 đ");
  await dialog.getByRole("button", { name: "Tạo ca" }).click();
  await expect(dialog.getByRole("alert")).toContainText("trùng với một ca đã có");
  await dialog.getByLabel("Giờ bắt đầu *").fill("21:30");
  await dialog.getByRole("button", { name: "Tạo ca" }).click();

  await expect(page.getByText(/Đã tạo ca 6 ngày/)).toBeVisible();
  expect(submitted).toMatchObject({
    work_date: "2099-01-03",
    opening_cash: "200000.00",
    start_time: "21:30",
    end_time: "05:30",
  });
  expect(submitted).not.toHaveProperty("shift_number");
  expect(submitted?.work_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
});


test("a manager records a verified VNPay refund only once on a cancelled order", async ({ page }) => {
  await mockManagerSession(page);
  const confirmations: unknown[] = [];
  const code = "DH-REFUND";
  const base = "/api/v1/online-orders";
  const header = {
    order_code: code, created_at: "2026-12-14T17:15:00Z", status: "DA_HUY",
    payment_status: "CHO_HOAN_TIEN", receiver_name: "Khách thử nghiệm",
    subtotal: 150000, discount: 0, shipping_fee: 30000, total: 180000,
  };
  await page.route(url => url.pathname === base, route =>
    route.fulfill({ json: { items: [header], total: 1 } }));
  await page.route("**" + base + "/" + code, route => route.fulfill({ json: {
    header, items: [], history: [], shipments: [],
    payments: [{ id: 1, method: "VNPAY", status: header.payment_status, amount: header.total }],
    permissions: { can_manage: true, can_prepare: true },
  } }));
  await page.route("**" + base + "/" + code + "/reconcile", route => {
    expect(route.request().method()).toBe("POST");
    confirmations.push(route.request().postDataJSON());
    header.payment_status = "DA_HOAN_TIEN";
    return route.fulfill({ json: { updated: true, order_code: code, status: header.status } });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  await expect(page.getByRole("button", { name: /DH-REFUND/ })).toContainText("00:15");
  await page.getByRole("button", { name: /DH-REFUND/ }).click();
  const dialog = page.getByRole("dialog");
  const confirm = dialog.getByRole("button", { name: "Xác nhận đã hoàn tiền" });
  await expect(dialog.getByText("VNPAY · Chờ hoàn tiền")).toBeVisible();
  page.once("dialog", prompt => prompt.dismiss());
  await confirm.click();
  page.once("dialog", prompt => prompt.accept("AB"));
  await confirm.click();
  await expect(dialog.getByRole("alert")).toContainText("Mã đối soát");
  expect(confirmations).toHaveLength(0);

  page.once("dialog", prompt => prompt.accept("  CI-REF-42  "));
  await confirm.click();
  await expect(dialog.getByText("VNPAY · Đã hoàn tiền")).toBeVisible();
  await expect(dialog.getByText("Đã hủy", { exact: true })).toBeVisible();
  await expect(confirm).toHaveCount(0);
  expect(confirmations).toEqual([{ action: "confirm_refund", reference: "CI-REF-42" }]);
});

test("a legacy order needs GHN preparation before dispatch and keeps the customer price",async({page})=>{
  await mockManagerSession(page);
  const base="/api/v1/online-orders",code="DH-LEGACY";
  const header={order_code:code,created_at:"2026-12-15T08:00:00",status:"DANG_CHUAN_BI",payment_status:"COD_CHO_THU",
    receiver_name:"Khách thử nghiệm",subtotal:150000,discount:0,shipping_fee:15000,total:165000};
  let prepared=false;
  await page.route(url=>url.pathname===base,route=>route.fulfill({json:{items:[header],total:1}}));
  await page.route("**"+base+"/"+code,route=>route.fulfill({json:{
    header,items:[],history:[],payments:[],shipments:[],
    ghn:prepared?{ready:true,environment:"staging",weight:450,length:28,width:22,height:4}:null,
    permissions:{can_manage:true,can_prepare:true},
  }}));
  await page.route("**"+base+"/"+code+"/ghn/prepare",route=>{
    expect(route.request().method()).toBe("POST");
    prepared=true;
    return route.fulfill({json:{prepared:true,carrier_fee:21800}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Đơn hàng online",exact:true}).click();
  await page.getByRole("button",{name:/DH-LEGACY/}).click();
  const dialog=page.getByRole("dialog");
  const dispatch=dialog.getByRole("button",{name:/Bàn giao vận chuyển/});
  await expect(dispatch).toBeDisabled();
  await expect(dialog.getByRole("button",{name:"Tạo vận đơn"})).toHaveCount(0);
  page.once("dialog",prompt=>prompt.accept());
  await dialog.getByRole("button",{name:"Chuẩn bị giao qua GHN"}).click();
  await expect(dispatch).toBeEnabled();
  await expect(dialog.getByText(/Kiện đã chốt/)).toContainText(/165[.,]000/);
});

test("manager edits employee contact details without managing SQL accounts", async ({ page }) => {
  await mockManagerSession(page);
  const item = { manv: "NV001", tennv: "Lê An", sdt: "0900000001" as string | null, vaitro: "Thu ngân" };
  const permissions = { can_create: false, can_manage_accounts: false, can_edit_profile: true };
  const writes: unknown[] = [];
  await page.route("**/api/v1/employees?*", route => route.fulfill({ json: { items: [item], permissions } }));
  await page.route("**/api/v1/employees/NV001", route =>
    route.fulfill({ json: { item, permissions, account: null } }));
  await page.route("**/api/v1/employees/NV001/profile", route => {
    const request = route.request();
    const changes = request.postDataJSON();
    writes.push({ method: request.method(), changes });
    if ("name" in changes) item.tennv = changes.name;
    if ("phone" in changes) item.sdt = changes.phone;
    return route.fulfill({ json: { updated: true, item } });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Nhân viên", exact: true }).click();
  const row = page.getByRole("row").filter({ hasText: "NV001" });
  await row.getByRole("button", { name: "NV001" }).click();
  const detail = page.getByRole("dialog", { name: "Chi tiết nhân viên NV001" });
  const name = detail.getByLabel("Họ tên nhân viên");
  const phone = detail.getByLabel("Số điện thoại");
  const save = detail.getByRole("button", { name: "Lưu thông tin" });
  await expect(name).toHaveValue("Lê An");
  await expect(page.getByRole("button", { name: "Thêm nhân viên" })).toHaveCount(0);
  await expect(detail.getByLabel("Vai trò SQL Server")).toHaveCount(0);
  await expect(detail.getByRole("button", { name: /Ngưng hoạt động tài khoản|Kích hoạt lại tài khoản/ })).toHaveCount(0);
  await name.fill("   ");
  await expect(save).toBeDisabled();
  await name.fill("Lê Hà");
  await phone.fill("abc");
  await save.click();
  await expect(detail.getByRole("alert")).toContainText("Số điện thoại không hợp lệ");
  await detail.getByRole("button", { name: "Hoàn tác" }).click();
  await expect(name).toHaveValue("Lê An");
  await expect(phone).toHaveValue("0900000001");
  await expect(save).toBeDisabled();
  await name.fill("  Lê Hà  ");
  await save.click();
  await expect(row).toContainText("Lê Hà");
  await expect(row).toContainText("0900000001");

  await page.setViewportSize({ width: 390, height: 844 });
  await row.getByRole("button", { name: "NV001" }).click();
  await phone.fill("");
  await save.click();
  await expect(detail).toHaveCount(0);
  await expect(row).not.toContainText("0900000001");
  await expect(row).toContainText("Thu ngân");
  expect(writes).toEqual([
    { method: "PATCH", changes: { name: "Lê Hà" } },
    { method: "PATCH", changes: { phone: null } },
  ]);
});

test("Admin can create an employee and manage that employee SQL Login", async ({ page }) => {
  await page.addInitScript(() => {
    document.cookie = "bookstore_csrf=e2e-admin-csrf; path=/; SameSite=Lax";
  });
  await page.route("**/api/v1/auth/me", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      authenticated: true,
      user: {
        username: "admin",
        employee_code: "admin",
        employee_name: "Quản trị hệ thống",
        role: "Quản trị hệ thống",
        phone: null,
      },
      permissions: ["home", "employees"],
      csrf_cookie_name: "bookstore_csrf",
    }),
  }));

  const employees = [{
    manv: "NV001", tennv: "Nhân viên hiện tại", vaitro: "Thu ngân", sdt: "0900000001",
  }];
  let employeeRole = "Nhân viên kho";
  let accountEnabled = true;
  await page.route(url => new URL(url).pathname.startsWith("/api/v1/employees"), async route => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;

    if (pathname === "/api/v1/employees" && request.method() === "GET") {
      await route.fulfill({
        status: 200, contentType: "application/json",
        body: JSON.stringify({
          items: employees,
          permissions: { can_manage_accounts: true, can_create: true },
        }),
      });
      return;
    }
    if (pathname === "/api/v1/employees/next-code" && request.method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ code: "NV002" }) });
      return;
    }
    if (pathname === "/api/v1/employees" && request.method() === "POST") {
      const payload = request.postDataJSON() as { name: string; role: string; phone: string | null };
      employeeRole = payload.role;
      employees.push({ manv: "NV002", tennv: payload.name, vaitro: employeeRole, sdt: payload.phone });
      await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ manv: "NV002" }) });
      return;
    }
    if (pathname === "/api/v1/employees/NV002" && request.method() === "GET") {
      await route.fulfill({
        status: 200, contentType: "application/json",
        body: JSON.stringify({
          item: employees[1],
          account: {
            ...employees[1],
            account_exists: true,
            account_enabled: accountEnabled,
          },
          permissions: { can_manage_accounts: true, can_edit_profile: true },
        }),
      });
      return;
    }
    if (pathname === "/api/v1/employees/NV002/role" && request.method() === "PATCH") {
      employeeRole = (request.postDataJSON() as { role: string }).role;
      employees[1].vaitro = employeeRole;
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ updated: true }) });
      return;
    }
    if (pathname === "/api/v1/employees/NV002/status" && request.method() === "PATCH") {
      accountEnabled = (request.postDataJSON() as { enabled: boolean }).enabled;
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ updated: true, enabled: accountEnabled }) });
      return;
    }
    await route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Not found" }) });
  });

  page.on("dialog", dialog => dialog.accept());
  await page.goto("/");
  await page.getByRole("button", { name: "Nhân viên", exact: true }).click();
  await page.getByRole("button", { name: "Thêm nhân viên", exact: true }).click();

  const createDialog = page.getByRole("dialog", { name: "Thêm nhân viên và tài khoản SQL" });
  await expect(createDialog.getByLabel("Mã nhân viên")).toHaveValue("NV002");
  await createDialog.getByLabel(/Họ tên nhân viên/).fill("Nhân viên kiểm thử");
  await createDialog.getByLabel(/Vai trò/).selectOption("Nhân viên kho");
  await createDialog.getByLabel(/Số điện thoại/).fill("0900000002");
  await createDialog.getByLabel(/Mật khẩu SQL Login/).fill("Test_SQL_Login_123!");
  await createDialog.getByLabel(/Xác nhận mật khẩu/).fill("Test_SQL_Login_123!");
  await expect(createDialog.getByRole("button", {name:"Hiện mật khẩu"})).toHaveCount(2);
  await createDialog.getByRole("button", { name: "Tạo nhân viên" }).click();

  await expect(page.getByText("Đã tạo nhân viên NV002 và SQL Login tương ứng.")).toBeVisible();
  await page.getByRole("button", { name: "NV002", exact: true }).click();

  const detail = page.getByRole("dialog", { name: "Chi tiết nhân viên NV002" });
  await expect(detail.getByText("Đang hoạt động")).toBeVisible();
  await expect(detail.getByLabel("Họ tên nhân viên")).toHaveValue("Nhân viên kiểm thử");
  await expect(detail.getByLabel("Số điện thoại")).toHaveValue("0900000002");
  await detail.getByLabel("Vai trò SQL Server").selectOption("Kế toán");
  await detail.getByRole("button", { name: "Cập nhật vai trò" }).click();
  await expect(page.getByText("Đã cập nhật vai trò NV002 thành Kế toán.")).toBeVisible();
  expect(employeeRole).toBe("Kế toán");

  await page.getByRole("button", { name: "NV002", exact: true }).click();
  await page.getByRole("dialog", { name: "Chi tiết nhân viên NV002" })
    .getByRole("button", { name: "Ngưng hoạt động tài khoản" }).click();
  await expect(page.getByText("Đã ngưng hoạt động tài khoản NV002.")).toBeVisible();
  expect(accountEnabled).toBe(false);
});

for (const [username, role, environment, allowed] of [
  ["QL001", "Quản lý", "staging", true],
  ["admin", "Quản trị hệ thống", "staging", true],
  ["NV002", "Nhân viên kho", "staging", false],
  ["admin", "Quản trị hệ thống", "production", false],
] as const) {
  test(`GHN manual status for ${role} in ${environment}`, async ({ page }) => {
    await mockManagerSession(page);
    await page.route("**/api/v1/auth/me", route => route.fulfill({
      json: { ...manager, user: { ...manager.user, username, role } },
    }));
    const base = "/api/v1/online-orders", code = "DH-TEST", path = base + "/" + code;
    const header = { order_code: code, created_at: "2026-12-15T08:00:00Z", status: "DANG_CHUAN_BI",
      payment_status: "COD_CHO_THU", receiver_name: "Khách thử nghiệm", subtotal: 150000,
      discount: 0, shipping_fee: 21800, total: 171800 };
    const shipment = { id: 7, carrier_name: "GHN", tracking_code: "GHN-TEST", status: "CHO_LAY_HANG",
      shipping_fee: 21800, history: [], ghn_status: "picking", manual: false, manual_steps: ["DA_LAY_HANG"] };
    await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [header], total: 1 } }));
    await page.route("**" + path, route => route.fulfill({ json: {
      header, items: [], history: [], payments: [], shipments: [shipment],
      ghn: { ready: true, environment, dispatched: true, weight: 450, length: 28, width: 22, height: 4 },
      permissions: { can_manage: role !== "Nhân viên kho", can_prepare: true, can_cancel: false },
    } }));
    const changes: string[] = [];
    await page.route("**" + path + "/ghn/**", route => {
      const request = route.request();
      expect(request.url()).toContain("/ghn/7/staging-status");
      expect(request.method()).toBe("PATCH");
      const { status } = request.postDataJSON();
      expect(request.postDataJSON()).toEqual({ previous_status: shipment.status, status });
      changes.push(status);
      shipment.manual = true;
      shipment.status = status;
      shipment.manual_steps = status === "DA_LAY_HANG" ? ["DANG_LUU_KHO", "DANG_GIAO", "GIAO_THAT_BAI"] :
        status === "DANG_GIAO" ? ["GIAO_THANH_CONG", "GIAO_THAT_BAI"] : [];
      header.status = status === "GIAO_THANH_CONG" ? "DA_GIAO" : "DANG_GIAO";
      return route.fulfill({ json: { updated: true, status, order_status: header.status } });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
    await page.getByRole("button", { name: /DH-TEST/ }).click();
    const dialog = page.getByRole("dialog");
    const start = dialog.getByRole("button", { name: "Chuyển trạng thái", exact: true });
    const sync = dialog.getByRole("button", { name: "Đồng bộ GHN" });
    await expect(sync).toBeVisible();
    if (!allowed) {
      await expect(start).toHaveCount(0);
      return;
    }
    const select = dialog.getByLabel("Trạng thái vận đơn tiếp theo");
    const confirm = dialog.getByRole("button", { name: "Xác nhận chuyển" });
    await start.click();
    await expect(select.locator("option")).toHaveText(["Đã lấy hàng"]);
    await expect(dialog.getByText(/BookHub sẽ dừng đồng bộ GHN/)).toBeVisible();
    await dialog.getByRole("button", { name: "Quay lại" }).click();
    expect(changes).toEqual([]);
    await start.click();
    await confirm.click();
    await expect(dialog.getByText(/Đã dừng đồng bộ GHN/)).toBeVisible();
    await expect(sync).toHaveCount(0);
    await expect(dialog.getByText("Đang đến lấy hàng")).toHaveCount(0);
    await start.click();
    await select.selectOption("DANG_GIAO");
    await confirm.click();
    await expect(dialog.getByRole("status")).toContainText("Đang giao");
    await start.click();
    await expect(dialog.getByText(/xác nhận thu COD riêng/)).toBeVisible();
    await confirm.click();
    await expect(dialog.getByRole("button", { name: "Xác nhận đã thu COD" })).toBeVisible();
    await expect(start).toHaveCount(0);
    expect(changes).toEqual(["DA_LAY_HANG", "DANG_GIAO", "GIAO_THANH_CONG"]);
  });
}

test("order history distinguishes pickup, storage and delivery even when the order stays in transit", async ({ page }) => {
  await mockManagerSession(page);
  const base = "/api/v1/online-orders", code = "DH-HISTORY";
  const header = { order_code: code, created_at: "2026-12-18T06:45:14Z", status: "DANG_GIAO",
    payment_status: "COD_CHO_THU", receiver_name: "Khách thử nghiệm", subtotal: 150000,
    discount: 0, shipping_fee: 21800, total: 171800 };
  const event = { from_status: "DANG_GIAO", to_status: "DANG_GIAO", source: "NHAN_VIEN", updated_by: "admin" };
  const history = [
    { ...event, updated_at: "2026-12-18T06:49:29Z", note: "Chuyển thủ công · Đang giao" },
    { ...event, updated_at: "2026-12-18T06:49:22Z", note: "Chuyển thủ công · Đang lưu kho" },
    { ...event, from_status: "DANG_CHUAN_BI", updated_at: "2026-12-18T06:48:58Z", note: "Chuyển thủ công · Đã lấy hàng" },
    { ...event, from_status: "DA_XAC_NHAN", to_status: "DANG_CHUAN_BI", updated_at: "2026-12-18T06:46:59Z", note: "Đã đóng gói" },
  ];
  await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [header], total: 1 } }));
  await page.route("**" + base + "/" + code, route => route.fulfill({ json: {
    header, items: [], history, payments: [], shipments: [{ id: 7, carrier_name: "GHN", tracking_code: "GHN-TEST",
      status: "DANG_GIAO", shipping_fee: 21800, history: [], ghn_status: "ready_to_pick", manual: true }],
    ghn: { ready: true, environment: "staging", dispatched: true, weight: 450, length: 28, width: 22, height: 4 },
    permissions: { can_manage: true, can_prepare: true, can_cancel: false },
  } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  await page.getByRole("button", { name: /DH-HISTORY/ }).click();
  const dialog = page.getByRole("dialog");
  const rows = dialog.locator(".online-orders-history");
  await expect(rows.locator("b")).toHaveText(["Đang giao", "Đang lưu kho", "Đã lấy hàng thành công", "Đang chuẩn bị"]);
  await expect(rows.nth(2)).toContainText("13:48:58 18/12/2026 · admin");
  await expect(rows.nth(2).locator("span")).toHaveText("Chuyển thủ công");
  await expect(rows.last()).toContainText("Đã đóng gói");
  await expect(dialog.locator(".online-orders-info").getByText("Đang giao", { exact: true })).toBeVisible();
});

test("GHN shipments use the provider actions instead of the manual shipping form",async({page})=>{
  await mockManagerSession(page);
  const base="/api/v1/online-orders", code="DH-GHN";
  const header={order_code:code,created_at:"2026-12-15T08:00:00",status:"DANG_GIAO",payment_status:"COD_CHO_THU",
    receiver_name:"Khách thử nghiệm",subtotal:150000,discount:0,shipping_fee:21800,total:171800};
  const actions:string[]=[];
  const shipment={id:1,carrier_name:"GHN",tracking_code:"GHN-CI",status:"CHO_LAY_HANG",
    shipping_fee:21800,history:[],ghn_status:"ready_to_pick",ghn_actions:[] as string[]};
  await page.route(url=>url.pathname===base,route=>route.fulfill({json:{items:[header],total:1}}));
  await page.route("**"+base+"/"+code,route=>route.fulfill({json:{
    header,items:[],history:[],payments:[],shipments:actions.includes("?previous_shipment_id=0")?[shipment]:[],
    ghn:{ready:true,environment:"staging",weight:450,length:28,width:22,height:4},
    permissions:{can_manage:true,can_prepare:true,can_cancel:header.status!=="DA_HUY"},
  }}));
  await page.route("**"+base+"/"+code+"/ghn**",route=>{
    expect(route.request().method()).toBe("POST");
    const path=route.request().url().split("/ghn")[1];
    actions.push(path);
    if(path.startsWith("/preview?")){
      if(actions.length===1) return route.fulfill({status:503,json:{detail:"GHN không lấy được thông tin kho khi xem trước vận đơn."}});
      return route.fulfill({json:{carrier_fee:22500}});
    }
    return route.fulfill({json:{ghn_status:shipment.ghn_status}});
  });
  const reason="Sách đã hết hàng.";
  await page.route("**"+base+"/"+code+"/cancel",route=>{
    expect(route.request().method()).toBe("POST");
    expect(route.request().postDataJSON()).toEqual({reason,shipment_id:1});
    actions.push("order-cancel");
    shipment.ghn_status="cancel";
    shipment.status="DA_HOAN_VE";
    Object.assign(header,{status:"DA_HUY",payment_status:"THAT_BAI",cancellation_reason:reason,awaiting_restock:true});
    return route.fulfill({json:{status:"DA_HUY"}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Đơn hàng online",exact:true}).click();
  await page.getByRole("button",{name:/DH-GHN/}).click();
  const dialog=page.getByRole("dialog");
  await expect(dialog.getByText(/Kiện đã chốt/)).toContainText(/171[.,]800/);
  await expect(dialog.getByLabel("Mã vận đơn nội bộ")).toHaveCount(0);
  const preview=dialog.getByRole("button",{name:"Xem trước vận đơn GHN"});
  await preview.click();
  await expect(dialog.getByRole("alert")).toContainText("GHN không lấy được thông tin kho");
  await preview.click();
  await expect(dialog.getByRole("status")).toContainText(/22[.,]500.*Chưa tạo vận đơn/);
  await expect(dialog.getByText(/Kiện đã chốt/)).toContainText(/171[.,]800/);
  await expect(dialog.getByText("Chưa tạo vận đơn cho đơn hàng này.")).toBeVisible();
  expect(actions).toEqual(["/preview?previous_shipment_id=0","/preview?previous_shipment_id=0"]);
  await dialog.getByRole("button",{name:"Tạo vận đơn GHN"}).click();
  await expect(dialog.getByText("Mã vận đơn GHN: GHN-CI")).toBeVisible();
  await expect(dialog.getByRole("button",{name:"Sửa thông tin vận đơn"})).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:"Đã lấy hàng"})).toHaveCount(0);
  await dialog.getByRole("button",{name:"Đồng bộ GHN"}).click();
  await expect(dialog.getByRole("button",{name:"Hủy vận đơn GHN"})).toHaveCount(0);
  const cancel=dialog.getByRole("button",{name:"Hủy đơn hàng",exact:true});
  await cancel.click();
  const submit=dialog.getByRole("button",{name:"Xác nhận hủy đơn"});
  const field=dialog.getByLabel("Lý do hủy đơn hàng");
  await field.fill("   ");
  await expect(submit).toBeDisabled();
  await dialog.getByRole("button",{name:"Quay lại"}).click();
  await cancel.click();
  await expect(field).toHaveValue("");
  await field.fill("  "+reason+"  ");
  await submit.click();
  await expect(dialog.getByText(reason,{exact:true})).toBeVisible();
  await expect(dialog.getByText("Đã hủy vận đơn",{exact:true})).toBeVisible();
  await expect(cancel).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:/Giao lại|Tạo vận đơn GHN/i})).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:"Kiểm nhận và nhập lại kho"})).toBeVisible();
  expect(actions.slice(2)).toEqual(["?previous_shipment_id=0","/1/sync","order-cancel"]);

  // Inspection is recorded in the cancelled order, independently of the overview.
  await page.route("**"+base+"/"+code+"/reconcile",route=>{
    expect(route.request().postDataJSON()).toEqual({action:"restock",reference:"BB-001"});
    Object.assign(header,{awaiting_restock:false});
    return route.fulfill({json:{updated:true,order_code:code,status:"DA_HUY"}});
  });
  page.once("dialog",prompt=>prompt.accept("BB-001"));
  const restock = dialog.getByRole("button",{name:"Kiểm nhận và nhập lại kho"});
  await restock.click();
  await expect(dialog.getByRole("status")).toContainText("Đã ghi nhận đối soát.");
  await expect(restock).toHaveCount(0);
});

for (const accepted of [null, true]) {
  test(`GHN cancellation with ${accepted ? "acknowledged" : "unknown"} POST waits for confirmation`, async ({ page }) => {
    await mockManagerSession(page);
    const code = "DH-PENDING", base = "/api/v1/online-orders", path = base + "/" + code;
    const reason = "Sách bị hỏng khi đóng gói.";
    const header = { order_code: code, created_at: "2026-12-15T08:00:00", status: "DANG_CHUAN_BI",
      payment_status: "COD_CHO_THU", receiver_name: "Khách thử nghiệm", subtotal: 150000, discount: 0,
      shipping_fee: 21800, total: 171800, cancellation_pending: false };
    const shipment = { id: 1, carrier_name: "GHN", tracking_code: "GHN1", status: "CHO_LAY_HANG",
      shipping_fee: 21800, history: [], ghn_status: "ready_to_pick", ghn_actions: [] };
    let requests = 0;
    await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [header], total: 1 } }));
    await page.route("**" + path, route => route.fulfill({ json: {
      header, items: [], history: [], payments: [], shipments: [shipment],
      ghn: { ready: true, environment: "staging", dispatched: true, weight: 450, length: 28, width: 22, height: 4 },
      permissions: { can_manage: true, can_prepare: true, can_cancel: requests === 0 },
    } }));
    await page.route("**" + path + "/cancel", route => {
      requests++;
      expect(route.request().postDataJSON()).toEqual({ reason, shipment_id: 1 });
      Object.assign(header, { cancellation_pending: true, cancellation_reason: reason,
        cancellation_requested_at: "2026-12-15T09:00:00Z" });
      return route.fulfill({ json: { status: header.status, accepted, pending_sync: true } });
    });
    await page.route("**" + path + "/ghn/1/sync", route => {
      Object.assign(header, { status: "DA_HUY", payment_status: "THAT_BAI", cancellation_pending: false,
        cancellation_requested_at: null, awaiting_restock: true });
      Object.assign(shipment, { status: "DA_HOAN_VE", ghn_status: "cancel" });
      return route.fulfill({ json: { updated: true, ghn_status: "cancel" } });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
    const open = page.getByRole("button", { name: /DH-PENDING/ });
    await open.click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("button", { name: "Hủy đơn hàng", exact: true }).click();
    await dialog.getByLabel("Lý do hủy đơn hàng").fill(reason);
    await dialog.getByRole("button", { name: "Xác nhận hủy đơn" }).click();
    await expect(dialog.getByRole("status")).toContainText(accepted ? "GHN đã nhận yêu cầu" : "Chưa rõ GHN đã nhận");
    await dialog.getByRole("button", { name: "Đóng chi tiết đơn hàng" }).click();
    await open.click();
    await expect(dialog.getByText("Đang chờ GHN xác nhận hủy đơn")).toBeVisible();
    await expect(dialog.getByText(/Ghi nhận lúc/)).toBeVisible();
    await expect(dialog.getByText(/liên hệ GHN với mã vận đơn/)).toBeVisible();
    await expect(dialog.getByText(reason, { exact: true })).toBeVisible();
    await expect(dialog.getByRole("button", { name: /In nhãn A5|Hủy đơn hàng|Kiểm nhận và nhập lại kho/ })).toHaveCount(0);
    await dialog.getByRole("button", { name: "Đồng bộ GHN" }).click();
    await expect(dialog.getByText("Đã hủy vận đơn", { exact: true })).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Kiểm nhận và nhập lại kho" })).toBeVisible();
    await expect(dialog.getByText("Đang chờ GHN xác nhận hủy đơn")).toHaveCount(0);
    expect(requests).toBe(1);
  });
}

test("staff can recover a missing GHN code without issuing stock or requesting another pickup", async ({ page }) => {
  await mockManagerSession(page);
  const base = "/api/v1/online-orders", code = "DH-RECOVER", path = base + "/" + code;
  const header = { order_code: code, created_at: "2026-12-15T08:00:00", status: "DANG_CHUAN_BI",
    payment_status: "COD_CHO_THU", receiver_name: "Khách thử nghiệm", subtotal: 150000, discount: 0,
    shipping_fee: 21800, total: 171800 };
  const shipment = { id: 12, tracking_code: "GHN-EXISTING", carrier_name: "GHN", status: "DA_LAY_HANG",
    ghn_status: "picked", shipping_fee: 22500, history: [], ghn_actions: [] };
  const actions: string[] = [];
  await page.route(url => url.pathname === base, route => route.fulfill({ json: {
    items: [header], total: 1,
  } }));
  await page.route("**" + path, route => route.fulfill({ json: {
    header, items: [], payments: [], shipments: header.status === "DANG_GIAO" ? [shipment] : [],
    history: header.status === "DANG_GIAO" ? [{
      from_status: "DANG_CHUAN_BI", to_status: "DANG_GIAO", source: "HE_THONG", updated_by: null,
      updated_at: "2026-12-15T08:15:00Z", note: "GHN · Đã lấy hàng",
    }] : [],
    ghn: { ready: true, dispatched: true, environment: "staging", weight: 450, length: 28, width: 22, height: 4 },
    permissions: { can_manage: true, can_prepare: true, can_cancel: false },
  } }));
  await page.route("**" + path + "/**", route => {
    actions.push(route.request().url().split(path)[1]);
    if (actions.length === 1) return route.fulfill({ status: 502, json: { detail: "Tra cứu GHN tạm gián đoạn." } });
    header.status = "DANG_GIAO";
    return route.fulfill({ json: { shipment_id: 12, tracking_code: shipment.tracking_code, shipping_fee: 22500 } });
  });
  await page.goto("/");
  await expect(page.getByText("Không có đơn cần xác nhận.")).toBeVisible();
  await expect(page.getByText(code)).toHaveCount(0);
  await page.getByRole("button", {name: "Đơn hàng online", exact: true}).click();
  await page.getByRole("combobox", {name: "Việc cần xử lý"}).selectOption("missing");
  await page.getByRole("button", {name: /DH-RECOVER/}).click();
  const dialog = page.getByRole("dialog");
  const recover = dialog.getByRole("button", { name: "Kiểm tra mã GHN" });
  await expect(dialog.getByText(/Đã xuất kho, chưa lưu được mã/)).toBeVisible();
  await expect(dialog.getByRole("button", { name: /Chuẩn bị hàng|Hủy đơn hàng|In nhãn/ })).toHaveCount(0);
  await recover.click();
  await expect(dialog.getByRole("alert")).toContainText("Tra cứu GHN tạm gián đoạn");
  await recover.click();
  await expect(dialog.getByText("Mã vận đơn GHN: GHN-EXISTING")).toBeVisible();
  await expect(dialog.locator(".online-shipment-status")).toHaveText("Đã lấy hàng");
  await expect(dialog.locator(".online-orders-history b")).toHaveText("Đã lấy hàng thành công");
  await expect(dialog.locator(".online-orders-history span")).toHaveText("GHN");
  await expect(page.getByRole("region", {name: "Đơn cần xử lý"})).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: /Kiểm tra mã GHN|Tạo vận đơn|In nhãn|Hủy đơn hàng/ })).toHaveCount(0);
  expect(actions).toEqual(["/ghn/recover", "/ghn/recover"]);
});

test("completing a delivered order leaves COD for separate manager reconciliation", async ({ page }) => {
  await mockManagerSession(page);
  const base = "/api/v1/online-orders", code = "DH-COD", path = base + "/" + code;
  const header = { order_code: code, created_at: "2026-12-15T08:00:00", status: "DA_HOAN_TAT",
    payment_status: "COD_CHO_THU", receiver_name: "Khách thử nghiệm", subtotal: 150000, discount: 0,
    shipping_fee: 21800, total: 171800 };
  let collected = 0;
  await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [header], total: 1 } }));
  await page.route("**" + path, route => route.fulfill({ json: {
    header, items: [], history: [], payments: [{ method: "COD", amount: header.total, id: 1,
      status: collected ? "THANH_CONG" : "CHO_THANH_TOAN" }],
    shipments: [{ id: 1, carrier_name: "GHN", tracking_code: "GHN-COD", status: "GIAO_THANH_CONG",
      ghn_status: "delivered", shipping_fee: 22500, history: [] }],
    ghn: { ready: true, dispatched: true, environment: "staging", weight: 450, length: 28, width: 22, height: 4 },
    permissions: { can_manage: true, can_prepare: true, can_cancel: false },
  } }));
  await page.route("**" + path + "/cod-collected", route => {
    collected++;
    header.payment_status = "COD_DA_THU";
    return route.fulfill({ json: { updated: true, payment_status: header.payment_status } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  await page.getByRole("button", { name: /DH-COD/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Chờ thu COD", { exact: true })).toBeVisible();
  const confirm = dialog.getByRole("button", { name: "Xác nhận đã thu COD" });
  await confirm.click();
  await expect(dialog.getByText("Đã thu COD", { exact: true })).toBeVisible();
  await expect(dialog.getByText("Hoàn tất", { exact: true })).toBeVisible();
  await expect(dialog.getByText(/Kiện đã chốt/)).toContainText(/Thu hộ 171[.,]800/);
  await expect(dialog.getByText(/Cước GHN cao hơn phí khách trả 700/)).toBeVisible();
  await expect(confirm).toHaveCount(0);
  expect(collected).toBe(1);
});

test("GHN issues the label on preparation and only allows confirmed requests to the carrier",async({page})=>{
  await mockManagerSession(page);
  const base="/api/v1/online-orders",code="DH-AUTO";
  const header={order_code:code,created_at:"2026-12-15T08:00:00",status:"DA_XAC_NHAN",payment_status:"COD_CHO_THU",
    receiver_name:"Khách thử nghiệm",subtotal:150000,discount:0,shipping_fee:21800,total:171800};
  const shipment={id:42,carrier_name:"GHN",tracking_code:"GHN-AUTO",status:"CHO_LAY_HANG",
    shipping_fee:21800,history:[],ghn_status:"ready_to_pick",ghn_actions:[] as string[]};
  let prepares=0;
  const actions:string[]=[];
  await page.route(url=>url.pathname===base,route=>route.fulfill({json:{items:[header],total:1}}));
  await page.route("**"+base+"/"+code,route=>route.fulfill({json:{
    header,items:[],history:[],payments:[],shipments:prepares?[shipment]:[],
    ghn:{ready:true,dispatched:!!prepares,environment:"staging",weight:450,length:28,width:22,height:4},
    permissions:{can_manage:true,can_prepare:true},
  }}));
  await page.route("**"+base+"/"+code+"/status",route=>{
    expect(route.request().postDataJSON()).toEqual({status:"DANG_CHUAN_BI"});
    prepares++;
    header.status="DANG_CHUAN_BI";
    return route.fulfill({json:{status:header.status,shipment}});
  });
  const labelURL = "https://dev-online-gateway.ghn.vn/a5/public-api/printA5?token=test";
  await page.context().route(labelURL,r=>r.fulfill({contentType:"text/html",body:"Nhãn GHN mẫu"}));
  await page.route("**"+base+"/"+code+"/ghn/42/*",route=>{
    const action=route.request().url().split("/").pop()!;
    if(action==="label")return route.fulfill({json:{url:labelURL}});
    actions.push(action);
    if(action==="sync"){
      shipment.ghn_status="waiting_to_return";shipment.status="GIAO_THAT_BAI";
      shipment.ghn_actions=["return"];
      header.status="DANG_GIAO";
    }
    if(action==="return"){
      shipment.ghn_status="return";shipment.ghn_actions=[];
    }
    return route.fulfill({json:{updated:true,ghn_status:shipment.ghn_status}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Đơn hàng online",exact:true}).click();
  await page.getByRole("button",{name:/DH-AUTO/}).click();
  const dialog=page.getByRole("dialog");
  await dialog.getByRole("button",{name:"Chuẩn bị hàng",exact:true}).click();
  await expect(dialog.getByText("Mã vận đơn GHN: GHN-AUTO")).toBeVisible();
  await expect(dialog.getByRole("button",{name:"Tạo vận đơn GHN"})).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:"Bàn giao vận chuyển"})).toHaveCount(0);
  const popup=page.waitForEvent("popup");
  await dialog.getByRole("button",{name:"In nhãn A5"}).click();
  const label=await popup;
  await expect(label).toHaveURL(labelURL);
  await label.close();
  await expect(dialog.getByText(/Mô phỏng giao hàng/)).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:"Đã lấy hàng"})).toHaveCount(0);
  const again=dialog.getByRole("button",{name:"Yêu cầu GHN giao lại"});
  const sendBack=dialog.getByRole("button",{name:"Yêu cầu GHN trả hàng"});
  await expect(again).toHaveCount(0);
  await dialog.getByRole("button",{name:"Đồng bộ GHN"}).click();
  await expect(sendBack).toBeVisible();
  await expect(dialog.getByText(/Nếu khách từ chối nhận/)).toBeVisible();
  await expect(again).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:/Hủy vận đơn GHN|Hủy đơn hàng/})).toHaveCount(0);
  await expect(dialog.locator(".online-shipment-status")).toHaveText("Chờ trả hàng");
  page.once("dialog",prompt=>prompt.accept());
  await sendBack.click();
  await expect(dialog.locator(".online-shipment-status")).toHaveText("Đã yêu cầu trả hàng");
  await expect(sendBack).toHaveCount(0);
  await expect(dialog.getByText(/GHN đang hoàn kiện/)).toBeVisible();
  expect(prepares).toBe(1);
  expect(actions).toEqual(["sync","return"]);
});

function pagination(page: import("@playwright/test").Page, position:"top"|"bottom") {
  return page.getByRole("navigation", {name:position === "top" ? "Phân trang đầu danh sách" : "Phân trang cuối danh sách"});
}

test("managers filter pending work across pages, search and order statuses", async ({ page }) => {
  await mockManagerSession(page);
  await page.clock.setFixedTime(new Date("2026-12-15T10:17:00Z"));
  const base = "/api/v1/online-orders";
  const row = {
    created_at: "2026-12-15T09:00:00Z", status: "DANG_CHUAN_BI", payment_status: "COD_CHO_THU",
    receiver_name: "Khách thử nghiệm", total: 171800, carrier_name: "GHN", tracking_code: "GHN-CI",
  };
  await page.route(url => url.pathname === base, route => {
    const query = new URL(route.request().url()).searchParams;
    const queue = query.get("queue");
    const offset = query.get("offset");
    const order = {
      ...row, order_code: ["DH", queue ?? "all", offset, query.get("keyword"), query.get("status")].filter(Boolean).join("-"),
      waiting_since: queue ? "2026-12-15T10:00:00Z" : null,
      ghn_synced_at: queue === "cancel" ? "2026-12-15T10:15:00Z" : null,
    };
    if (queue !== "cancel") Object.assign(order, { status: "DA_HUY", payment_status: "CHO_HOAN_TIEN" });
    return route.fulfill({ json: { items: [order], total: queue === "cancel" ? 31 : 1 } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  const queue = page.getByRole("combobox", { name: "Việc cần xử lý" });
  const status = page.getByRole("combobox", { name: "Trạng thái đơn hàng" });
  await queue.selectOption({ label: "Chờ GHN xác nhận hủy" });
  const pending = page.getByRole("button", { name: /DH-cancel-0/ });
  await expect(pending).toContainText("Đã chờ 17 phút");
  await expect(pending).toContainText("Đồng bộ GHN gần nhất lúc");
  await pagination(page,"bottom").getByRole("button", { name: "Trang sau", exact: true }).click();
  await expect(pagination(page,"top")).toContainText("Trang 2/2");
  await expect(page.getByText("DH-cancel-30")).toBeVisible();
  await queue.selectOption({ label: "Chờ kiểm nhận và nhập lại" });
  await expect(page.getByText("DH-restock-0")).toBeVisible();
  await expect(page.getByText("Chưa ghi nhận lần đồng bộ GHN")).toBeVisible();
  await status.selectOption("DA_HUY");
  await page.getByPlaceholder(/Tìm mã đơn/).fill("  sach  ");
  await queue.selectOption({ label: "Chờ hoàn tiền" });
  await expect(page.getByText("DH-refund-0-sach-DA_HUY")).toBeVisible();
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(queue).toBeInViewport();
    await expect(page.getByRole("button", { name: "Làm mới", exact: true })).toBeInViewport({ ratio: 1 });
    expect(await page.locator(".online-orders-page").evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  await page.getByRole("button", { name: "Xóa bộ lọc" }).click();
  await expect(page.getByText("DH-all-0")).toBeVisible();
  await expect(page.locator(".order-wait")).toHaveCount(0);
});

test("warehouse users cannot select manager work queues", async ({ page }) => {
  await page.route("**/api/v1/overview/orders", route => route.fulfill({ json: { counts: {}, unpaid: 0 } }));
  await page.route("**/api/v1/auth/me", route => route.fulfill({ json: {
    ...manager, user: { ...manager.user, username: "KHO", role: "Nhân viên kho" }, permissions: ["home", "online_orders", "chat"],
  } }));
  await page.route(url => url.pathname === "/api/v1/online-orders", route =>
    route.fulfill({ json: { items: [], total: 0 } }));
  await page.goto("/");
  await expect(page.getByRole("button", {name: /đơn hàng chờ xác nhận/})).toContainText("0");
  await expect(page.getByRole("region", {name: "Đơn cần xử lý"})).toHaveCount(0);
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Trạng thái đơn hàng" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Việc cần xử lý" })).toHaveCount(0);
});

test("explicit GHN refusal leaves the order open and shows guidance after reopening", async ({ page }) => {
  await mockManagerSession(page);
  const base = "/api/v1/online-orders", code = "DH-REFUSED", path = base + "/" + code;
  const header = { order_code: code, created_at: "2026-12-15T09:00:00Z", status: "DANG_CHUAN_BI",
    payment_status: "COD_CHO_THU", receiver_name: "Khách thử nghiệm", subtotal: 150000, discount: 0,
    shipping_fee: 21800, total: 171800 };
  const shipment = { id: 1, carrier_name: "GHN", tracking_code: "GHN1", status: "CHO_LAY_HANG",
    shipping_fee: 21800, history: [], ghn_status: "ready_to_pick", ghn_actions: [] };
  let requests = 0;
  await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [header], total: 1 } }));
  await page.route("**" + path, route => route.fulfill({ json: {
    header, items: [], history: [], payments: [], shipments: [shipment],
    ghn: { ready: true, environment: "staging", dispatched: true, weight: 450, length: 28, width: 22, height: 4 },
    permissions: { can_manage: true, can_prepare: true, can_cancel: true },
  } }));
  await page.route("**" + path + "/cancel", route => {
    requests++;
    Object.assign(header, { cancellation_refused_at: "2026-12-15T10:00:00Z" });
    return route.fulfill({ status: 409, json: { detail: "GHN chưa chấp nhận yêu cầu hủy vận đơn." } });
  });
  await page.route("**" + path + "/ghn/1/sync", route => {
    Object.assign(shipment, { ghn_synced_at: "2026-12-15T10:02:00Z" });
    return route.fulfill({ json: { updated: false, ghn_status: "ready_to_pick" } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  const open = page.getByRole("button", { name: /DH-REFUSED/ });
  await open.click();
  const dialog = page.getByRole("dialog");
  const cancel = dialog.getByRole("button", { name: "Hủy đơn hàng", exact: true });
  await cancel.click();
  await dialog.getByLabel("Lý do hủy đơn hàng").fill("Sách bị hỏng.");
  await dialog.getByRole("button", { name: "Xác nhận hủy đơn" }).click();
  await expect(dialog.getByText(/GHN đã từ chối yêu cầu hủy lúc/)).toBeVisible();
  await dialog.getByRole("button", { name: "Đóng chi tiết đơn hàng" }).click();
  await open.click();
  await expect(dialog.getByText(/kiểm tra nguyên nhân với GHN/)).toBeVisible();
  await expect(dialog.getByText("Sách bị hỏng.")).toHaveCount(0);
  await dialog.getByRole("button", { name: "Đồng bộ GHN" }).click();
  await expect(dialog.getByText(/Đồng bộ GHN gần nhất lúc/)).toBeVisible();
  await expect(cancel).toBeEnabled();
  expect(requests).toBe(1);
});

test("overview separates sellable stock and opens the selected order or product filter", async ({ page }) => {
  await mockManagerSession(page);
  await mockProductNavigation(page);
  let count = 7;
  await page.route("**/api/v1/overview/orders", route => route.fulfill({ json: {
    counts: { CHO_XAC_NHAN: count, DA_XAC_NHAN: 3, DANG_GIAO: 12 }, unpaid: 2,
    work: { group: "confirm", confirm: count - 2, ongoing: 15, items: [
      { order_code: "DH01234567890123456789", created_at: "2026-12-14T10:00:00Z", status: "CHO_XAC_NHAN" },
    ] },
  } }));
  await page.route("**/api/v1/overview/stock?*", route => {
    const query = new URL(route.request().url()).searchParams;
    const out = query.get("group") === "out";
    const code = out ? "SP008" : query.get("offset") === "5" ? "SP006" : "SP001";
    return route.fulfill({ json: {
      items: [{code, name: "Sách kiểm thử", on_hand: 8, available: out ? 0 : 4, unit: "Cuốn"}],
      low: 7, out: 1, threshold: 5,
    } });
  });
  await page.route(url => url.pathname === "/api/v1/online-orders", route =>
    route.fulfill({ json: { items: [], total: 0, alerts: [{kind:"refund", count:2, order_code:"DH001"}] } }));
  await page.goto("/");
  const pending = page.getByRole("button", { name: /đơn hàng chờ xác nhận/ });
  await expect(pending).toContainText("7");
  const bar = page.getByRole("region", {name:"Cảnh báo quan trọng"});
  await expect(bar.getByRole("button")).toHaveCount(7);
  await expect(bar.getByRole("button", {name:"3 đơn hàng cần chuẩn bị"})).toBeVisible();
  await expect(bar.getByRole("button", {name:"12 đơn hàng đang giao"})).toBeVisible();
  await expect(pending).toHaveAccessibleDescription("2 đơn còn chờ thanh toán");
  await expect(page.getByRole("region",{name:"Đơn cần xử lý"})).toContainText("Còn 2 đơn chờ thanh toán VNPAY.");
  await expect(page.locator(".overview-heading")).toContainText("7 đơn hàng chờ xác nhận");
  await expect(page.locator(".overview-stages")).toHaveCount(0);
  count = 8;
  await page.getByRole("button", {name:"Làm mới"}).click();
  await expect(pending).toContainText("8");
  const list = page.waitForRequest(r => r.url().includes("online-orders?") && r.url().includes("status=CHO_XAC_NHAN"));
  await pending.click();
  expect(new URL((await list).url()).searchParams.get("from_overview")).toBe("true");
  await expect(page.getByRole("combobox", { name: "Trạng thái đơn hàng" })).toHaveValue("CHO_XAC_NHAN");
  await expect(page.getByRole("region", { name: "Đơn cần xử lý" })).toHaveCount(0);
  const reset = page.waitForRequest(r => r.url().includes("online-orders?") && !r.url().includes("from_overview"));
  await page.getByRole("button", { name: "Xóa bộ lọc" }).click();
  await reset;
  await page.getByRole("button", { name: "Tổng quan", exact: true }).last().click();
  await page.setViewportSize({ width: 375, height: 810 });
  await expect(page.getByRole("button", {name: /SP001/})).toContainText("4");
  await page.getByRole("button", {name: "Trang tồn kho sau"}).click();
  await expect(page.getByText(/SP006/)).toBeVisible();
  await expect(page.getByRole("group",{name:"Cảnh báo tồn kho"})).toContainText("7 sản phẩm sắp hết hàng");
  await page.getByRole("group", {name:"Cảnh báo tồn kho"}).getByRole("button", {name:"1 sản phẩm hết hàng"}).click();
  await expect(page.getByRole("region", { name:"Cảnh báo và gợi ý nhập hàng" })).toBeFocused();
  await expect(page.getByRole("region", { name:"Tồn kho cần bổ sung" })).toHaveCount(0);
  await expect(page.locator(".stock-panel").getByRole("button", { name:"1 sản phẩm hết hàng" })).toHaveAttribute("aria-pressed","true");
  await expect(page.getByText(/SP008/)).toBeVisible();
  expect(await page.locator(".overview").evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await page.getByRole("button", {name: /SP008/}).click();
  await expect(page.getByPlaceholder(/Tìm theo mã, mã vạch/)).toHaveValue("SP008");
});

test("a stock error does not block order counts or masquerade as zero stock", async ({ page }) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/overview/stock?*", route =>
    route.fulfill({ status: 503, json: { detail: "Không thể tổng hợp tồn kho." } }));
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Không thể tổng hợp tồn kho.");
  await expect(page.getByRole("button", { name: /đơn hàng chờ xác nhận/ })).toContainText("0");
  const bar = page.getByRole("region", {name:"Cảnh báo quan trọng"});
  await expect(bar.getByRole("button", { name: /sắp hết hàng/ })).toHaveCount(0);
  await expect(bar.getByRole("button", { name: /nguy cơ hết hàng/ })).toBeVisible();
});

test("overview separates new orders from unfinished deliveries until receipt is confirmed", async ({ page }) => {
  await mockManagerSession(page);
  const created_at = "2026-12-14T10:00:00Z";
  let delivered = true;
  await page.route(url => url.pathname === "/api/v1/overview/orders", route => {
    const query = new URL(route.request().url()).searchParams;
    const group = query.get("group") || "confirm";
    const offset = Number(query.get("offset"));
    const ongoing = ["DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO", "DANG_GIAO", "DANG_GIAO"];
    if (delivered) ongoing.push("DA_GIAO");
    const items = group === "confirm" ? [{ status: "CHO_XAC_NHAN", order_code: "DH-MOI", created_at }]
      : ongoing.map((status, i) => ({ status, order_code: "DH" + String(i).repeat(20), created_at })).slice(offset, offset + 5);
    return route.fulfill({ json: {
      counts: { CHO_XAC_NHAN: 2, DA_XAC_NHAN: 1, DANG_CHUAN_BI: 1, DANG_GIAO: 3, DA_GIAO: Number(delivered) },
      unpaid: 1, work: { group, confirm: 1, ongoing: ongoing.length, items },
    } });
  });
  const header = {order_code: "DH-MOI", created_at, status: "CHO_XAC_NHAN",
    payment_status: "COD_CHO_THU", receiver_name: "Khách thử", subtotal: 100000, total: 100000};
  await page.route(url => url.pathname === "/api/v1/online-orders", route => {
    expect(new URL(route.request().url()).searchParams.get("keyword")).toBe(header.order_code);
    return route.fulfill({json: {items: [header], total: 1}});
  });
  await page.route("**/api/v1/online-orders/DH-MOI", route => route.fulfill({json: {
    header, items: [], history: [], payments: [], shipments: [],
    permissions: {can_manage: true, can_prepare: true, can_cancel: true},
  }}));
  await page.setViewportSize({width: 360, height: 800});
  await page.goto("/");
  const panel = page.getByRole("region", { name: "Đơn cần xử lý" });
  await expect(panel.getByRole("button", {name: "Chờ xác nhận 1"})).toHaveAttribute("aria-pressed", "true");
  await expect(panel.getByText("DH-MOI")).toBeVisible();
  await expect(panel).not.toContainText(/GHN|hoàn tiền|nhập lại|đối soát|thiếu mã vận đơn/);
  await panel.getByRole("button", { name: "Chưa hoàn tất 6" }).click();
  await expect(panel.getByText("Cần chuẩn bị", {exact:true})).toBeVisible();
  await expect(panel.getByText("Đang chuẩn bị")).toBeVisible();
  await expect(panel.getByText("Đang giao", {exact:true})).toHaveCount(3);
  await expect(panel.getByText("DH-MOI")).toHaveCount(0);
  await panel.getByRole("button", {name: "Trang đơn sau"}).click();
  await expect(panel.getByText("Đã giao, chờ khách xác nhận")).toBeVisible();
  expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  delivered = false;
  await page.getByRole("button", {name: "Làm mới"}).click();
  await expect(panel.getByText("Đang chuẩn bị")).toBeVisible();
  await expect(panel.getByText("Đã giao, chờ khách xác nhận")).toHaveCount(0);
  await expect(panel.getByRole("button", {name: "Trang đơn sau"})).toHaveCount(0);
  await panel.getByRole("button", {name: "Chờ xác nhận 1"}).click();
  await panel.getByRole("button", { name: /DH-MOI/ }).click();
  const dialog = page.getByRole("dialog", {name: "Chi tiết đơn DH-MOI"});
  await expect(dialog.getByRole("button", {name: "Xác nhận đơn"})).toBeVisible();
  await expect(panel).toHaveCount(0);
});

test("customer inbox keeps the recipient and drafts separate, supports search and mobile navigation", async ({ page }) => {
  await mockManagerSession(page);
  const base = "/api/v1/chat/conversations";
  const sent_at = "2026-12-16T09:00:00Z";
  const contacts = [
    { customer_code: "KH01", name: "Nguyễn An", preview: "Có sách mới không?", pending: true, sent_at },
    { customer_code: "KH02", name: "Lê Chi", preview: "Đã gửi sách.", pending: false, sent_at,
      employee_code: "NV001", employee_name: " nv001 " },
  ];
  await page.route(url => url.pathname === base, route => {
    const params = new URL(route.request().url()).searchParams;
    const keyword = params.get("keyword") || "";
    const items = contacts.filter(c => (params.get("pending") !== "true" || c.pending) &&
      (c.name.includes(keyword) || c.customer_code.includes(keyword)));
    return route.fulfill({ json: { items, total: items.length, pending: 1 } });
  });
  for (const c of contacts) {
    await page.route(url => url.pathname === base + "/" + c.customer_code + "/messages", route =>
      route.fulfill({ json: { customer_code: c.customer_code, more: false, items: [
        { id: 1, text: c.preview, sender: c.pending ? "customer" : "staff", sent_at,
          employee_code: c.employee_code, employee_name: c.employee_code },
      ] } }));
  }
  await page.goto("/");
  await page.getByRole("button", { name: "Mở hộp thư khách hàng" }).click();
  const inbox = page.getByRole("region", { name: "Tin nhắn khách hàng", exact: true });
  const list = inbox.getByRole("region", { name: "Danh sách hội thoại" });
  const composer = inbox.getByRole("textbox", { name: "Tin nhắn" });
  await expect(inbox.getByRole("log")).toContainText(contacts[0].preview);
  await expect(list.locator(".inbox-author")).toHaveAttribute("title", "NV001");
  await expect(list.locator(".inbox-author")).toHaveText("NV001");
  await composer.fill("Bản nháp cho An");
  await list.getByRole("button", { name: /Lê Chi/ }).click();
  await expect(inbox.locator(".chat-author")).toHaveText("NV001");
  await expect(composer).toHaveValue("");
  await composer.fill("Bản nháp cho Chi");
  await list.getByRole("button", { name: /Nguyễn An/ }).click();
  await expect(composer).toHaveValue("Bản nháp cho An");
  contacts.reverse();
  await inbox.getByRole("button", { name: "Làm mới hộp thư" }).click();
  await expect(list.getByRole("button").first()).toContainText("Lê Chi");
  await expect(inbox.getByRole("heading", { name: "Nguyễn An" })).toBeVisible();
  await expect(composer).toHaveValue("Bản nháp cho An");
  await inbox.getByRole("searchbox").fill("KH02");
  await expect(list.getByRole("button")).toHaveCount(1);
  await expect(composer).toHaveValue("Bản nháp cho Chi");
  await inbox.getByRole("button", { name: "Xóa tìm kiếm khách hàng" }).click();
  await inbox.getByRole("button", { name: "Chờ trả lời 1" }).click();
  await expect(list.getByRole("button")).toHaveCount(1);
  await expect(composer).toHaveValue("Bản nháp cho An");
  await page.setViewportSize({ width: 360, height: 800 });
  await page.reload();
  await expect(list.getByRole("button")).toHaveCount(2);
  await expect(composer).toBeHidden();
  await list.getByRole("button", { name: /Lê Chi/ }).click();
  await expect(list).toBeHidden();
  await expect(inbox.getByRole("log")).toContainText("Đã gửi sách.");
  await expect(inbox.locator(".chat-author")).toHaveText("NV001");
  expect(await inbox.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await inbox.getByRole("button", { name: "Quay lại hộp thư" }).click();
  await expect(list).toBeVisible();
});

test("staff reply from the dedicated inbox and process a full return through the order statuses", async ({ page }) => {
  await mockManagerSession(page);
  const base = "/api/v1/online-orders", code = "DH-CHAT", path = base + "/" + code;
  const stamp = "2026-12-16T09:00:00Z";
  const header = { order_code: code, customer_code: "KH01", created_at: stamp, status: "DA_HOAN_TAT",
    payment_status: "COD_CHO_THU", receiver_name: "Nguyễn An", subtotal: 450000, discount: 0,
    shipping_fee: 21800, total: 471800 };
  const items = [{ product_code: "SP01", product_name: "Sách văn học", quantity: 3, unit_price: 150000, line_total: 450000 }];
  const settlement: Record<string, unknown> = {};
  const requests: Array<Record<string, unknown>> = [];
  const messages = [
    { id: 1, text: "Bạn cần hỗ trợ gì ạ?", sender: "staff", sent_at: stamp,
      employee_code: "NV015", employee_name: "Lê Phương Anh" },
    { id: 2, text: "Hai cuốn sách bị rách bìa.", sender: "customer", sent_at: stamp },
  ];
  let lastStatus = "";
  await page.route(url => url.pathname === base, route => {
    lastStatus = new URL(route.request().url()).searchParams.get("status") || "";
    return route.fulfill({ json: { items: [{ ...header, waiting_since: stamp }], total: 1 } });
  });
  await page.route("**" + path, route => route.fulfill({ json: {
    header, items, history: [], payments: [], shipments: [],
    returns: { window_days: 7, deadline: "2026-12-22T09:00:00Z", blocked: null,
      remaining: { SP01: requests.length ? 0 : 3 }, requests, ...settlement },
    permissions: { can_manage: true, can_prepare: true, can_cancel: false },
  } }));
  const inbox = "/api/v1/chat/conversations";
  await page.route(url => url.pathname === inbox, route => {
    const last = messages[messages.length - 1];
    const pending = last.sender === "customer";
    const items = !pending && route.request().url().includes("pending=true") ? [] : [
      { customer_code: "KH01", name: header.receiver_name, preview: last.text, pending, sent_at: stamp,
        employee_code: last.employee_code, employee_name: last.employee_name },
    ];
    return route.fulfill({ json: { items, total: items.length, pending: Number(pending) } });
  });
  await page.route(url => url.pathname === inbox + "/KH01/messages", route => {
    if (route.request().method() === "POST") {
      messages.push({ id: 3, text: route.request().postDataJSON().text, sender: "staff", sent_at: stamp,
        employee_code: manager.user.employee_code, employee_name: manager.user.employee_name });
      return route.fulfill({ json: { id: 3 } });
    }
    const after = Number(new URL(route.request().url()).searchParams.get("after"));
    return route.fulfill({ json: { customer_code: "KH01", items: messages.filter(m => m.id > after), more: false } });
  });
  await page.route("**" + path + "/returns", route => {
    const body = route.request().postDataJSON();
    expect(route.request().headers()["idempotency-key"]).toMatch(/^[0-9a-f]{32}$/);
    expect(body).toEqual({ items: [{ product_code: "SP01", quantity: 3 }], reason: "Rách bìa", channel: "CHAT" });
    header.status = "CHO_DUYET_TRA";
    requests.push({ ...body, id: 7, status: "CHO_DUYET", created_by: "NV01", created_at: stamp });
    return route.fulfill({ json: { id: 7 } });
  });
  let created = 0;
  const pickup = path + "/returns/7/ghn";
  await page.route("**" + pickup + "/preview", route => route.fulfill({ json: {
    fee_payer: route.request().postDataJSON().fee_payer,
    from_name: "Nguyễn An", from_phone: "0900000000", from_address: "10 Nguyễn Văn Linh, Phường Hải Châu, Đà Nẵng",
    to_name: "Kho nhà sách", to_phone: "0900000001", to_address: "7 Thành Thái, Phường 10, Quận 10, TP. Hồ Chí Minh",
    environment: "staging", carrier_fee: 21000, expires: 12345, signature: "preview-7-" + route.request().postDataJSON().fee_payer, insurance_value: 450000,
    weight: 562, length: 22, width: 16, height: 5,
  } }));
  await page.route("**" + pickup, route => {
    expect(route.request().postDataJSON()).toEqual({ carrier_fee: 21000, expires: 12345, signature: "preview-7-buyer", confirm_ghn: true, fee_payer: "buyer" });
    requests[0].fee_payer = "buyer";
    header.status = "DANG_TRA_HANG";
    created++;
    requests[0].pickup = { tracking_code: "BHR-7", ghn_status: "ready_to_pick", description: "Chờ GHN đến lấy hàng",
      shipping_fee: 21500, synced_at: stamp, created_by: "QL01" };
    return route.fulfill({ json: requests[0].pickup });
  });
  await page.route("**" + pickup + "/sync", route => {
    Object.assign(requests[0].pickup as object, { ghn_status: "picked", description: "Đã lấy hàng từ khách",
      manual_steps: [{status: "delivering", label: "Đang giao về nhà sách"}, {status: "storing", label: "Đang lưu kho"}] });
    return route.fulfill({ json: { updated: true } });
  });
  await page.route("**" + pickup + "/staging-status", route => {
    expect(route.request().method()).toBe("PATCH");
    const parcel = requests[0].pickup as {ghn_status: string};
    if (parcel.ghn_status === "picked") {
      expect(route.request().postDataJSON()).toEqual({previous_status: "picked", status: "delivering"});
      Object.assign(parcel, {ghn_status: "delivering", manual: true, description: "Đang giao về nhà sách",
        manual_steps: [{status: "delivered", label: "Đã giao về nhà sách, chờ kiểm nhận"}]});
      return route.fulfill({json: {updated: true}});
    }
    expect(route.request().postDataJSON()).toEqual({previous_status: "delivering", status: "delivered"});
    header.status = "CHO_KIEM_NHAN";
    Object.assign(requests[0].pickup as object, { ghn_status: "delivered", description: "Đã giao về nhà sách, chờ kiểm nhận" });
    return route.fulfill({ json: { updated: true } });
  });
  await page.route("**" + path + "/returns/7/review", route => {
    const decision = route.request().postDataJSON();
    expect(decision).toEqual({ status: "CHO_NHAN_HANG", response: "Vui lòng đóng gói ba cuốn sách trước khi gửi." });
    header.status = "CHO_GUI_TRA";
    Object.assign(requests[0], decision, { reviewed_by: "QL01", reviewed_at: stamp });
    return route.fulfill({ json: { id: 7 } });
  });
  await page.route("**" + path + "/returns/inspect", route => {
    const body = route.request().postDataJSON();
    expect(body).toEqual({ items: [{ product_code: "SP01", quantity: 3, damaged: 1 }], confirmed: true, note: null });
    header.status = "CHO_DOI_SOAT_COD";
    settlement.inspection = { at: stamp, items: [{product_code: "SP01", damaged: 1, restocked: 2}] };
    return route.fulfill({json: {updated: true, restocked: 2}});
  });
  await page.route("**" + path + "/cod-collected", route => {
    header.status = header.payment_status = "CHO_HOAN_TIEN";
    return route.fulfill({json: {updated: true}});
  });
  await page.route("**" + path + "/returns/refund", route => {
    const body = route.request().postDataJSON();
    expect(body).toEqual({ method: "CHUYEN_KHOAN", amount: 471800, reference: "BANK-4718", confirmed: true });
    header.status = header.payment_status = "DA_HOAN_TIEN";
    settlement.refund = {...body, at: stamp};
    return route.fulfill({json: {updated: true}});
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Tin nhắn khách hàng" }).click();
  const chat = page.getByRole("region", { name: "Tin nhắn khách hàng", exact: true });
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await chat.getByRole("button", { name: "Chờ trả lời 1" }).click();
  await chat.getByRole("button", { name: /Nguyễn An/ }).click();
  const log = chat.getByRole("log");
  await expect(log).toContainText(messages[1].text);
  await expect(log.locator(".chat-author")).toHaveText(["Lê Phương Anh · NV015"]);
  await expect(chat.locator(".inbox-author")).toHaveCount(0);
  await chat.getByRole("textbox", { name: "Tin nhắn" }).fill("Mình sẽ lập phiếu để quản lý xem xét.");
  await chat.getByRole("button", { name: "Gửi", exact: true }).click();
  await expect(chat.getByRole("log")).toContainText("Mình sẽ lập phiếu");
  await expect(log.locator(".chat-author")).toHaveText(["Lê Phương Anh · NV015", "Quản lý thử nghiệm · QL001"]);
  await expect(chat).toContainText("Đã trả lời tất cả khách hàng.");
  await chat.getByRole("button", { name: "Tất cả", exact: true }).click();
  await expect(chat.locator(".inbox-author")).toHaveText("Quản lý thử nghiệm");
  await expect(log.locator(".chat-author")).toHaveCount(2);
  await page.setViewportSize({ width: 360, height: 800 });
  await expect(log.getByText("Quản lý thử nghiệm · QL001")).toBeVisible();
  expect(await log.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  const queue = page.getByLabel("Việc cần xử lý");
  await expect(queue.locator('option[value="chat"]')).toHaveCount(0);
  await page.getByRole("button", { name: /DH-CHAT/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("log")).toHaveCount(0);
  await dialog.getByText("Lập phiếu trả hàng").click();
  await dialog.getByLabel("Kênh khách đã liên hệ").selectOption("CHAT");
  await expect(dialog.locator(".return-form")).toContainText("Sách văn học × 3");
  await expect(dialog.getByRole("spinbutton")).toHaveCount(0);
  await expect(dialog.getByText("Gửi duyệt")).toBeDisabled();
  await dialog.getByLabel("Lý do khách muốn trả").fill("Rách bìa");
  await dialog.getByText("Gửi duyệt").click();
  await expect(dialog.getByText("Chờ duyệt trả hàng", { exact: true })).toBeVisible();
  await dialog.getByLabel("Đóng chi tiết đơn hàng").click();
  await page.getByLabel("Trạng thái đơn hàng").selectOption("CHO_DUYET_TRA");
  await expect.poll(() => lastStatus).toBe("CHO_DUYET_TRA");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: /DH-CHAT/ }).click();
  await dialog.getByRole("button", { name: "Từ chối", exact: true }).click();
  await expect(dialog.getByRole("button", { name: "Xác nhận từ chối" })).toBeDisabled();
  await dialog.getByLabel("Lý do từ chối").fill("   ");
  await expect(dialog.getByRole("button", { name: "Xác nhận từ chối" })).toBeDisabled();
  await dialog.getByRole("button", { name: "Quay lại" }).click();
  await dialog.getByRole("button", { name: "Duyệt phiếu", exact: true }).click();
  await dialog.getByLabel(/Hướng dẫn gửi trả/).fill("Vui lòng đóng gói ba cuốn sách trước khi gửi.");
  await dialog.getByText("Xác nhận duyệt").click();
  await expect(dialog.getByText("Chờ gửi trả hàng", {exact: true})).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Duyệt phiếu", exact: true })).toHaveCount(0);
  const create = dialog.getByRole("button", { name: "Tạo vận đơn ngược", exact: true });
  await dialog.getByRole("button", { name: "Khách tự gửi" }).click();
  await expect(dialog.getByText("Xác nhận đã gửi")).toBeDisabled();
  await dialog.getByText("Quay lại", { exact: true }).click();
  await dialog.getByRole("button", { name: "Nhận tại quầy" }).click();
  await expect(dialog.getByText("Xác nhận đã nhận")).toBeEnabled();
  await dialog.getByText("Quay lại", { exact: true }).click();
  await create.click();
  await expect(dialog.locator(".pickup-preview")).toContainText("10 Nguyễn Văn Linh");
  await expect(dialog.locator(".pickup-preview")).toContainText("7 Thành Thái");
  await expect(dialog.locator(".pickup-preview")).toContainText("21.000 ₫");
  await expect(dialog.locator(".pickup-preview")).toContainText("COD 0 ₫");
  const payer = dialog.getByRole("group", {name: "Bên trả phí gửi trả"});
  await expect(payer.getByRole("button", {name: "Người bán trả"})).toHaveAttribute("aria-pressed", "true");
  await payer.getByRole("button", {name: "Người mua trả"}).click();
  await expect(payer.getByRole("button", {name: "Người mua trả"})).toHaveAttribute("aria-pressed", "true");
  expect(created).toBe(0);
  expect(await dialog.locator(".order-support").last().evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await dialog.getByRole("button", { name: "Xác nhận tạo vận đơn ngược" }).click();
  await expect(dialog.locator(".return-delivery")).toContainText("BHR-7");
  await expect(dialog.locator(".return-delivery")).toContainText("Người mua trả 21.500 ₫");
  await expect(create).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "Khách tự gửi" })).toHaveCount(0);
  await dialog.getByRole("button", { name: "Đồng bộ vận đơn ngược" }).click();
  const changeStep = dialog.locator(".return-record").getByRole("button", {name: "Chuyển trạng thái"});
  await changeStep.click();
  await expect(dialog.getByLabel("Trạng thái vận đơn ngược tiếp theo")).toHaveValue("delivering");
  await dialog.getByRole("button", {name: "Quay lại", exact: true}).click();
  await changeStep.click();
  await dialog.getByRole("button", {name: "Xác nhận chuyển", exact: true}).click();
  await expect(dialog.locator(".return-delivery")).toContainText("Đã dừng đồng bộ GHN");
  await expect(dialog.getByRole("button", {name: "Đồng bộ vận đơn ngược"})).toHaveCount(0);
  await changeStep.click();
  await expect(dialog.getByLabel("Trạng thái vận đơn ngược tiếp theo")).toHaveValue("delivered");
  await dialog.getByRole("button", {name: "Xác nhận chuyển", exact: true}).click();
  await expect(changeStep).toHaveCount(0);
  await expect(dialog.getByText("Chờ kiểm nhận hàng trả", {exact: true})).toBeVisible();
  await dialog.getByText("Kiểm nhận và nhập kho").click();
  const panel = dialog.locator(".settlement");
  await expect(panel).toContainText("471.800 ₫");
  await checkQuantityControls(panel, "Số lượng hỏng Sách văn học", 0);
  const damaged = panel.getByRole("spinbutton");
  await damaged.fill("4");
  await expect(panel).toContainText("Số lượng hỏng vượt số đã giao");
  await damaged.fill("1");
  await expect(panel).toContainText("Nhập lại kho 2 · Hỏng 1");
  await expect(panel.getByText("Xác nhận kiểm nhận")).toBeDisabled();
  await panel.getByRole("checkbox").check();
  expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await panel.getByText("Xác nhận kiểm nhận").click();
  await expect(dialog.getByText("Chờ đối soát COD để hoàn tiền")).toBeVisible();
  await expect(dialog.getByText("Ghi nhận hoàn tiền")).toHaveCount(0);
  await dialog.getByRole("button", {name: "Xác nhận đã thu COD"}).click();
  await dialog.getByText("Ghi nhận hoàn tiền").click();
  await expect(panel).toContainText("bên ngoài BookHub");
  await panel.getByLabel("Phương thức hoàn").selectOption("CHUYEN_KHOAN");
  await panel.getByLabel("Mã chứng từ hoàn tiền").fill("BANK-4718");
  await expect(panel.getByText("Xác nhận hoàn tiền")).toBeDisabled();
  await panel.getByRole("checkbox").check();
  await panel.getByText("Xác nhận hoàn tiền").click();
  await expect(dialog.locator(".return-history")).toContainText("Đã hoàn 471.800 ₫ · Chuyển khoản");
  await expect(dialog.locator(".return-history")).toContainText("BANK-4718");
  await expect(panel).toHaveCount(0);
  expect(created).toBe(1);
});

test("legacy internal parcels must all arrive before a single simulated refund", async ({ page }) => {
  await mockManagerSession(page);
  const base = "/api/v1/online-orders", code = "DH-INTERNAL", path = base + "/" + code;
  const stamp = "2026-12-16T09:00:00Z";
  const header = { order_code: code, created_at: stamp, status: "CHO_GUI_TRA", payment_status: "COD_DA_THU",
    receiver_name: "Nguyễn An", subtotal: 450000, discount: 0, shipping_fee: 24000, total: 474000 };
  const items = [{ product_code: "SP01", product_name: "Sách văn học", quantity: 3, unit_price: 150000, line_total: 450000 }];
  const settlement: Record<string, unknown> = {};
  const requests: Array<Record<string, unknown>> = [7, 8, 9].map(id => ({
    id, status: "CHO_NHAN_HANG", internal_shipping: true, created_at: stamp, created_by: "NV01",
    reviewed_at: stamp, reviewed_by: "QL01", channel: "DIEN_THOAI", reason: "Sách bị rách bìa",
    items: [{ product_code: "SP01", quantity: 1 }],
  }));
  await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [header], total: 1 } }));
  await page.route("**" + path, route => route.fulfill({json: {
    header, items, history: [], payments: [], shipments: [], internal_shipping: true,
    returns: {window_days: 7, deadline: null, blocked: "Tất cả sản phẩm đã có phiếu.", remaining: { SP01: 0 }, requests, ...settlement },
    permissions: { can_manage: true, can_prepare: true, can_cancel: false },
  }}));
  const first = path + "/returns/7", tracking_code = "NB-TRA-DH-INTERNAL-7";
  const ticket = {carrier_fee: 24000, expires: 12345, signature: "internal-7", fee_payer: "seller"};
  await page.route("**" + first + "/ghn/preview", route => route.fulfill({json: {
    ...ticket, environment: "staging", internal_shipping: true, from_name: "Nguyễn An", from_phone: "0900000000",
    from_address: "10 Nguyễn Văn Linh, Phường Hải Châu, Đà Nẵng", to_name: "Kho nhà sách", to_phone: "", to_address: "",
    weight: 450, length: 28, width: 22, height: 4, insurance_value: 150000,
  }}));
  await page.route("**" + first + "/ghn", route => {
    expect(route.request().postDataJSON()).toEqual({...ticket, confirm_internal: true});
    requests[0].pickup = { tracking_code, ghn_status: "ready_to_pick", description: "Chờ lấy hàng tại địa chỉ của khách",
      shipping_fee: 24000, synced_at: stamp, created_by: "NV01" };
    return route.fulfill({json: requests[0].pickup});
  });
  const steps: string[] = [];
  await page.route("**" + first + "/internal/status", route => {
    const {status} = route.request().postDataJSON();
    steps.push(status);
    requests[0].pickup = {tracking_code, ghn_status: status, description: status};
    return route.fulfill({json: {updated: true}});
  });
  await page.route("**" + path + "/returns/8/self-shipment", route => {
    const data = route.request().postDataJSON();
    expect(data).toEqual({carrier: "BookHub nội bộ", tracking_code: "NB-GUI-8"});
    requests[1].handoff = {...data, reported_at: stamp};
    return route.fulfill({json: {received: false}});
  });
  for (const [i, method] of [[1, "NHAN_KIEN"], [2, "TAI_QUAY"]] as const) {
    await page.route("**" + path + "/returns/" + requests[i].id + "/receipt", route => {
      expect(route.request().postDataJSON()).toEqual({method});
      if (i === 2) header.status = "CHO_KIEM_NHAN";
      requests[i].handoff = {...(requests[i].handoff as object), received_at: stamp, received_by: "NV01"};
      return route.fulfill({json: {received: true}});
    });
  }
  await page.route("**" + path + "/returns/inspect", route => {
    expect(route.request().postDataJSON().items).toEqual([{product_code: "SP01", quantity: 3, damaged: 3}]);
    header.payment_status = header.status = "CHO_HOAN_TIEN";
    settlement.inspection = {at: stamp, items: [{product_code: "SP01", damaged: 3, restocked: 0}]};
    return route.fulfill({json: {updated: true}});
  });
  await page.route("**" + path + "/returns/refund", route => {
    const body = route.request().postDataJSON();
    expect(body).toEqual({amount: 474000, method: "NOI_BO", reference: "NB-HOAN-DH-INTERNAL", confirmed: true});
    header.payment_status = header.status = "DA_HOAN_TIEN";
    settlement.refund = {...body, at: stamp};
    return route.fulfill({json: {updated: true}});
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  await page.getByRole("button", { name: /DH-INTERNAL/ }).click();
  const panels = page.locator(".return-record");
  const button = (name: string, index = 0) => panels.nth(index).getByRole("button", {name, exact: true});
  await expect(panels.first()).toContainText("Giao nội bộ");
  await button("Tạo vận đơn ngược").click();
  const preview = panels.first().locator(".pickup-preview");
  await expect(preview).toContainText("Cước nội bộ 24.000 ₫");
  await expect(preview).toContainText("Không gửi yêu cầu đến GHN");
  expect(requests[0].pickup).toBeUndefined();
  await page.setViewportSize({width: 390, height: 844});
  expect(await preview.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await button("Xác nhận tạo vận đơn nội bộ").click();
  await expect(panels.first()).toContainText(tracking_code);
  await expect(button("Đồng bộ vận đơn ngược")).toHaveCount(0);
  await button("Hủy lấy hàng").click();
  await button("Quay lại").click();
  await button("Đã lấy hàng từ khách").click();
  await button("Bắt đầu giao về kho").click();
  await button("Đã nhận tại kho").click();
  await expect(panels.first()).toContainText("delivered");
  expect(steps).toEqual(["picked", "delivering", "delivered"]);
  await button("Khách tự gửi", 1).click();
  await expect(panels.nth(1).getByLabel("Mã vận đơn gửi trả")).toHaveValue("NB-GUI-8");
  await button("Xác nhận đã gửi", 1).click();
  await button("Nhận kiện khách gửi", 1).click();
  await button("Xác nhận đã nhận", 1).click();
  await expect(panels.nth(1)).toContainText("Nhà sách đã nhận lúc");
  await expect(page.locator(".settlement")).toHaveCount(0);
  await button("Nhận tại quầy", 2).click();
  await button("Xác nhận đã nhận", 2).click();
  await expect(panels.nth(2)).toContainText("Nhà sách đã nhận lúc");
  await expect(panels.getByRole("button")).toHaveCount(0);
  const panel = page.locator(".settlement");
  await panel.getByText("Kiểm nhận và nhập kho").click();
  await panel.getByRole("spinbutton").fill("3");
  await expect(panel).toContainText("Nhập lại kho 0 · Hỏng 3");
  await panel.getByRole("checkbox").check();
  await panel.getByText("Xác nhận kiểm nhận").click();
  await panel.getByText("Mô phỏng hoàn tiền").click();
  await expect(panel).toContainText("Không chuyển tiền thật");
  await panel.getByRole("checkbox").check();
  await panel.getByText("Xác nhận hoàn tiền").click();
  await expect(page.locator(".return-history")).toContainText("Đã hoàn 474.000 ₫ · Mô phỏng nội bộ");
});

test("catalog pages keep separate searches when moving between authors and genres", async ({ page }) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/catalogs/**", route => {
    const url = new URL(route.request().url());
    const author = url.pathname.endsWith("/authors");
    const name = author ? "Nguyễn Nhật Ánh" : "Thiếu nhi";
    const matches = name.includes(url.searchParams.get("keyword") || "");
    return route.fulfill({ json: {
      items: matches ? [{ code: author ? "TG01" : "TL01", name, extra: null }] : [],
      permissions: { can_add: false, can_edit: false, can_delete: false },
    } });
  });
  await page.goto("/");
  const navigate = async (name: string) => {
    const menu = page.getByRole("searchbox", { name: "Tìm chức năng" });
    await menu.fill(name);
    await menu.press("Enter");
    await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  };
  const keyword = page.getByPlaceholder("Tìm theo mã, tên hoặc thông tin liên quan...");
  await navigate("Tác giả");
  await keyword.fill("Nhật");
  await keyword.press("Enter");
  await expect(page.getByText("Nguyễn Nhật Ánh")).toBeVisible();
  await navigate("Thể loại");
  await expect(keyword).toHaveValue("");
  await expect(page.getByText("Thiếu nhi")).toBeVisible();
  await keyword.fill("Thiếu");
  await navigate("Tác giả");
  await expect(keyword).toHaveValue("Nhật");
  await expect(page.getByText("Nguyễn Nhật Ánh")).toBeVisible();
});


test("cash register rounds half cents like SQL Server and rejects malformed cash amounts", async ({page}) => {
  await page.route("**/api/v1/invoice-drafts", route => route.fulfill({status:503,json:{detail:"Tạm ngừng ghép."}}));
  await mockManagerSession(page);
  let saved: unknown = null;
  await page.route("**/api/v1/invoices**", route => {
    if (route.request().url().endsWith("/lookups")) return route.fulfill({json:{
      employee:{manv:"QL001",tennv:"Quản lý"}, active_shift:null, can_create:true,
      products:[{masp:"SP01",tensp:"Sách thử",price:"13663.00",stock:5,vat:"8.00",dvt:"Cuốn"}],
      promotions:[{code:"KM01",name:"Ưu đãi",discount_rate:"7.50", minimum_subtotal:13663},
        {code:"KM02",name:"Mua nhiều",discount_rate:10,minimum_subtotal:27326}],
    }});
    if (route.request().method()==="POST"){
      saved=route.request().postDataJSON();
      return route.fulfill({status:409,json:{detail:"Giá bán đã thay đổi."}});
    }
    return route.fulfill({json:{items:[],permissions:{can_create:true,can_cancel:true}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Hóa đơn",exact:true}).click();
  await page.getByRole("button",{name:"Tạo hóa đơn"}).click();
  const pos=page.locator(".invoice-pos-page");
  await pos.getByLabel("Tìm sản phẩm").fill("SP01");
  await pos.getByLabel("Tìm sản phẩm").press("Enter");
  await pos.getByRole("button",{name:"Chọn mã"}).click();
  const offers = page.getByRole("dialog",{name:"Chọn mã tại quầy"});
  await expect(offers.getByRole("button",{name:/KM02/})).toBeDisabled();
  await expect(offers.getByRole("button",{name:/KM01/})).toBeEnabled();
  await offers.getByRole("button",{name:"Đóng"}).click();
  await pos.getByLabel("Số lượng SP01", {exact:true}).fill("2");
  await pos.getByLabel("Khuyến mãi").fill("km02");
  await pos.getByLabel("Số lượng SP01", {exact:true}).fill("1");
  await pos.getByLabel("Tiền khách đưa").focus();
  await expect(pos.getByRole("alert")).toContainText("Cần thêm 13.663");
  await expect(pos.getByRole("button",{name:"Lưu hóa đơn"})).toBeDisabled();
  await pos.getByLabel("Khuyến mãi").fill("KM01");
  await expect(pos.locator(".invoice-grand-total")).toContainText("12.638,27");
  for(const amount of ["1e6","12.3.456","12.638,27"]){
    await pos.getByLabel("Tiền khách đưa").fill(amount);
    await pos.getByRole("button",{name:"Lưu hóa đơn"}).click();
    if(amount!=="12.638,27"){
      await expect(pos.getByText("Tiền khách đưa không hợp lệ hoặc chưa đủ thanh toán.")).toBeVisible();
      expect(saved).toBeNull();
    }
  }
  await expect(pos.getByText("Giá bán đã thay đổi.")).toBeVisible();
  expect(saved).toMatchObject({cash:"12638.27",expected_discount_rate:7.5,promotion_code:"KM01"});
});

test("report filters follow the template, Vietnam date and latest request", async ({ page }) => {
  await mockManagerSession(page);
  await page.clock.setFixedTime(new Date("2026-12-31T17:05:00Z"));
  await page.addInitScript(() => {
    localStorage.setItem("bookhub.pageState.reports.period", JSON.stringify("year"));
    localStorage.setItem("bookhub.pageState.reports.datePreset", JSON.stringify("this_month"));
    localStorage.setItem("bookhub.pageState.reports.startDate", JSON.stringify("2021-01-01"));
    localStorage.setItem("bookhub.pageState.reports.endDate", JSON.stringify("2021-01-05"));
  });
  const items = [
    ...reportGroups.groups[0].items,
    {key: "shift", title: "Báo cáo cuối ca", today_only: true},
    {key: "stock_card", title: "Thẻ kho", search: true},
  ];
  const requests: URL[] = [];
  let release!: () => void;
  const waiting = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/v1/reports", route => route.fulfill({json:{groups:[{title:"Mẫu", items}]}}));
  await page.route("**/api/v1/reports/**", async route => {
    const url = new URL(route.request().url());
    requests.push(url);
    const key = url.pathname.split("/").pop();
    if (key === "sales_time") await waiting;
    const data = key === "stock_card" ? {
      ...dailySales, key, title: "THẺ KHO", headers: Array.from({length:14}, (_, i) => "Cột " + i),
      rows: [["SP1", "Sách", null, "", "", "Số dư đầu kỳ", "Cuốn", 10000, 0, 0, 0, 0, 7, 70000]],
      money_cols:[13], number_cols:[12], date_cols:[], sum_cols:[],
    } : {...dailySales, key, title:key === "shift" ? "CUỐI CA" : "BÁN HÀNG"};
    await route.fulfill({json:data});
  });
  await page.goto("/");
  await page.getByRole("button", {name:"BÁO CÁO", exact:true}).click();
  await page.getByRole("button", {name:"Trung tâm báo cáo"}).click();
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  await expect(page.getByText("HD000001")).toBeVisible();
  await page.getByRole("button",{name:"Bộ lọc",exact:true}).click();
  expect(requests[0].search).toBe("");
  await page.getByLabel("Từ khóa").fill("HD");
  await page.getByLabel("Từ khóa").press("Enter");
  await expect.poll(() => requests.at(-1)?.search).toBe("?keyword=HD&page=1&page_size=30");
  const type = page.getByLabel("Loại báo cáo");
  await type.selectOption("sales_time");
  await expect.poll(() => requests.at(-1)?.search).toBe("?start_date=2027-01-01&end_date=2027-01-01&period=year&page=1&page_size=30");
  await type.selectOption("shift");
  await expect(page.locator(".report-heading h2")).toHaveText("CUỐI CA");
  expect(requests.at(-1)?.search).toBe("?page=1&page_size=30");
  await expect(page.locator(".report-filters input")).toHaveCount(0);
  await expect(page.getByLabel("Lọc nhanh")).toHaveCount(0);
  release();
  await type.selectOption("stock_card");
  await expect(page.getByLabel("Từ khóa")).toHaveValue("");
  const opening = page.locator(".stock-card-opening-row");
  await expect(opening).toContainText("Số dư đầu kỳ");
  await expect(opening.locator("td").nth(1)).toHaveText("7");
  await expect(opening.locator("td").last()).toHaveText("70.000 đ");
});

test("paging and sorting keep full report totals and applied filters for export", async ({page}) => {
  await mockManagerSession(page);
  const inventory = {
    ...dailySales, key:"current_inventory", title:"TỒN KHO", no_date:true, date_cols:[],
    headers:["STT","Mã hàng","Tên hàng","ĐVT","Tồn thực tế","Giá trị tồn","Giá nhập","Giá bán","Mã vạch","Đang giữ","Khả dụng","Tình trạng"],
    rows:Array.from({length:101}, (_, i)=>[i+1,"SP"+(i+1),"Sách "+(i+1),"Cuốn",2,300,150,200,"",1,1,"Sắp hết"]),
    sum_cols:[4,5,9,10], money_cols:[5,6,7], number_cols:[0,4,9,10], totals:{4:202,5:30300,9:101,10:101},
  };
  await page.route("**/api/v1/reports", route=>route.fulfill({json:{groups:[reportGroups.groups[1]]}}));
  const pages:string[]=[];
  await page.route(url=>url.pathname==="/api/v1/reports/current_inventory", route=>{
    const params=new URL(route.request().url()).searchParams;
    const size=Number(params.get("page_size"));
    if (!size) return route.fulfill({json:inventory});
    const number=Number(params.get("page"));
    pages.push(number+"/"+size);
    return route.fulfill({json:{...inventory,page:number,page_size:size,row_count:101,included_count:101,
      rows:inventory.rows.slice((number-1)*size,number*size)}});
  });
  await page.route("**/api/v1/reports/current_inventory/export.xlsx?*", route=>route.fulfill({
    contentType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    body:Buffer.from("e2e-xlsx-file"),
  }));
  await page.goto("/");
  await page.getByRole("button",{name:"BÁO CÁO",exact:true}).click();
  await page.getByRole("button",{name:"Trung tâm báo cáo"}).click();
  await page.getByRole("button",{name:"Có thể bán",exact:true}).click();
  await expect(page.locator(".metric-hint")).toContainText("đơn Shop và giao dịch VNPAY tại quầy");
  await page.getByRole("button",{name:/Tất cả số liệu/}).click();
  await page.getByRole("dialog").getByRole("button",{name:/Đang giữ/}).click();
  await expect(page.locator(".metric-hint")).toContainText("VNPAY tại quầy");
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  const rows=page.locator(".report-table tbody tr");
  const footer=page.locator(".report-table tfoot");
  await expect(rows).toHaveCount(30);
  await pagination(page,"bottom").getByRole("button",{name:"Trang cuối"}).click();
  await expect(pagination(page,"top")).toContainText("91–101 / 101 dòng");
  await expect(rows).toHaveCount(11);
  await pagination(page,"top").getByRole("button",{name:"Trang đầu"}).click();
  await expect(pagination(page,"bottom")).toContainText("Trang 1/4");
  await pagination(page,"top").getByLabel("Số dòng mỗi trang").selectOption("100");
  await expect(rows).toHaveCount(100);
  await pagination(page,"bottom").getByRole("button",{name:"Trang sau"}).click();
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("SP101");
  expect(pages).toEqual(["4/30","1/30","1/100","2/100"]);
  await expect(footer).toContainText("30.300 đ");
  await page.getByRole("button",{name:/Mã hàng/}).click();
  await expect(rows).toHaveCount(100);
  await expect(pagination(page,"top").getByRole("button",{name:"Trang trước"})).toBeDisabled();
  await page.getByRole("button",{name:"Bộ lọc",exact:true}).click();
  await page.getByLabel("Từ khóa").fill("Sách");
  await page.getByLabel("Tình trạng kho").selectOption("low");
  const download=page.getByRole("button",{name:"Xuất Excel"});
  await expect(download).toBeDisabled();
  await page.getByRole("button",{name:"Xem báo cáo"}).click();
  await pagination(page,"bottom").getByRole("button",{name:"Trang sau"}).click();
  const request=page.waitForRequest(req=>req.url().includes("export.xlsx"));
  await download.click();
  expect(Object.fromEntries(new URL((await request).url()).searchParams)).toEqual({keyword:"Sách",threshold:"5",status:"low"});
});

test("online item vouchers combine groups and individual overrides without changing POS rates", async ({page}) => {
  await mockManagerSession(page);
  let saved: Record<string,unknown> | undefined;
  await page.route("**/api/v1/promotions**", route => {
    const request = route.request();
    if (request.method() === "POST") {
      saved = request.postDataJSON();
      return route.fulfill({status: 201, json:{created:true,makm:"KM0042"}});
    }
    if (request.url().endsWith("/voucher/products")) return route.fulfill({json:{items:[
      {code:"SP1",name:"Dế Mèn",publisher:"Kim Đồng",categories:["Văn học","Thiếu nhi"],genres:["Truyện"],authors:["Tô Hoài"],price:60000,cost:35000},
      {code:"SP2",name:"Doraemon",publisher:"NXB Trẻ",categories:["Thiếu nhi"],genres:["Truyện tranh"],price:20000,cost:17000},
      {code:"SP3",name:"Bút",brand:"Thiên Long",price:10000,cost:7000},
    ]}});
    return route.fulfill({json:{items:[],permissions:{can_manage:true}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Khuyến mãi",exact:true}).click();
  await page.getByRole("button",{name:"Thêm khuyến mãi"}).click();
  const modal = page.getByRole("dialog");
  await expect(modal.getByLabel("Phạm vi áp dụng")).toHaveValue("pos");
  await expect(modal.getByLabel("Giảm tối đa mỗi đơn")).toHaveCount(0);
  await modal.getByLabel("Phạm vi áp dụng").selectOption("shipping");
  await expect(modal.getByLabel("Giảm phí vận chuyển (%)")).toHaveValue("100");
  await modal.getByLabel("Phạm vi áp dụng").selectOption("items");
  const tiers = modal.getByRole("group",{name:"Hạng hội viên"});
  await tiers.getByRole("button",{name:"Đồng",exact:true}).click();
  await tiers.getByRole("button",{name:"Vàng",exact:true}).click();
  await tiers.getByRole("button",{name:"Kim cương",exact:true}).click();
  await expect(tiers.getByRole("button",{name:"Bạc",exact:true})).toHaveAttribute("aria-pressed","false");
  await modal.getByLabel("Mã khuyến mãi *").fill("SACH10");
  await modal.getByLabel("Lượt mỗi tài khoản").fill("2");
  await modal.getByLabel("Số lượng tối thiểu").fill("4");
  await modal.getByLabel("Chỉ giảm khi mua đủ bộ").check();
  await modal.getByLabel("Công khai trong kho voucher Shop").check();
  await modal.getByLabel("Giá trị đơn tối thiểu").fill("300000");
  await expect(modal).toContainText("Áp dụng từ 300.000 đ");
  await modal.getByLabel("Giảm tối đa mỗi đơn").fill("60000");
  await modal.getByLabel("Tổng số lượt dùng").fill("100");
  await modal.getByLabel("Ngân sách chương trình").fill("3000000");
  await expect(modal.getByLabel("Ngân sách chương trình")).toHaveValue("3.000.000 đ");
  await expect(modal.getByLabel("Giá trị đơn tối thiểu")).toHaveValue("300.000 đ");
  await expect(modal.getByLabel("Giảm tối đa mỗi đơn")).toHaveValue("60.000 đ");
  await expect(modal).toContainText("Với ngân sách 3.000.000 đ");
  await expect(modal).toContainText("Tổng tiền giảm không vượt quá 60.000 đ");
  await modal.getByLabel("Tên chương trình").fill("Tháng đọc sách");
  await modal.getByLabel("Danh mục",{exact:true}).selectOption("Thiếu nhi");
  await modal.getByText("Áp dụng cho 2 kết quả").click();
  await modal.getByLabel("Kiểu giảm SP2").selectOption("amount");
  await modal.getByLabel("Mức giảm SP2").fill("5000");
  await expect(modal.getByLabel("Mức giảm SP2")).toHaveValue("5.000 đ");
  await expect(modal).toContainText("1 mặt hàng có giá sau giảm thấp hơn giá nhập");
  await modal.getByLabel("Nhà xuất bản",{exact:true}).selectOption("Kim Đồng");
  await expect(modal.locator(".voucher-row")).toHaveCount(1);
  await expect(modal.locator(".voucher-row")).toContainText("Dế Mèn");
  await modal.getByLabel("Thương hiệu",{exact:true}).selectOption("Thiên Long");
  await expect(modal.locator(".voucher-row")).toHaveCount(1);
  await expect(modal.locator(".voucher-row")).toContainText("Bút");
  await expect(modal.getByLabel("Danh mục",{exact:true})).toHaveValue("");
  await modal.getByRole("button",{name:"Xóa bộ lọc"}).click();
  await expect(modal.locator(".voucher-row")).toHaveCount(3);
  await expect(modal.getByText("Đã chọn 2 mặt hàng")).toBeVisible();
  await modal.getByLabel("Thể loại",{exact:true}).selectOption("Truyện");
  await expect(modal.getByText("Doraemon")).toHaveCount(0);
  await page.setViewportSize({width:390,height:844});
  expect(await modal.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await modal.getByRole("button",{name:"Tạo khuyến mãi"}).click();
  await expect(page.getByText("Đã tạo chương trình khuyến mãi.")).toBeVisible();
  expect(saved).toMatchObject({scope:"items",member_tiers:[1,3,4],voucher_code:"SACH10",per_account_limit:2,minimum_quantity:4,require_bundle:true,is_public:true,minimum_subtotal:300000,max_discount:60000,usage_limit:100,budget:3000000,discount_rate:"0.00",items:[
    {product_code:"SP1",kind:"percent",value:"10"},{product_code:"SP2",kind:"amount",value:"5000"},
  ]});
});

test("an unused promotion can change scope and minimum before any receipt", async ({page}) => {
  await mockManagerSession(page);
  const item = {makm:"KM111",tenkm:"Đọc sách",scope:"pos",used:false,minimum_subtotal:0,tylegiam:10,
    ngaybd:"2026-12-29T00:00:00",ngaykt:"2026-12-31T12:59:59",is_deleted:false,trangthai:"Đang áp dụng"};
  let saved: unknown=null;
  await page.route("**/api/v1/promotions**", route => {
    if(route.request().method()==="PUT"){
      saved=route.request().postDataJSON();
      return route.fulfill({json:{updated:true}});
    }
    return route.fulfill({json:{items:[item],item,permissions:{can_manage:true}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Khuyến mãi",exact:true}).click();
  await page.getByRole("button",{name:"KM111",exact:true}).click();
  const modal=page.getByRole("dialog");
  await expect(modal).toContainText("29/12/2026 00:00:00");
  await expect(modal).toContainText("31/12/2026 12:59:59");
  await modal.getByRole("button",{name:"Sửa khuyến mãi"}).click();
  await expect(modal.getByLabel("Giờ bắt đầu")).toHaveValue("00:00:00");
  await expect(modal.getByLabel("Giờ kết thúc")).toHaveValue("12:59:59");
  await modal.getByLabel("Phạm vi áp dụng").selectOption("shop");
  await modal.getByLabel("Giảm tối đa mỗi đơn").fill("50000");
  await modal.getByLabel("Phạm vi áp dụng").selectOption("both");
  await expect(modal.getByLabel("Giảm tối đa mỗi đơn")).toHaveCount(0);
  await expect(modal).toContainText("sẽ bỏ các hạn mức");
  await modal.getByLabel("Mã khuyến mãi *").fill("don-300");
  await modal.getByLabel("Giá trị đơn tối thiểu").fill("300000");
  await modal.getByRole("button",{name:"Lưu điều chỉnh"}).click();
  await expect.poll(()=>saved).toMatchObject({name:"Đọc sách",scope:"both",voucher_code:"DON-300",
    start_at:item.ngaybd,end_at:item.ngaykt,
    minimum_subtotal:300000,max_discount:0,usage_limit:0,budget:0,discount_rate:"10.00",items:[]});
});

test("a used voucher locks only discounted books during group edits", async ({page}) => {
  await mockManagerSession(page);
  const used = {makm:"KM123",tenkm:"Ưu đãi",scope:"items",used:true,minimum_subtotal:200000,max_discount:60000,
    usage_limit:1,usage_count:1,budget:150000,discount_committed:30000,
    tylegiam:0,ngaybd:"2026-01-01T00:00:00",ngaykt:"2027-01-01T00:00:00",is_deleted:false,trangthai:"Đang áp dụng",
    items:[{product_code:"A",kind:"percent",value:15,locked:true},{product_code:"B",kind:"percent",value:20,locked:false}]};
  let saved: unknown = null;
  await page.route("**/api/v1/promotions**", route => {
    const request=route.request();
    if(request.method()==="PATCH"){
      saved=request.postDataJSON();
      return route.fulfill({json:{updated:true}});
    }
    if(request.url().endsWith("/KM123"))return route.fulfill({json:{item:used}});
    if(request.url().endsWith("/voucher/products"))return route.fulfill({json:{items:["A","B","C"].map(code=>
      ({code,name:"Cuốn "+code,categories:["Sách"],price:60000,cost:30000}))}});
    return route.fulfill({json:{items:[used],permissions:{can_manage:true}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Khuyến mãi",exact:true}).click();
  await page.getByRole("button",{name:"KM123",exact:true}).click();
  const modal=page.getByRole("dialog");
  await expect(modal.getByText("Đổi tên",{exact:true})).toBeVisible();
  await expect(modal.getByText("Ngừng áp dụng",{exact:true})).toHaveCount(0);
  await expect(modal).toContainText("60.000 đ");
  await expect(modal).toContainText("30.000 đ / 150.000 đ");
  await expect(modal).toContainText("Đã hết lượt sử dụng.");
  await expect(modal.getByText("Nhật ký chỉnh sửa")).toHaveCount(0);
  await modal.getByText("Điều chỉnh mặt hàng",{exact:true}).click();
  await expect(modal.getByLabel("Giảm tối đa mỗi đơn")).toHaveCount(0);
  await expect(modal.getByLabel("Giá trị đơn tối thiểu")).toHaveCount(0);
  await expect(modal.getByRole("checkbox",{name:/Cuốn A/})).toBeDisabled();
  await modal.getByLabel("Danh mục",{exact:true}).selectOption("Sách");
  await modal.getByText("Bỏ chọn kết quả").click();
  await expect(modal.getByText("Đã chọn 1 mặt hàng")).toBeVisible();
  await modal.getByText("Áp dụng cho 2 kết quả").click();
  await modal.getByRole("checkbox",{name:/Cuốn B/}).uncheck();
  await modal.getByRole("button",{name:"Lưu điều chỉnh"}).click();
  await expect.poll(()=>saved).toEqual({items:[
    {product_code:"A",kind:"percent",value:15},{product_code:"C",kind:"percent",value:"10"},
  ]});
});

test("voucher report shows gross losses and flags missing costs without a false total", async ({page}) => {
  await mockManagerSession(page);
  const item = {key:"voucher", title:"Hiệu quả voucher Shop", search:true};
  const data = {
    ...dailySales, ...item, date_cols:[], money_cols:[7,8,9,10,11,13,14], number_cols:[3,4,5,16], percent_cols:[6,12,15],
    headers:["Mã voucher","Chương trình","Phạm vi","Lượt đặt","Đã giao","Đã hủy","Tỷ lệ giao","Tiền hàng","Tiền giảm",
      "Doanh số sau giảm","Bình quân mỗi đơn","Chênh lệch","Giảm thực tế","Giá vốn","Lợi nhuận gộp","Biên gộp","Dòng thiếu giá vốn"],
    group_headers:[{start:3,end:6,label:"ĐƠN ĐẶT"},{start:7,end:12,label:"ĐÃ GIAO"},{start:13,end:16,label:"LÃI GỘP ĐƠN ĐÃ GIAO"}],
    rows:[["BOOK","Sách","Mặt hàng",1,1,0,100,100000,20000,80000,80000,null,20,90000,-10000,-12.5,0],
          ["SALE","Tết","Toàn đơn",1,1,0,100,200000,20000,180000,180000,null,10,null,null,null,1]],
    sum_cols:[3,4,5,7,8,9,13,14,16], totals:{3:2,4:2,5:0,7:300000,8:40000,9:260000,13:null,14:null,16:1},
  };
  await page.route("**/api/v1/reports", route=>route.fulfill({json:{groups:[{title:"Shop",items:[item]}]}}));
  await page.route(url=>url.pathname==="/api/v1/reports/voucher", route=>route.fulfill({json:data}));
  await page.goto("/");
  await page.getByRole("button",{name:"BÁO CÁO",exact:true}).click();
  await page.getByRole("button",{name:"Trung tâm báo cáo"}).click();
  await expect(page.locator(".report-pending")).toContainText("1 dòng thiếu giá vốn");
  await expect(page.locator(".report-summary dd").last()).toHaveText("—");
  await expect(page.getByRole("button",{name:"Lợi nhuận gộp"})).toBeDisabled();
  await page.getByRole("button",{name:/Tất cả số liệu/}).click();
  const picker=page.getByRole("dialog",{name:"Chọn số liệu"});
  await expect(picker).toBeVisible();
  await expect(picker.getByRole("button",{name:/Lợi nhuận gộp|^Giá vốn/})).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  await expect(page.locator(".report-table tbody tr").first()).toContainText("-10.000 đ");
  await expect(page.locator(".report-table tfoot td").nth(14)).toHaveText("—");
  await expect(page.locator(".report-table tfoot td").nth(9)).toHaveText("260.000 đ");
  const code = page.locator(".report-table tbody td").first();
  const before = await code.evaluate(el => el.getBoundingClientRect().left);
  await page.locator(".report-table-scroll").evaluate(el => el.scrollLeft = el.scrollWidth);
  expect(Math.abs(await code.evaluate(el => el.getBoundingClientRect().left) - before)).toBeLessThan(2);
});

test("book vote management requires a full bracket and keeps past results separate",async({page})=>{
  await mockManagerSession(page);
  await page.route("**/api/v1/auth/me",route=>route.fulfill({json:{...manager,permissions:["home","book_vote"]}}));
  const books = Array.from({length:8},(_,i)=>({code:"BC"+i,name:"Sách "+i,votes:i,group_size:i===0?12:null}));
  const first = [[0,1],[2,3],[4,5],[6,7]].map((ids,i)=>({
    slot:i+1,books:ids.map(n=>books[n]),winner:null as string|null,
  }));
  const game={id:8,current:1,rounds:[first],title:"Sách mùa hè",finished:null,deadline:null,now:"2026-07-02T10:00:00Z",
    round_starts:["2026-07-01T10:00:00Z"]};
  const past={id:7,title:"Sách tháng trước",started:"2026-06-01T18:00:00Z",finished:"2026-06-02T18:00:00Z",round_count:1};
  await page.route("**/api/v1/book-vote/history",route=>route.fulfill({json:{items:[past],more:false}}));
  await page.route("**/api/v1/book-vote/history/7",route=>route.fulfill({json:{game:{...past,current:1,
    round_starts:[past.started],rounds:[[{slot:1,books:books.slice(0,2),winner:"BC1"}]]}}}));
  let opened=false;
  await page.route("**/api/v1/book-vote/books?*",route=>route.fulfill({json:{items:books,total:books.length,more:false}}));
  await page.route("**/api/v1/book-vote",async route=>{
    if(route.request().method()==="GET") return route.fulfill({json:{game:opened?game:null}});
    expect(route.request().postDataJSON()).toEqual({title:game.title,automatic:true,books:books.map(b=>b.code)});
    opened=true;
    return route.fulfill({json:{ok:true}});
  });
  await page.route("**/api/v1/book-vote/next",async route=>{
    expect(route.request().postDataJSON()).toEqual({game_id:8,round:1});
    game.current=2;
    game.round_starts.push(game.now);
    first.forEach(match=>match.winner=match.books[1].code);
    game.rounds.push([{slot:1,books:[books[1],books[3]],winner:null},{slot:2,books:[books[5],books[7]],winner:null}]);
    return route.fulfill({json:{ok:true}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Bình chọn sách"}).click();
  await page.getByLabel("Tên hiển thị trên Shop").fill(game.title);
  await expect(page.locator(".bv-catalog button").first()).toContainText("Nhóm 12 sách · BC0");
  const submit=page.getByRole("button",{name:"Mở bình chọn trên Shop"});
  await expect(submit).toBeDisabled();
  for(let i=0;i<8;i++){
    await page.locator(".bv-catalog button").nth(i).click();
    if ([2,4,8].includes(i+1)) await expect(submit).toBeEnabled();
    else await expect(submit).toBeDisabled();
    if(i===5){
      await expect(page.locator(".bv-builder")).toContainText("Chọn thêm 2 cuốn để đủ 8 hoặc bỏ 2 cuốn để còn 4");
      await expect(page.locator(".bv-preview")).toHaveCount(0);
    }
  }
  await expect(page.locator(".bv-preview p")).toHaveText(["Sách 0 gặp Sách 1","Sách 2 gặp Sách 3","Sách 4 gặp Sách 5","Sách 6 gặp Sách 7"]);
  await page.getByRole("button",{name:"Lịch sử bình chọn"}).click();
  const history=page.getByRole("dialog",{name:"Lịch sử bình chọn"});
  await history.getByRole("button",{name:/Sách tháng trước/}).click();
  await expect(history).toContainText("Quán quân · Sách 1");
  await expect(history).toContainText("03/06/2026");
  await expect(history.getByRole("button",{name:/Chốt|Chuyển vòng/})).toHaveCount(0);
  await history.getByRole("button",{name:"Đóng lịch sử"}).click();
  await submit.click();
  await expect(page.getByRole("heading",{name:game.title})).toBeVisible();
  await expect(page.getByRole("button",{name:/Bình chọn cho/})).toHaveCount(0);
  await page.getByRole("button",{name:"Chuyển vòng tiếp theo"}).click();
  await page.getByRole("button",{name:"Xác nhận chốt vòng"}).click();
  await expect(page.getByText(/Bán kết ·/)).toBeVisible();
  await page.getByText("Kết quả tứ kết").click();
  await expect(page.locator(".bv-admin details")).toContainText("01/07/2026");
  await expect(page.locator(".bv-admin details")).toContainText("02/07/2026");
});

test("book vote only offers ending after a winner and keeps cancelled and hidden results in Admin",async({page})=>{
  await mockManagerSession(page);
  await page.route("**/api/v1/auth/me",route=>route.fulfill({json:{...manager,permissions:["home","book_vote"]}}));
  const books = ["Mắt biếc","Kính vạn hoa"].map((name,i)=>({code:"S"+i,name,votes:10-i}));
  const started="2026-08-01T01:00:00Z", ended="2026-08-02T01:00:00Z";
  const makeGame=(id:number,title:string,finished:string|null,closure:string|null=null)=>({
    id,title,started,finished,closure,current:1,round_count:1,round_starts:[started],deadline:null,now:ended,
    rounds:[[{slot:1,books,winner:finished && closure!=="cancelled" ? "S0" : null}]],
  });
  let game: ReturnType<typeof makeGame>|null=makeGame(7,"Vòng đọc sách",null);
  const history=[makeGame(6,"Cuộc thi cũ",ended)];
  const path="**/api/v1/book-vote";
  await page.route(path,route=>route.fulfill({json:{game}}));
  await page.route(path+"/books?*",route=>route.fulfill({json:{items:books,total:books.length,more:false}}));
  await page.route(path+"/history",route=>route.fulfill({json:{items:history,more:false}}));
  await page.route(path+"/history/*",route=>route.fulfill({json:{
    game:history.find(g=>route.request().url().endsWith("/"+g.id))}}));
  await page.route(path+"/cancel",route=>{
    expect(route.request().postDataJSON()).toEqual({game_id:7,round:1});
    history.unshift(makeGame(7,"Vòng đọc sách",ended,"cancelled"));
    game=null;
    return route.fulfill({json:{ok:true}});
  });
  await page.route(path+"/next",route=>{
    expect(route.request().postDataJSON()).toEqual({game_id:8,round:1});
    game=makeGame(8,"Sách tháng tám",ended);
    history.unshift(game);
    return route.fulfill({json:{ok:true}});
  });
  const closed:number[]=[];
  await page.route(path+"/close",route=>{
    const {game_id,round}=route.request().postDataJSON();
    expect(round).toBe(1);
    history.find(g=>g.id===game_id)!.closure="closed";
    closed.push(game_id);
    if(game?.id===game_id) game=null;
    return route.fulfill({json:{ok:true}});
  });
  await page.goto("/");
  const click=(name:string)=>page.getByRole("button",{name,exact:true}).click();
  await click("Bình chọn sách");
  const finish=page.getByRole("button",{name:"Kết thúc bình chọn"});
  await click("Hủy bình chọn");
  await click("Quay lại");
  await expect(finish).toHaveCount(0);
  await click("Hủy bình chọn");
  await click("Xác nhận hủy");
  await expect(page.getByLabel("Tên hiển thị trên Shop")).toBeVisible();
  game=makeGame(8,"Sách tháng tám",null);
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await click("Chốt chung kết");
  await click("Xác nhận chốt vòng");
  await expect(page.locator(".bv-admin h3.bv-winning")).toContainText("Mắt biếc");
  await expect(page.getByRole("button",{name:"Hủy bình chọn"})).toHaveCount(0);
  await finish.click();
  await expect(page.getByRole("dialog")).toContainText("ẩn khỏi Shop");
  await click("Quay lại");
  expect(closed).toEqual([]);
  await finish.click();
  await click("Xác nhận kết thúc");
  await expect(page.getByLabel("Tên hiển thị trên Shop")).toBeVisible();
  await click("Lịch sử bình chọn");
  const dialog=page.getByRole("dialog",{name:"Lịch sử bình chọn"});
  await dialog.getByRole("button",{name:/Vòng đọc sách.*Đã hủy/}).click();
  await expect(dialog).toContainText("10 phiếu");
  await expect(dialog).not.toContainText("Quán quân");
  await click("Quay lại danh sách");
  await dialog.getByRole("button",{name:/Sách tháng tám.*Đã ẩn khỏi Shop/}).click();
  await expect(dialog).toContainText("Quán quân · Mắt biếc");
  await expect(finish).toHaveCount(0);
  await click("Quay lại danh sách");
  await dialog.getByRole("button",{name:/Cuộc thi cũ/}).click();
  await finish.click();
  await click("Xác nhận kết thúc");
  await expect(dialog).toBeHidden();
  expect(closed).toEqual([8,6]);
});

test("product groups keep a starred representative independent of member order across saves", async ({page})=>{
  await mockManagerSession(page);
  await mockProductNavigation(page);
  const path = "/api/v1/products/groups";
  const products = ["Bút đỏ","Bút xanh","Bút tím","Bút đen"].map((name,i)=>({
    code:"SP00"+(i+1),name,visible:i!==2,deleted:false,representative:false,group:i===3?5:null as number|null,
  }));
  const groups = [{id:5,name:"Nhóm khác",description:"",revision:1}];
  const writes:string[] = [];
  await page.route("**"+path+"/catalog",route=>route.fulfill({json:{products,groups}}));
  await page.route(url=>[path,path+"/6"].includes(url.pathname),async route=>{
    const request=route.request();
    const method=request.method();
    if(method==="DELETE"){
      expect(request.url()).toContain("/6?revision=2");
      groups.pop();
    }else{
      const data=request.postDataJSON();
      if (method==="POST"){
        expect(data).toEqual({name:"Bút màu",description:"**Mô tả chung**",products:["SP001","SP003","SP002"],representative_code:"SP002",revision:0});
        groups.push({id:6,name:data.name,description:data.description,revision:1});
      }else{
        expect(method).toBe("PUT");
        expect(data).toEqual({name:"Bút viết",description:"*Mô tả mới*",products:["SP003","SP002"],representative_code:"SP002",revision:1});
        groups[1]={id:6,name:data.name,description:data.description,revision:2};
      }
      for(const p of products){
        if(p.group!==5) p.group=data.products.includes(p.code)?6:null;
        p.representative=p.code===data.representative_code;
      }
      products.sort((a,b)=>data.products.indexOf(a.code)-data.products.indexOf(b.code));
    }
    writes.push(method);
    return route.fulfill({json:{id:6}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Sản phẩm",exact:true}).click();
  await page.getByRole("button",{name:"Nhóm sản phẩm",exact:true}).click();
  await expect(page.getByRole("heading",{name:"Nhóm sản phẩm",exact:true})).toBeVisible();
  const dialog = page.getByRole("dialog");
  const create = page.getByRole("button",{name:"Tạo nhóm mới"});
  await create.click();
  await expect(dialog).toHaveAccessibleName("Tạo nhóm mới");
  await expect(dialog.getByRole("combobox")).toHaveCount(0);
  await expect(dialog.getByRole("button",{name:/Chỉnh sửa|Lưu thay đổi|Giải tán/})).toHaveCount(0);
  await expect(dialog.getByText("Bút đen")).toHaveCount(0);
  await dialog.getByLabel("Tên nhóm trên Shop").fill("Bút màu");
  const groupText = dialog.getByLabel("Mô tả nhóm", {exact:true});
  await groupText.fill("X".repeat(4000));
  await groupText.selectText();
  await groupText.press("Control+b");
  await expect(dialog.getByRole("alert")).toContainText("Không đủ chỗ");
  await expect(groupText).toHaveValue("X".repeat(4000));
  await groupText.fill("Bút đỏ\nBút xanh");
  await groupText.selectText();
  await dialog.getByRole("button",{name:"Danh sách dấu đầu dòng"}).click();
  await expect(groupText).toHaveValue("- Bút đỏ\n- Bút xanh");
  await dialog.getByRole("button",{name:"Danh sách đánh số"}).click();
  await dialog.getByRole("button",{name:"Xem trước",exact:true}).click();
  await expect(dialog.locator(".formatted-description ol li")).toHaveText(["Bút đỏ","Bút xanh"]);
  await dialog.getByRole("button",{name:"In đậm",exact:true}).click();
  await expect(groupText).toHaveValue("1. **Bút đỏ**\n2. **Bút xanh**");
  await expect(dialog.locator(".formatted-description ol li strong")).toHaveText(["Bút đỏ","Bút xanh"]);
  await groupText.press("Control+b");
  await expect(groupText).toHaveValue("1. Bút đỏ\n2. Bút xanh");
  await groupText.fill("Mô tả chung");
  await groupText.selectText();
  await groupText.press("Control+b");
  await expect(dialog.locator(".formatted-description strong")).toHaveText("Mô tả chung");
  const search=dialog.getByRole("searchbox");
  await search.fill("but do");
  await dialog.getByRole("button",{name:/Bút đỏ/}).click();
  await search.clear();
  await search.fill("but");
  await dialog.getByRole("button",{name:"Thêm cả 2 kết quả"}).click();
  const order=dialog.locator('[aria-label="Thứ tự trong nhóm"] .group-choice > span');
  const blue=dialog.getByRole("button",{name:"Đặt làm đại diện Bút xanh"});
  const red=dialog.getByRole("button",{name:"Đặt làm đại diện Bút đỏ"});
  const original=await order.allTextContents();
  await expect(red).toHaveAttribute("aria-pressed","true");
  await blue.click();
  await expect(blue).toHaveAttribute("aria-pressed","true");
  await expect(red).toHaveAttribute("aria-pressed","false");
  expect(await order.allTextContents()).toEqual(original);
  await dialog.getByRole("button",{name:"Đưa lên Bút xanh"}).click();
  await expect(order.nth(1)).toContainText("Bút xanh");
  await expect(blue).toHaveAttribute("aria-pressed","true");
  await dialog.getByRole("button",{name:"Xếp theo tên A–Z"}).click();
  await expect(order).toHaveText([/Bút đỏ/,/Bút tím/,/Bút xanh/]);
  await expect(blue).toHaveAttribute("aria-pressed","true");
  await dialog.getByRole("button",{name:"Tạo nhóm"}).click();
  await expect(dialog).toBeHidden();
  const filter=page.getByRole("searchbox",{name:"Tìm nhóm sản phẩm"});
  await filter.fill("khong ton tai");
  await expect(page.getByText("Không tìm thấy nhóm phù hợp.")).toBeVisible();
  await filter.fill("SP003");
  const row=page.getByRole("row",{name:/Bút màu/});
  await expect(row).toBeVisible();
  await expect(page.getByText("Nhóm khác")).toBeHidden();
  await filter.fill("BUT MAU");
  await expect(page.getByRole("columnheader",{name:"Thao tác"})).toHaveCount(0);
  await expect(row.getByRole("button",{name:"Xem chi tiết"})).toHaveCount(0);
  await row.getByRole("cell").nth(1).click();
  await expect(dialog).toHaveAccessibleName("Chi tiết nhóm sản phẩm");
  await page.keyboard.press("Escape");
  await row.getByRole("button",{name:"Bút màu"}).press("Enter");
  await expect(dialog).toHaveAccessibleName("Chi tiết nhóm sản phẩm");
  await expect(dialog.getByRole("textbox")).toHaveCount(0);
  await expect(dialog.getByText("Mô tả chung")).toBeVisible();
  await expect(dialog.getByRole("listitem")).toHaveText([/Bút đỏ/,/Bút tím/,/Bút xanh.*Đại diện/]);
  await dialog.getByRole("button",{name:"Chỉnh sửa nhóm"}).click();
  await expect(blue).toHaveAttribute("aria-pressed","true");
  await dialog.getByRole("button",{name:"Bỏ Bút xanh"}).click();
  await expect(red).toHaveAttribute("aria-pressed","true");
  await dialog.getByLabel("Mô tả nhóm").fill("Không lưu");
  await dialog.getByRole("button",{name:"Hủy"}).click();
  await expect(dialog.getByText("Mô tả chung")).toBeVisible();
  await dialog.getByRole("button",{name:"Chỉnh sửa nhóm"}).click();
  await expect(groupText).toHaveValue("**Mô tả chung**");
  await expect(blue).toHaveAttribute("aria-pressed","true");
  await expect(order).toHaveText([/Bút đỏ/,/Bút tím/,/Bút xanh/]);
  await groupText.fill("Mô tả mới");
  await groupText.selectText();
  await dialog.getByRole("button",{name:"In nghiêng",exact:true}).click();
  await dialog.getByLabel("Tên nhóm trên Shop").fill("Bút viết");
  await dialog.getByRole("button",{name:"Bỏ Bút đỏ"}).click();
  await dialog.getByRole("button",{name:"Lưu thay đổi"}).click();
  await expect(dialog).toBeHidden();
  await filter.fill("but tim");
  await page.setViewportSize({width:375,height:812});
  await page.getByRole("row",{name:/Bút viết/}).click();
  await expect(dialog.locator(".formatted-description em")).toHaveText("Mô tả mới");
  await expect(dialog.getByRole("listitem")).toHaveText([/Bút tím/,/Bút xanh.*Đại diện/]);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  page.once("dialog",alert=>alert.accept());
  await dialog.getByRole("button",{name:"Giải tán nhóm"}).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByText("Không tìm thấy nhóm phù hợp.")).toBeVisible();
  await create.click();
  await expect(dialog.getByLabel("Tên nhóm trên Shop")).toHaveValue("");
  await expect(dialog.getByLabel("Mô tả nhóm")).toHaveValue("");
  await expect(dialog.getByRole("button",{name:"Tạo nhóm"})).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  expect(writes).toEqual(["POST","PUT","DELETE"]);
});

test("admin sees why the internal shipping switch is locked and can refresh it", async ({ page }) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/auth/me", route => route.fulfill({ json: {
    ...manager, user: { ...manager.user, username: "admin", role: "Quản trị hệ thống" },
  } }));
  const base = "/api/v1/online-orders";
  await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [], total: 0 } }));
  let ready = false;
  await page.route("**" + base + "/settings/internal-shipping", route => route.fulfill({ json: ready
    ? { available: true, enabled: false, fee: 30000 }
    : { available: false, reason: "Kiểm tra BOOKSTORE_GHN_SHOP_ID trong .env." } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  const toggle = page.getByRole("button", { name: "Bật giao nội bộ" });
  await expect(toggle).toBeVisible();
  await expect(toggle).toBeDisabled();
  await expect(page.locator(".internal-shipping")).toContainText("BOOKSTORE_GHN_SHOP_ID");
  ready = true;
  await page.locator(".online-orders-heading").getByRole("button", { name: "Làm mới" }).click();
  await expect(toggle).toBeEnabled();
  await expect(page.getByLabel("Phí mỗi đơn (đ)")).toHaveValue("30.000 đ");
});

test("admin switches internal shipping and can hand over an existing internal order after disabling it", async ({ page }) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/auth/me", route => route.fulfill({ json: {
    ...manager, user: { ...manager.user, username: "admin" },
  } }));
  const base = "/api/v1/online-orders", code = "DH-INTERNAL";
  const header = { order_code: code, created_at: "2026-12-18T06:45:14Z", status: "DANG_CHUAN_BI",
    payment_status: "COD_CHO_THU", receiver_name: "Khách thử nghiệm", subtotal: 150000,
    discount: 0, shipping_fee: 24000, total: 174000 };
  let settings = { enabled: false, fee: 30000 };
  await page.route("**" + base + "/settings/internal-shipping", route => {
    if (route.request().method() === "PUT") {
      expect(route.request().headers()["x-csrf-token"]).toBe("e2e-csrf-token");
      settings = route.request().postDataJSON();
    }
    return route.fulfill({ json: { available: true, ...settings } });
  });
  await page.route(url => url.pathname === base, route => route.fulfill({ json: { items: [header], total: 1 } }));
  await page.route("**" + base + "/" + code, route => route.fulfill({ json: {
    header, items: [], history: [], payments: [], shipments: [], ghn: null, internal_shipping: true,
    permissions: { can_manage: true, can_prepare: true, can_cancel: true },
  } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Đơn hàng online", exact: true }).click();
  const fee = page.getByLabel("Phí mỗi đơn (đ)");
  await fee.fill("5000001");
  await page.getByRole("button", { name: "Bật giao nội bộ" }).click();
  await expect(fee).toBeFocused();
  expect(settings.enabled).toBe(false);
  await fee.fill("24000");
  await expect(fee).toHaveValue("24.000 đ");
  await page.getByRole("button", { name: "Bật giao nội bộ" }).click();
  await expect(page.locator(".internal-shipping")).toContainText(/24[.,]000/);
  expect(settings).toEqual({ enabled: true, fee: 24000 });
  await page.getByRole("button", { name: "Tắt giao nội bộ" }).click();
  await expect(page.getByRole("button", { name: "Bật giao nội bộ" })).toBeVisible();
  expect(settings.enabled).toBe(false);
  await page.getByRole("button", { name: /DH-INTERNAL/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Đơn cũ chưa có thông tin GHN")).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "Bàn giao vận chuyển" })).toBeEnabled();
});

for (const scope of ["flash", "direct"]) {
test("product discounts with optional age filter · " + scope, async ({page}) => {
  await mockManagerSession(page);
  let saved: unknown;
  await page.route("**/api/v1/promotions**", route => {
    if (route.request().method()==="POST") {
      saved = route.request().postDataJSON();
      return route.fulfill({status:201,json:{created:true,makm:"KHO20"}});
    }
    if(route.request().url().endsWith("/voucher/products")) return route.fulfill({json:{items:[
      {code:"A",name:"Sách cũ",price:100000,cost:40000,stock:10,age_one:6,age_two:3},
      {code:"B",name:"Bút",price:20000,cost:7000,stock:5,age_one:0,age_two:0},
      {code:"C",name:"Sách khác",price:30000,cost:15000,stock:2,age_one:2,age_two:2,makm:"OTHER"},
    ]}});
    return route.fulfill({json:{items:[],permissions:{can_manage:true}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Khuyến mãi",exact:true}).click();
  await page.getByRole("button",{name:"Thêm khuyến mãi"}).click();
  const modal = page.getByRole("dialog");
  await modal.getByLabel("Phạm vi áp dụng").selectOption(scope);
  await modal.getByLabel("Mã khuyến mãi *").fill("KHO20");
  await modal.getByLabel("Tên chương trình *").fill("Tuần lễ đọc sách");
  await modal.getByLabel("Tỷ lệ giảm (%)").fill("20");
  await expect(modal.getByRole("checkbox",{name:/Sách khác/})).toBeDisabled();
  if (scope === "flash") {
    await modal.getByLabel("Tuổi tồn kho").selectOption("2");
    await modal.getByRole("button",{name:"Áp dụng cho 1 kết quả"}).click();
    await expect(modal.getByText("80.000 đ",{exact:true})).toBeVisible();
  } else {
    await expect(modal.getByLabel("Tuổi tồn kho")).toHaveValue("");
    await modal.getByRole("checkbox",{name:/Bút/}).check();
    await expect(modal.getByText("16.000 đ",{exact:true})).toBeVisible();
  }
  await modal.getByRole("button",{name:"Tạo khuyến mãi"}).click();
  await expect.poll(()=>saved).toMatchObject({scope,discount_rate:"20.00",is_public:false,
    items:[{product_code:scope==="flash"?"A":"B",kind:"percent",value:"20"}]});
});
}

test("member chart groups filtered totals and switches measures", async ({page}) => {
  await mockManagerSession(page);
  const item = {key:"members",title:"Hội viên Shop",no_date:true,search:true};
  await page.route("**/api/v1/reports",route=>route.fulfill({json:{groups:[{title:"Shop",items:[item]}]}}));
  await page.route("**/api/v1/reports/members?*",route=>route.fulfill({json:{
    ...dailySales,...item,headers:["Mã hội viên","Họ tên","Hạng","Đơn trong năm","Chi tiêu trong năm","Đơn còn thiếu","Tiền còn thiếu","Gần nhất"],
    rows:[["KH01","An","Bạc",2,1000000,100,200,null],["KH02","Bình","Bạc",3,1200000,120,180,null]],
    totals:{3:5,4:2200000},sum_cols:[3,4],money_cols:[4,6],number_cols:[3,5],date_cols:[7],
  }}));
  await page.goto("/");
  await page.getByRole("button",{name:"BÁO CÁO",exact:true}).click();
  await page.getByRole("button",{name:"Trung tâm báo cáo"}).click();
  const chart=page.locator(".report-chart");
  await expect(chart.locator("li")).toHaveText(["Bạc2.200.000 đ"]);
  await page.getByRole("button",{name:"Số đơn trong năm"}).click();
  await expect(chart.locator("li")).toHaveText(["Bạc5"]);
  await page.getByRole("button",{name:"Số hội viên"}).click();
  await expect(chart.locator("li")).toHaveText(["Bạc2"]);
  await expect(page.getByRole("button",{name:/Tất cả số liệu/})).toHaveCount(0);
  await page.getByRole("button",{name:"Bộ lọc",exact:true}).click();
  await page.getByLabel("Hạng hội viên").selectOption("2");
  await expect(chart).toBeHidden();
  const request=page.waitForRequest("**/api/v1/reports/members?tier=2");
  await page.getByRole("button",{name:"Xem báo cáo"}).click();
  await request;
  await expect(chart).toBeVisible();
  await expect(chart.locator("li")).toHaveText(["Bạc2"]);
});

test("product list removes an expired MAKM and refreshes the offer when it returns", async ({page}) => {
  await mockManagerSession(page);
  await mockProductNavigation(page);
  await page.clock.install();
  let active = true;
  const product = {masp:"SP01", tensp:"Sách mới", loai:"Sách", dvt:"Cuốn", giaban:100000, slton:4};
  await page.route(url => url.pathname === "/api/v1/products", route => route.fulfill({json:{items:[{
    ...product, ...(active ? {makm:"FSCW", offer_price:80000, offer_scope:"flash", offer_remaining_ms:5000}
      : {makm:null, offer_price:null, offer_scope:null}),
  }]}}));
  await page.goto("/");
  await page.getByRole("button", {name:"Sản phẩm", exact:true}).click();
  const code = page.locator('.product-table td[data-label="MAKM"]');
  const filter = page.getByLabel("Khuyến mãi sản phẩm");
  await expect(code).toContainText("FSCW");
  await expect(code).toContainText("80.000");
  active = false;
  await page.clock.fastForward(6000);
  await expect(code).toHaveText("—");
  await filter.selectOption("linked");
  await expect(page.getByText("Không có sản phẩm phù hợp.")).toBeVisible();
  await filter.selectOption("none");
  await expect(code).toHaveText("—");
  active = true;
  await page.clock.fastForward(61000);
  await expect(code).toHaveCount(0);
  await filter.selectOption("flash");
  await expect(code).toContainText("FSCW");
});

test("product list combines category, publisher and stock and switches to a brand", async ({page})=>{
  await mockManagerSession(page);
  await mockProductNavigation(page);
  const book={loai:"Sách",dvt:"Cuốn",giaban:80000,slton:5,categories:["Văn học","Thiếu nhi"],publisher:"Kim Đồng"};
  await page.route(url=>url.pathname==="/api/v1/products",route=>route.fulfill({json:{items:[
    {...book,masp:"FA",tensp:"Sách A"}, {...book,masp:"FB",tensp:"Sách B",publisher:"NXB Trẻ"},
    {...book,masp:"FC",tensp:"Sách C",slton:0},
    {masp:"FD",tensp:"Bút đỏ",loai:"Sản phẩm khác",brand:"Thiên Long",dvt:"Cây",giaban:8000,slton:3},
  ]}}));
  await page.goto("/");
  await page.getByRole("button",{name:"Sản phẩm",exact:true}).click();
  const filters=page.locator(".stock-controls");
  const names=page.locator(".product-table .product-name-cell button");
  await filters.getByLabel("Danh mục").selectOption("Thiếu nhi");
  await filters.getByLabel("Nhà xuất bản").selectOption("Kim Đồng");
  await expect(names).toHaveText(["Sách A","Sách C"]);
  await filters.getByLabel("Lượng tồn").selectOption("in");
  await expect(names).toHaveText(["Sách A"]);
  await filters.getByLabel("Thương hiệu").selectOption("Thiên Long");
  await expect(names).toHaveText(["Bút đỏ"]);
  await filters.getByRole("button",{name:"Xóa bộ lọc"}).click();
  await expect(names).toHaveCount(4);
});

test("report chart orders periods, shows losses and switches to the full channel mix",async({page})=>{
  await mockManagerSession(page);
  const item={key:"actual_profit",title:"Lợi nhuận theo kênh",period:true};
  const report={...dailySales,...item,
    headers:["Ngày","Kênh","Tiền hàng","Giảm giá","Hoàn tiền","Doanh thu sau hoàn","Giá vốn","Hàng hỏng","Lợi nhuận gộp","Biên gộp","Dòng thiếu giá vốn"],
    rows:[["2026-12-02","Shop",100,0,0,100,220,0,-120,-120,0],
      ["2026-12-01","Tại quầy",700,0,0,700,400,0,300,42.86,0],
      ["2026-12-01","Shop",200,0,0,200,100,0,100,50,0]],
    totals:{2:1000,3:0,4:0,5:1000,6:720,7:0,8:280,10:0},
    money_cols:[2,3,4,5,6,7,8],number_cols:[10],sum_cols:[2,3,4,5,6,7,8,10],date_cols:[0],percent_cols:[9],
  };
  await page.route("**/api/v1/reports",route=>route.fulfill({json:{groups:[{title:"Kinh doanh",items:[item]}]}}));
  await page.route("**/api/v1/reports/actual_profit?*",route=>route.fulfill({json:report}));
  await page.goto("/");
  await page.getByRole("button",{name:"BÁO CÁO",exact:true}).click();
  await page.getByRole("button",{name:"Trung tâm báo cáo"}).click();
  await expect(page.locator(".chart-plot polyline")).toBeVisible();
  await expect(page.locator(".chart-readout")).toBeHidden();
  await page.getByRole("button",{name:"02/12/2026 · -120 đ"}).hover();
  await expect(page.locator(".chart-readout")).toHaveText("02/12/2026-120 đ");
  await page.locator(".chart-title").hover();
  await expect(page.locator(".chart-readout")).toBeHidden();
  await expect(page.locator(".chart-change")).toContainText("Giảm 130%");
  await page.getByRole("button",{name:"01/12/2026 · 400 đ"}).focus();
  await expect(page.locator(".chart-readout")).toHaveText("01/12/2026400 đ");
  await page.getByRole("button",{name:"Biểu đồ cột"}).click();
  await expect(page.locator(".time-bar.negative")).toHaveCount(1);
  await page.getByLabel("Nhóm theo").selectOption("1");
  await expect(page.locator(".chart-ranking .negative")).toHaveCount(1);
  await expect(page.getByRole("button",{name:"Biểu đồ tỷ trọng"})).toHaveCount(0);
  await page.getByRole("button",{name:"Biểu đồ cột"}).click();
  await expect(page.locator(".chart-columns .time-bar.negative")).toHaveCount(1);
  await expect(page.locator(".chart-columns .chart-x")).toHaveText(["Tại quầy","Shop"]);
  await page.getByRole("button",{name:"Biểu đồ thanh ngang"}).click();
  await page.getByRole("button",{name:"Ưu tiên thấp nhất"}).click();
  await expect(page.locator(".chart-ranking li").first()).toHaveText("Shop-20 đ");
  await page.locator(".report-summary").getByRole("button",{name:"Doanh thu sau hoàn"}).click();
  await page.getByRole("button",{name:"Biểu đồ tỷ trọng"}).click();
  await expect(page.locator(".chart-key")).toContainText("Tại quầy70%700 đ");
  await expect(page.locator(".chart-key")).toContainText("Shop30%300 đ");
  const ring=page.locator(".chart-main .chart-ring");
  const box=(await ring.boundingBox())!;
  for(const [x,label] of [[0.09,"Shop300 đ · 30%"],[0.91,"Tại quầy700 đ · 70%"]] as const){
    await ring.hover({position:{x:box.width*x,y:box.height/2}});
    await expect(ring.getByRole("tooltip")).toHaveText(label);
  }
  await ring.hover();
  await expect(ring.getByRole("tooltip")).toHaveCount(0);
  await expect(ring).toHaveText("");
  await expect(page.locator(".chart-main .chart-readout")).toHaveCount(0);
  await ring.locator("path").last().focus();
  await expect(ring.getByRole("tooltip")).toHaveText("Shop300 đ · 30%");
  for(const width of [320,390,768,1280]){
    await page.setViewportSize({width,height:840});
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});

test("managers can review automatic Shop labels, override both and return to automatic", async ({page})=>{
  await mockManagerSession(page);
  await mockProductNavigation(page);
  const rows = [
    {code:"B1",name:"Bút mực",date:"2026-11-12",sold:42,rank:1,book:false},
    {code:"S1",name:"Đất rừng phương Nam",date:"2026-12-22",sold:3,rank:2,book:true},
    {code:"X",name:"Thước",date:null,sold:0,rank:3,book:false},
  ];
  const items = rows.map(({name,code,date,sold,rank,book})=>({
    code, group_id:null, name, last_import:date && date+"T12:00:00", sold, rank, members:[{name,code,book}],
    auto_trending:code==="S1",auto_popular:code==="B1",revision:null,trending:null,popular:null,
  }));
  await page.route("**/api/v1/products/shop-labels",route=>{
    const request=route.request();
    if(request.method()==="PUT"){
      expect(request.headers()["x-csrf-token"]).toBe("e2e-csrf-token");
      const {changes}=request.postDataJSON();
      expect(changes).toHaveLength(1);
      for(const change of changes) Object.assign(items.find(i=>i.code===change.code)!,change,{revision:"1234567812345678"});
      return route.fulfill({json:{updated:1}});
    }
    return route.fulfill({json:{items}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Sản phẩm",exact:true}).click();
  const launch=page.getByRole("button",{name:"Nhãn Shop",exact:true});
  const modal=page.getByRole("dialog",{name:"Nhãn sản phẩm"});
  const button=(name:string)=>modal.getByRole("button",{name,exact:true});
  const row=modal.getByRole("group",{name:rows[1].name,exact:true});
  const mode=(name:string)=>row.getByRole("button",{name,exact:true});
  const list=modal.locator(".trend-product strong");
  await launch.click();
  await expect(list).toHaveText([rows[1].name,rows[0].name,rows[2].name]);
  await button("Nhập mới nhất").click();
  await expect(list).toHaveText(rows.map(r=>r.name));
  await modal.getByRole("searchbox").fill("dat rung");
  await expect(list).toHaveText([rows[1].name]);
  await expect(row).toContainText("Có nhãn");
  await mode("Luôn ẩn").click();
  await expect(row).toContainText("Không gắn");
  await modal.getByRole("searchbox").clear();
  await button("Phổ biến").click();
  await expect(list).toHaveText(rows.map(r=>r.name));
  await expect(row).toContainText("3 đã bán");
  await mode("Luôn hiện").click();
  await button("Lưu thay đổi").click();
  await expect(modal).toBeHidden();
  expect(items[1]).toMatchObject({trending:false,popular:true});
  await launch.click();
  await page.setViewportSize({width:320,height:640});
  await expect(button("Lưu thay đổi")).toBeInViewport({ratio:1});
  await button("Ngoại lệ").click();
  await expect(list).toHaveText([rows[1].name]);
  expect(await modal.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  await expect(mode("Luôn ẩn")).toHaveAttribute("aria-pressed","true");
  await mode("Tự động").click();
  await button("Phổ biến").click();
  await mode("Tự động").click();
  await button("Lưu thay đổi").click();
  await expect(modal).toBeHidden();
  expect(items[1]).toMatchObject({trending:null,popular:null});
});

test("warehouse staff can edit products without managing Shop labels", async ({ page }) => {
  await mockManagerSession(page);
  await mockProductNavigation(page);
  await page.route("**/api/v1/auth/me", route => route.fulfill({json:{
    ...manager,user:{...manager.user,username:"KHO1",role:"Nhân viên kho"},permissions:["products","home"],
  }}));
  await page.goto("/");
  await page.getByRole("button",{name:"Sản phẩm",exact:true}).click();
  await expect(page.getByRole("button",{name:"Thêm sản phẩm",exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Nhãn Shop",exact:true})).toHaveCount(0);
});


test("promotion list shows a sortable type column matching all seven scope options", async ({page}) => {
  await mockManagerSession(page);
  const types = ["direct", "flash", "pos", "shop", "shipping", "items", "both"];
  const items = types.map((scope, i) => ({
    makm:"KM0"+i, tenkm:"Ưu đãi "+i, tylegiam:15, scope, is_deleted:false,
    trangthai:i === 1 ? "Sắp diễn ra" : "Đang áp dụng",
    ngaybd:"2026-10-01T00:00:00", ngaykt:"2026-12-20T00:00:00",
  }));
  await page.route("**/api/v1/promotions?*", route => route.fulfill({json:{items,permissions:{can_manage:true}}}));
  await page.goto("/");
  await page.getByRole("button", {name:"Khuyến mãi", exact:true}).click();
  const table = page.locator(".promotion-list-table");
  const header = table.getByRole("button", {name:"Loại khuyến mãi"});
  await expect(table.locator("th")).toHaveCount(7);
  const labels = await page.getByLabel("Lọc phạm vi").locator("option").allTextContents();
  const typeCells = table.locator("tbody td:nth-child(3)");
  await expect(typeCells).toHaveText(labels.slice(1));
  await expect(table.locator("tbody td:nth-child(2)")).toHaveText(items.map(item => item.tenkm));
  await expect(table.getByText("Sắp diễn ra")).toHaveCSS("background-color", "rgb(224, 242, 254)");
  await header.click();
  await expect(typeCells.first()).toHaveText("Cả hai kênh · Toàn đơn");
  await header.click();
  await expect(typeCells.first()).toHaveText("Tại quầy · Toàn hóa đơn");
  await page.getByLabel("Lọc phạm vi").selectOption("direct");
  await expect(typeCells).toHaveText(["Shop · Giảm tự động theo %"]);
  await page.getByLabel("Lọc trạng thái").selectOption({label:"Đã kết thúc"});
  await expect(table.locator(".empty-cell")).toHaveAttribute("colspan", "7");
});

test("promotion list includes stopped campaigns by default and only ended campaigns are red", async ({page}) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/promotions?*", route=>{
    const all=new URL(route.request().url()).searchParams.get("show_inactive")==="true";
    const items=["Đang áp dụng","Đã kết thúc","Ngừng áp dụng"].slice(0,all?3:2).map((trangthai,i)=>({
      makm:"KM0"+i,tenkm:"Sách tháng "+i,tylegiam:20,scope:"shop",is_deleted:i===2,trangthai,
      ngaybd:"2026-10-01T00:00:00",ngaykt:"2026-12-20T00:00:00",
    }));
    return route.fulfill({json:{items,permissions:{can_manage:true}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Khuyến mãi",exact:true}).click();
  const inclusion = page.getByRole("checkbox",{name:/Hiện cả khuyến mãi/});
  await expect(inclusion).toBeChecked();
  const badge=(text:string)=>page.locator(".supplier-status").filter({hasText:text});
  await expect(badge("Đã kết thúc")).toHaveCSS("color","rgb(181, 31, 43)");
  await expect(badge("Đang áp dụng")).toHaveClass(/supplier-status-active/);
  await expect(badge("Ngừng áp dụng")).toHaveClass(/supplier-status-inactive/);
  await inclusion.uncheck();
  await expect(badge("Ngừng áp dụng")).toHaveCount(0);
});
test("counter member lookup, clear and enroll before saving a paired invoice",async({page})=>{
  const {pos,saved}=await openScannerInvoice(page);
  await pos.getByLabel("Tìm sản phẩm").fill("SP01");
  await pos.getByLabel("Tìm sản phẩm").press("Enter");
  await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue("1");
  const contact=pos.getByLabel("Số điện thoại hoặc email");
  const save=pos.getByRole("button",{name:"Lưu hóa đơn"});
  await contact.fill("an@example.test");
  await contact.press("Enter");
  await expect(pos.getByText("Nguyễn An · Đồng")).toBeVisible();
  await pos.getByRole("button",{name:"Bỏ hội viên"}).click();
  await contact.fill("0912345678");
  await pos.getByRole("button",{name:"Tra hội viên"}).click();
  await expect(save).toBeDisabled();
  await pos.getByLabel("Họ tên khách hàng").fill("Nguyễn An");
  const enroll=pos.getByRole("button",{name:"Tạo hồ sơ và chọn"});
  const email=pos.getByLabel("Email (bắt buộc)");
  await expect(pos.getByLabel("Số điện thoại (tùy chọn)")).toHaveValue("0912345678");
  await expect(enroll).toBeDisabled();
  await email.fill("thieu@tenmien");
  await email.press("Enter");
  await expect(enroll).toBeDisabled();
  await email.fill("khach@example.test");
  await enroll.click();
  await expect(pos.getByText("Nguyễn An · Đồng")).toBeVisible();
  await pos.getByLabel("Tiền khách đưa").fill("40000");
  await expect(save).toBeEnabled();
  await save.click();
  await expect.poll(()=>saved.length).toBe(1);
  expect(saved[0]).toMatchObject({customer_code:"KH01"});
  expect(JSON.stringify(saved[0])).not.toContain("0912345678");
});

test("counter enrollment accepts an email without a phone number",async({page})=>{
  const {pos}=await openScannerInvoice(page);
  const contact=pos.getByLabel("Số điện thoại hoặc email");
  await contact.fill("moi@example.test");
  await contact.press("Enter");
  await expect(pos.getByLabel("Email (bắt buộc)")).toHaveValue("moi@example.test");
  await expect(pos.getByLabel("Số điện thoại (tùy chọn)")).toHaveValue("");
  await pos.getByLabel("Họ tên khách hàng").fill("Nguyễn An");
  const submit=page.waitForRequest(r=>r.url().endsWith("/member")&&r.method()==="POST");
  await pos.getByRole("button",{name:"Tạo hồ sơ và chọn"}).click();
  expect((await submit).postDataJSON().details).toEqual({contact:"moi@example.test",full_name:"Nguyễn An"});
  await expect(pos.getByText("Nguyễn An · Đồng")).toBeVisible();
});

test("stock issues restore a draft and require a reason only for other issues",async({page})=>{
  await mockManagerSession(page);
  const lookups={employee:{manv:"NV01",tennv:"Hà"},suppliers:[{code:"N1",name:"Nhà sách"}],
    products:[{masp:"SP01",tensp:"Sách",stock:2,dvt:"Cuốn",price:20000,vat:8}]};
  await page.route("**/api/v1/issue-drafts",route=>route.request().method()==="GET"
    ?route.fulfill({json:{items:[]}}):route.fulfill({status:503}));
  await page.route("**/api/v1/scan-links/stock_issues/start",route=>route.fulfill({status:503}));
  await page.route("**/api/v1/stock-issues?*",route=>route.fulfill({json:{items:[],permissions:{can_create:true,can_cancel:false}}}));
  await page.route("**/api/v1/stock-issues/lookups",route=>route.fulfill({json:lookups}));
  await page.route("**/api/v1/stock-issues",route=>route.fulfill({json:{code:"PX01"}}));
  await page.route("**/api/v1/stock-issues/PX01",route=>route.fulfill({json:{code:"PX01",kind:"TANG",
    issued_at:"2026-01-02T03:04:00",employee_name:"Hà",reason:null,items:[],quantity:1,value:20000}}));
  await page.goto("/");
  await page.getByRole("button",{name:"Phiếu xuất",exact:true}).click();
  await page.getByRole("button",{name:"Tạo phiếu xuất"}).click();
  const form=page.locator(".stock-issue"),review=form.getByRole("button",{name:"Kiểm tra phiếu"});
  const reason=form.getByLabel("Lý do xuất"),kind=form.getByLabel("Loại xuất");
  await expect(form.getByLabel("Nhân viên lập")).toHaveValue("Hà (NV01)");
  await form.getByLabel("Tìm sản phẩm").fill("SP01");
  await form.getByLabel("Tìm sản phẩm").press("Enter");
  for(const value of ["HUY","NOI_BO","TANG"]){
    await kind.selectOption(value);
    await expect(review).toBeEnabled();
    await expect(reason).not.toHaveAttribute("required");
  }
  await kind.selectOption("TRA_NCC");
  await expect(review).toBeDisabled();
  await form.getByRole("combobox",{name:"Nhà cung cấp",exact:true}).fill("N1");
  await form.getByRole("option",{name:/Nhà sách/}).click();
  await expect(review).toBeEnabled();
  await kind.selectOption("KHAC");
  await expect(reason).toHaveAttribute("required");
  await reason.fill("  ");
  await expect(review).toBeDisabled();
  await reason.fill("Trưng bày");
  await expect(review).toBeEnabled();
  await form.getByRole("button",{name:"Lưu nháp và đóng"}).click();
  await page.getByRole("button",{name:"Bản nháp",exact:true}).click();
  await page.getByRole("button",{name:"Mở lại"}).click();
  await expect(kind).toHaveValue("KHAC");
  await expect(reason).toHaveValue("Trưng bày");
  await kind.selectOption("TANG");
  await reason.fill("");
  await review.click();
  const sent=page.waitForRequest(r=>r.method()==="POST"&&r.url().endsWith("/stock-issues"));
  await page.getByRole("button",{name:"Xác nhận xuất"}).click();
  expect((await sent).postDataJSON()).toMatchObject({kind:"TANG",supplier_code:null,reason:null,items:[{product_code:"SP01",quantity:1}]});
});

test("stock issues filter, sort, print and edit with the original quantity and cost",async({page})=>{
  await mockManagerSession(page);
  const row={code:"PX02",employee_name:"Hà",employee_code:"NV01",issued_at:"2026-01-02T03:04:00",
    kind:"TANG",quantity:2,value:"40000",version:2,cancelled_at:null,reason:null};
  let locked=false;
  await page.route("**/api/v1/stock-issues?*",route=>route.fulfill({json:{
    items:[row,{...row,code:"PX01",kind:"HUY",value:"9000"}],permissions:{can_create:true,can_cancel:true}}}));
  await page.route("**/api/v1/stock-issues/PX02",route=>route.fulfill({json:route.request().method()==="PUT"
    ?{code:"PX02",updated:true}:{...row,items:[{product_code:"SP01",name:"Sách",unit:"Cuốn",quantity:2,cost:20000}],
      permissions:{can_edit_header:true,can_edit_details:!locked,has_later_stock_movement:locked,can_cancel:true}}}));
  await page.route("**/api/v1/stock-issues/lookups",route=>route.fulfill({json:{suppliers:[],products:[]}}));
  await page.route("**/api/v1/scan-links/stock_issues/start",route=>route.fulfill({status:503}));
  await page.goto("/");
  await page.getByRole("button",{name:"Phiếu xuất",exact:true}).click();
  await page.getByLabel("Lọc nhanh").selectOption("today");
  await page.getByLabel("Loại xuất").selectOption("TANG");
  await expect(page.locator(".table-footer")).toContainText("Tổng số phiếu xuất: 1");
  await page.getByRole("button",{name:"Xóa lọc"}).click();
  await expect(page.locator(".table-footer")).toContainText("Tổng số phiếu xuất: 2");
  await page.getByRole("button",{name:/Giá vốn/}).click();
  await expect(page.locator(".issue-list tbody tr").first()).toContainText("PX01");
  await page.getByRole("button",{name:"PX02"}).click();
  const modal=page.locator(".issue-details");
  const paper=await printVoucher(page,"PHIẾU XUẤT KHO",row.employee_name);
  await expect(modal).toBeHidden();
  await expect(paper.getByText("SP01")).toBeVisible();
  await expect(paper.locator(".voucher-totals dd")).toHaveText("40,000");
  await expect(paper.locator("footer em")).toHaveText("Bốn mươi nghìn đồng.");
  await page.emulateMedia({media:"screen"});
  await page.getByRole("button",{name:"Đóng xem trước"}).click();
  await modal.getByRole("button",{name:"Chỉnh sửa"}).click();
  const form=page.locator(".stock-issue");
  await expect(form.getByLabel("Tăng số lượng xuất SP01")).toBeDisabled();
  await form.getByLabel("Giảm số lượng xuất SP01").click();
  await expect(form.locator(".pos-import-total")).toContainText("20.000 đ");
  await form.getByRole("button",{name:"Kiểm tra thay đổi"}).click();
  const sent=page.waitForRequest(r=>r.method()==="PUT"&&r.url().endsWith("/stock-issues/PX02"));
  locked=true;
  await page.getByRole("button",{name:"Lưu thay đổi"}).click();
  expect((await sent).postDataJSON()).toEqual({kind:"TANG",version:2,reason:null,supplier_code:null,
    items:[{product_code:"SP01",quantity:1}]});
  await modal.getByRole("button",{name:"Chỉnh sửa"}).click();
  await expect(form.getByLabel("Số lượng xuất SP01",{exact:true})).toBeDisabled();
  await form.getByLabel("Loại xuất").selectOption("KHAC");
  await expect(form.getByRole("button",{name:"Kiểm tra thay đổi"})).toBeDisabled();
  await form.getByLabel("Lý do xuất").fill("Hàng mẫu");
  await form.getByRole("button",{name:"Kiểm tra thay đổi"}).click();
  const header=page.waitForRequest(r=>r.method()==="PUT"&&r.url().endsWith("/stock-issues/PX02"));
  await page.getByRole("button",{name:"Lưu thay đổi"}).click();
  expect((await header).postDataJSON()).toEqual({kind:"KHAC",version:2,reason:"Hàng mẫu",supplier_code:null});
});

test("stock issues confirm quantities, require a supplier and record cancellation",async({page})=>{
  await mockManagerSession(page);
  await page.route("**/api/v1/issue-drafts",route=>route.fulfill({status:503}));
  await page.route("**/api/v1/scan-links/stock_issues/start",route=>route.fulfill({status:503}));
  const issue={code:"PX01",employee_name:"Quản lý",issued_at:"2026-08-01T11:15:00",reason:"Bìa rách",
    kind:"HUY",quantity:2,value:40000,version:3,cancelled_at:null as string|null,
    items:[{product_code:"SP01",name:"Sách Văn học",unit:"Cuốn",quantity:2,cost:20000}]};
  const writes:unknown[]=[];
  await page.route("**/api/v1/stock-issues**",route=>{
    const request=route.request(),path=new URL(request.url()).pathname;
    if(path.endsWith("/lookups"))return route.fulfill({json:{suppliers:[{code:"N01",name:"Nhà sách Trẻ"}],
      products:[{masp:"SP01",tensp:"Sách Văn học",stock:2,dvt:"Cuốn",price:20000,vat:8}]}});
    if(request.method()==="POST"){
      writes.push(request.postDataJSON());
      if(path.endsWith("/cancel"))issue.cancelled_at="2026-08-01T11:18:00";
      return route.fulfill({json:{code:issue.code}});
    }
    if(path.endsWith("/PX01"))return route.fulfill({json:issue});
    return route.fulfill({json:{items:writes.length?[issue]:[],permissions:{can_create:true,can_cancel:true}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Phiếu xuất",exact:true}).click();
  await page.getByRole("button",{name:"Tạo phiếu xuất"}).click();
  const form=page.locator(".stock-issue");
  const input=form.getByLabel("Tìm sản phẩm");
  await input.fill("SP01");await input.press("Enter");
  const plus=form.getByRole("button",{name:"Tăng số lượng xuất SP01"});
  await plus.click();await expect(plus).toBeDisabled();
  await form.getByLabel("Lý do xuất").fill("Bìa rách");
  await form.getByLabel("Loại xuất").selectOption("TRA_NCC");
  const review=form.getByRole("button",{name:"Kiểm tra phiếu"});
  await expect(review).toBeDisabled();
  await form.getByRole("combobox",{name:"Nhà cung cấp"}).fill("N01");
  await form.getByRole("option",{name:/Nhà sách Trẻ/}).click();
  await expect(review).toBeEnabled();
  await form.getByLabel("Loại xuất").selectOption("HUY");
  await page.setViewportSize({width:390,height:820});
  await expect.poll(()=>form.evaluate(e=>e.scrollWidth<=e.clientWidth+1)).toBe(true);
  await review.click();
  expect(writes).toHaveLength(0);
  await page.getByRole("button",{name:"Xác nhận xuất"}).click();
  const dialog=page.getByRole("dialog",{name:"Chi tiết phiếu xuất PX01"});
  await expect(dialog).toContainText("40.000 đ");
  expect(writes[0]).toMatchObject({kind:"HUY",reason:"Bìa rách",items:[{product_code:"SP01",quantity:2}]});
  await dialog.getByRole("button",{name:"Hủy phiếu xuất"}).click();
  await dialog.getByLabel("Lý do hủy phiếu").fill("Ghi nhầm");
  await dialog.getByRole("button",{name:"Hủy và hoàn kho"}).click();
  await expect(page.getByText("Đã hủy",{exact:true})).toBeVisible();
  expect(writes[1]).toEqual({reason:"Ghi nhầm",version:3});
});

const member = {
  code:"KH000001", name:"Nguyễn Minh Anh", phone:"0912345678", email:"minhanh@example.test",
  status:"HOAT_DONG", from_counter:false, tier:2, orders:5, spend:1240000, next_orders:15, next_spend:3000000, year:2026,
};
const storePurchase = {
  channel:"pos", code:"HD000013", created_at:"2026-04-25T14:30:00", status:"HOAN_MOT_PHAN",
  payment:"TIEN_MAT", total:300000, discount:0, shipping:0, refunded:100000, annual_credit:200000,
  lines:[{code:"SP001",name:"Sổ tay bìa cứng",quantity:3,price:100000}],
};
const shopPurchase = {
  channel:"online", code:"DH000028", created_at:"2026-04-18T10:32:00", delivered_at:"2026-04-21T09:05:00",
  status:"DA_GIAO", payment:"COD_DA_THU", total:390000, discount:30000, shipping:20000, refunded:0,
  annual_credit:370000, lines:[{code:"SP002",name:"Lịch sử Việt Nam",quantity:2,price:200000}],
};

test("customer directory shows annual totals and purchase details for both channels", async ({page}) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/auth/me", r=>r.fulfill({json:{...manager,permissions:[...manager.permissions,"customers"]}}));
  const profiles = [member,
    {...member,code:"KH000002",name:"Trần Minh Quân",tier:4,email:"quantran@example.test",phone:"0934567890",orders:82,spend:16303000},
    {...member,code:"KH000003",name:"Lê Thùy Linh",tier:3,email:"linh.le@example.test",phone:"0978787888",orders:18,spend:4250000},
    {...member,code:"KH000004",name:"Phạm Vân",tier:1,email:null,phone:"0977343478",orders:2,spend:495000},
    {...member,code:"KH000005",name:"Hoàng Nguyễn Phương Thảo",tier:1,email:"phuongthao.nguyen@example.test",phone:null,orders:0,spend:0}];
  await page.route("**/api/v1/customers/search", r=>{
    const query=r.request().postDataJSON();
    const items=profiles.filter(c=>(!query.tier||c.tier===query.tier)&&c.name.includes(query.keyword));
    if(query.sort==="spend") items.sort((a,b)=>b.spend-a.spend);
    return r.fulfill({json:{items,total:items.length}});
  });
  await page.route("**/api/v1/customers/KH000001/purchases?*", r=>{
    const params=new URL(r.request().url()).searchParams;
    const orders=[storePurchase, shopPurchase,
      {...storePurchase,code:"HD000009",created_at:"2025-02-02T09:00:00",status:"DA_HUY",refunded:0,annual_credit:null}];
    const items=orders.filter(o=>(params.get("channel")==="all"||params.get("channel")===o.channel)
      &&(params.get("credited")==="false"||o.annual_credit!==null));
    return r.fulfill({json:{customer:member,items,total:items.length}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Khách hàng",exact:true}).click();
  const directory=page.getByRole("region",{name:"Quản lý khách hàng"});
  await expect(directory.getByText("Chi tiêu 2026")).toBeVisible();
  await expect(directory.getByText("Kim cương",{exact:true}).last()).toBeVisible();
  expect(await directory.getByRole("searchbox").evaluate(el=>parseFloat(getComputedStyle(el).paddingLeft))).toBeGreaterThan(28);
  await page.getByLabel("Sắp xếp khách hàng").selectOption("spend");
  await expect(directory.locator(".customer-row").first()).toContainText("Trần Minh Quân");
  const search=directory.getByRole("searchbox");
  await search.fill("Minh");
  await search.press("Enter");
  await expect(directory.locator(".customer-row")).toHaveCount(2);
  await page.getByLabel("Hạng hội viên").selectOption("2");
  await expect(directory.locator(".customer-row")).toHaveCount(1);
  await directory.getByRole("button",{name:/Nguyễn Minh Anh/}).click();
  const dialog=page.getByRole("dialog",{name:"Khách hàng Nguyễn Minh Anh"});
  await expect(dialog.getByText("1.240.000 đ")).toBeVisible();
  await expect(dialog.getByText("Để lên hạng Vàng, cần thêm 10 đơn và 1.760.000 đ.")).toBeVisible();
  await expect(dialog.locator("summary")).toHaveCount(3);
  await dialog.getByRole("button",{name:"Tại quầy"}).click();
  await expect(dialog.locator("summary")).toHaveCount(2);
  await dialog.getByLabel("Chỉ đơn tính hạng 2026").check();
  await expect(dialog.locator("summary")).toHaveCount(1);
  await dialog.locator("summary").click();
  await expect(dialog.getByText("Sổ tay bìa cứng")).toBeVisible();
  await expect(dialog.getByText("200.000 đ")).toBeVisible();
  await expect(dialog.getByText("Đã hoàn",{exact:true})).toBeVisible();
  await dialog.getByRole("button",{name:"Online"}).click();
  await dialog.locator("summary").filter({hasText:"DH000028"}).click();
  await expect(dialog.getByText("Giao thành công · 21/04/2026 · 09:05")).toBeVisible();
  await expect(dialog.getByText("370.000 đ")).toBeVisible();
  await page.setViewportSize({width:390,height:820});
  await dialog.getByText("370.000 đ").scrollIntoViewIfNeeded();
  await expect(dialog.getByText("370.000 đ")).toBeInViewport();
  expect(await dialog.locator(".customer-body").evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await search.clear();
  await page.getByLabel("Hạng hội viên").selectOption("0");
  await expect(directory.locator(".customer-row")).toHaveCount(5);
  expect(await directory.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
});

test("customer directory requires permission and supports retry and paging", async ({page})=>{
  await mockManagerSession(page);
  await page.goto("/");
  await expect(page.getByRole("heading",{name:"Tổng quan"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Khách hàng",exact:true})).toHaveCount(0);
  await page.route("**/api/v1/auth/me", r=>r.fulfill({json:{...manager,permissions:[...manager.permissions,"customers"]}}));
  let unavailable=true;
  await page.route("**/api/v1/customers/search", r=>{
    if(unavailable)return r.fulfill({status:500,json:{detail:"Lỗi tải khách hàng"}});
    const offset=r.request().postDataJSON().offset;
    return r.fulfill({json:{items:[offset===30?{...member,code:"KH31",name:"Mai Hoa"}:member],total:31}});
  });
  await page.reload();
  await page.getByRole("button",{name:"Khách hàng",exact:true}).click();
  await expect(page.getByRole("alert")).toContainText("Lỗi tải khách hàng");
  unavailable=false;
  await page.getByRole("button",{name:"Thử lại"}).click();
  await pagination(page,"bottom").getByRole("button",{name:"Trang sau"}).click();
  await expect(page.getByText("Mai Hoa")).toBeVisible();
  await expect(pagination(page,"bottom").getByRole("button",{name:"Trang sau"})).toBeDisabled();
  await pagination(page,"top").getByRole("button",{name:"Trang trước"}).click();
  await expect(page.getByText("Nguyễn Minh Anh")).toBeVisible();
});

test("report presets span every calendar bucket and keep a metric chosen from the full list",async({page})=>{
  await mockManagerSession(page);
  await page.clock.setFixedTime(new Date("2026-08-05T05:00:00Z"));
  const item={key:"sales_time",title:"Bán hàng theo thời gian",period:true};
  const queries:URLSearchParams[]=[];
  await page.route("**/api/v1/reports",route=>route.fulfill({json:{groups:[{title:"Bán hàng",items:[item]}]}}));
  await page.route("**/api/v1/reports/sales_time?*",route=>{
    const q=new URL(route.request().url()).searchParams;
    queries.push(q);
    const period=q.get("period"),start=q.get("start_date")!,end=q.get("end_date")!;
    const first=start==="1753-01-01"?"2023-01-01":start;
    const dates=first===end?[end]:[first,end];
    const rows=dates.map(date=>[date,2,100000,10000,90000,0,90000,30000,60000]);
    return route.fulfill({json:{...dailySales,...item,start_date:start,end_date:end,period_value:period,
      caption:start+" – "+end,
      headers:["Ngày","SL đơn bán","Tổng tiền hàng","Giảm giá HĐ","Doanh số","Tiền hoàn","Doanh số sau hoàn theo kỳ","Thu tiền mặt","Thu chuyển khoản"],
      rows,date_cols:[0],money_cols:[2,3,4,5,6,7,8],sum_cols:[1,2,3,4,5,6,7,8],number_cols:[1],
      totals:Object.fromEntries(rows[0].slice(1).map((value,i)=>[i+1,Number(value)*rows.length]))}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"BÁO CÁO",exact:true}).click();
  await page.getByRole("button",{name:"Trung tâm báo cáo"}).click();
  const hits=page.locator(".chart-time .time-hit");
  await expect(hits).toHaveCount(5);
  await page.getByRole("button",{name:/Tất cả số liệu/}).click();
  const dialog=page.getByRole("dialog",{name:"Chọn số liệu"});
  await expect(dialog.getByRole("heading",{name:"Số tiền"})).toBeVisible();
  await expect(dialog.getByRole("heading",{name:"Số lượng"})).toBeVisible();
  await dialog.getByRole("button",{name:/Giảm giá hóa đơn/}).click();
  await expect(dialog).toBeHidden();
  const chosen=page.locator(".report-summary .chosen");
  await expect(chosen).toHaveText("Giảm giá hóa đơn20.000 đ");
  await page.getByRole("button",{name:"Bộ lọc",exact:true}).click();
  const preset=page.getByLabel("Lọc nhanh");
  await expect(preset.locator("option")).toHaveText(datePresetLabels);
  await preset.selectOption("last_7_days");
  await expect(hits).toHaveCount(7);
  await expect(hits.first()).toHaveAccessibleName("30/07/2026 · 10.000 đ");
  await expect(hits.last()).toHaveAccessibleName("05/08/2026 · 10.000 đ");
  await hits.nth(3).focus();
  await expect(page.locator(".chart-readout")).toHaveText("02/08/2026Không có dữ liệu");
  await expect(page.locator(".chart-change")).toContainText("05/08/2026 so với 30/07/2026");
  await preset.selectOption("last_month");
  await expect(hits).toHaveCount(31);
  await expect(hits.first()).toHaveAccessibleName("01/07/2026 · 10.000 đ");
  await preset.selectOption("this_year");
  await expect(hits).toHaveCount(8);
  expect(queries.at(-1)?.get("period")).toBe("month");
  await expect(hits.first()).toHaveAccessibleName("01/2026 · 10.000 đ");
  await expect(hits.last()).toHaveAccessibleName("08/2026 · 10.000 đ");
  await page.getByLabel("Tổng hợp").selectOption("quarter");
  await expect(hits).toHaveCount(3);
  await expect(hits.first()).toHaveAccessibleName("Quý 1/2026 · 10.000 đ");
  await expect(hits.nth(1)).toHaveAccessibleName("Quý 2/2026 · Không có dữ liệu");
  await expect(hits.last()).toHaveAccessibleName("Quý 3/2026 · 10.000 đ");
  await expect(page.locator(".chart-title")).toHaveText("Giảm giá hóa đơn theo quý");
  await expect(page.locator(".report-chart .chart-axis-x")).toHaveText("Quý");
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  await expect(page.locator(".report-table tbody td:first-child")).toHaveText(["Quý 1/2026","Quý 3/2026"]);
  await page.getByRole("button",{name:"Biểu đồ",exact:true}).click();
  await page.getByLabel("Tổng hợp").selectOption("year");
  await expect(hits).toHaveCount(1);
  await expect(hits.first()).toHaveAccessibleName("2026 · 20.000 đ");
  for (const [key, start, end] of [
    ["q1","01-01","03-31"], ["q2","04-01","06-30"], ["q3","07-01","08-05"], ["q4","10-01","12-31"],
  ]) {
    await preset.selectOption(key);
    await expect.poll(() => {
      const query = queries.at(-1);
      return [query?.get("start_date"), query?.get("end_date"), query?.get("period")];
    }).toEqual(["2026-" + start, "2026-" + end, "month"]);
  }
  await preset.selectOption("last_quarter");
  await expect.poll(() => queries.at(-1)?.get("start_date")).toBe("2026-04-01");
  await expect(hits).toHaveCount(3);
  expect(queries.at(-1)?.get("start_date")).toBe("2026-04-01");
  expect(queries.at(-1)?.get("end_date")).toBe("2026-06-30");
  await preset.selectOption("this_quarter");
  await expect(hits).toHaveCount(2);
  expect(queries.at(-1)?.get("start_date")).toBe("2026-07-01");
  await preset.selectOption("today");
  await expect(hits.first()).toHaveAccessibleName("05/08/2026 · 10.000 đ");
  expect(queries.at(-1)?.get("period")).toBe("day");
  await preset.selectOption("all");
  await expect(hits).toHaveCount(4);
  await expect(hits.first()).toHaveAccessibleName("2023 · 10.000 đ");
  await page.getByLabel("Từ ngày").fill("2025-12-30");
  await page.getByLabel("Đến ngày").fill("2026-01-02");
  await expect(hits).toHaveCount(0);
  await page.getByRole("button",{name:"Xem báo cáo"}).click();
  await expect(hits).toHaveCount(4);
  await expect(hits.first()).toHaveAccessibleName("30/12/2025 · 10.000 đ");
  await expect(hits.last()).toHaveAccessibleName("02/01/2026 · 10.000 đ");
  await expect(chosen).toHaveText("Giảm giá hóa đơn20.000 đ");
  await page.setViewportSize({width:320,height:690});
  await page.getByRole("button",{name:/Tất cả số liệu/}).click();
  expect(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  await dialog.getByRole("button",{name:/Số đơn bán/}).click();
  await expect(hits.last()).toHaveAccessibleName("02/01/2026 · 2");
});

test.describe("document date filters", () => {
  test.use({ timezoneId: "America/Los_Angeles" });

  for (const key of ["invoices", "returns", "imports", "stock-issues"]) {
    test(key + " follows Vietnam midnight and keeps custom dates", async ({ page }) => {
      await mockManagerSession(page);
      await page.clock.setFixedTime(new Date("2026-12-31T16:59:00Z"));
      await page.addInitScript(key => localStorage.setItem("bookhub.activePage", key), key==="stock-issues"?"stock_issues":key);
      const requests: string[] = [];
      await page.route("**/api/v1/imports/lookups", route => route.fulfill({json:{products:[],suppliers:[]}}));
      await page.route(url => url.pathname === "/api/v1/" + key, route => {
        const params = new URL(route.request().url()).searchParams;
        requests.push(params.get("start_date") + "/" + params.get("end_date"));
        return route.fulfill({json:{items:[],permissions:{can_create:false,can_delete:false}}});
      });
      await page.goto("/");
      const quick = page.getByLabel("Lọc nhanh");
      await expect(quick.locator("option")).toHaveText(datePresetLabels);
      await quick.selectOption("today");
      await expect.poll(() => requests.at(-1)).toBe("2026-12-31/2026-12-31");
      await page.clock.setFixedTime(new Date("2026-12-31T17:01:00Z"));
      await page.evaluate(() => window.dispatchEvent(new Event("focus")));
      await expect.poll(() => requests.at(-1)).toBe("2027-01-01/2027-01-01");
      await page.clock.setFixedTime(new Date("2027-01-01T17:01:00Z"));
      await page.reload();
      await expect(quick).toHaveValue("today");
      await expect.poll(() => requests.at(-1)).toBe("2027-01-02/2027-01-02");
      await page.getByLabel("Từ ngày").fill("2026-12-28");
      await expect(quick).toHaveValue("custom");
      await page.getByRole("button",{name:"Tìm kiếm",exact:true}).click();
      await expect.poll(() => requests.at(-1)).toBe("2026-12-28/2027-01-02");
      await page.clock.setFixedTime(new Date("2027-02-03T17:01:00Z"));
      requests.length = 0;
      await page.reload();
      await expect.poll(() => requests.at(-1)).toBe("2026-12-28/2027-01-02");
      await quick.selectOption("last_month");
      await expect.poll(() => requests.at(-1)).toBe("2027-01-01/2027-01-31");
      await page.getByRole("button",{name:"Xóa lọc",exact:true}).click();
      await expect.poll(() => requests.at(-1)).toBe("1753-01-01/2027-02-04");
    });
  }

  test("a delayed invoice response cannot replace a newer date filter", async ({ page }) => {
    await mockManagerSession(page);
    await page.clock.setFixedTime(new Date("2026-06-15T05:00:00Z"));
    await page.addInitScript(() => localStorage.setItem("bookhub.activePage","invoices"));
    let release!: () => void;
    const waiting = new Promise<void>(resolve => { release = resolve; });
    await page.route("**/api/v1/invoices?*", async route => {
      const date = new URL(route.request().url()).searchParams.get("start_date")!;
      if (date === "2026-06-14") await waiting;
      const item = {mahd:"HD"+date.slice(-2),ngaylap:date+"T09:37:00",payment_method:"TIEN_MAT",cash:80000,total:80000,status:1};
      await route.fulfill({json:{items:[item],permissions:{can_create:false}}});
    });
    await page.goto("/");
    const quick = page.getByLabel("Lọc nhanh");
    const code = page.locator(".invoice-list-table .table-link");
    await expect(code).toHaveText("HD01");
    const previous = page.waitForRequest(req => req.url().includes("start_date=2026-06-14"));
    await quick.selectOption("yesterday");
    const oldRequest = await previous;
    const cancelled = page.waitForEvent("requestfailed", req => req === oldRequest);
    await quick.selectOption("today");
    await expect(code).toHaveText("HD15");
    release();
    await cancelled;
    await expect(quick).toHaveValue("today");
    await expect(code).toHaveText("HD15");
    await expect(page.locator(".business-error")).toHaveCount(0);
  });
});

test("chart separates identical names by code, combines repeat lines and groups returns by type", async ({page}) => {
  await mockManagerSession(page);
  await page.setViewportSize({width:390,height:844});
  await page.addInitScript(() => localStorage.setItem("bookhub.activePage","report_center"));
  const stock = {
    ...dailySales, key:"stock_movement", title:"Nhập xuất tồn", date_cols:[],
    headers:["Mã hàng","Tên hàng","ĐVT","SL","GT","SL","GT","SL","GT","SL","GT"],
    rows:[["SP01","Bút bi","Cây",3,0,0,0,0,0,3,0],["SP02","Bút bi","Cây",7,0,0,0,0,0,7,0]],
    number_cols:[3,5,7,9], money_cols:[4,6,8,10], sum_cols:[3,5,7,9], totals:{3:10,5:0,7:0,9:10},
  };
  const employees = {
    ...dailySales, key:"sales_employee", title:"Theo nhân viên", date_cols:[],
    headers:["Mã NV","Tên nhân viên","SL hóa đơn","Tiền hàng","Giảm giá","Doanh số","Tiền hoàn","Thu tiền mặt","Thu chuyển khoản"],
    rows:[["NV01","An",1,100000,0,100000,0,100000,0],["NV02","An",1,250000,0,250000,0,250000,0]],
    number_cols:[2], money_cols:[3,4,5,6,7,8], sum_cols:[2,3,4,5,6,7,8], totals:{2:2,3:350000,4:0,5:350000,6:0,7:350000,8:0},
  };
  const imports = {
    ...dailySales, key:"import_detail", title:"Chi tiết nhập hàng", date_cols:[1],
    headers:["Mã phiếu nhập","Ngày nhập","Loại phiếu","Nhà cung cấp","Mã hàng","Tên hàng","ĐVT","Số lượng","Đơn giá nhập","Thành tiền","Số HĐ NCC","Nhân viên lập"],
    rows:[["PN1","2026-12-01","","","SP01","Bút bi","Cây",2,1000,2000,"",""],
      ["PN2","2026-12-01","","","SP01","Bút bi","Cây",3,1000,3000,"",""],
      ["PN3","2026-12-01","","","SP02","Bút bi","Cây",4,1000,4000,"",""]],
    number_cols:[7], money_cols:[8,9], sum_cols:[7,9], totals:{7:9,9:9000},
  };
  const daily = {
    ...dailySales, totals:{...dailySales.totals,6:30000,7:-29800},
    rows:[...dailySales.rows,...[1,2].map(n=>["DT"+n,"2026-12-01T09:10:00",0,0,0,0,n*10000,-n*10000,
      "NV01","Ca 1","Hợp lệ","Đổi trả · HD0"+n,null,null,0,0])],
  };
  const reports=[stock,employees,imports,daily,{...daily,key:"sales_detail",title:"Chi tiết chứng từ"}];
  await page.route("**/api/v1/reports",route=>route.fulfill({json:{groups:[{title:"Báo cáo",items:reports.map(({key,title})=>({key,title}))}]}}));
  await page.route("**/api/v1/reports/**",route=>route.fulfill({json:reports.find(r=>new URL(route.request().url()).pathname.endsWith("/"+r.key))}));
  await page.goto("/");
  const type=page.getByLabel("Loại báo cáo");
  const by=page.getByLabel("Nhóm theo");
  const bars=page.locator(".chart-ranking li");
  await expect(bars.locator("span")).toHaveText(["Bút bi · SP02","Bút bi · SP01"]);
  await expect(bars.locator("b")).toHaveText(["7","3"]);
  await by.selectOption("0");
  await expect(bars.locator("span")).toHaveText(["SP02","SP01"]);
  await type.selectOption("sales_employee");
  await expect(bars.locator("span")).toHaveText(["An · NV02","An · NV01"]);
  await expect(bars.locator("b")).toHaveText(["250.000 đ","100.000 đ"]);
  await type.selectOption("import_detail");
  await by.selectOption("5");
  await expect(bars.locator("span")).toHaveText(["Bút bi · SP01","Bút bi · SP02"]);
  await expect(bars.locator("b")).toHaveText(["5.000 đ","4.000 đ"]);
  for(const key of ["daily_sales","sales_detail"]) {
    await type.selectOption(key);
    await by.selectOption("11");
    await page.getByRole("button",{name:"Tiền hoàn",exact:true}).click();
    await expect(bars.locator("span")).toHaveText(["Đổi trả","Bán hàng"]);
    await expect(bars.locator("b")).toHaveText(["30.000 đ","0 đ"]);
  }
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  await expect(page.locator(".report-table tbody")).toContainText("Đổi trả · HD01");
  await expect(page.locator(".report-table tbody")).toContainText("Đổi trả · HD02");
});

test("dashboard matches revenue periods and ranks groups and distinct product codes on mobile", async ({page}) => {
  await mockManagerSession(page);
  await page.setViewportSize({width:390, height:844});
  await page.route("**/api/v1/overview/best-sellers?period=day", route => route.fulfill({json:{
    ...bestOverview, start:bestOverview.end, groups:[bestOverview.groups[1]],
  }}));
  await page.goto("/");
  await expect(page.locator(".overview-revenue strong")).toHaveText(["8.490.000 đ","81.320.000 đ","396.780.000 đ"]);
  const trend = page.getByRole("region",{name:"Biểu đồ doanh thu"});
  const hits = trend.locator(".time-hit");
  await expect(hits).toHaveCount(7);
  await expect(trend.locator(".chart-axis-x")).toHaveText("Ngày");
  await expect(trend.locator(".chart-readout")).toHaveCSS("justify-content", /^(?:flex|flow)-start$/);
  await expect(trend.locator(".chart-readout + h2 + .chart-axes .chart-plot")).toBeVisible();
  await expect(trend.locator(".chart-readout")).toBeEmpty();
  const plotTop = () => trend.locator(".chart-plot").evaluate(el=>el.getBoundingClientRect().top+window.scrollY);
  const initialTop = await plotTop();
  await hits.nth(5).hover();
  expect(await plotTop()).toBe(initialTop);
  await expect(hits.nth(5)).toHaveClass(/picked/);
  expect(await hits.nth(5).evaluate(el=>getComputedStyle(el).backgroundColor)).toMatch(/^rgba\(.*?, 0\.0/);
  await expect(trend.locator(".chart-readout")).toHaveText("11/12/20267.000.000 đ");
  await trend.getByRole("heading").hover();
  await expect(trend.locator(".chart-readout")).toBeHidden();
  await expect(trend.locator(".chart-readout")).toBeEmpty();
  await expect(trend.locator(".picked")).toHaveCount(0);
  expect(await plotTop()).toBe(initialTop);
  await expect(hits.first()).toHaveAccessibleName("06/12/2026 · 7.400.000 đ");
  await trend.getByLabel("Kỳ biểu đồ doanh thu").selectOption("this_month");
  await expect(hits).toHaveCount(12);
  await trend.getByLabel("Kỳ biểu đồ doanh thu").selectOption("this_quarter");
  await expect(hits).toHaveCount(3);
  await hits.first().click();
  await expect(trend.locator(".chart-readout b")).toHaveText("145.720.000 đ");
  await trend.getByRole("heading").hover();
  await expect(trend.locator(".chart-readout")).toBeHidden();
  const ranking = page.getByRole("region",{name:"Xếp hạng bán chạy"});
  await expect(ranking.getByRole("heading")).toHaveText("Nhóm hàng bán chạy");
  await expect(ranking.locator("h2 + .chart-axes ol")).toBeVisible();
  await expect(ranking.locator("li").first()).toContainText("234");
  await ranking.getByRole("button",{name:"Xếp hạng theo sản phẩm"}).click();
  await expect(ranking.locator("li span")).toHaveText(["Bút bi · SP08","Bút bi · SP01"]);
  await expect(ranking.locator(".stock-warning")).toHaveText(["Hết hàng","Sắp hết · còn 4"]);
  await expect(page.locator(".revenue-card.day")).toContainText("12 đơn giao thành công");
  await expect(trend.locator(".chart-axis-y")).toHaveText("Doanh thu (đồng)");
  await ranking.getByRole("button",{name:"Xếp hạng theo nhóm hàng"}).click();
  await ranking.getByLabel("Kỳ bán chạy").selectOption("today");
  await expect(ranking.locator("li")).toHaveCount(1);
  await expect(ranking.locator("li")).toContainText("Bút bi Thiên Long");
  await expect(ranking).not.toContainText("01/12/2026");
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({width, height:840});
    expect(await page.locator(".overview").evaluate(el=>el.scrollWidth <= el.clientWidth)).toBe(true);
  }
});

test("hourly revenue hides a stale day or mismatched amount until refresh", async ({page}) => {
  await mockManagerSession(page);
  let date = "2026-12-11", amount = 8490000;
  await page.route("**/api/v1/overview/hourly-sales?*", route => route.fulfill({json:{
    date, amounts:Array.from({length:24}, (_,i) => i===8 ? amount : 0),
  }}));
  await page.goto("/");
  const trend = page.getByRole("region",{name:"Biểu đồ doanh thu"});
  const filter = trend.getByLabel("Kỳ biểu đồ doanh thu");
  await filter.selectOption("today");
  await expect(trend.getByRole("status")).toContainText("chưa khớp");
  await expect(trend.locator(".time-hit")).toHaveCount(0);
  date = "2026-12-12";
  amount = 8500000;
  await filter.selectOption("last_7_days");
  await expect(trend.locator(".time-hit")).toHaveCount(7);
  await filter.selectOption("today");
  await expect(trend.getByRole("status")).toContainText("chưa khớp");
  await expect(trend.locator(".time-hit")).toHaveCount(0);
  amount = 8490000;
  await page.getByRole("button",{name:"Làm mới",exact:true}).click();
  await expect(trend.locator(".time-hit")).toHaveCount(24);
});

test("dashboard filters offer independent presets without manual date fields", async ({page}) => {
  await mockManagerSession(page);
  const periods: string[][] = [];
  const rankings: string[] = [];
  const hourly: string[] = [];
  await page.route("**/api/v1/overview/hourly-sales?*", route => {
    const period = new URL(route.request().url()).searchParams.get("period")!;
    hourly.push(period);
    const today = period === "today";
    const amounts = Array.from({length:24},(_,hour) => today
      ? hour > 15 ? null : hour === 9 ? 8490000 : 0
      : hour === 23 ? 7100000 : hour === 1 ? -100000 : 0);
    return route.fulfill({json:{date:today ? "2026-12-12" : "2026-12-11",amounts}});
  });
  await page.route("**/api/v1/reports/channel_sales?*", route => {
    const params = new URL(route.request().url()).searchParams;
    const start = params.get("start_date")!, end = params.get("end_date")!, period = params.get("period")!;
    periods.push([start,end,period]);
    const first = start === "1753-01-01" ? "2024-01-01" : start;
    return route.fulfill({json:{key:"channel_sales",start_date:start,end_date:end,period:true,period_value:period,
      rows:[[first,"Shop",1,250,0,250,30,220,50],[first,"Tại quầy",1,120,0,120,0,120,0]]}});
  });
  await page.route("**/api/v1/overview/best-sellers?*", route => {
    const period = new URL(route.request().url()).searchParams.get("period")!;
    rankings.push(period);
    return route.fulfill({json:{...bestOverview,start:period === "all" ? "1753-01-01" : bestOverview.start}});
  });
  await page.goto("/");
  const trend = page.getByRole("region",{name:"Biểu đồ doanh thu"});
  const ranking = page.getByRole("region",{name:"Xếp hạng bán chạy"});
  const revenue = trend.getByRole("combobox"), sellers = ranking.getByRole("combobox");
  for (const filter of [revenue,sellers]) {
    await expect(filter.locator("option")).toHaveText(datePresetLabels.filter(label=>label!=="Tùy chọn"));
  }
  await expect(page.locator('.overview-charts input[type="date"]')).toHaveCount(0);
  await expect(revenue).toHaveValue("last_7_days");
  await expect(sellers).toHaveValue("this_month");
  const hits = trend.locator(".time-hit");
  expect(hourly).toHaveLength(0);
  await revenue.selectOption("today");
  await expect(hits).toHaveCount(24);
  await expect(trend.getByRole("heading")).toHaveText("Doanh thu theo giờ");
  await expect(trend.locator(".chart-axis-x")).toHaveText("Giờ");
  await expect(hits.first()).toHaveAccessibleName("00:00 · 0 đ");
  await expect(hits.last()).toHaveAccessibleName("23:00 · Không có dữ liệu");
  await hits.nth(9).hover();
  await expect(trend.locator(".chart-readout")).toHaveText("09:008.490.000 đ");
  await trend.getByRole("heading").hover();
  await expect(trend.locator(".chart-readout")).toBeHidden();
  await revenue.selectOption("yesterday");
  await expect(hits.last()).toHaveAccessibleName("23:00 · 7.100.000 đ");
  await expect(hits).toHaveCount(24);
  await expect(hits.nth(1)).toHaveAccessibleName("01:00 · -100.000 đ");
  await expect(trend.locator(".time-bar.negative")).toHaveCSS("background-color", "rgb(192, 69, 57)");
  expect(hourly).toEqual(["today","yesterday"]);
  await expect(sellers).toHaveValue("this_month");
  await revenue.selectOption("this_week");
  await expect(trend.locator(".chart-axis-x")).toHaveText("Ngày");
  await expect(hits).toHaveCount(6);
  expect(periods).toHaveLength(0);
  for (const [key,start,end,period,n] of [
    ["last_30_days","2026-11-13","2026-12-12","day",30],
    ["last_month","2026-11-01","2026-11-30","day",30],
    ["last_quarter","2026-07-01","2026-09-30","month",3],
    ["all","1753-01-01","2026-12-12","year",3],
  ] as const) {
    await revenue.selectOption(key);
    await expect.poll(()=>periods.at(-1)).toEqual([start,end,period]);
    await expect(hits).toHaveCount(n);
    await expect(hits.first()).toHaveAccessibleName(/340 đ/);
    await sellers.selectOption(key);
    await expect.poll(()=>rankings.at(-1)).toBe(key);
  }
  await expect(hits.first()).toHaveAccessibleName("2024 · 340 đ");
  await expect(ranking).not.toContainText("1753");
  await sellers.selectOption("last_7_days");
  await expect.poll(()=>rankings.at(-1)).toBe("last_7_days");
  await expect(revenue).toHaveValue("all");
  await expect(page.locator('.overview-charts input[type="date"]')).toHaveCount(0);
  for (const width of [320,390,768,1280]) {
    await page.setViewportSize({width,height:840});
    for (const chart of [trend, ranking]) expect(await chart.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  }
});

test("dashboard changes the low-stock threshold, resets paging and keeps the setting on refresh", async ({page}) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/overview/stock?*", route => {
    const query = new URL(route.request().url()).searchParams;
    const threshold = Number(query.get("threshold"));
    const code = "SL-" + threshold + "-" + query.get("offset");
    return route.fulfill({json:{threshold,low:12,out:0,items:[{code, name:"Bút", on_hand:8, available:2, unit:"Cây"}]}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Trang tồn kho sau"}).click();
  await expect(page.locator(".overview-stock")).toContainText("SL-5-5");
  await page.getByLabel("Ngưỡng").selectOption("10");
  await expect(page.locator(".overview-stock")).toContainText("SL-10-0");
  await page.reload();
  await expect(page.locator(".overview-stock")).toContainText("SL-10-0");
});

test("dashboard separates report access from warehouse and order access", async ({page}) => {
  await mockManagerSession(page);
  const paths:string[] = [];
  page.on("request", req => {
    if(req.url().includes("/api/v1/overview/")) paths.push(new URL(req.url()).pathname.split("/").at(-1)!);
  });
  let permissions = ["home","online_orders","products","product_groups"];
  await page.route("**/api/v1/auth/me", route=>route.fulfill({json:{...manager,permissions}}));
  await page.goto("/");
  await expect(page.getByText("Không có sản phẩm sắp hết.")).toBeVisible();
  await expect(page.getByText("Doanh thu hôm nay")).toHaveCount(0);
  const bar = page.getByRole("region", {name:"Cảnh báo quan trọng"});
  await expect(bar.getByRole("button")).toHaveCount(5);
  await expect(bar).not.toContainText("tồn lâu");
  expect(paths).not.toContain("stock-alerts");
  expect(paths).not.toContain("sales");
  expect(paths).not.toContain("best-sellers");
  paths.length = 0;
  permissions = ["home","report_center","products"];
  await page.route("**/api/v1/overview/best-sellers?*", route => route.fulfill({json:{...bestOverview,groups:null}}));
  await page.reload();
  await expect(page.getByText("Doanh thu hôm nay")).toBeVisible();
  await expect(page.getByRole("heading",{name:"Sản phẩm bán chạy",exact:true})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Tổng quan"})).toHaveCount(1);
  await expect(bar.getByRole("button")).toHaveCount(2);
  await expect(bar).toContainText("tồn lâu");
  await expect(bar).not.toContainText("đơn hàng");
  expect(paths).not.toContain("orders");
  expect(paths).not.toContain("stock");
});

test("dashboard keeps other panels usable on sales failure and falls back to individual products", async ({page}) => {
  await mockManagerSession(page);
  let fail = true;
  await page.route("**/api/v1/overview/sales", route => fail
    ? route.fulfill({status:503,json:{detail:"Không thể tải doanh thu."}}) : route.fulfill({json:salesOverview}));
  await page.route("**/api/v1/overview/best-sellers?*", route => route.fulfill({json:{...bestOverview,groups:[]}}));
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Không thể tải doanh thu.");
  await expect(page.locator(".overview-revenue")).toHaveCount(0);
  await expect(page.locator(".overview-best")).toContainText("Chưa có nhóm bán được hàng.");
  await expect(page.getByRole("button",{name:/đơn hàng chờ xác nhận/})).toBeVisible();
  fail = false;
  await page.getByRole("button",{name:"Làm mới"}).click();
  await expect(page.locator(".overview-revenue")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("counter suggests phone prefixes and confirms the selected number before assigning a member",async({page})=>{
  const {pos}=await openScannerInvoice(page);
  const prefixes:string[]=[];
  await page.route("**/api/v1/invoices/member/suggestions",route=>{
    const {prefix}=route.request().postDataJSON();
    prefixes.push(prefix);
    return route.fulfill({json:{phones:["0912311111","0912322222"],members:[{phone:"0912311111",name:"Nguyễn An"},{phone:"0912322222",name:"Mai Bình"}]}});
  });
  const contact=pos.getByLabel("Số điện thoại hoặc email");
  await contact.fill("0912");
  await expect(pos.getByText(/5 chữ số đầu/)).toBeVisible();
  await contact.fill("+84 9123");
  await expect(pos.getByRole("option",{name:"0912311111 · Nguyễn An"})).toBeVisible();
  expect(prefixes).toEqual(["09123"]);
  await contact.press("Escape");
  await expect(pos.getByRole("listbox",{name:"Số điện thoại gợi ý"})).toHaveCount(0);
  await contact.fill("09123");
  await expect(pos.getByRole("option",{name:"0912311111 · Nguyễn An"})).toBeVisible();
  await contact.press("ArrowDown");
  await contact.press("Enter");
  await expect(pos.getByText("Nguyễn An · Đồng")).toBeVisible();
  await pos.getByRole("button",{name:"Bỏ hội viên"}).click();
  await contact.fill("09123");
  await pos.getByRole("option",{name:"0912311111 · Nguyễn An"}).click();
  await expect(pos.getByText("Nguyễn An · Đồng")).toBeVisible();
});

test("cashier scans a paper voucher without a member or auto-saving",async({page})=>{
  const {pos,saved}=await openScannerInvoice(page);
  await page.route("**/api/v1/invoices/paper-voucher",route=>{
    const {code}=route.request().postDataJSON();
    return code==="PHIEU-ABC123" ? route.fulfill({json:{code,name:"Phiếu giấy",discount_rate:15,minimum_subtotal:40000}})
      :route.fulfill({status:404,json:{detail:"Phiếu hết hạn"}});
  });
  const product=pos.getByLabel("Tìm sản phẩm");
  await product.fill("SP01");
  await product.press("Enter");
  const code=pos.getByLabel("Khuyến mãi");
  await code.click();
  await code.pressSequentially("phieu-abc123");
  await code.press("Enter");
  await expect(pos.getByText("Giảm giá (15%)")).toBeVisible();
  await code.fill("PHIEU-EXPIRED");
  await expect(pos.getByText("Phiếu hết hạn")).toBeVisible();
  await expect(pos.getByText("Giảm giá (0%)")).toBeVisible();
  expect(saved).toEqual([]);
});

test("cashier selects eligible promotions and can remove them without typing",async({page})=>{
  const {pos}=await openScannerInvoice(page);
  const open=pos.getByRole("button",{name:"Chọn mã"});
  const dialog=page.getByRole("dialog",{name:"Chọn mã tại quầy"});
  const offer=dialog.getByRole("button",{name:/KM10/});
  await open.click();
  await expect(offer).toBeDisabled();
  await expect(offer).toContainText("Cần thêm 80.000");
  await page.keyboard.press("Escape");
  const product=pos.getByLabel("Tìm sản phẩm");
  for(const n of [1,2]){
    await product.fill("SP01");
    await product.press("Enter");
    await expect(pos.getByLabel("Số lượng SP01",{exact:true})).toHaveValue(String(n));
  }
  await open.click();
  await offer.click();
  await expect(pos.getByLabel("Khuyến mãi")).toHaveValue("KM10");
  await expect(pos.getByText("Giảm giá (10%)")).toBeVisible();
  await open.click();
  await dialog.getByRole("button",{name:"Không dùng mã"}).click();
  await expect(pos.getByLabel("Khuyến mãi")).toHaveValue("");
  await expect(pos.getByText("Giảm giá (0%)")).toBeVisible();
});

test("delivered metric counts orders separately from units and switches axis labels",async({page})=>{
  await mockManagerSession(page);
  const item={key:"online_sales",title:"Chi tiết đơn Shop đã giao",search:true};
  await page.route("**/api/v1/reports",route=>route.fulfill({json:{groups:[{title:"Shop",items:[item]}]}}));
  await page.route("**/api/v1/reports/online_sales?*",route=>route.fulfill({json:{
    ...dailySales,...item,headers:["Mã đơn","Giao thành công","SL bán","Tiền hàng","Giảm giá","Doanh số","Phí giao hàng","COD chờ đối soát","COD đã đối soát","Mã KM"],
    rows:[["DH1","2026-12-02",5,500,0,500,0,0,0,"KM1"],["DH2","2026-12-02",2,200,0,200,0,0,0,"KM2"]],
    totals:{2:7,3:700,4:0,5:700,6:0,7:0,8:0},date_cols:[1],money_cols:[3,4,5,6,7,8],number_cols:[2],sum_cols:[2,3,4,5,6,7,8],
  }}));
  await page.goto("/");
  await page.getByRole("button",{name:"BÁO CÁO",exact:true}).click();
  await page.getByRole("button",{name:"Trung tâm báo cáo"}).click();
  await expect(page.locator(".report-summary .chosen")).toHaveText("Số đơn giao thành công2");
  await expect(page.locator(".metric-hint")).toContainText("vận đơn mới nhất");
  await page.getByLabel("Nhóm theo").selectOption("9");
  await expect(page.locator(".chart-axis-x")).toHaveText("Số đơn giao thành công (đơn)");
  await expect(page.locator(".chart-axis-y")).toHaveText("Mã khuyến mãi");
  await page.getByRole("button",{name:"Biểu đồ cột"}).click();
  await expect(page.locator(".chart-axis-x")).toHaveText("Mã khuyến mãi");
  await expect(page.locator(".chart-axis-y")).toHaveText("Số đơn giao thành công (đơn)");
});

async function openTimedSession(page: import("@playwright/test").Page) {
  await mockManagerSession(page);
  await page.clock.install({time:new Date("2027-01-01T03:00:00Z")});
  await page.clock.pauseAt(new Date("2027-01-01T03:00:05Z"));
}

test("dashboard polls sales, risks and stock suggestions every 30 seconds without a stream", async ({page}) => {
  await openTimedSession(page);
  const streams: string[] = [];
  page.on("request", request => {
    if (request.url().includes("/overview/events")) streams.push(request.url());
  });
  let sold = 1;
  const reads: number[] = [];
  await page.route("**/api/v1/overview/stock-alerts?*", route => {
    if (route.request().headers()["x-report-refresh"]) reads.push(sold);
    const item = {code:"SP01",name:"Vở học sinh",unit:"Cuốn",sold,available:3-sold,on_hand:3-sold,
      held:0, forecast_sold:sold,forecast_days:3,days_left:3*(3-sold)/sold,reorder:Math.ceil(14*sold/3)+10-(3-sold)};
    return route.fulfill({json:{start:"2026-12-26",end:"2027-01-01",end_hour:10,
      items:sold ? [item] : [],sales_series:sold ? [{...item,risk:true,hours:[[154,sold]]}] : []}});
  });
  await page.route("**/api/v1/overview/best-sellers?*", route => route.fulfill({json:{
    start:"2027-01-01",end:"2027-01-01",groups:[],products:[{code:"SP01",name:"Vở học sinh",total:sold,counter:sold,shop:0}],
  }}));
  await page.goto("/");
  const plan = page.locator(".plan-results");
  const ranking = page.locator(".overview-best li strong");
  await expect(plan).toContainText("Nhập thêm 13 cuốn");
  await expect(ranking).toHaveText("1");
  await page.getByLabel("Chia theo").selectOption("hour");
  const plot = page.getByRole("slider",{name:"Mốc thời gian bán hàng"});
  await plot.focus();
  sold = 2;
  await page.clock.fastForward(29_999);
  await expect(ranking).toHaveText("1");
  expect(reads).toEqual([]);
  await page.clock.fastForward(1);
  await expect(plan).toContainText("Nhập thêm 19 cuốn");
  await expect(ranking).toHaveText("2");
  await expect(plot).toBeFocused();
  await expect(plot).toHaveAttribute("aria-valuetext", /10:00 · 01\/01\/2027 · Vở học sinh 2 Cuốn/);
  expect(reads).toEqual([2]);
  sold = 0;
  await page.clock.fastForward(30_000);
  await expect(plan).toContainText("Không có sản phẩm thuộc nhóm này");
  await expect(page.getByRole("region",{name:"Biểu đồ sản phẩm bán chạy nhất"})).toContainText("Không có sản phẩm bán ròng dương");
  expect(reads).toEqual([2,0]);
  expect(streams).toEqual([]);
});

test("dashboard skips hidden, offline and busy polls without queuing a catch-up read", async ({page}) => {
  await openTimedSession(page);
  let release!: () => void;
  const waiting = new Promise<void>(resolve => { release = resolve; });
  let polls = 0;
  await page.route("**/api/v1/overview/best-sellers?*", async route => {
    const background = route.request().headers()["x-report-refresh"] === "1";
    const name = background ? "Lượt tự tải " + (++polls) : "Tải thủ công";
    if (background && polls === 1) await waiting;
    return route.fulfill({json:{...bestOverview, groups:[], products:[{...bestOverview.products[0],name}]}});
  });
  await page.goto("/");
  const ranking = page.locator(".overview-best li");
  await expect(ranking).toContainText("Tải thủ công");
  await page.evaluate(() => { Object.defineProperty(document, "hidden", {value:true,configurable:true}); });
  await page.clock.fastForward(30_000);
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {value:false,configurable:true});
    Object.defineProperty(navigator, "onLine", {value:false,configurable:true});
  });
  await page.clock.fastForward(30_000);
  await page.evaluate(() => { Object.defineProperty(navigator, "onLine", {value:true,configurable:true}); });
  await expect(ranking).toContainText("Tải thủ công");
  expect(polls).toBe(0);
  await page.clock.fastForward(30_000);
  await expect.poll(() => polls).toBe(1);
  await page.clock.fastForward(30_000);
  release();
  await expect(ranking).toContainText("Lượt tự tải 1");
  await page.clock.fastForward(29_999);
  expect(polls).toBe(1);
  await page.clock.fastForward(1);
  await expect(ranking).toContainText("Lượt tự tải 2");
  await page.getByRole("button",{name:"Làm mới",exact:true}).click();
  await expect(ranking).toContainText("Tải thủ công");
  expect(polls).toBe(2);
});

test("dashboard releases a stalled request and uses the next scheduled poll", async ({page}) => {
  await openTimedSession(page);
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  let count = 0;
  await page.route("**/api/v1/overview/best-sellers?*", async route => {
    if (route.request().headers()["x-report-refresh"] && ++count === 1) await pending;
    await route.fulfill({json:bestOverview});
  });
  try {
    await page.goto("/");
    const ranking = page.getByRole("region", {name:"Xếp hạng bán chạy"});
    await expect(ranking.locator("li").first()).toBeVisible();
    await page.clock.fastForward(30_000);
    await expect.poll(() => count).toBe(1);
    await page.clock.fastForward(90_000);
    await expect(ranking.getByRole("alert")).toContainText("90 giây");
    await page.clock.fastForward(30_000);
    await expect.poll(() => count).toBe(2);
    await expect(ranking.locator("li").first()).toBeVisible();
  } finally {
    release();
  }
});

test("report polls every 30 seconds, keeps the selected view and skips pending filters", async ({page}) => {
  await openTimedSession(page);
  let units = 3;
  const queries: string[] = [];
  const item = {key:"restock",title:"Đề xuất nhập hàng",no_date:true,search:true};
  await page.route("**/api/v1/reports", route => route.fulfill({json:{groups:[{title:"Nhập hàng",items:[item]}]}}));
  await page.route("**/api/v1/reports/restock?*", route => {
    queries.push(new URL(route.request().url()).search);
    return route.fulfill({json:{...dailySales,...item,caption:"7 ngày bán đến 01/01/2027",
      headers:["Mã hàng","Tên hàng","ĐVT","Đề xuất nhập","Chi phí","Tồn","Giữ","Khả dụng","Bán ròng","Mục tiêu","Giá","Lý do"],
      rows:[["SP01","Sách","Cuốn",units,1000*units,1,0,1,2,units+1,1000,"Thiếu"]],
      date_cols:[],money_cols:[4,10],number_cols:[3,5,6,7,8,9],sum_cols:[3,4],totals:{3:units,4:units*1000}}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"BÁO CÁO",exact:true}).click();
  await page.getByRole("button",{name:"Trung tâm báo cáo"}).click();
  await page.getByRole("button",{name:"Bảng chi tiết",exact:true}).click();
  const amount = page.locator(".report-table tbody td:nth-child(4)");
  await expect(amount).toHaveText("3");
  units = 8;
  await page.clock.fastForward(29_999);
  await expect(amount).toHaveText("3");
  expect(queries).toHaveLength(1);
  await page.clock.fastForward(1);
  await expect(amount).toHaveText("8");
  expect(queries).toEqual([queries[0],queries[0]]);
  await page.getByRole("button",{name:"Bộ lọc",exact:true}).click();
  await page.getByLabel("Số ngày tính sức bán").selectOption("30");
  await page.clock.fastForward(30_000);
  expect(queries).toHaveLength(2);
  await page.getByRole("button",{name:"Xem báo cáo"}).click();
  await expect(amount).toHaveText("8");
  expect(queries).toHaveLength(3);
  expect(queries[2]).toContain("history=30");
});

test.describe("dashboard at Vietnam midnight", () => {
  test.use({timezoneId:"America/Los_Angeles"});

  test("sales, rankings and all stock intervals roll into January without reloading", async ({page}) => {
    await mockManagerSession(page);
    await page.clock.install({time:new Date("2026-12-31T16:59:55Z")});
    await page.clock.pauseAt(new Date("2026-12-31T16:59:59Z"));
    let january = false;
    await page.route("**/api/v1/overview/sales", route => {
      const today = january ? "2027-01-01" : "2026-12-31";
      const daily = Array.from({length:7}, (_, i) => ({
        date:new Date(Date.parse(today) - (6-i)*86400000).toISOString().slice(0,10), amount:i*1000,
      }));
      return route.fulfill({json:{...salesOverview,today,daily}});
    });
    await page.route("**/api/v1/overview/best-sellers?*", route => route.fulfill({json:{
      ...bestOverview, start:january ? "2027-01-01" : "2026-12-01", end:january ? "2027-01-01" : "2026-12-31",
    }}));
    await page.route("**/api/v1/overview/stock-alerts?*", route => route.fulfill({json:{
      start:january ? "2026-12-26" : "2026-12-25", end:january ? "2027-01-01" : "2026-12-31",
      end_hour:january ? 0 : 23, items:[],
      sales_series:[{name:"Vở ô ly",code:"SP01",unit:"Cuốn",risk:true,
        sold:january ? 8 : 5, hours:january ? [[143,5],[144,3]] : [[167,5]]}],
    }}));
    await page.goto("/");
    const chart = page.getByRole("region",{name:"Biểu đồ sản phẩm bán chạy nhất"});
    const plot = chart.getByRole("slider");
    const interval = page.getByLabel("Chia theo");
    const revenue = page.getByRole("region",{name:"Biểu đồ doanh thu"}).locator(".time-hit");
    const ranking = page.getByRole("region",{name:"Xếp hạng bán chạy"});
    await expect(revenue.last()).toHaveAccessibleName(/31\/12\/2026/);
    await expect(ranking).toContainText("31/12/2026");
    await interval.selectOption("hour");
    await expect(plot).toHaveAttribute("aria-valuetext", /23:00 · 31\/12\/2026/);

    january = true;
    await page.clock.fastForward(1000);
    await expect(chart).toContainText("Bán ròng từ 26/12/2026 đến 01/01/2027");
    await expect(page.locator(".plan-results")).toContainText("26/12/2026 đến 01/01/2027");
    await expect(revenue.first()).toHaveAccessibleName(/26\/12\/2026/);
    await expect(revenue.last()).toHaveAccessibleName(/01\/01\/2027/);
    await expect(ranking).toContainText("01/01/2027");
    for (const [unit, label, size, sold] of [
      ["hour","00:00 · 01/01/2027","145","3"], ["day","01/01/2027","7","3"],
      ["week","28/12 – 01/01/2027","2","8"], ["month","01/2027","2","3"],
      ["quarter","Quý 1/2027","2","3"],
    ]) {
      await interval.selectOption(unit);
      await expect(plot).toHaveAttribute("aria-valuemax",size);
      await expect(chart.locator(".stock-sales-legend")).toContainText(label);
      await expect(chart.locator(".stock-sales-row b")).toHaveText(sold);
      await expect(chart.locator(".stock-sales-row strong")).toHaveText("8");
    }
  });
});

async function openStockChart(page: import("@playwright/test").Page) {
  await mockManagerSession(page);
  const names = ["Dế Mèn phiêu lưu ký", "Bút bi Thiên Long", "Nhà giả kim", "Vở ô ly 96 trang", "Đất rừng phương Nam"];
  const daily = [[8,4,9,6,10,7,11], [4,6,4,8,6,9,6], [2,5,3,5,8,4,7], [4,2,6,2,4,5,3], [1,3,2,4,2,3,5]];
  const requests: number[] = [];
  await page.route("**/api/v1/overview/stock-alerts?*", route => {
    const history = Number(new URL(route.request().url()).searchParams.get("history"));
    requests.push(history);
    const offset = (history - 7) * 24;
    const leaders = names.map((name, i) => ({
      risk:true,
      name, code: "SP00" + (i+1), unit: i === 1 ? "Cây" : "Cuốn",
      sold: daily[i].reduce((a,b) => a+b),
      hours: daily[i].flatMap((quantity,day) => day === 0 && i === 0
        ? [[offset+1,-1],[offset+8,9]] : [[offset+day*24+8,quantity]]),
    }));
    const items = leaders.map(({hours,...item},i) => ({ ...item, on_hand:i+1, available:i+1, held:0,
      reorder:2*item.sold+10-i-1, forecast_days:7, forecast_sold:item.sold, days_left:(i+1)*7/item.sold }));
    items.push({...items[4],code:"SP006",name:"Bút dạ quang",sold:10,forecast_sold:10,days_left:3.5,reorder:25});
    const sales_series = [
      {code:"SP007",name:"Sổ tay bìa da",unit:"Cuốn",sold:65,risk:false,hours:[[offset+8,65]]},
      ...leaders,
    ];
    const start = new Date(Date.UTC(2027,0,6-history)).toISOString().slice(0,10);
    return route.fulfill({json:{start,end:"2027-01-05",items,sales_series}});
  });
  await page.goto("/");
  const panel = page.getByRole("region", {name:"Cảnh báo và gợi ý nhập hàng"});
  const chart = panel.getByRole("region", {name:"Biểu đồ sản phẩm bán chạy nhất"});
  const plot = chart.getByRole("slider");
  const filters = panel.getByRole("group", {name:"Bộ lọc cảnh báo"});
  const interval = filters.getByLabel("Chia theo");
  const values = chart.locator(".stock-sales-row b");
  const totals = chart.locator(".stock-sales-row strong");
  await expect(chart.locator("polyline")).toHaveCount(5);
  return {panel,chart,plot,filters,interval,values,totals,requests};
}

test("dashboard keeps every alert and the selected page when switching the chart scope", async ({page}) => {
  const {panel,chart,filters,totals,values,requests} = await openStockChart(page);
  const initialRequests = requests.length;
  await expect(totals).toHaveText(["55","43","34","26","20"]);
  await expect(values).toHaveText(["11","6","7","3","5"]);
  await expect(filters.getByRole("combobox")).toHaveCount(5);
  await expect(chart.locator("button, select, input")).toHaveCount(0);
  const scope = filters.getByLabel("Phạm vi biểu đồ");
  await expect(scope).toHaveValue("risk");
  await expect(panel.getByRole("button", {name:/6 sản phẩm có nguy cơ/})).toBeVisible();
  await panel.getByRole("button", {name:"Trang cảnh báo sau"}).click();
  await expect(panel.locator(".plan-list")).toContainText("Bút dạ quang");
  await scope.selectOption("store");
  await expect(totals).toHaveText(["65","55","43","34","26"]);
  await expect(chart).toContainText("Sổ tay bìa da");
  await expect(panel.locator(".plan-list")).toContainText("Bút dạ quang");
  await scope.selectOption("risk");
  await expect(chart).not.toContainText("Sổ tay bìa da");
  const bar = page.getByRole("region", {name:"Cảnh báo quan trọng"});
  await bar.getByRole("button", {name:"6 sản phẩm có nguy cơ hết hàng"}).click();
  await expect(panel).toBeFocused();
  await expect(panel.locator(".plan-list")).not.toContainText("Bút dạ quang");
  await expect(panel.locator(".overview-pages")).toContainText("1–5 / 6");
  for (const width of [320,390,768,1024,1280,1440,1920,2400]) {
    await page.setViewportSize({width,height:800});
    expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
    expect(await bar.evaluate(el => el.scrollWidth <= el.clientWidth && [...el.querySelectorAll("button")].every(
      button => button.scrollWidth <= button.clientWidth + 1))).toBe(true);
    const left = (await chart.boundingBox())!;
    const right = (await panel.locator(".plan-results").boundingBox())!;
    if (width >= 1024) {
      const title = (await page.getByRole("heading",{name:"Tổng quan",exact:true}).boundingBox())!;
      const alerts = (await bar.boundingBox())!;
      const refresh = (await page.getByRole("button",{name:"Làm mới",exact:true}).boundingBox())!;
      expect(alerts.x).toBeGreaterThanOrEqual(title.x + title.width);
      expect(alerts.x + alerts.width).toBeLessThanOrEqual(refresh.x);
      expect(Math.abs(alerts.y + alerts.height/2 - refresh.y - refresh.height/2)).toBeLessThan(1);
      expect(left.x + left.width).toBeLessThan(right.x);
      const rows = await filters.getByRole("combobox").evaluateAll(fields => fields.map(el => el.getBoundingClientRect().top));
      expect(new Set(rows).size).toBe(1);
    } else expect(left.y + left.height).toBeLessThan(right.y);
  }
  expect(requests).toHaveLength(initialRequests);
});

test("dashboard groups net units by hour and calendar periods across the year boundary", async ({page}) => {
  const {panel,chart,plot,interval,values,totals,requests} = await openStockChart(page);
  const initialRequests = requests.length;
  await plot.hover({position:{x:2,y:20}});
  await expect(chart.locator(".stock-sales-legend")).toContainText("30/12/2026");
  await expect(values.first()).toHaveText("8");
  await interval.selectOption("hour");
  await expect(plot).toHaveAttribute("aria-valuemax","168");
  await plot.press("Home");
  await expect(values.first()).toHaveText("0");
  await plot.press("ArrowRight");
  await expect(chart).toContainText("01:00 · 30/12/2026");
  await expect(values.first()).toHaveText("-1");
  await interval.selectOption("week");
  await expect(chart).toContainText("04/01 – 05/01/2027");
  await expect(values.first()).toHaveText("18");
  await plot.press("ArrowLeft");
  await expect(chart).toContainText("30/12 – 03/01/2027");
  await expect(values.first()).toHaveText("37");
  for (const unit of ["month", "quarter"]) {
    await interval.selectOption(unit);
    await expect(plot).toHaveAttribute("aria-valuemax","2");
    await expect(values.first()).toHaveText("43");
    await plot.press("Home");
    await expect(values.first()).toHaveText("12");
  }
  await expect(chart).toContainText("Quý 4/2026");
  await expect(totals).toHaveText(["55","43","34","26","20"]);
  expect(requests).toHaveLength(initialRequests);
  await panel.getByLabel("Sức bán").selectOption("14");
  await expect(chart).toContainText("23/12/2026");
  await expect(interval).toHaveValue("quarter");
  await interval.selectOption("day");
  await expect(plot).toHaveAttribute("aria-valuemax","14");
  await panel.getByLabel("Sức bán").selectOption("365");
  await expect(chart).toContainText("06/01/2026");
  await interval.selectOption("hour");
  await expect(plot).toHaveAttribute("aria-valuemax","8760");
  await plot.press("PageDown");
  await expect(chart).toContainText("23:00 · 04/01/2027");
  await interval.selectOption("quarter");
  await expect(plot).toHaveAttribute("aria-valuemax","5");
  await expect(values.first()).toHaveText("43");
  await panel.getByRole("button", {name:/tồn lâu/}).click();
  await expect(chart).toHaveCount(0);
  await expect(interval).toHaveCount(0);
});

test("dashboard can show store sales when there are no at-risk products", async ({page}) => {
  await mockManagerSession(page);
  await page.route("**/api/v1/overview/stock-alerts?*", route => route.fulfill({json:{
    start:"2026-12-05",end:"2026-12-11",items:[],
    sales_series:[{code:"SP1",name:"Sổ tay",unit:"Cuốn",sold:12,risk:false,hours:[[10,12]]}],
  }}));
  await page.goto("/");
  const chart = page.getByRole("region",{name:"Biểu đồ sản phẩm bán chạy nhất"});
  await expect(chart.getByRole("status")).toContainText("Không có sản phẩm");
  await page.getByLabel("Phạm vi biểu đồ").selectOption("store");
  await expect(chart.locator(".stock-sales-row strong")).toHaveText("12");
  await expect(page.locator(".plan-results")).toContainText("Không có sản phẩm thuộc nhóm này");
});

test("dashboard flags fast depletion and aging lots with independent actions on mobile",async({page})=>{
  await mockManagerSession(page);
  await mockProductNavigation(page);
  const queries:URLSearchParams[]=[];
  await page.route("**/api/v1/overview/stock-alerts?*",route=>{
    const query = new URL(route.request().url()).searchParams;
    queries.push(query);
    const coverage=Number(query.get("coverage"));
    const stock={unit:"Cuốn",on_hand:8,held:2,available:6,oldest:null,days_old:null,unknown:0};
    return route.fulfill({json:{start:"2026-12-05",end:"2026-12-11",sales_series:[
      {code:"BK1", name:"Sách bán nhanh", unit:"Cuốn", sold:12, risk:true, hours:[[150,12]]},
      {code:"BK4", name:"Còn ít", unit:"Cuốn", sold:7, risk:true, hours:[[42,7]]},
      {code:"BK5", name:"Đã bán hết", unit:"Cuốn", sold:7, risk:true, hours:[[81,7]]},
    ],items:[
      {...stock,code:"BK1",name:"Sách bán nhanh",sold:12,forecast_days:3,forecast_sold:12,available:24,on_hand:26,days_left:6,reorder:4*coverage+10-24},
      {...stock,code:"BK4",name:"Còn ít",on_hand:5,sold:7,forecast_days:7,forecast_sold:7,available:3,days_left:3,reorder:coverage+10-3},
      {...stock,code:"BK5",name:"Đã bán hết",on_hand:2,sold:7,forecast_days:7,forecast_sold:7,available:0,days_left:0,reorder:coverage+10},
      {...stock,code:"BK2",name:"Sách tồn lâu",sold:0,days_left:null,reorder:0,oldest:"2026-09-01",days_old:102},
      {...stock,code:"BK3",name:"Sách thiếu phiếu nhập",sold:0,days_left:null,reorder:0,unknown:8},
    ]}});
  });
  await page.goto("/");
  const panel=page.getByRole("region",{name:"Cảnh báo và gợi ý nhập hàng"});
  await expect(panel.getByLabel("Dự trữ")).toHaveValue("14");
  const chart = panel.getByRole("region", {name:"Biểu đồ sản phẩm bán chạy nhất"});
  await panel.getByLabel("Chia theo").selectOption("month");
  await expect(chart.getByRole("slider")).toHaveAttribute("aria-valuemax","1");
  await expect(chart.locator("rect")).toHaveCount(3);
  await expect(chart.locator(".stock-sales-row b")).toHaveText(["12","7","7"]);
  await expect(panel).toContainText("Nhập thêm 42 cuốn");
  await expect(panel).toContainText("Cả kỳ 12 cuốn / 7 ngày");
  await expect(panel.locator(".days-left")).toHaveText(["0 ngày","Khoảng 3 ngày","Khoảng 6 ngày"]);
  await expect(panel.locator(".days-left[data-level=out]")).toHaveText("0 ngày");
  await expect(panel.locator(".days-left[data-level=low]")).toHaveText("Khoảng 3 ngày");
  await expect(panel.getByLabel("Tồn từ")).toHaveCount(0);
  await expect(panel.getByLabel("Chờ hàng về")).toHaveCount(0);
  expect(Object.fromEntries(queries[0])).toEqual({history:"7",coverage:"14",reserve:"10",age:"90"});
  await panel.getByLabel("Dự trữ").selectOption("7");
  await expect(panel).toContainText("Nhập thêm 14 cuốn");
  const bar = page.getByRole("region", {name:"Cảnh báo quan trọng"});
  await bar.getByRole("button",{name:"1 sản phẩm tồn lâu"}).click();
  await expect(panel).toBeFocused();
  await expect(panel.getByRole("button",{name:"1 sản phẩm tồn lâu"})).toHaveAttribute("aria-pressed","true");
  await expect(panel.locator("select")).toHaveCount(1);
  await expect(panel.getByLabel("Tồn từ")).toBeVisible();
  await expect(panel).toContainText("102 ngày");
  await panel.getByLabel("Tồn từ").selectOption("180");
  await expect(bar).toContainText("0 sản phẩm tồn lâu");
  await expect(panel.getByRole("button",{name:"0 sản phẩm tồn lâu"})).toHaveAttribute("aria-pressed","true");
  await panel.getByLabel("Tồn từ").selectOption("90");
  await expect(bar).toContainText("1 sản phẩm tồn lâu");
  await expect(panel).toContainText("Từ 01/09/2026");
  await expect(panel).toContainText("Tạm ngừng nhập");
  await expect(panel.getByRole("button",{name:/chưa rõ tuổi tồn/i})).toHaveCount(0);
  await expect(panel.getByRole("group",{name:"Loại cảnh báo"}).getByRole("button")).toHaveCount(4);
  for (const width of [320,390,768,1280]){
    await page.setViewportSize({width,height:800});
    for (const name of [/3 sản phẩm có nguy cơ hết hàng/, /1 sản phẩm tồn lâu/]) {
      await panel.getByRole("button",{name}).click();
      expect(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
    }
  }
  await panel.getByRole("button",{name:/BK2/}).click();
  await expect(page.getByPlaceholder(/Tìm theo mã, mã vạch/)).toHaveValue("BK2");
});

test("admin products paginate filtered results and allow showing all rows",async({page})=>{
  await mockManagerSession(page);
  await mockProductNavigation(page);
  const items=Array.from({length:65},(_,i)=>({masp:"SP"+(101+i),tensp:"Sách "+i,loai:"Sách",dvt:"Cuốn",slton:i<33?10:0,giaban:10000}));
  await page.route(url=>url.pathname==="/api/v1/products",r=>r.fulfill({json:{items}}));
  await page.goto("/");
  await page.getByRole("button",{name:"Sản phẩm",exact:true}).click();
  const rows=page.locator(".product-table tbody tr");
  const size=pagination(page,"top").getByLabel("Số dòng mỗi trang");
  const bottom = pagination(page,"bottom");
  const lowerSize = bottom.getByLabel("Số dòng mỗi trang");
  await expect(rows).toHaveCount(30);
  await expect(size).toHaveValue("30");
  await expect(lowerSize).toHaveValue("30");
  await expect(page.locator(".list-pagination + .table-scroll + .list-pagination")).toBeVisible();
  await pagination(page,"bottom").getByRole("button",{name:"Trang sau"}).click();
  await expect(rows.first()).toContainText("SP131");
  await expect(pagination(page,"top")).toContainText("31–60 / 65 dòng");
  await pagination(page,"top").getByRole("button",{name:"Trang sau"}).click();
  await expect(bottom).toContainText("Trang 3/3");
  await expect(rows).toHaveCount(5);
  await page.getByLabel("Lượng tồn",{exact:true}).selectOption("out");
  await expect(rows).toHaveCount(30);
  await expect(rows.first()).toContainText("SP134");
  await expect(pagination(page,"top").getByRole("button",{name:"Trang trước"})).toBeDisabled();
  await lowerSize.selectOption({label:"Toàn bộ"});
  await expect(size).toHaveValue("all");
  await expect(rows).toHaveCount(32);
  await page.getByRole("button",{name:"Xóa bộ lọc"}).click();
  await expect(rows).toHaveCount(65);
  await size.selectOption("50");
  await expect(lowerSize).toHaveValue("50");
  await expect(rows).toHaveCount(50);
  await page.setViewportSize({width:320,height:800});
  await pagination(page,"bottom").getByRole("button",{name:"Trang sau"}).click();
  await expect(rows).toHaveCount(15);
  await expect(page.locator(".list-pagination")).toHaveCount(2);
  expect(await page.locator(".list-pagination").evaluateAll(els=>els.every(el=>el.scrollWidth<=el.clientWidth))).toBe(true);
});

test("customer paging combines bounded responses for 100 rows and all filtered results",async({page})=>{
  await mockManagerSession(page);
  await page.route("**/api/v1/auth/me",r=>r.fulfill({json:{...manager,permissions:[...manager.permissions,"customers"]}}));
  const customers=Array.from({length:115},(_,i)=>({...member,code:"KH"+i}));
  await page.route("**/api/v1/customers/search",r=>{
    const {offset,limit}=r.request().postDataJSON();
    expect(limit).toBeLessThanOrEqual(50);
    return r.fulfill({json:{items:customers.slice(offset,offset+limit),total:customers.length}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Khách hàng",exact:true}).click();
  const rows=page.locator(".customer-row");
  await expect(rows).toHaveCount(30);
  await pagination(page,"top").getByLabel("Số dòng mỗi trang").selectOption("100");
  await expect(rows).toHaveCount(100);
  await pagination(page,"bottom").getByRole("button",{name:"Trang sau"}).click();
  await expect(rows).toHaveCount(15);
  await pagination(page,"bottom").getByLabel("Số dòng mỗi trang").selectOption("all");
  await expect(pagination(page,"top").getByLabel("Số dòng mỗi trang")).toHaveValue("all");
  await expect(rows).toHaveCount(115);
  await expect(rows.last()).toContainText("KH114");
});

test("all online orders continue after the last order even if a new order arrives", async ({page})=>{
  await mockManagerSession(page);
  const time = "2026-12-31T23:59:59.123000+07:00";
  const orders=Array.from({length:101},(_,i)=>({
    order_code:"KEY-"+String(101-i).padStart(3,"0"), created_at:time, status:"DA_GIAO",
    payment_status:"COD_CHO_THU", receiver_name:"Đơn thử", total:50000,
  }));
  await page.route(url=>url.pathname==="/api/v1/online-orders",route=>{
    const query=new URL(route.request().url()).searchParams;
    const limit=Number(query.get("limit"));
    expect(query.get("offset")).toBe("0");
    if (!query.has("after_code")) {
      return route.fulfill({json:{items:orders.slice(0,limit),total:orders.length,has_more:true}});
    }
    expect(query.get("after_time")).toBe(time);
    expect(query.get("after_code")).toBe("KEY-002");
    const updated=[{...orders[0],order_code:"KEY-102"},...orders];
    return route.fulfill({json:{items:updated.slice(101),total:null,has_more:false}});
  });
  await page.goto("/");
  await page.getByRole("button",{name:"Đơn hàng online",exact:true}).click();
  const rows=page.locator(".online-orders-row");
  await expect(rows).toHaveCount(30);
  await pagination(page,"top").getByLabel("Số dòng mỗi trang").selectOption("all");
  await expect(rows).toHaveCount(101);
  await expect(rows.locator("b").first()).toHaveText("KEY-101");
  await expect(rows.last()).toContainText("KEY-001");
});
