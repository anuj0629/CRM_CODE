import { useState } from "react";
import { Navigate } from "react-router";

import { Card } from "../../components/ui/card";
import { EmptyState, ErrorState, Pagination, SkeletonRows } from "../../components/ui/feedback";
import { Select } from "../../components/ui/form";
import { PageHeader } from "../../components/ui/layout-bits";
import { Table, TBody, TD, TH, THead, TR } from "../../components/ui/table";
import { formatDateTime } from "../../lib/format";
import { useAudit } from "../../lib/queries";
import { useAuth } from "../auth/auth";

const ENTITIES = ["customer", "communication", "follow_up", "sync_job", "ai_proposal", "ai_run", "user", "tag"];

function changes(before: Record<string, unknown> | null, after: Record<string, unknown> | null): string {
  const keys = Object.keys(after ?? before ?? {}).filter((k) => k !== "updated_at").slice(0, 4);
  return keys.map((k) => `${k}: ${before && k in before ? `${JSON.stringify(before[k])} → ` : ""}${JSON.stringify(after?.[k])}`).join("; ");
}

export function AuditPage() {
  const { isAdmin } = useAuth();
  const [entity, setEntity] = useState("");
  const [page, setPage] = useState(1);
  const { data, isPending, error, refetch } = useAudit({ entity_type: entity, page, page_size: 50 });
  if (!isAdmin) return <Navigate to="/" replace />;
  return (
    <>
      <PageHeader title="Audit log" description="Every change in the CRM, made by a user, the WooCommerce sync or the AI agent."
        actions={
          <Select aria-label="Entity type" value={entity} onChange={(e) => { setEntity(e.target.value); setPage(1); }} className="w-48">
            <option value="">All entities</option>
            {ENTITIES.map((e) => <option key={e} value={e}>{e.replace("_", " ")}</option>)}
          </Select>
        } />
      <Card>
        {isPending ? <SkeletonRows /> : error ? <ErrorState error={error} onRetry={() => void refetch()} /> : data.items.length === 0 ? (
          <EmptyState title="No audit events" />
        ) : (
          <>
            <Table aria-label="Audit events">
              <THead><tr><TH>When</TH><TH>Actor</TH><TH>Action</TH><TH>Entity</TH><TH>Changes</TH></tr></THead>
              <TBody>
                {data.items.map((a) => (
                  <TR key={a.id}>
                    <TD className="text-slate-500">{formatDateTime(a.created_at)}</TD>
                    <TD>{a.actor_name ?? a.actor_type}</TD>
                    <TD className="font-mono text-xs">{a.action}</TD>
                    <TD>{a.entity_type}{a.entity_id ? ` #${a.entity_id}` : ""}</TD>
                    <TD className="max-w-md truncate text-xs text-slate-500" title={changes(a.before, a.after)}>{changes(a.before, a.after)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <Pagination page={page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
