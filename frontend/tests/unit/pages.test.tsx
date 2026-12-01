import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { AssistantPage } from "../../src/features/ai/AssistantPage";
import { LoginPage } from "../../src/features/auth/LoginPage";
import { DashboardPage } from "../../src/features/dashboard/DashboardPage";
import { adminUser, API, dashboard, page, proposal } from "../msw/handlers";
import { server } from "../msw/server";
import { renderWithProviders } from "./test-utils";

describe("DashboardPage", () => {
  it("renders real metrics from the API, labelled as demo data", async () => {
    server.use(http.get(`${API}/dashboard/summary`, () => HttpResponse.json(dashboard)));
    renderWithProviders(<DashboardPage />);
    const metrics = await screen.findByRole("region", { name: "Key metrics" });
    expect(within(metrics).getByText("51")).toBeInTheDocument();
    expect(within(metrics).getByText("$2,543.00")).toBeInTheDocument();
    expect(screen.getByText("Demo data")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /At risk: 10 customers/ })).toBeInTheDocument();
    expect(screen.getByRole("table", { hidden: true })).toHaveTextContent("Revenue per day");
  });

  it("guides admins to the import when there is no data", async () => {
    server.use(http.get(`${API}/dashboard/summary`, () => HttpResponse.json({
      ...dashboard, customers_total: 0, orders_total: 0, sync: { last_job: null, last_success_at: null, last_webhook_at: null } })));
    renderWithProviders(<DashboardPage />);
    expect(await screen.findByText("No customers or orders yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Go to WooCommerce sync" })).toBeInTheDocument();
  });
});

describe("LoginPage", () => {
  it("shows the server's error for bad credentials", async () => {
    server.use(
      http.get(`${API}/auth/me`, () => HttpResponse.json({ error: { code: "unauthorized", message: "Please sign in." } }, { status: 401 })),
      http.post(`${API}/auth/login`, () => HttpResponse.json(
        { error: { code: "invalid_credentials", message: "Incorrect e-mail or password." } }, { status: 401 })),
    );
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-mail"), "admin@test.local");
    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect e-mail or password.");
  });

  it("signs in and leaves the login page (regression: session must reach the app)", async () => {
    let signedIn = false;
    server.use(
      http.get(`${API}/auth/me`, () => signedIn ? HttpResponse.json(adminUser)
        : HttpResponse.json({ error: { code: "unauthorized", message: "Please sign in." } }, { status: 401 })),
      http.post(`${API}/auth/login`, () => { signedIn = true; return HttpResponse.json(adminUser); }),
    );
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-mail"), "admin@test.local");
    await user.type(screen.getByLabelText("Password"), "right-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Home page")).toBeInTheDocument();
  });

  it("validates empty fields without calling the API", async () => {
    server.use(http.get(`${API}/auth/me`, () => HttpResponse.json({ error: { code: "unauthorized", message: "x" } }, { status: 401 })));
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter your password")).toBeInTheDocument();
  });
});

describe("AssistantPage", () => {
  it("labels the rules fallback and approves a proposal through the API", async () => {
    let approved = false;
    server.use(
      http.get(`${API}/ai/proposals`, () => HttpResponse.json(page(approved ? [] : [proposal]))),
      http.get(`${API}/ai/runs`, () => HttpResponse.json(page([]))),
      http.post(`${API}/ai/proposals/7/approve`, () => {
        approved = true;
        return HttpResponse.json({ ...proposal, status: "executed", result: { follow_up_id: 5 } });
      }),
    );
    renderWithProviders(<AssistantPage />);
    expect((await screen.findAllByText("Rules-based (no AI model)")).length).toBeGreaterThan(0);
    expect(await screen.findByText(/Check in with Emma/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Approved and applied")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("No pending proposals")).toBeInTheDocument());
  });
});
