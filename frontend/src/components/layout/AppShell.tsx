import {
  Bot,
  ClipboardList,
  Copy,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  MessagesSquare,
  PlugZap,
  ShoppingBag,
  Users,
  X,
} from "lucide-react";
import { type ReactNode, Suspense, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";

import { useAuth } from "../../features/auth/auth";
import { useIntegrationStatus } from "../../lib/queries";
import { cn } from "../../lib/utils";
import { Avatar } from "../domain";
import { LoadingBlock } from "../ui/feedback";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  adminOnly?: boolean;
}

const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: <LayoutDashboard className="h-4 w-4" /> },
  { to: "/customers", label: "Customers", icon: <Users className="h-4 w-4" /> },
  { to: "/orders", label: "Orders", icon: <ShoppingBag className="h-4 w-4" /> },
  { to: "/communications", label: "Communications", icon: <MessagesSquare className="h-4 w-4" /> },
  { to: "/follow-ups", label: "Follow-ups", icon: <ListChecks className="h-4 w-4" /> },
  { to: "/assistant", label: "AI Assistant", icon: <Bot className="h-4 w-4" /> },
  { to: "/duplicates", label: "Duplicates", icon: <Copy className="h-4 w-4" /> },
  { to: "/integration", label: "WooCommerce", icon: <PlugZap className="h-4 w-4" /> },
  { to: "/audit", label: "Audit log", icon: <ClipboardList className="h-4 w-4" />, adminOnly: true },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user, isAdmin, logout } = useAuth();
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center gap-2.5 px-5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">SL</div>
        <div>
          <p className="text-sm font-semibold leading-tight text-slate-900">StoreLink CRM</p>
          <p className="text-xs leading-tight text-slate-500">for WooCommerce</p>
        </div>
      </div>
      <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2">
        {NAV.filter((item) => !item.adminOnly || isAdmin).map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
              )
            }
          >
            {item.icon}
            {item.label}
          </NavLink>
        ))}
      </nav>
      {user && (
        <div className="border-t border-slate-200 p-3">
          <div className="flex items-center gap-3 rounded-lg px-2 py-2">
            <Avatar name={user.full_name} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-slate-900">{user.full_name}</p>
              <p className="truncate text-xs capitalize text-slate-500">{user.role}</p>
            </div>
            <button onClick={() => void logout()} className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
              aria-label="Sign out" title="Sign out">
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function ModeBanner() {
  const { data } = useIntegrationStatus();
  if (!data) return null;
  if (data.gateway_error) {
    return (
      <div role="status" className="bg-rose-600 px-4 py-2 text-center text-sm text-white">
        WooCommerce live mode is misconfigured: {data.gateway_error}
      </div>
    );
  }
  if (data.mode !== "demo") return null;
  return (
    <div role="status" className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-sm text-amber-900">
      <strong className="font-semibold">Demo mode.</strong> Store data is synthetic and comes from a simulated WooCommerce
      store. To connect a real store, set <code className="rounded bg-amber-100 px-1">WOO_MODE=live</code> in <code className="rounded bg-amber-100 px-1">.env</code>.
    </div>
  );
}

export function AppShell() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-slate-200 bg-white lg:block">
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-white shadow-xl">
            <button onClick={() => setOpen(false)} className="absolute right-3 top-4 rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
              aria-label="Close navigation">
              <X className="h-5 w-5" />
            </button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(true)} className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100" aria-label="Open navigation">
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold">StoreLink CRM</span>
        </header>
        <ModeBanner />
        <main id="main" key={location.pathname} className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Suspense fallback={<LoadingBlock />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
