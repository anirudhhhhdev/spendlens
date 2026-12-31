import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, session, tokenStore } from "./api";

export type User = { id: string; name: string; email: string; is_demo?: boolean; keep_photos?: boolean };
type AuthResp = { token: string; user: User };

type AuthCtx = {
  user: User | null;
  loading: boolean;
  /** The server could not be asked who this is. The session is kept. */
  unreachable: boolean;
  retry: () => void;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  demo: () => Promise<void>;
  /** After a password change (new token) or a settings change (same token). */
  update: (user: User, token?: string) => void;
  logout: () => void;
};

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(() => tokenStore.get() !== null);
  const [unreachable, setUnreachable] = useState(false);

  const whoAmI = useCallback(() => {
    if (!tokenStore.get()) return;
    api<User>("/api/auth/me")
      .then((u) => { setUser(u); setUnreachable(false); })
      // only a 401 ends the session (api.ts clears the token); a sleeping server must not sign anyone out
      .catch((e) => setUnreachable(!(e instanceof ApiError && e.status === 401)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    session.onExpired = () => setUser(null);
    whoAmI();
  }, [whoAmI]);

  const retry = useCallback(() => { setLoading(true); setUnreachable(false); whoAmI(); }, [whoAmI]);
  const finish = (r: AuthResp) => { tokenStore.set(r.token); setUnreachable(false); setUser(r.user); };
  const login = useCallback(async (email: string, password: string) => {
    finish(await api<AuthResp>("/api/auth/login", { method: "POST", json: { email, password } }));
  }, []);
  const register = useCallback(async (name: string, email: string, password: string) => {
    finish(await api<AuthResp>("/api/auth/register", { method: "POST", json: { name, email, password } }));
  }, []);
  const demo = useCallback(async () => { finish(await api<AuthResp>("/api/auth/demo", { method: "POST" })); }, []);
  const update = useCallback((u: User, token?: string) => { if (token) tokenStore.set(token); setUser(u); }, []);
  const logout = useCallback(() => { tokenStore.set(null); setUnreachable(false); setUser(null); }, []);

  return (
    <Ctx.Provider value={{ user, loading, unreachable, retry, login, register, demo, update, logout }}>{children}</Ctx.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
