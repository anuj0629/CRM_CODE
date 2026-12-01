import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { CustomerFormDialog } from "../../src/features/customers/CustomerFormDialog";
import { CustomersPage } from "../../src/features/customers/CustomersPage";
import type { CustomerDetail } from "../../src/lib/types";
import { API, customer, page } from "../msw/handlers";
import { server } from "../msw/server";
import { renderWithProviders } from "./test-utils";

describe("CustomersPage", () => {
  it("shows a loading skeleton, then customer rows", async () => {
    server.use(http.get(`${API}/customers`, () => HttpResponse.json(page([customer(), customer({ id: 2, full_name: "Liam Bennett",
      first_name: "Liam", last_name: "Bennett", lifecycle_stage: "at_risk", email: "liam@example.org", total_spent_cents: 12_000 })]))));
    renderWithProviders(<CustomersPage />, { route: "/customers" });
    const table = await screen.findByRole("table", { name: "Customers" });
    expect(within(table).getByText("Emma Walker")).toBeInTheDocument();
    expect(within(table).getByText("At risk")).toBeInTheDocument();
    expect(within(table).getByText("$456.00")).toBeInTheDocument();
  });

  it("passes filters to the API and shows a helpful empty state", async () => {
    const seen: URL[] = [];
    server.use(http.get(`${API}/customers`, ({ request }) => { seen.push(new URL(request.url)); return HttpResponse.json(page([])); }));
    renderWithProviders(<CustomersPage />, { route: "/customers" });
    await userEvent.click(await screen.findByRole("button", { name: "Lapsed" }));
    expect(await screen.findByText("No customers match these filters")).toBeInTheDocument();
    await waitFor(() => expect(seen.at(-1)?.searchParams.get("stage")).toBe("lapsed"));
  });

  it("shows an error state with retry", async () => {
    server.use(http.get(`${API}/customers`, () => HttpResponse.json({ error: { code: "internal_error", message: "Database offline" } }, { status: 500 })));
    renderWithProviders(<CustomersPage />, { route: "/customers" });
    expect(await screen.findByText("Database offline")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("CustomerFormDialog", () => {
  const open = (props: Partial<Parameters<typeof CustomerFormDialog>[0]> = {}) =>
    renderWithProviders(<CustomerFormDialog open onOpenChange={() => {}} onSaved={() => {}} {...props} />);

  it("validates required fields, e-mail and country before calling the API", async () => {
    const post = vi.fn();
    server.use(http.post(`${API}/customers`, () => { post(); return HttpResponse.json({}); }));
    open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Create customer" }));
    expect(await screen.findByText("First name is required")).toBeInTheDocument();
    expect(screen.getByText("Provide an e-mail address or a phone number")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/First name/), "Maria");
    await user.type(screen.getByLabelText("E-mail"), "not-an-email");
    await user.type(screen.getByLabelText("Country"), "S1");
    await user.click(screen.getByRole("button", { name: "Create customer" }));
    expect(await screen.findByText("Enter a valid e-mail address")).toBeInTheDocument();
    expect(screen.getByText(/2-letter country code/)).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  it("submits a clean payload and reports success", async () => {
    let body: Record<string, unknown> = {};
    const onSaved = vi.fn();
    server.use(http.post(`${API}/customers`, async ({ request }) => {
      body = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ ...customer({ id: 9, source: "manual", woo_customer_id: null }), possible_duplicates: [] }, { status: 201 });
    }));
    open({ onSaved });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/First name/), "  Maria ");
    await user.type(screen.getByLabelText("Phone"), "+34 600 555 010");
    await user.type(screen.getByLabelText("Country"), "es");
    await user.click(screen.getByRole("button", { name: "Create customer" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(body).toMatchObject({ first_name: "Maria", email: null, phone: "+34 600 555 010", country: "ES" });
    expect(await screen.findByText("Customer created")).toBeInTheDocument();
  });

  it("shows a duplicate e-mail conflict next to the field", async () => {
    server.use(http.post(`${API}/customers`, () => HttpResponse.json(
      { error: { code: "duplicate_email", message: "A customer with this e-mail already exists.", details: { existing_customer_id: 1 } } },
      { status: 409 })));
    open();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/First name/), "Emma");
    await user.type(screen.getByLabelText("E-mail"), "emma.walker@example.com");
    await user.click(screen.getByRole("button", { name: "Create customer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already exists");
  });

  it("locks WooCommerce-owned fields when editing a linked customer", async () => {
    const linked: CustomerDetail = { ...customer(), notes: null, first_order_at: null, woo_date_created: null, last_synced_at: null,
      deleted_in_woo: false, open_follow_ups: 0, woo_owned_fields: ["first_name", "last_name", "email", "phone", "company", "city", "country"] };
    open({ customer: linked });
    expect(await screen.findByLabelText("E-mail")).toBeDisabled();
    expect(screen.getByLabelText("Internal notes")).toBeEnabled();
    expect(screen.getAllByText("Managed in WooCommerce: change it in the store").length).toBeGreaterThan(0);
  });
});
