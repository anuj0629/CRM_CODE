import { Copy, Plus, Search, Users } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";

import { Avatar, LifecycleBadge, SourceBadge, TagChip } from "../../components/domain";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { EmptyState, ErrorState, Pagination, SkeletonRows } from "../../components/ui/feedback";
import { Input, Select } from "../../components/ui/form";
import { PageHeader } from "../../components/ui/layout-bits";
import { Table, TBody, TD, TH, THead, TR } from "../../components/ui/table";
import { formatDate, formatMoney, STAGE_LABELS, STAGE_ORDER } from "../../lib/format";
import { useDebounced } from "../../lib/hooks";
import { useCustomers, useTags } from "../../lib/queries";
import type { CustomerCreateResult } from "../../lib/types";
import { cn } from "../../lib/utils";
import { CustomerFormDialog } from "./CustomerFormDialog";

const SORTS = {
  name: { sort: "name", order: "asc", label: "Name (A–Z)" },
  recent: { sort: "last_order_at", order: "desc", label: "Last order (newest)" },
  value: { sort: "total_spent", order: "desc", label: "Total spent (highest)" },
  orders: { sort: "order_count", order: "desc", label: "Most orders" },
  created: { sort: "created_at", order: "desc", label: "Recently added" },
} as const;

export function CustomersPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [search, setSearch] = useState(params.get("q") ?? "");
  const [creating, setCreating] = useState(false);
  const q = useDebounced(search);
  const stage = params.get("stage") ?? "";
  const source = params.get("source") ?? "";
  const tagId = params.get("tag") ?? "";
  const sortKey = (params.get("sort") ?? "name") as keyof typeof SORTS;
  const page = Number(params.get("page") ?? 1);
  const sort = SORTS[sortKey] ?? SORTS.name;

  const tags = useTags();
  const { data, isPending, error, refetch, isFetching } = useCustomers({
    q, stage, source, tag_id: tagId, sort: sort.sort, order: sort.order, page, page_size: 20,
  });

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  };

  const onCreated = (c: CustomerCreateResult | { id: number }) => {
    const hints = "possible_duplicates" in c ? c.possible_duplicates : [];
    if (hints.length) {
      toast.warning(`Possible duplicate of ${hints[0].full_name} (${hints[0].reasons.join(", ")})`, {
        action: { label: "Review", onClick: () => navigate(`/customers/${hints[0].customer_id}`) },
        duration: 10_000,
      });
    }
    navigate(`/customers/${c.id}`);
  };

  const filtered = Boolean(q || stage || source || tagId);

  return (
    <>
      <PageHeader
        title="Customers"
        description="Everyone who has bought from your store or been added by your team."
        actions={
          <>
            <Link to="/duplicates"><Button variant="secondary" icon={<Copy className="h-4 w-4" />}>Duplicates</Button></Link>
            <Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreating(true)}>New customer</Button>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Lifecycle segment">
        {[{ id: "", label: "All" }, ...STAGE_ORDER.map((s) => ({ id: s, label: STAGE_LABELS[s] }))].map((chip) => (
          <button
            key={chip.id || "all"}
            onClick={() => update("stage", chip.id)}
            aria-pressed={stage === chip.id}
            className={cn(
              "rounded-full border px-3 py-1 text-sm font-medium transition-colors",
              stage === chip.id ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-200 bg-white text-slate-600 hover:border-slate-300",
            )}
          >
            {chip.label}
          </button>
        ))}
      </div>

      <Card>
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
            <Input
              value={search}
              onChange={(e) => { setSearch(e.target.value); update("q", e.target.value); }}
              placeholder="Search name, e-mail, company or phone…"
              aria-label="Search customers"
              className="pl-9"
            />
          </div>
          <Select aria-label="Source" value={source} onChange={(e) => update("source", e.target.value)} className="md:w-44">
            <option value="">All sources</option>
            <option value="woocommerce">WooCommerce</option>
            <option value="guest_order">Guest checkout</option>
            <option value="manual">Added in CRM</option>
          </Select>
          <Select aria-label="Tag" value={tagId} onChange={(e) => update("tag", e.target.value)} className="md:w-40">
            <option value="">All tags</option>
            {tags.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </Select>
          <Select aria-label="Sort by" value={sortKey} onChange={(e) => update("sort", e.target.value)} className="md:w-52">
            {Object.entries(SORTS).map(([k, s]) => <option key={k} value={k}>{s.label}</option>)}
          </Select>
        </div>

        {isPending ? (
          <SkeletonRows />
        ) : error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : data.items.length === 0 ? (
          <EmptyState
            icon={<Users className="h-6 w-6" />}
            title={filtered ? "No customers match these filters" : "No customers yet"}
            description={filtered ? "Try a different search or clear the filters." : "Import customers from WooCommerce or add one manually."}
            action={filtered ? <Button variant="secondary" onClick={() => { setSearch(""); setParams({}, { replace: true }); }}>Clear filters</Button>
              : <Button onClick={() => setCreating(true)}>Add a customer</Button>}
          />
        ) : (
          <div className={cn(isFetching && "opacity-70 transition-opacity")}>
            <Table aria-label="Customers">
              <THead>
                <tr>
                  <TH>Customer</TH>
                  <TH>Stage</TH>
                  <TH className="text-right">Orders</TH>
                  <TH className="text-right">Total spent</TH>
                  <TH>Last order</TH>
                  <TH className="hidden lg:table-cell">Source</TH>
                  <TH className="hidden xl:table-cell">Tags</TH>
                </tr>
              </THead>
              <TBody>
                {data.items.map((c) => (
                  <TR key={c.id} onClick={() => navigate(`/customers/${c.id}`)}>
                    <TD>
                      <div className="flex items-center gap-3">
                        <Avatar name={c.full_name} />
                        <div className="min-w-0">
                          <Link to={`/customers/${c.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-slate-900 hover:text-indigo-600">
                            {c.full_name}
                          </Link>
                          <p className="truncate text-xs text-slate-500">{c.email ?? c.phone ?? "No contact details"}</p>
                        </div>
                      </div>
                    </TD>
                    <TD><LifecycleBadge stage={c.lifecycle_stage} /></TD>
                    <TD className="tabular text-right">{c.order_count}</TD>
                    <TD className="tabular text-right font-medium text-slate-900">{formatMoney(c.total_spent_cents)}</TD>
                    <TD className="text-slate-500">{formatDate(c.last_order_at)}</TD>
                    <TD className="hidden lg:table-cell"><SourceBadge source={c.source} /></TD>
                    <TD className="hidden xl:table-cell">
                      <div className="flex flex-wrap gap-1">{c.tags.map((t) => <TagChip key={t.id} tag={t} />)}</div>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={(p) => update("page", String(p))} />
          </div>
        )}
      </Card>

      <CustomerFormDialog open={creating} onOpenChange={setCreating} onSaved={onCreated} />
    </>
  );
}
