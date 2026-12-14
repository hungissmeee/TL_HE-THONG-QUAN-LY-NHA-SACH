import { expect, test } from "@playwright/test";

const product = {
  product_code: "SP000001",
  name: "Sách kiểm thử BookHub",
  slug: "sach-kiem-thu-bookhub",
  short_description: "Mô tả ngắn của sách.",
  price: 150000,
  vat: 0,
  stock_quantity: 8,
  image_url: null,
  publisher: "Nhà xuất bản thử nghiệm",
  authors: "Tác giả kiểm thử",
};

const productDetail = {
  ...product,
  description: "Nội dung giới thiệu sách dùng để kiểm tra trang chi tiết.",
  unit: "Cuốn",
  isbn: "9786040000001",
  publication_year: 2026,
  authors: ["Tác giả kiểm thử"],
  genres: ["Công nghệ"],
  images: [],
};

function emptyCart() {
  return { cart_id: 1, items: [], subtotal: 0, item_count: 0 };
}

function cartWithBook() {
  return {
    cart_id: 1,
    items: [{
      product_code: product.product_code,
      name: product.name,
      slug: product.slug,
      unit_price: product.price,
      quantity: 1,
      image_url: null,
      available_quantity: 8,
      line_total: product.price,
    }],
    subtotal: product.price,
    item_count: 1,
  };
}

async function mockStorefrontApi(page: import("@playwright/test").Page) {
  await page.addInitScript(() => {
    document.cookie = "bookstore_store_csrf=e2e-shop-csrf; path=/; SameSite=Lax";
  });

  let cart = emptyCart();
  let customer: {
    customer_code: string;
    full_name: string;
    email: string;
    phone: string | null;
  } | null = null;
  let submittedOrder: {
    body: Record<string, unknown>;
    idempotencyKey: string | undefined;
  } | null = null;

  await page.route(
    url => new URL(url).pathname.startsWith("/api/v1/storefront"),
    async route => {
      const request = route.request();
      const pathname = new URL(request.url()).pathname;
      const method = request.method();

      if (pathname === "/api/v1/storefront/session" && method === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ ready: true }),
        });
        return;
      }

      if (pathname === "/api/v1/storefront/products" && method === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ items: [product] }),
        });
        return;
      }

      if (
        pathname === "/api/v1/storefront/products/sach-kiem-thu-bookhub" &&
        method === "GET"
      ) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ item: productDetail }),
        });
        return;
      }

      if (pathname === "/api/v1/storefront/cart" && method === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(cart),
        });
        return;
      }

      if (pathname === "/api/v1/storefront/auth/me" && method === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            authenticated: Boolean(customer),
            customer,
          }),
        });
        return;
      }

      if (pathname === "/api/v1/storefront/cart/items" && method === "POST") {
        cart = cartWithBook();
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(cart),
        });
        return;
      }

      if (pathname === "/api/v1/storefront/orders" && method === "POST") {
        submittedOrder = {
          body: request.postDataJSON() as Record<string, unknown>,
          idempotencyKey: request.headers()["idempotency-key"],
        };
        cart = emptyCart();
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify({
            order_code: "DH000001",
            total: 180000,
            payment_method: "COD",
          }),
        });
        return;
      }

      if (pathname === "/api/v1/storefront/auth/register" && method === "POST") {
        const data = request.postDataJSON() as {
          full_name: string;
          email: string;
          phone: string;
        };
        customer = {
          customer_code: "KH000001",
          full_name: data.full_name,
          email: data.email,
          phone: data.phone,
        };
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify({ customer_code: customer.customer_code }),
        });
        return;
      }

      if (pathname === "/api/v1/storefront/auth/logout" && method === "POST") {
        customer = null;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ authenticated: false }),
        });
        return;
      }

      await route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Not found" }),
      });
    },
  );

  return {
    getSubmittedOrder: () => submittedOrder,
  };
}

test("customer can browse a book, view details, add to cart and place a COD guest order", async ({ page }) => {
  const api = await mockStorefrontApi(page);
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Khám phá sách" })).toBeVisible();
  await expect(page.getByRole("button", { name: product.name })).toBeVisible();
  await page.getByRole("button", { name: product.name }).click();

  const detail = page.getByRole("dialog", { name: "Chi tiết sản phẩm" });
  await expect(detail.getByText("Nhà xuất bản thử nghiệm")).toBeVisible();
  await expect(detail.getByText("9786040000001")).toBeVisible();
  await detail.getByRole("button", { name: /Thêm vào giỏ hàng/ }).click();

  await expect(page.getByText("Đã thêm sản phẩm vào giỏ hàng.")).toBeVisible();
  await page.getByRole("button", { name: "Giỏ hàng", exact: true }).click();

  const cart = page.getByRole("dialog", { name: "Giỏ hàng" });
  await expect(cart.getByText(product.name)).toBeVisible();
  await expect(cart.locator(".store-cart-summary strong")).toContainText("150.000");
  await cart.getByRole("button", { name: /Tiến hành đặt hàng/ }).click();

  const checkout = page.getByRole("dialog", { name: "Đặt hàng" });
  await checkout.getByLabel("Người nhận").fill("Nguyễn An");
  await checkout.getByLabel("Số điện thoại").fill("0912345678");
  await checkout.getByLabel("Tỉnh/Thành phố").fill("Đà Nẵng");
  await checkout.getByLabel("Quận/Huyện").fill("Hải Châu");
  await checkout.getByLabel("Địa chỉ chi tiết").fill("12 Nguyễn Văn Linh");
  await checkout.getByRole("button", { name: "Xác nhận đặt hàng" }).click();

  await expect(page.getByRole("heading", { name: "Đặt hàng thành công!" })).toBeVisible();
  await expect(page.locator(".store-payment-result").getByText(/DH000001/)).toBeVisible();

  const submitted = api.getSubmittedOrder();
  expect(submitted?.body.payment_method).toBe("COD");
  expect(submitted?.body.receiver_name).toBe("Nguyễn An");
  expect(submitted?.idempotencyKey).toMatch(/^[0-9a-f-]{36}$/i);
});

test("customer registration displays the account profile and supports logout", async ({ page }) => {
  await mockStorefrontApi(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Tài khoản" }).click();

  const account = page.getByRole("dialog", { name: "Tài khoản khách hàng" });
  await account.getByRole("button", { name: "Tạo tài khoản", exact: true }).first().click();
  await account.getByLabel("Họ và tên").fill("Nguyễn An");
  await account.getByLabel("Số điện thoại").fill("0912345678");
  await account.getByLabel("Email").fill("an@example.test");
  await account.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await account.getByRole("button", { name: "Tạo tài khoản", exact: true }).last().click();

  await expect(page.getByText("Tạo tài khoản thành công.")).toBeVisible();
  await page.getByRole("button", { name: "Tài khoản" }).click();

  const profile = page.getByRole("dialog", { name: "Tài khoản khách hàng" });
  await expect(profile.getByRole("heading", { name: "Nguyễn An" })).toBeVisible();
  await expect(profile.getByText("an@example.test")).toBeVisible();
  await profile.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(page.getByRole("button", { name: "Tài khoản" })).toBeVisible();
});
