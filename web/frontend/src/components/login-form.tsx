"use client";

import { useEffect, useState } from "react";
import { api, errorMessage, getSession } from "@/lib/api";
import { Brand } from "./brand";

export function LoginForm({ next }: { next: string }) {
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    getSession(controller.signal)
      .then((session) => {
        if (controller.signal.aborted) return;
        if (session.auth_enabled) setReady(true);
        else window.location.replace(next);
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(errorMessage(reason));
      });
    return () => controller.abort();
  }, [next]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setSending(true);
    setError("");
    try {
      await api("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: fields.get("username"),
          password: fields.get("password"),
        }),
      });
      window.location.replace(next);
    } catch (reason) {
      setError(errorMessage(reason));
      setSending(false);
    }
  }

  return (
    <main id="main-content" className="login-page">
      {ready ? (
        <form className="upload-card login-form" onSubmit={submit}>
          <Brand compact />
          <h1>登入分析工作台</h1>
          <label className="form-field">
            使用者名稱
            <input
              name="username"
              autoComplete="username"
              maxLength={80}
              required
            />
          </label>
          <label className="form-field">
            密碼
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              maxLength={1024}
              required
            />
          </label>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button className="button button-dark" disabled={sending}>
            {sending ? "登入中…" : "登入"}
          </button>
        </form>
      ) : (
        <div className="upload-card login-form">
          <Brand compact />
          {error ? (
            <>
              <p className="form-error" role="alert">
                {error}
              </p>
              <button
                className="button"
                onClick={() => window.location.reload()}
              >
                重新連線
              </button>
            </>
          ) : (
            <p role="status">正在連線…</p>
          )}
        </div>
      )}
    </main>
  );
}
