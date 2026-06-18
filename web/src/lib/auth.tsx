import { createContext, useContext, useEffect, useState, ReactNode, useCallback } from 'react';
import { useRouter } from 'next/router';
import * as api from './api';
import { User, Role } from './api';

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<User>;
  register: (p: { username: string; password: string; email?: string; role: 'user' | 'professional' }) => Promise<User>;
  startAnonymous: (displayName?: string) => Promise<User>;
  refresh: () => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const cached = api.getStoredUser();
    if (cached) setUser(cached);
    if (api.getToken()) {
      api.fetchMe().then(setUser).catch(() => api.clearToken()).finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const u = await api.login({ username, password }); setUser(u); return u;
  }, []);
  const register = useCallback(async (p: { username: string; password: string; email?: string; role: 'user' | 'professional' }) => {
    const u = await api.register(p); setUser(u); return u;
  }, []);
  const startAnonymous = useCallback(async (displayName?: string) => {
    const u = await api.loginAnonymous(displayName); setUser(u); return u;
  }, []);
  const refresh = useCallback(async () => { try { setUser(await api.fetchMe()); } catch { /* ignore */ } }, []);
  const logout = useCallback(() => { api.logout(); setUser(null); }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, register, startAnonymous, refresh, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

/** Redirect to /login if not signed in (or not in an allowed role). Returns auth state. */
export function useRequireAuth(allowed?: Role[]) {
  const auth = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (auth.loading) return;
    if (!auth.user) { router.replace(`/login?next=${encodeURIComponent(router.asPath)}`); return; }
    if (allowed && !allowed.includes(auth.user.role)) { router.replace('/chat'); }
  }, [auth.loading, auth.user, allowed, router]);
  return auth;
}

/** Where a user should land after auth, based on role. */
export function homeForRole(role?: Role): string {
  if (role === 'admin') return '/admin';
  if (role === 'professional') return '/pro';
  return '/chat';
}
