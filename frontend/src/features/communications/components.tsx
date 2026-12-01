import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bot, Check, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { toast } from "sonner";
import { z } from "zod";

import { ChannelIcon, CommStatusBadge } from "../../components/domain";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Dialog } from "../../components/ui/dialog";
import { Field, Input, Select, Textarea } from "../../components/ui/form";
import { api, errorMessage } from "../../lib/api";
import { CHANNEL_LABELS, formatDate, formatDateTime } from "../../lib/format";
import { useDebounced } from "../../lib/hooks";
import { useCustomers } from "../../lib/queries";
import type { Communication, FollowUp } from "../../lib/types";
import { cn } from "../../lib/utils";

function useInvalidateEngagement() {
  const qc = useQueryClient();
  return () => {
    for (const key of ["communications", "follow-ups", "customer", "dashboard", "order"]) {
      void qc.invalidateQueries({ queryKey: [key] });
    }
  };
}

function inDays(days: number): string {
  const d = new Date(Date.now() + days * 86_400_000);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
}

/** Small type-ahead for choosing a customer when the dialog is opened outside a customer page. */
function CustomerPicker({ value, onChange, error }: { value: number | null; onChange: (id: number | null) => void; error?: string }) {
  const [text, setText] = useState("");
  const q = useDebounced(text, 250);
  const { data } = useCustomers({ q, page_size: 8, sort: "name" });
  return (
    <Field label="Customer" required error={error}>
      {(a) => (
        <div>
          <Input {...a} placeholder="Type a name or e-mail…" value={text} onChange={(e) => { setText(e.target.value); onChange(null); }} />
          {!value && q && (
            <ul className="mt-1 max-h-48 overflow-y-auto rounded-lg border border-slate-200 bg-white shadow-sm" role="listbox">
              {data?.items.map((c) => (
                <li key={c.id}>
                  <button type="button" role="option" aria-selected={false} className="w-full px-3 py-2 text-left text-sm hover:bg-indigo-50"
                    onClick={() => { onChange(c.id); setText(c.full_name); }}>
                    <span className="font-medium">{c.full_name}</span>
                    <span className="ml-2 text-slate-500">{c.email}</span>
                  </button>
                </li>
              ))}
              {data && data.items.length === 0 && <li className="px-3 py-2 text-sm text-slate-500">No matches</li>}
            </ul>
          )}
        </div>
      )}
    </Field>
  );
}

const commSchema = z.object({
  channel: z.enum(["email", "phone", "sms", "meeting", "internal_note"]),
  direction: z.enum(["inbound", "outbound", "internal"]),
  subject: z.string().max(200, "Maximum 200 characters"),
  body: z.string().trim().min(1, "Write what was said or agreed").max(5000, "Maximum 5000 characters"),
  status: z.enum(["logged", "draft"]),
  addFollowUp: z.boolean(),
  followUpTitle: z.string(),
  followUpDue: z.string(),
}).refine((v) => !v.addFollowUp || v.followUpTitle.trim().length >= 3, { message: "Give the follow-up a short title", path: ["followUpTitle"] });

type CommValues = z.infer<typeof commSchema>;

