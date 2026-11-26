import { createContext, useContext, useEffect, useState } from "react";
import { api, tokenStore } from "./api";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!tokenStore.get()) return setReady(true);
    api.get("/auth/me").then(setUser).catch(() => tokenStore.clear()).finally(() => setReady(true));
  }, []);

  const login = async (username, password) => {
    const res = await api.post("/auth/login", { username, password });
    tokenStore.set(res.token);
    setUser(res.user);
  };
  const logout = () => { tokenStore.clear(); setUser(null); };

  return <Ctx.Provider value={{ user, ready, login, logout }}>{children}</Ctx.Provider>;
}
