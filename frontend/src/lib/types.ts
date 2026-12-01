// Types mirroring the backend API schemas (backend/app/schemas, backend/app/ai/schemas.py).

export type Role = "admin" | "staff";
export type LifecycleStage = "lead" | "new" | "active" | "loyal" | "at_risk" | "lapsed";
export type CustomerSource = "woocommerce" | "guest_order" | "manual";
export type CommunicationStatus = "logged" | "draft" | "posted_to_woocommerce" | "simulated" | "failed";
export type Channel = "email" | "phone" | "sms" | "meeting" | "internal_note" | "woo_order_note";
export type Direction = "inbound" | "outbound" | "internal";

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
}

export interface Tag {
  id: number;
  name: string;
  color: string;
}

export interface CustomerSummary {
  id: number;
  full_name: string;
  first_name: string;
  last_name: string;
  email: string | null;
  phone: string | null;
  company: string | null;
  city: string | null;
  country: string | null;
  source: CustomerSource;
  lifecycle_stage: LifecycleStage;
  order_count: number;
  total_spent_cents: number;
  last_order_at: string | null;
  created_at: string;
  woo_customer_id: number | null;
  tags: Tag[];
}

export interface CustomerDetail extends CustomerSummary {
  notes: string | null;
  first_order_at: string | null;
  woo_date_created: string | null;
  last_synced_at: string | null;
  deleted_in_woo: boolean;
  open_follow_ups: number;
  woo_owned_fields: string[];
}

export interface DuplicateHint {
  customer_id: number;
  full_name: string;
  email: string | null;
  score: number;
  reasons: string[];
}

export interface CustomerCreateResult extends CustomerDetail {
  possible_duplicates: DuplicateHint[];
}

export interface DuplicatePair {
  score: number;
  reasons: string[];
  a: CustomerSummary;
  b: CustomerSummary;
}

export interface Activity {
  id: number;
  type: string;
  summary: string;
  details: Record<string, unknown> | null;
  actor_type: "user" | "sync" | "agent" | "system";
  occurred_at: string;
}

export interface OrderItem {
  id: number;
  name: string;
  sku: string | null;
  quantity: number;
  total_cents: number;
  product_id: number | null;
}

export interface OrderSummary {
  id: number;
  woo_order_id: number;
  number: string;
  status: string;
  currency: string;
  total_cents: number;
  date_created_gmt: string;
  customer_id: number | null;
  customer_name: string | null;
  billing_email: string | null;
  payment_method_title: string | null;
  item_count: number;
}

export interface OrderDetail extends OrderSummary {
  items: OrderItem[];
  total_tax_cents: number;
  discount_cents: number;
  shipping_cents: number;
  date_modified_gmt: string | null;
  date_paid_gmt: string | null;
  date_completed_gmt: string | null;
  billing_first_name: string | null;
  billing_last_name: string | null;
  billing_city: string | null;
  billing_country: string | null;
  customer_note: string | null;
  last_synced_at: string | null;
}

export interface Communication {
  id: number;
  customer_id: number;
  customer_name: string | null;
  order_id: number | null;
  order_number: string | null;
  channel: Channel;
  direction: Direction;
  subject: string | null;
  body: string;
  status: CommunicationStatus;
  occurred_at: string;
  created_by_id: number | null;
  created_by_name: string | null;
  woo_note_id: number | null;
  posted_at: string | null;
  error: string | null;
  created_at: string;
}

export interface FollowUp {
  id: number;
  customer_id: number;
  customer_name: string | null;
  communication_id: number | null;
  title: string;
  notes: string | null;
  due_at: string;
  status: "open" | "done" | "cancelled";
  source: "manual" | "ai";
  assigned_to_id: number | null;
  assigned_to_name: string | null;
  completed_at: string | null;
  created_at: string;
  is_overdue: boolean;
}

