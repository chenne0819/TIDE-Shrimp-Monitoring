import type { Metadata } from "next";
import { AssistantWorkspace } from "@/features/assistant/workspace";
import { DemoAssistant } from "@/features/assistant/demo";
import "../../features/assistant/assistant.css";

export const metadata: Metadata = { title: "AI 分析" };
export default async function AssistantPage({
  searchParams,
}: {
  searchParams: Promise<{ demo?: string }>;
}) {
  const params = await searchParams;
  return params.demo === "1" ? <DemoAssistant /> : <AssistantWorkspace />;
}
