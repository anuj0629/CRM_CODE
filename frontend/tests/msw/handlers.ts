import { http, HttpResponse } from "msw";

import type { CustomerSummary, DashboardSummary, Page, Proposal, User } from "../../src/lib/types";

export const API = "*/api/v1";

export const adminUser: User = { id: 1, email: "admin@test.local", full_name: "Ada Admin", role: "admin" };

export function customer(overrides: Partial<CustomerSummary> = {}): CustomerSummary {
  return {
    id: 1, full_name: "Emma Walker", first_name: "Emma", last_name: "Walker", email: "emma.walker@example.com",
    phone: "+1 503 555 0101", company: null, city: "Portland", country: "US", source: "woocommerce",
    lifecycle_stage: "loyal", order_count: 4, total_spent_cents: 45_600, last_order_at: "2026-11-20T10:00:00Z",
    created_at: "2026-01-02T10:00:00Z", woo_customer_id: 2, tags: [], ...overrides,
  };
}

export function page<T>(items: T[], total = items.length): Page<T> {
  return { items, page: 1, page_size: 20, total };
}

export const dashboard: DashboardSummary = {
  data_mode: "demo",
  currency: "USD",
  customers_total: 51,
  new_customers_30d: 7,
  orders_total: 100,
  orders_30d: 18,
  revenue_30d_cents: 254_300,
  revenue_all_time_cents: 1_234_500,
  avg_order_value_30d_cents: 14_128,
  orders_by_status: { completed: 80, processing: 12, refunded: 8 },
  customers_by_stage: { lead: 5, new: 8, active: 10, loyal: 8, at_risk: 10, lapsed: 10 },
  revenue_by_day: Array.from({ length: 30 }, (_, i) => ({ date: `2026-11-${String(i + 1).padStart(2, "0")}`, revenue_cents: i * 1000 })),
  recent_orders: [{ id: 9, number: "1099", status: "processing", total_cents: 8_900, currency: "USD",
    date_created_gmt: "2026-11-30T10:00:00Z", customer_id: 1, customer_name: "Emma Walker" }],
  recent_activity: [{ id: 3, type: "order_placed", summary: "Order #1099 placed", occurred_at: "2026-11-30T10:00:00Z",
    customer_id: 1, customer_name: "Emma Walker", actor_type: "sync" }],
  follow_ups: { overdue: 2, due_next_7_days: 3 },
  sync: { last_job: { id: 1, kind: "full", status: "succeeded", mode: "demo", started_at: "2026-11-30T09:00:00Z",
    finished_at: "2026-11-30T09:00:05Z", error_summary: null }, last_success_at: "2026-11-30T09:00:05Z", last_webhook_at: null },
};

export const proposal: Proposal = {
  id: 7, ai_run_id: 3, customer_id: 1, customer_name: "Emma Walker", action_type: "create_follow_up",
  payload: { title: "Check in with Emma: no order in 120 days", due_in_days: 3, notes: "" },
  rationale: "At risk: last order 120 days ago after 4 paid orders.", status: "pending", provider: "rules",
  decided_by_id: null, decided_at: null, result: null, created_at: "2026-11-30T10:00:00Z",
};

/** Handlers every page needs (session + app chrome). Tests override per scenario with server.use(). */
export const defaultHandlers = [
  http.get(`${API}/auth/me`, () => HttpResponse.json(adminUser)),
  http.get(`${API}/integration/status`, () => HttpResponse.json({
    mode: "demo", store_url: null, credentials_configured: false, webhook_secret_configured: true,
    webhook_url_path: "/api/v1/webhooks/woocommerce", gateway_error: null, last_jobs: [], recent_errors: [],
    recent_webhooks: [], orders_cursor: null, synced_customers: 40, synced_orders: 100,
  })),
  http.get(`${API}/tags`, () => HttpResponse.json([{ id: 1, name: "VIP", color: "amber" }])),
  http.get(`${API}/ai/status`, () => HttpResponse.json({
    provider: "rules", model: null, live: false, label: "Rules-based fallback (no ANTHROPIC_API_KEY set)" })),
];
