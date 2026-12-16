"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getSession } from "@/lib/api";
import { demoOverview } from "@/lib/demo";
import { AppShell } from "@/components/app-shell";
import { AssistantWorkspace } from "./workspace";
import { SexChart } from "@/components/charts";

export function DemoAssistant() {
  const [mode, setMode] = useState<"loading" | "live" | "preview">("loading");
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      const settings = await getSession(signal);
      const guest = settings.auth_enabled && !(await getSession(signal, "include")).user;
      if (!signal.aborted) setMode(guest ? "preview" : "live");
    }
    void load().catch(() => { if (!signal.aborted) setMode("live"); });
    return () => controller.abort();
  }, []);
  if (mode === "live") return <AssistantWorkspace demo />;
  return (
    <AppShell demo variant="assistant">
      <div className="page-heading"><h1>AI 分析</h1></div>
      {mode === "preview" ? <>
        <div className="notice">
          <p>以下使用合成示範資料。登入後即可使用 AI 問答。</p>
          <Link className="text-link" href="/login?next=%2Fassistant%3Fdemo%3D1">登入工作台</Link>
        </div>
        <SexChart data={demoOverview({}).sex} />
      </> : <p role="status">正在連線…</p>}
    </AppShell>
  );
}
