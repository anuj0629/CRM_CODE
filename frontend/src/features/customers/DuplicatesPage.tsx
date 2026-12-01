import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, GitMerge } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { LifecycleBadge, SourceBadge } from "../../components/domain";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { ConfirmDialog } from "../../components/ui/dialog";
import { EmptyState, ErrorState, LoadingBlock } from "../../components/ui/feedback";
import { PageHeader } from "../../components/ui/layout-bits";
import { api, errorMessage } from "../../lib/api";
import { formatMoney } from "../../lib/format";
import { useDuplicates } from "../../lib/queries";
import type { CustomerSummary, DuplicatePair } from "../../lib/types";
import { useAuth } from "../auth/auth";

function Side({ c, primary }: { c: CustomerSummary; primary: boolean }) {
  return (
    <div className={`rounded-lg border p-4 ${primary ? "border-indigo-200 bg-indigo-50/40" : "border-slate-200"}`}>
      <div className="flex items-center justify-between gap-2">
        <Link to={`/customers/${c.id}`} className="font-medium text-slate-900 hover:text-indigo-600">{c.full_name}</Link>
        {primary && <Badge tone="indigo">Keeps</Badge>}
      </div>
      <p className="mt-1 text-sm text-slate-600">{c.email ?? "No e-mail"}</p>
      <p className="text-sm text-slate-600">{c.phone ?? "No phone"}{c.city ? ` · ${c.city}` : ""}</p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        <SourceBadge source={c.source} />
        <LifecycleBadge stage={c.lifecycle_stage} />
        <Badge>{c.order_count} orders · {formatMoney(c.total_spent_cents)}</Badge>
      </div>
    </div>
  );
}

/** The WooCommerce-linked record must survive a merge (the backend enforces this too). */
function pickPrimary(pair: DuplicatePair): [CustomerSummary, CustomerSummary] {
  if (pair.b.woo_customer_id && !pair.a.woo_customer_id) return [pair.b, pair.a];
  return [pair.a, pair.b];
}

export function DuplicatesPage() {
  const { data, isPending, error, refetch } = useDuplicates();
  const { isAdmin } = useAuth();
  const qc = useQueryClient();
  const [pending, setPending] = useState<DuplicatePair | null>(null);

  const merge = useMutation({
    mutationFn: (pair: DuplicatePair) => {
      const [primary, duplicate] = pickPrimary(pair);
      return api.post(`/customers/${primary.id}/merge`, { duplicate_id: duplicate.id });
    },
    onSuccess: () => {
      toast.success("Customers merged. History moved to the kept record.");
      setPending(null);
      for (const k of ["duplicates", "customers", "dashboard"]) void qc.invalidateQueries({ queryKey: [k] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <>
      <PageHeader title="Possible duplicates"
        description="Found by matching e-mail (ignoring +tags and Gmail dots), phone number and similar names. Review before merging." />
      {isPending ? <LoadingBlock /> : error ? <ErrorState error={error} onRetry={() => void refetch()} /> : data.length === 0 ? (
        <Card><EmptyState icon={<CheckCircle2 className="h-6 w-6" />} title="No likely duplicates found" description="Your customer list looks clean." /></Card>
      ) : (
        <div className="space-y-4">
          {!isAdmin && <p className="text-sm text-slate-500">Only admins can merge customers.</p>}
          {data.map((pair) => {
            const [primary, duplicate] = pickPrimary(pair);
            return (
              <Card key={`${pair.a.id}-${pair.b.id}`} className="p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={pair.score >= 80 ? "rose" : "amber"}>Match score {pair.score}</Badge>
                    {pair.reasons.map((r) => <Badge key={r}>{r}</Badge>)}
                  </div>
                  {isAdmin && (
                    <Button size="sm" variant="secondary" icon={<GitMerge className="h-4 w-4" />} onClick={() => setPending(pair)}>
                      Merge
                    </Button>
                  )}
                </div>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <Side c={primary} primary />
                  <Side c={duplicate} primary={false} />
                </div>
              </Card>
            );
          })}
        </div>
      )}
      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(o) => !o && setPending(null)}
        title="Merge these customers?"
        confirmLabel="Merge customers"
        loading={merge.isPending}
        onConfirm={() => pending && merge.mutate(pending)}
      >
        {pending && (
          <p className="text-sm text-slate-600">
            Orders, communications, follow-ups, tags and timeline entries from <strong>{pickPrimary(pending)[1].full_name}</strong> will
            move to <strong>{pickPrimary(pending)[0].full_name}</strong>, and the duplicate record will be hidden. Every merge is recorded in
            the audit log.
          </p>
        )}
      </ConfirmDialog>
    </>
  );
}
