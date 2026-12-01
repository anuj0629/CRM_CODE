import { type ComponentType, lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router";

import { AppShell } from "./components/layout/AppShell";
import { LoadingBlock } from "./components/ui/feedback";
import { useAuth } from "./features/auth/auth";
import { LoginPage } from "./features/auth/LoginPage";

/** Route-level code splitting: each page is downloaded on first visit. */
function page<K extends string>(loader: () => Promise<Record<K, ComponentType>>, name: K) {
  return lazy(() => loader().then((m) => ({ default: m[name] })));
}

const DashboardPage = page(() => import("./features/dashboard/DashboardPage"), "DashboardPage");
const CustomersPage = page(() => import("./features/customers/CustomersPage"), "CustomersPage");
const CustomerDetailPage = page(() => import("./features/customers/CustomerDetailPage"), "CustomerDetailPage");
const DuplicatesPage = page(() => import("./features/customers/DuplicatesPage"), "DuplicatesPage");
const OrdersPage = page(() => import("./features/orders/OrdersPage"), "OrdersPage");
const OrderDetailPage = page(() => import("./features/orders/OrderDetailPage"), "OrderDetailPage");
const CommunicationsPage = page(() => import("./features/communications/CommunicationsPage"), "CommunicationsPage");
const FollowUpsPage = page(() => import("./features/follow-ups/FollowUpsPage"), "FollowUpsPage");
const AssistantPage = page(() => import("./features/ai/AssistantPage"), "AssistantPage");
const IntegrationPage = page(() => import("./features/integration/IntegrationPage"), "IntegrationPage");
const AuditPage = page(() => import("./features/audit/AuditPage"), "AuditPage");

function RequireAuth() {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <LoadingBlock label="Starting StoreLink CRM…" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <AppShell />;
}

const routes: [string, ComponentType][] = [
  ["customers", CustomersPage],
  ["customers/:id", CustomerDetailPage],
  ["duplicates", DuplicatesPage],
  ["orders", OrdersPage],
  ["orders/:id", OrderDetailPage],
  ["communications", CommunicationsPage],
  ["follow-ups", FollowUpsPage],
  ["assistant", AssistantPage],
  ["integration", IntegrationPage],
  ["audit", AuditPage],
];

export function App() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<RequireAuth />}>
          <Route index element={<DashboardPage />} />
          {routes.map(([path, Component]) => <Route key={path} path={path} element={<Component />} />)}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
