import type { Channel, CommunicationStatus, LifecycleStage } from "./types";

export function formatMoney(cents: number, currency = "USD", compact = false): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    notation: compact ? "compact" : "standard",
    maximumFractionDigits: compact ? 1 : 2,
  }).format(cents / 100);
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat("en-US").format(n);
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function relativeTime(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return "never";
  const diffMs = new Date(iso).getTime() - now.getTime();
  const abs = Math.abs(diffMs);
  const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  const minute = 60_000;
  const hour = 60 * minute;
  const day = 24 * hour;
  if (abs < hour) return rtf.format(Math.round(diffMs / minute), "minute");
  if (abs < day) return rtf.format(Math.round(diffMs / hour), "hour");
  if (abs < 30 * day) return rtf.format(Math.round(diffMs / day), "day");
  if (abs < 365 * day) return rtf.format(Math.round(diffMs / (30 * day)), "month");
  return rtf.format(Math.round(diffMs / (365 * day)), "year");
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export const STAGE_LABELS: Record<LifecycleStage, string> = {
  lead: "Lead",
  new: "New",
  active: "Active",
  loyal: "Loyal",
  at_risk: "At risk",
  lapsed: "Lapsed",
};

export const STAGE_ORDER: LifecycleStage[] = ["lead", "new", "active", "loyal", "at_risk", "lapsed"];

export const CHANNEL_LABELS: Record<Channel, string> = {
  email: "E-mail",
  phone: "Phone call",
  sms: "SMS",
  meeting: "Meeting",
  internal_note: "Internal note",
  woo_order_note: "Order note",
};

export const COMM_STATUS_LABELS: Record<CommunicationStatus, string> = {
  logged: "Logged",
  draft: "Draft",
  posted_to_woocommerce: "Posted to WooCommerce",
  simulated: "Simulated (demo store)",
  failed: "Failed",
};

export const SOURCE_LABELS: Record<string, string> = {
  woocommerce: "WooCommerce",
  guest_order: "Guest checkout",
  manual: "Added in CRM",
};

export function titleCase(value: string): string {
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
