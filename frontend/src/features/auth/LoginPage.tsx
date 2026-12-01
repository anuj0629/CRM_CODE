import { zodResolver } from "@hookform/resolvers/zod";
import { LockKeyhole } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useLocation, useNavigate } from "react-router";
import { z } from "zod";

import { Button } from "../../components/ui/button";
import { Field, Input } from "../../components/ui/form";
import { errorMessage } from "../../lib/api";
import { useAuth } from "./auth";

const schema = z.object({
  email: z.string().trim().min(3, "Enter your e-mail address"),
  password: z.string().min(1, "Enter your password"),
});
type FormValues = z.infer<typeof schema>;

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<FormValues>({ resolver: zodResolver(schema) });

  if (user) return <Navigate to="/" replace />;

  const onSubmit = handleSubmit(async (values) => {
    setError(null);
    try {
      await login(values.email, values.password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from !== "/login" ? from : "/", { replace: true });
    } catch (e) {
      setError(errorMessage(e));
    }
  });

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-b from-slate-50 to-indigo-50/60 px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center text-center">
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-600 text-lg font-bold text-white shadow-sm">
            SL
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">StoreLink CRM</h1>
          <p className="mt-1 text-sm text-slate-500">Customer relationships for your WooCommerce store</p>
        </div>
        <form onSubmit={onSubmit} noValidate className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <Field label="E-mail" error={formState.errors.email?.message}>
            {(a) => <Input type="email" autoComplete="username" autoFocus {...a} {...register("email")} />}
          </Field>
          <Field label="Password" error={formState.errors.password?.message}>
            {(a) => <Input type="password" autoComplete="current-password" {...a} {...register("password")} />}
          </Field>
          {error && (
            <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>
          )}
          <Button type="submit" className="w-full justify-center" loading={formState.isSubmitting}
            icon={<LockKeyhole className="h-4 w-4" />}>
            Sign in
          </Button>
        </form>
        <p className="mt-4 text-center text-xs text-slate-500">
          Accounts are created by <code className="rounded bg-slate-100 px-1">scripts\setup.ps1</code>. The sign-in details are in your local{" "}
          <code className="rounded bg-slate-100 px-1">.env</code> file.
        </p>
      </div>
    </div>
  );
}
