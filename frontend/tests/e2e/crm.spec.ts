import { expect, type Page, test } from "@playwright/test";

const ADMIN = { email: "admin@e2e.local", password: "E2e-Admin-Pass-1" };
const STAFF = { email: "staff@e2e.local", password: "E2e-Staff-Pass-1" };

async function signIn(page: Page, who = ADMIN) {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill(who.email);
  await page.getByLabel("Password").fill(who.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
}

test.describe.configure({ mode: "serial" });

test("sign-in rejects a wrong password, accepts the right one, and signs out", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("E-mail").fill(ADMIN.email);
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Incorrect e-mail or password.");
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /Welcome back/ })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
});

test("dashboard shows real, demo-labelled metrics", async ({ page }) => {
  await signIn(page);
  const metrics = page.getByRole("region", { name: "Key metrics" });
  await expect(metrics.getByText("100", { exact: true })).toBeVisible(); // 100 demo orders imported
  await expect(page.getByText("Demo mode.", { exact: false })).toBeVisible();
  await expect(page.getByText("Demo data")).toBeVisible();
  await page.getByRole("button", { name: /Lapsed: \d+ customers/ }).click();
  await expect(page).toHaveURL(/\/customers\?stage=lapsed/);
  await expect(page.getByRole("table", { name: "Customers" }).getByText("Lapsed").first()).toBeVisible();
});

test("customer workflow: create, open, log a communication with a follow-up", async ({ page }) => {
  await signIn(page);
  const unique = Date.now();
  await page.goto("/customers");
  await page.getByRole("button", { name: "New customer" }).click();
  const dialog = page.getByRole("dialog", { name: "New customer" });
  await dialog.getByRole("button", { name: "Create customer" }).click();
  await expect(dialog.getByText("First name is required")).toBeVisible(); // client-side validation
  await dialog.getByLabel("First name").fill("Erin");
  await dialog.getByLabel("Last name").fill(`Tester${unique}`);
  await dialog.getByLabel("E-mail").fill(`erin.${unique}@example.com`);
  await dialog.getByLabel("Country").fill("gb");
  await dialog.getByRole("button", { name: "Create customer" }).click();

  await expect(page).toHaveURL(/\/customers\/\d+$/);
  await expect(page.getByRole("heading", { name: `Erin Tester${unique}` })).toBeVisible();

  await page.getByRole("button", { name: "Log communication" }).click();
  const log = page.getByRole("dialog", { name: "Log a communication" });
  await log.getByLabel("Subject").fill("Asked about boot sizes");
  await log.getByLabel("Details").fill("Customer wants a size guide for hiking boots.");
  await log.getByLabel("Schedule a follow-up").check();
  await log.getByLabel("Follow-up title").fill("Send the size guide");
  await log.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Communication recorded")).toBeVisible();

  await page.getByRole("tab", { name: "Communications" }).click();
  await expect(page.getByRole("tabpanel").getByText("Asked about boot sizes")).toBeVisible();
  await page.getByRole("tab", { name: /Follow-ups/ }).click();
  await expect(page.getByRole("tabpanel").getByText("Send the size guide")).toBeVisible();
  await page.getByRole("tab", { name: "Timeline" }).click();
  await expect(page.getByText(/Follow-up scheduled: Send the size guide/)).toBeVisible();
});

test("order viewing and posting a note to WooCommerce (simulated on the demo store)", async ({ page }) => {
  await signIn(page);
  await page.goto("/orders");
  await page.getByLabel("Status").selectOption("completed");
  const table = page.getByRole("table", { name: "Orders" });
  await expect(table.getByText("Completed").first()).toBeVisible();
  await table.getByRole("link", { name: /^#\d+$/ }).first().click();
  await expect(page.getByRole("table", { name: "Order items" })).toBeVisible();

  await page.getByRole("button", { name: "Add note or message" }).click();
  const log = page.getByRole("dialog", { name: "Log a communication" });
  await log.getByLabel("Type").selectOption("email");
  await log.getByLabel("Direction").selectOption("outbound");
  await log.getByLabel("Subject").fill("Delivery update");
  await log.getByLabel("Details").fill("Your order is on its way.");
  await log.getByLabel("Record as").selectOption("draft");
  await log.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Draft saved (not sent)")).toBeVisible();

  await page.getByRole("button", { name: "Post to WooCommerce" }).click();
  const confirm = page.getByRole("dialog", { name: "Post as WooCommerce order note" });
  await confirm.getByRole("button", { name: "Post private note" }).click();
  await expect(page.getByText(/Simulated on the demo store/)).toBeVisible();
  await expect(page.getByText("Simulated (demo store)")).toBeVisible();
});

test("synchronisation: re-import is idempotent and a store order arrives via signed webhook", async ({ page }) => {
  await signIn(page);
  await page.goto("/integration");
  await page.getByRole("button", { name: "Full import (customers + orders)" }).click();
  await expect(page.getByText(/Sync succeeded: 100 fetched · 0 new · 0 updated · 100 unchanged/)).toBeVisible();
  await page.getByRole("button", { name: "Simulate a new store order" }).click();
  await expect(page.getByText(/signed webhook accepted/)).toBeVisible();
  await expect(page.getByText(/order\.created · #\d+/)).toBeVisible();
  await expect(page.getByText("Processed").first()).toBeVisible();
});

test("AI follow-up sweep proposes actions that only apply after approval", async ({ page }) => {
  await signIn(page);
  await page.goto("/assistant");
  await expect(page.getByText("Rules-based (no AI model)").first()).toBeVisible();
  await page.getByRole("button", { name: "Run follow-up sweep" }).click();
  await expect(page.getByText(/proposal\(s\) ready for your review/)).toBeVisible();
  const approve = page.getByRole("button", { name: "Approve" }).first();
  await approve.click();
  await expect(page.getByText(/Approved/).first()).toBeVisible();
});

test("staff users cannot run syncs or see the audit log", async ({ page }) => {
  await signIn(page, STAFF);
  await expect(page.getByRole("link", { name: "Audit log" })).toHaveCount(0);
  await page.goto("/integration");
  await expect(page.getByRole("button", { name: "Full import (customers + orders)" })).toBeDisabled();
});
