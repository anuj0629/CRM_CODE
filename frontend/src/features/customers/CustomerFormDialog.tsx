import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "../../components/ui/button";
import { Dialog } from "../../components/ui/dialog";
import { Field, Input, Textarea } from "../../components/ui/form";
import { api, ApiError, errorMessage } from "../../lib/api";
import type { CustomerCreateResult, CustomerDetail } from "../../lib/types";

const optional = (max: number) => z.string().trim().max(max, `Maximum ${max} characters`);

export const customerSchema = z
  .object({
    first_name: z.string().trim().min(1, "First name is required").max(100, "Maximum 100 characters"),
    last_name: optional(100),
    email: z.string().trim().max(255).refine((v) => v === "" || z.email().safeParse(v).success, "Enter a valid e-mail address"),
    phone: optional(40),
    company: optional(150),
    city: optional(100),
    country: z.string().trim().refine((v) => v === "" || /^[A-Za-z]{2}$/.test(v), "Use a 2-letter country code, e.g. US, GB, IN"),
    notes: optional(5000),
  })
  .refine((v) => v.email !== "" || v.phone !== "", { message: "Provide an e-mail address or a phone number", path: ["email"] });

export type CustomerFormValues = z.infer<typeof customerSchema>;

const EMPTY: CustomerFormValues = { first_name: "", last_name: "", email: "", phone: "", company: "", city: "", country: "", notes: "" };

function toValues(c?: CustomerDetail): CustomerFormValues {
  if (!c) return EMPTY;
  return {
    first_name: c.first_name, last_name: c.last_name, email: c.email ?? "", phone: c.phone ?? "", company: c.company ?? "",
    city: c.city ?? "", country: c.country ?? "", notes: c.notes ?? "",
  };
}

const nullIfEmpty = (v: string) => (v.trim() === "" ? null : v.trim());

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  customer?: CustomerDetail;
  onSaved: (customer: CustomerDetail | CustomerCreateResult) => void;
}

export function CustomerFormDialog({ open, onOpenChange, customer, onSaved }: Props) {
  const queryClient = useQueryClient();
  const editing = Boolean(customer);
  const locked = new Set(customer?.woo_owned_fields ?? []);
  const { register, handleSubmit, reset, setError, formState } = useForm<CustomerFormValues>({
    resolver: zodResolver(customerSchema),
    defaultValues: toValues(customer),
  });

  useEffect(() => {
    if (open) reset(toValues(customer));
  }, [open, customer, reset]);

  const mutation = useMutation({
    mutationFn: async (values: CustomerFormValues) => {
      const payload = {
        first_name: values.first_name.trim(),
        last_name: values.last_name.trim(),
        email: nullIfEmpty(values.email),
        phone: nullIfEmpty(values.phone),
        company: nullIfEmpty(values.company),
        city: nullIfEmpty(values.city),
        country: values.country ? values.country.toUpperCase() : null,
        notes: nullIfEmpty(values.notes),
      };
      if (customer) {
        const changed = Object.fromEntries(
          Object.entries(payload).filter(([k, v]) => !locked.has(k) && v !== (customer[k as keyof CustomerDetail] ?? null)),
        );
        return api.patch<CustomerDetail>(`/customers/${customer.id}`, changed);
      }
      return api.post<CustomerCreateResult>("/customers", payload);
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ["customers"] });
      void queryClient.invalidateQueries({ queryKey: ["customer", saved.id] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(editing ? "Customer updated" : "Customer created");
      onSaved(saved);
      onOpenChange(false);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === "duplicate_email") {
        setError("email", { message: "A customer with this e-mail already exists." });
        return;
      }
      toast.error(errorMessage(error));
    },
  });

  const lockHint = (field: string) => (locked.has(field) ? "Managed in WooCommerce: change it in the store" : undefined);
  const e = formState.errors;

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={editing ? "Edit customer" : "New customer"}
      description={editing && locked.size ? "This customer is linked to WooCommerce. Profile fields are synced from the store." : undefined}
      wide
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" form="customer-form" loading={mutation.isPending}>{editing ? "Save changes" : "Create customer"}</Button>
        </>
      }
    >
      <form id="customer-form" noValidate onSubmit={handleSubmit((v) => mutation.mutate(v))} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="First name" required error={e.first_name?.message} hint={lockHint("first_name")}>
          {(a) => <Input {...a} disabled={locked.has("first_name")} {...register("first_name")} />}
        </Field>
        <Field label="Last name" error={e.last_name?.message} hint={lockHint("last_name")}>
          {(a) => <Input {...a} disabled={locked.has("last_name")} {...register("last_name")} />}
        </Field>
        <Field label="E-mail" error={e.email?.message} hint={lockHint("email")}>
          {(a) => <Input type="email" {...a} disabled={locked.has("email")} {...register("email")} />}
        </Field>
        <Field label="Phone" error={e.phone?.message} hint={lockHint("phone")}>
          {(a) => <Input type="tel" {...a} disabled={locked.has("phone")} {...register("phone")} />}
        </Field>
        <Field label="Company" error={e.company?.message} hint={lockHint("company")}>
          {(a) => <Input {...a} disabled={locked.has("company")} {...register("company")} />}
        </Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label="City" className="col-span-2" error={e.city?.message} hint={lockHint("city")}>
            {(a) => <Input {...a} disabled={locked.has("city")} {...register("city")} />}
          </Field>
          <Field label="Country" error={e.country?.message}>
            {(a) => <Input maxLength={2} placeholder="US" className="uppercase" {...a} disabled={locked.has("country")} {...register("country")} />}
          </Field>
        </div>
        <Field label="Internal notes" className="sm:col-span-2" error={e.notes?.message} hint="Only visible inside the CRM.">
          {(a) => <Textarea rows={3} {...a} {...register("notes")} />}
        </Field>
      </form>
    </Dialog>
  );
}
