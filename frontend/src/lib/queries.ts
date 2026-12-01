import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api } from "./api";
import type {
  Activity,
  AIRun,
  AIRunDetail,
  AIStatus,
  AuditEvent,
  Communication,
  CustomerDetail,
  CustomerSummary,
  DashboardSummary,
  DuplicatePair,
  FollowUp,
  Insight,
  IntegrationStatus,
  OrderDetail,
  OrderSummary,
  Page,
  Proposal,
  Tag,
  User,
} from "./types";

type Params = Record<string, string | number | boolean | undefined | null>;

/** Central query keys so mutations can invalidate precisely. */
export const keys = {
  me: ["me"] as const,
  dashboard: ["dashboard"] as const,
  customers: (p?: Params) => ["customers", p ?? {}] as const,
  customer: (id: number) => ["customer", id] as const,
  activities: (id: number) => ["customer", id, "activities"] as const,
  duplicates: ["duplicates"] as const,
  tags: ["tags"] as const,
  orders: (p?: Params) => ["orders", p ?? {}] as const,
  order: (id: number) => ["order", id] as const,
  communications: (p?: Params) => ["communications", p ?? {}] as const,
  followUps: (p?: Params) => ["follow-ups", p ?? {}] as const,
  integration: ["integration"] as const,
  aiStatus: ["ai", "status"] as const,
  insight: (id: number) => ["ai", "insight", id] as const,
  proposals: (status: string) => ["ai", "proposals", status] as const,
  runs: ["ai", "runs"] as const,
  run: (id: number) => ["ai", "run", id] as const,
  audit: (p?: Params) => ["audit", p ?? {}] as const,
};

export const useMe = () =>
  useQuery({ queryKey: keys.me, queryFn: () => api.get<User>("/auth/me"), retry: false, staleTime: 5 * 60_000 });

export const useDashboard = () =>
  useQuery({ queryKey: keys.dashboard, queryFn: () => api.get<DashboardSummary>("/dashboard/summary") });

export const useCustomers = (params: Params) =>
  useQuery({
    queryKey: keys.customers(params),
    queryFn: () => api.get<Page<CustomerSummary>>("/customers", params),
    placeholderData: keepPreviousData,
  });

export const useCustomer = (id: number) =>
  useQuery({ queryKey: keys.customer(id), queryFn: () => api.get<CustomerDetail>(`/customers/${id}`) });

export const useActivities = (id: number) =>
  useQuery({
    queryKey: keys.activities(id),
    queryFn: () => api.get<Page<Activity>>(`/customers/${id}/activities`, { page_size: 50 }),
  });

export const useDuplicates = () =>
  useQuery({ queryKey: keys.duplicates, queryFn: () => api.get<DuplicatePair[]>("/customers/duplicates") });

export const useTags = () => useQuery({ queryKey: keys.tags, queryFn: () => api.get<Tag[]>("/tags"), staleTime: 60_000 });

export const useOrders = (params: Params) =>
  useQuery({
    queryKey: keys.orders(params),
    queryFn: () => api.get<Page<OrderSummary>>("/orders", params),
    placeholderData: keepPreviousData,
  });

export const useOrder = (id: number) =>
  useQuery({ queryKey: keys.order(id), queryFn: () => api.get<OrderDetail>(`/orders/${id}`) });

export const useCommunications = (params: Params) =>
  useQuery({
    queryKey: keys.communications(params),
    queryFn: () => api.get<Page<Communication>>("/communications", params),
    placeholderData: keepPreviousData,
  });

export const useFollowUps = (params: Params) =>
  useQuery({
    queryKey: keys.followUps(params),
    queryFn: () => api.get<Page<FollowUp>>("/follow-ups", params),
    placeholderData: keepPreviousData,
  });

export const useIntegrationStatus = () =>
  useQuery({ queryKey: keys.integration, queryFn: () => api.get<IntegrationStatus>("/integration/status") });

export const useAIStatus = () =>
  useQuery({ queryKey: keys.aiStatus, queryFn: () => api.get<AIStatus>("/ai/status"), staleTime: 5 * 60_000 });

export const useLatestInsight = (customerId: number) =>
  useQuery({
    queryKey: keys.insight(customerId),
    queryFn: () => api.get<Insight | null>(`/customers/${customerId}/insights/latest`),
  });

export const useProposals = (status: string) =>
  useQuery({
    queryKey: keys.proposals(status),
    queryFn: () => api.get<Page<Proposal>>("/ai/proposals", { status, page_size: 100 }),
  });

export const useRuns = () =>
  useQuery({ queryKey: keys.runs, queryFn: () => api.get<Page<AIRun>>("/ai/runs", { page_size: 10 }) });

export const useRun = (id: number | null) =>
  useQuery({
    queryKey: keys.run(id ?? 0),
    queryFn: () => api.get<AIRunDetail>(`/ai/runs/${id}`),
    enabled: id !== null,
  });

export const useAudit = (params: Params) =>
  useQuery({
    queryKey: keys.audit(params),
    queryFn: () => api.get<Page<AuditEvent>>("/audit", params),
    placeholderData: keepPreviousData,
  });
