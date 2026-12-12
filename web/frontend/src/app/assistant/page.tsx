import type { Metadata } from "next";
import { AssistantWorkspace } from "@/components/assistant-workspace";
import { DemoAssistant } from "@/components/demo-assistant";
import "../assistant.css";

export const metadata: Metadata = { title: "AI 分析" };
export default async function AssistantPage({
  searchParams,
}: {
  searchParams: Promise<{ demo?: string }>;
}) {
  const params = await searchParams;
  return params.demo === "1" ? <DemoAssistant /> : <AssistantWorkspace />;
}