export function LogCommunicationDialog({ open, onOpenChange, customerId, orderId, orderLabel }: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  customerId?: number;
  orderId?: number;
  orderLabel?: string;
}) {
  const invalidate = useInvalidateEngagement();
  const [pickedCustomer, setPickedCustomer] = useState<number | null>(null);
  const [customerError, setCustomerError] = useState<string>();
  const { register, handleSubmit, watch, reset, formState } = useForm<CommValues>({
    resolver: zodResolver(commSchema),
    defaultValues: { channel: "phone", direction: "inbound", subject: "", body: "", status: "logged", addFollowUp: false,
      followUpTitle: "", followUpDue: inDays(2) },
  });
  useEffect(() => { if (open) { reset(); setPickedCustomer(null); setCustomerError(undefined); } }, [open, reset]);

  const mutation = useMutation({
    mutationFn: (v: CommValues) => api.post<Communication>("/communications", {
      customer_id: customerId ?? pickedCustomer,
      order_id: orderId ?? null,
      channel: v.channel,
      direction: v.channel === "internal_note" ? "internal" : v.direction,
      subject: v.subject.trim() || null,
      body: v.body,
      status: v.status,
      follow_up: v.addFollowUp ? { title: v.followUpTitle.trim(), due_at: new Date(`${v.followUpDue}T09:00:00`).toISOString() } : null,
    }),
    onSuccess: (c) => {
      invalidate();
      toast.success(c.status === "draft" ? "Draft saved (not sent)" : "Communication recorded");
      onOpenChange(false);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const submit = handleSubmit((v) => {
    if (!customerId && !pickedCustomer) { setCustomerError("Choose a customer"); return; }
    mutation.mutate(v);
  });
  const e = formState.errors;
  const channel = watch("channel");

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Log a communication" wide
      description={<>Records an interaction in the CRM. Nothing is sent to the customer from here.{orderLabel ? ` Linked to ${orderLabel}.` : ""}</>}
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button type="submit" form="comm-form" loading={mutation.isPending}>Save</Button></>}>
      <form id="comm-form" noValidate onSubmit={submit} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {!customerId && <div className="sm:col-span-2"><CustomerPicker value={pickedCustomer} onChange={setPickedCustomer} error={customerError} /></div>}
        <Field label="Type">
          {(a) => <Select {...a} {...register("channel")}>
            {(["phone", "email", "sms", "meeting", "internal_note"] as const).map((c) => <option key={c} value={c}>{CHANNEL_LABELS[c]}</option>)}
          </Select>}
        </Field>
        <Field label="Direction">
          {(a) => <Select {...a} disabled={channel === "internal_note"} {...register("direction")}>
            <option value="inbound">Inbound (customer contacted us)</option>
            <option value="outbound">Outbound (we contacted them)</option>
            <option value="internal">Internal</option>
          </Select>}
        </Field>
        <Field label="Subject" className="sm:col-span-2" error={e.subject?.message}>
          {(a) => <Input {...a} placeholder="e.g. Question about delivery" {...register("subject")} />}
        </Field>
        <Field label="Details" required className="sm:col-span-2" error={e.body?.message}>
          {(a) => <Textarea rows={4} {...a} placeholder="What was discussed or agreed?" {...register("body")} />}
        </Field>
        <Field label="Record as">
          {(a) => <Select {...a} {...register("status")}>
            <option value="logged">Logged (it already happened)</option>
            <option value="draft">Draft (to send or post later)</option>
          </Select>}
        </Field>
        <label className="mt-7 flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-indigo-600" {...register("addFollowUp")} />
          Schedule a follow-up
        </label>
        {watch("addFollowUp") && (
          <>
            <Field label="Follow-up title" error={e.followUpTitle?.message}>
              {(a) => <Input {...a} placeholder="e.g. Confirm dispatch date" {...register("followUpTitle")} />}
            </Field>
            <Field label="Due date">
              {(a) => <Input type="date" {...a} {...register("followUpDue")} />}
            </Field>
          </>
        )}
      </form>
    </Dialog>
  );
}

export function PostToWooDialog({ comm, onOpenChange }: { comm: Communication | null; onOpenChange: (open: boolean) => void }) {
  const invalidate = useInvalidateEngagement();
  const [customerVisible, setCustomerVisible] = useState(false);
  useEffect(() => { if (comm) setCustomerVisible(false); }, [comm]);
  const mutation = useMutation({
    mutationFn: () => api.post<Communication>(`/communications/${comm!.id}/post-to-woocommerce`,
      { confirm: true, customer_note: customerVisible }),
    onSuccess: (c) => {
      invalidate();
      toast.success(c.status === "simulated" ? "Simulated on the demo store (no real store or customer involved)"
        : "Posted to WooCommerce. The store confirmed the order note was created.");
      onOpenChange(false);
    },
    onError: (e) => { invalidate(); toast.error(errorMessage(e)); },
  });
  return (
    <Dialog open={comm !== null} onOpenChange={onOpenChange} title="Post as WooCommerce order note"
      description={comm?.order_number ? `This adds a note to order #${comm.order_number} in WooCommerce.` : undefined}
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button icon={<Send className="h-4 w-4" />} loading={mutation.isPending} onClick={() => mutation.mutate()}>
          {customerVisible ? "Post and notify customer" : "Post private note"}
        </Button></>}>
      <div className="space-y-4 text-sm">
        <blockquote className="whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3 text-slate-700">
          {comm?.subject && <strong className="block">{comm.subject}</strong>}{comm?.body}
        </blockquote>
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600" checked={customerVisible}
            onChange={(e) => setCustomerVisible(e.target.checked)} />
          <span>Make the note visible to the customer (<code>customer_note</code>)</span>
        </label>
        {customerVisible && (
          <p className="flex gap-2 rounded-lg bg-amber-50 p-3 text-amber-900">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            WooCommerce shows customer notes to the customer and notifies them, usually by e-mail through your store. The CRM can
            only confirm that WooCommerce accepted the note, not that an e-mail was delivered.
          </p>
        )}
      </div>
    </Dialog>
  );
}