export interface DashboardSummary {
  data_mode: "demo" | "live";
  currency: string;
  customers_total: number;
  new_customers_30d: number;
  orders_total: number;
  orders_30d: number;
  revenue_30d_cents: number;
  revenue_all_time_cents: number;
  avg_order_value_30d_cents: number;
  orders_by_status: Record<string, number>;
  customers_by_stage: Partial<Record<LifecycleStage, number>>;
  revenue_by_day: { date: string; revenue_cents: number }[];
  recent_orders: {
    id: number;
    number: string;
    status: string;
    total_cents: number;
    currency: string;
    date_created_gmt: string;
    customer_id: number | null;
    customer_name: string | null;
  }[];
  recent_activity: {
    id: number;
    type: string;
    summary: string;
    occurred_at: string;
    customer_id: number;
    customer_name: string;
    actor_type: string;
  }[];
  follow_ups: { overdue: number; due_next_7_days: number };
  sync: {
    last_job: SyncJobLite | null;
    last_success_at: string | null;
    last_webhook_at: string | null;
  };
}

export interface SyncJobLite {
  id: number;
  kind: string;
  status: string;
  mode: string;
  started_at: string;
  finished_at: string | null;
  error_summary: string | null;
}

export interface SyncStats {
  fetched: number;
  created: number;
  updated: number;
  unchanged: number;
  failed: number;
}

export interface SyncJob extends SyncJobLite {
  trigger: string;
  stats: { customers?: SyncStats; orders?: SyncStats };
}

export interface SyncError {
  id: number;
  resource: string;
  woo_id: number | null;
  message: string;
  created_at: string;
}

export interface WebhookEvent {
  id: number;
  topic: string;
  resource: string;
  resource_id: number;
  status: string;
  received_at: string;
  processed_at: string | null;
  error: string | null;
}

export interface IntegrationStatus {
  mode: "demo" | "live";
  store_url: string | null;
  credentials_configured: boolean;
  webhook_secret_configured: boolean;
  webhook_url_path: string;
  gateway_error: string | null;
  last_jobs: SyncJob[];
  recent_errors: SyncError[];
  recent_webhooks: WebhookEvent[];
  orders_cursor: string | null;
  synced_customers: number;
  synced_orders: number;
}

export interface ConnectionTest {
  ok: boolean;
  mode: string;
  message: string;
  details: Record<string, unknown>;
}

export interface AIStatus {
  provider: "claude" | "rules";
  model: string | null;
  live: boolean;
  label: string;
}

export interface NextAction {
  action: string;
  priority: "high" | "medium" | "low";
  description: string;
}

export interface InsightBrief {
  summary: string;
  risk_level: "low" | "medium" | "high";
  risk_reason: string;
  signals: string[];
  next_best_actions: NextAction[];
  suggested_tags: string[];
}

export interface Insight {
  run_id: number;
  provider: "claude" | "rules";
  model: string | null;
  created_at: string;
  brief: InsightBrief;
}

export interface Proposal {
  id: number;
  ai_run_id: number;
  customer_id: number;
  customer_name: string | null;
  action_type: "create_follow_up" | "add_tag" | "draft_message";
  payload: Record<string, string | number>;
  rationale: string;
  status: "pending" | "executed" | "rejected" | "failed";
  provider: "claude" | "rules" | null;
  decided_by_id: number | null;
  decided_at: string | null;
  result: Record<string, unknown> | null;
  created_at: string;
}

export interface ToolCall {
  tool: string;
  input: Record<string, unknown>;
  ok: boolean;
  result_summary: string;
  ms: number;
}

export interface AIRun {
  id: number;
  kind: "insight" | "follow_up_agent";
  provider: "claude" | "rules";
  model: string | null;
  status: "running" | "succeeded" | "failed";
  customer_id: number | null;
  summary: string | null;
  error: string | null;
  input_tokens: number;
  output_tokens: number;
  started_at: string;
  finished_at: string | null;
  proposals_count: number;
}

export interface AIRunDetail extends AIRun {
  tool_calls: ToolCall[];
  proposals: Proposal[];
}

export interface AuditEvent {
  id: number;
  actor_type: string;
  actor_user_id: number | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  request_id: string | null;
  created_at: string;
}
