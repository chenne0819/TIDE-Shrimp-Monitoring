"use client";

import { ChartBarIcon, ChatCircleTextIcon } from "@phosphor-icons/react";
import { AppShell } from "@/components/app-shell";
import { ResultsCanvas } from "./components/results-canvas";
import { ChatPanel } from "./components/chat-panel";
import { useAssistantWorkspace } from "./use-assistant-workspace";

export function AssistantWorkspace({ demo = false }: { demo?: boolean }) {
  const { layout, canvas, chat } = useAssistantWorkspace(demo);
  const {
    layoutRef,
    panelStyle,
    dragging,
    separatorProps,
    mobileTab,
    setMobileTab,
    chatCollapsed,
    toggleChat,
    results,
    processing,
  } = layout;
  return (
    <AppShell demo={demo} variant="assistant">
      <div className="ai-workspace">
        <div className="ai-mobile-tabs" role="group" aria-label="分析頁面區域">
          <button
            aria-pressed={mobileTab === "boards"}
            onClick={() => setMobileTab("boards")}
          >
            <ChartBarIcon size={18} />
            圖表
            {processing ? (
              <span className="ai-pending-dot" />
            ) : results.length ? (
              <span>{results.length}</span>
            ) : null}
          </button>
          <button
            aria-pressed={mobileTab === "chat"}
            onClick={() => toggleChat(false)}
          >
            <ChatCircleTextIcon size={18} />
            對話
          </button>
        </div>
        <div
          className={`ai-layout ai-tab-${mobileTab}`}
          ref={layoutRef}
          style={panelStyle}
          data-resizing={dragging || undefined}
          data-chat-collapsed={chatCollapsed || undefined}
        >
          <ResultsCanvas {...canvas} />
          <div className="ai-panel-resizer" {...separatorProps}>
            <span aria-hidden="true" />
          </div>
          <ChatPanel {...chat} />
        </div>
      </div>
    </AppShell>
  );
}