export function CommunicationItem({ comm, onPost, showCustomer = true }: {
  comm: Communication;
  onPost?: (c: Communication) => void;
  showCustomer?: boolean;
}) {
  const canPost = comm.order_id !== null && ["logged", "draft", "failed"].includes(comm.status);
  return (
    <li className="flex gap-3 px-5 py-4">
      <span className="mt-0.5 rounded-lg bg-slate-100 p-2 text-slate-600"><ChannelIcon channel={comm.channel} /></span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-sm font-medium text-slate-900">{comm.subject || CHANNEL_LABELS[comm.channel]}</p>
          <CommStatusBadge status={comm.status} />
          <span className="text-xs capitalize text-slate-500">{comm.direction}</span>
        </div>
        <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{comm.body}</p>
        <p className="mt-1.5 text-xs text-slate-500">
          {formatDateTime(comm.occurred_at)}
          {comm.created_by_name && ` · by ${comm.created_by_name}`}
          {showCustomer && comm.customer_name && <> · <Link to={`/customers/${comm.customer_id}`} className="hover:text-indigo-600">{comm.customer_name}</Link></>}
          {comm.order_number && <> · <Link to={`/orders/${comm.order_id}`} className="hover:text-indigo-600">order #{comm.order_number}</Link></>}
          {comm.woo_note_id && ` · WooCommerce note #${comm.woo_note_id}`}
        </p>
        {comm.error && <p className="mt-1 text-xs text-rose-600">Last attempt failed: {comm.error}</p>}
      </div>
      {canPost && onPost && (
        <Button size="sm" variant="secondary" icon={<Send className="h-3.5 w-3.5" />} onClick={() => onPost(comm)}>
          Post to WooCommerce
        </Button>
      )}
    </li>
  );
}

const followUpSchema = z.object({
  title: z.string().trim().min(3, "At least 3 characters").max(200),
  due: z.string().min(1, "Pick a date"),
  notes: z.string().max(2000),
});

export function FollowUpDialog({ open, onOpenChange, customerId }: { open: boolean; onOpenChange: (o: boolean) => void; customerId: number }) {
  const invalidate = useInvalidateEngagement();
  const { register, handleSubmit, reset, formState } = useForm<z.infer<typeof followUpSchema>>({
    resolver: zodResolver(followUpSchema), defaultValues: { title: "", due: inDays(3), notes: "" },
  });
  useEffect(() => { if (open) reset({ title: "", due: inDays(3), notes: "" }); }, [open, reset]);
  const mutation = useMutation({
    mutationFn: (v: z.infer<typeof followUpSchema>) => api.post<FollowUp>("/follow-ups", {
      customer_id: customerId, title: v.title, notes: v.notes || null, due_at: new Date(`${v.due}T09:00:00`).toISOString(),
    }),
    onSuccess: () => { invalidate(); toast.success("Follow-up scheduled"); onOpenChange(false); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Schedule a follow-up"
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button type="submit" form="fu-form" loading={mutation.isPending}>Schedule</Button></>}>
      <form id="fu-form" noValidate onSubmit={handleSubmit((v) => mutation.mutate(v))} className="space-y-4">
        <Field label="What needs to happen?" required error={formState.errors.title?.message}>
          {(a) => <Input {...a} placeholder="e.g. Call about the late delivery" {...register("title")} />}
        </Field>
        <Field label="Due date" required error={formState.errors.due?.message}>
          {(a) => <Input type="date" {...a} {...register("due")} />}
        </Field>
        <Field label="Notes">{(a) => <Textarea rows={3} {...a} {...register("notes")} />}</Field>
      </form>
    </Dialog>
  );
}

export function FollowUpRow({ fu, showCustomer = true }: { fu: FollowUp; showCustomer?: boolean }) {
  const invalidate = useInvalidateEngagement();
  const toggle = useMutation({
    mutationFn: () => api.patch<FollowUp>(`/follow-ups/${fu.id}`, { status: fu.status === "done" ? "open" : "done" }),
    onSuccess: (updated) => { invalidate(); toast.success(updated.status === "done" ? "Marked as done" : "Reopened"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const done = fu.status === "done";
  return (
    <li className="flex items-start gap-3 px-5 py-3.5">
      <button
        onClick={() => toggle.mutate()}
        disabled={toggle.isPending}
        aria-label={done ? `Reopen ${fu.title}` : `Mark ${fu.title} as done`}
        className={cn("mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 transition-colors",
          done ? "border-emerald-500 bg-emerald-500 text-white" : "border-slate-300 hover:border-indigo-500")}
      >
        {done && <Check className="h-3 w-3" />}
      </button>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className={cn("text-sm font-medium", done ? "text-slate-400 line-through" : "text-slate-900")}>{fu.title}</p>
          {fu.source === "ai" && <Badge tone="violet" icon={<Bot className="h-3 w-3" />}>AI-suggested</Badge>}
          {fu.is_overdue && <Badge tone="rose">Overdue</Badge>}
        </div>
        {fu.notes && <p className="mt-0.5 text-sm text-slate-500">{fu.notes}</p>}
        <p className="mt-1 text-xs text-slate-500">
          Due {formatDate(fu.due_at)}
          {showCustomer && fu.customer_name && <> · <Link to={`/customers/${fu.customer_id}`} className="hover:text-indigo-600">{fu.customer_name}</Link></>}
          {fu.assigned_to_name && ` · ${fu.assigned_to_name}`}
          {done && fu.completed_at && ` · done ${formatDate(fu.completed_at)}`}
        </p>
      </div>
    </li>
  );
}
