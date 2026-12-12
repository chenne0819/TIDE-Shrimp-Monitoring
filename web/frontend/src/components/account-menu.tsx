"use client";

import { useEffect, useState } from "react";
import { api, errorMessage, getSession } from "@/lib/api";
import type { Account } from "@/lib/types";

export function AccountMenu() {
  const [user, setUser] = useState<Account | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      const session = await getSession(signal);
      if (session.auth_enabled) {
        const account = await api<Account>("/auth/me", { signal });
        if (!signal.aborted) setUser(account);
      }
    }
    void load().catch(() => {});
    return () => controller.abort();
  }, []);

  if (!user) return null;
  async function logout() {
    try {
      await api<void>("/auth/logout", { method: "POST" });
      window.location.replace("/login");
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }
  return (
    <div className="sidebar-note">
      <p>登入身分　{user.username}</p>
      <button type="button" className="button button-small" onClick={logout}>登出</button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
