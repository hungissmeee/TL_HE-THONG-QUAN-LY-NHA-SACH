import { expect, test } from "@playwright/test";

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
    "home", "products", "suppliers", "imports", "invoices", "returns",
    "promotions", "authors", "genres", "publishers", "brands",
    "shifts", "report_center",
  ],
  csrf_cookie_name: "bookstore_csrf",
};

const reportGroups = {
  groups: [
    {
      title: "BÁO CÁO BÁN HÀNG",
      items: [
        { key: "daily_sales", title: "Báo cáo cuối ngày" },
        { key: "sales_time", title: "Bán hàng theo thời gian" },
      ],
    },
    {
      title: "BÁO CÁO HÀNG HÓA / KHO",
      items: [
        { key: "current_inventory", title: "Tồn kho hiện tại" },
        { key: "stock_movement", title: "Báo cáo nhập xuất tồn" },
      ],
    },
  ],
};

const dailySales = {
  key: "daily_sales",
  title: "BÁO CÁO CUỐI NGÀY BÁN HÀNG",
  headers: [
    "Mã chứng từ", "Thời gian", "SL sản phẩm", "Doanh thu", "Giảm giá",
    "Thực thu", "Tiền hoàn", "Doanh thu sau hoàn", "Nhân viên", "Ca",
    "Trạng thái", "Loại chứng từ",
  ],
  rows: [
    ["HD000001", "2026-12-01T10:00:00", 2, 200, 0, 200, 0, 200, "NV001", "Ca 1", "Hợp lệ", "Bán hàng"],
    ["HD000002", "2026-12-01T10:30:00", 1, 100, 0, 0, 0, 0, "NV001", "Ca 1", "Đã hủy", "Bán hàng"],
  ],
  money_cols: [3, 4, 5, 6, 7],
  number_cols: [2],
  date_cols: [1],
  percent_cols: [],
  sum_cols: [2, 3, 4, 5, 6, 7],
  period: false,
  period_value: "day",
  no_date: false,
};

async function mockManagerSession(page: import("@playwright/test").Page) {
  await page.addInitScript(() => {
    document.cookie = "bookstore_csrf=e2e-csrf-token; path=/; SameSite=Lax";
  });
  await page.route("**/api/v1/auth/me", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(manager),
  }));
}

test("reports page loads report rows, totals and downloads XLSX", async ({ page }) => {
  await mockManagerSession(page);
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
    return pathname === "/api/v1/reports/daily_sales" || pathname === "/api/v1/reports/current_inventory";
  }, route => {
    const isInventory = new URL(route.request().url()).pathname.endsWith("/current_inventory");
    const payload = isInventory ? {
      ...dailySales,
      key: "current_inventory",
      title: "BÁO CÁO TỒN KHO HIỆN TẠI",
      headers: ["Mã hàng", "Tên hàng hóa", "Số lượng tồn"],
      rows: [["SP000001", "Sách thử nghiệm", 12]],
      money_cols: [], number_cols: [2], date_cols: [], percent_cols: [], sum_cols: [2],
      no_date: true,
    } : dailySales;
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(payload) });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "BÁO CÁO" }).click();
  await page.getByRole("button", { name: "Trung tâm báo cáo" }).click();
  await expect(page.getByText("HD000001")).toBeVisible();
  await expect(page.getByText("HD000002")).toBeVisible();
  await expect(page.getByRole("cell", { name: "TỔNG CỘNG" })).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Xuất Excel" }).click();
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

test("mobile navigation opens drawer and report table keeps horizontal scrolling", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await context.newPage();
  await mockManagerSession(page);
  await page.route(url => new URL(url).pathname === "/api/v1/reports", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(reportGroups),
  }));
  await page.route(url => new URL(url).pathname === "/api/v1/reports/daily_sales", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(dailySales),
  }));

  await page.goto("/");
  await page.getByRole("button", { name: "Mở menu" }).click();
  await page.getByRole("button", { name: "BÁO CÁO" }).click();
  await page.getByRole("button", { name: "Trung tâm báo cáo" }).click();
  await expect(page.getByText("HD000001")).toBeVisible();
  const canScrollHorizontally = await page.locator(".report-table-scroll").evaluate(
    element => element.scrollWidth > element.clientWidth,
  );
  expect(canScrollHorizontally).toBeTruthy();
  await context.close();
});

test("import list matches desktop quick filters, columns and double-click detail", async ({ page }) => {
  await mockManagerSession(page);
  const queries: string[] = [];
  await page.route("**/api/v1/imports/lookups", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      employee: { manv: "QL001", tennv: "Quản lý thử nghiệm", vaitro: "Quản lý" },
      suppliers: [{ code: "NCC000001", name: "Nhà cung cấp thử nghiệm" }],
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
  await page.getByRole("button", { name: "Phiếu nhập" }).click();
  const quickFilter = page.getByLabel("Lọc nhanh");
  await expect(quickFilter).toHaveValue("this_month");
  await quickFilter.selectOption("yesterday");
  await expect.poll(() => queries.some(query => query.includes("start_date=") && query.includes("end_date="))).toBeTruthy();
  await expect(page.getByRole("columnheader")).toHaveCount(8);
  await expect(page.getByRole("columnheader", { name: "Thao tác" })).toHaveCount(0);
  await page.getByRole("row", { name: /PN000001/ }).dblclick();
  await expect(page.getByText("Chi tiết phiếu nhập PN000001")).toBeVisible();
});
