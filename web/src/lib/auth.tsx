import { createContext, useContext, useEffect, useState, ReactNode, useCallback } from 'react';
import { useRouter } from 'next/router';
import * as api from './api';
import { User, Role } from './api';
import { disablePush } from './push';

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

// Set by a deliberate sign-out (menu, account deletion): the caller navigates home itself,
// so protected pages must not race it with a redirect to /login. An expired token (401)
// doesn't set it, and still lands on /login.
let signingOut = false;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const cached = api.getStoredUser();
    if (cached) setUser(cached);
    if (api.getToken()) {
      api.fetchMe().then(setUser).catch((e) => {
        // Only a rejected token signs the user out; a network blip must not wipe a
        // guest's only credential.
        if (e instanceof api.ApiError && e.status === 401) { api.logout(); setUser(null); }
      }).finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const u = await api.login({ username, password }); signingOut = false; setUser(u); return u;
  }, []);
  const register = useCallback(async (p: { username: string; password: string; email?: string; role: 'user' | 'professional' }) => {
    const u = await api.register(p); signingOut = false; setUser(u); return u;
  }, []);
  const startAnonymous = useCallback(async (displayName?: string) => {
    const u = await api.loginAnonymous(displayName); signingOut = false; setUser(u); return u;
  }, []);
  const refresh = useCallback(async () => { try { setUser(await api.fetchMe()); } catch { /* ignore */ } }, []);
  const logout = useCallback(() => {
    signingOut = true;
    disablePush(api.getToken()); // with the token of the session being closed
    api.logout();
    setUser(null);
  }, []);

  // The sign-out's own navigation has landed: guard protected pages normally again.
  const router = useRouter();
  useEffect(() => {
    const done = () => { signingOut = false; };
    router.events.on('routeChangeComplete', done);
    return () => router.events.off('routeChangeComplete', done);
  }, [router.events]);

  // Any request rejected with 401 mid-session (expired token) signs out cleanly.
  useEffect(() => {
    const onUnauthorized = () => setUser(null);
    window.addEventListener(api.UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(api.UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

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
  const permitted = !!auth.user && (!allowed || allowed.includes(auth.user.role));
  useEffect(() => {
    if (auth.loading) return;
    if (!auth.user) { if (!signingOut) router.replace(`/login?next=${encodeURIComponent(router.asPath)}`); return; }
    if (!permitted) { router.replace(homeForRole(auth.user.role)); }
  }, [auth.loading, auth.user, permitted, router]);
  // Pages gate on `user`, so a wrong-role user never renders the page or fires its API calls.
  // Also wait for the token check: a cached user with an expired token must not render the
  // page (and fire a burst of doomed requests) before being signed out.
  return { ...auth, user: permitted && !auth.loading ? auth.user : null };
}

/** Where a user should land after auth, based on role. */
export function homeForRole(role?: Role): string {
  if (role === 'admin') return '/admin';
  if (role === 'professional') return '/pro';
  return '/chat';
}
