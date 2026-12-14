import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, tokenStore } from "./api";
import type { User } from "./types";

const USER_KEY = "civicmind.user";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  isCitizen: boolean;
  isGovernment: boolean;
  isAdmin: boolean;
  isSuperAdmin: boolean;
  loginCitizen: (email: string, password: string) => Promise<User>;
  loginOfficer: (email: string, password: string) => Promise<User>;
  registerCitizen: (payload: Record<string, string>) => Promise<User>;
  registerOfficer: (payload: Record<string, string | number | number[]>) => Promise<User>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  updateProfile: (payload: Record<string, string>) => Promise<User>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function readStoredUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(readStoredUser);
  const [loading, setLoading] = useState(false);

  const persist = useCallback((next: User | null) => {
    setUser(next);
    if (next) localStorage.setItem(USER_KEY, JSON.stringify(next));
    else localStorage.removeItem(USER_KEY);
  }, []);

  useEffect(() => {
    const onExpired = () => persist(null);
    window.addEventListener("civicmind:session-expired", onExpired);
    return () => window.removeEventListener("civicmind:session-expired", onExpired);
  }, [persist]);

  const refreshProfile = useCallback(async () => {
    if (!tokenStore.access) return;
    setLoading(true);
    try {
      const { data } = await api.get<User>("/api/auth/me/");
      persist(data);
    } catch {
      /* keep the cached profile when the network is unavailable */
    } finally {
      setLoading(false);
    }
  }, [persist]);

  useEffect(() => {
    if (tokenStore.access && user) void refreshProfile();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loginCitizen = useCallback(
    async (email: string, password: string) => {
      const { data } = await api.post<{ access: string; refresh: string; user: User }>(
        "/api/auth/citizen/login/",
        { email, password },
      );
      tokenStore.set(data.access, data.refresh);
      persist(data.user);
      return data.user;
    },
    [persist],
  );

  const loginOfficer = useCallback(
    async (email: string, password: string) => {
      const { data } = await api.post<{ access: string; refresh: string; user: User }>(
        "/api/auth/officer/login/",
        { email, password },
      );
      tokenStore.set(data.access, data.refresh);
      persist(data.user);
      return data.user;
    },
    [persist],
  );

  const registerCitizen = useCallback(
    async (payload: Record<string, string>) => {
      const { data } = await api.post<{ access: string; refresh: string; user: User }>(
        "/api/auth/citizen/register/",
        payload,
      );
      tokenStore.set(data.access, data.refresh);
      persist(data.user);
      return data.user;
    },
    [persist],
  );

  const registerOfficer = useCallback(
    async (payload: Record<string, string | number | number[]>) => {
      const { data } = await api.post<{ access: string; refresh: string; user: User }>(
        "/api/auth/officer/register/",
        payload,
      );
      tokenStore.set(data.access, data.refresh);
      persist(data.user);
      return data.user;
    },
    [persist],
  );

  const logout = useCallback(async () => {
    const refresh = tokenStore.refresh;
    try {
      if (refresh) await api.post("/api/auth/logout/", { refresh });
    } catch {
      /* logging out locally is enough */
    } finally {
      tokenStore.clear();
      persist(null);
    }
  }, [persist]);

  const updateProfile = useCallback(
    async (payload: Record<string, string>) => {
      const { data } = await api.patch<User>("/api/auth/me/", payload);
      persist(data);
      return data;
    },
    [persist],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      isCitizen: user?.role === "CITIZEN",
      isGovernment: user?.role === "OFFICER" || user?.role === "DEPARTMENT_ADMIN" || user?.role === "SUPER_ADMIN",
      isAdmin: user?.role === "DEPARTMENT_ADMIN" || user?.role === "SUPER_ADMIN",
      isSuperAdmin: user?.role === "SUPER_ADMIN",
      loginCitizen,
      loginOfficer,
      registerCitizen,
      registerOfficer,
      logout,
      refreshProfile,
      updateProfile,
    }),
    [user, loading, loginCitizen, loginOfficer, registerCitizen, registerOfficer, logout, refreshProfile, updateProfile],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

export function homePathFor(user: User | null): string {
  if (!user) return "/";
  return user.role === "CITIZEN" ? "/citizen" : "/admin";
}
