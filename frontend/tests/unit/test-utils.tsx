import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { Toaster } from "sonner";

import { AuthProvider } from "../../src/features/auth/auth";

// Default URL is "/page" so the catch-all route renders `ui` (an exact "/" route would outrank "*").
export function renderWithProviders(ui: ReactElement, { route = "/page", path = "*" }: { route?: string; path?: string } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <AuthProvider>
          <Routes>
            <Route path={path} element={ui} />
            <Route path="/customers/:id" element={<p>Customer page</p>} />
            <Route path="/" element={<p>Home page</p>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
      <Toaster />
    </QueryClientProvider>,
  );
}
