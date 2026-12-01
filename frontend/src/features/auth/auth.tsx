import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo } from "react";

import { api, ApiError, setUnauthorizedHandler } from "../../lib/api";
import { keys, useMe } from "../../lib/queries";
import type { User } from "../../lib/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  isAdmin: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const me = useMe();

  useEffect(() => {
    // Any 401 from the API (expired session) sends the user back to the sign-in screen.
    setUnauthorizedHandler(() => queryClient.setQueryData(keys.me, null));
    return () => setUnauthorizedHandler(null);
  }, [queryClient]);

  // Drop cached data from any previous session, but keep the "me" query itself: clearing it would detach the
  // mounted useMe() observer, and the app would never see the new session (stuck on the login page).
  const resetSessionData = useCallback((user: User | null) => {
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== keys.me[0] });
    queryClient.setQueryData(keys.me, user);
  }, [queryClient]);

  const login = useCallback(async (email: string, password: string) => {
    const user = await api.post<User>("/auth/login", { email, password });
    resetSessionData(user);
    return user;
  }, [resetSessionData]);

  const logout = useCallback(async () => {
    await api.post("/auth/logout").catch(() => undefined);
    resetSessionData(null);
  }, [resetSessionData]);

  const unauthenticated = me.error instanceof ApiError && me.error.status === 401;
  const user = unauthenticated ? null : (me.data ?? null);
  const value = useMemo<AuthState>(
    () => ({ user, loading: me.isPending && !unauthenticated, isAdmin: user?.role === "admin", login, logout }),
    [user, me.isPending, unauthenticated, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
