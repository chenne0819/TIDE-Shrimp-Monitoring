import { useEffect, useRef, useState } from "react";
import { assistantApi } from "@/features/assistant/api";
import {
  createAssistantSession,
  initialAssistantState,
  isPending,
  type AssistantSession,
} from "@/features/assistant/session";
import type { AssistantMessage } from "@/features/assistant/types";
import { useAssistantPanelResize } from "@/features/assistant/panel";

export function useAssistantWorkspace(demo: boolean) {
  const {
    layoutRef,
    panelWidth,
    containerWidth: panelContainerWidth,
    style: panelStyle,
    dragging,
    separatorProps,
  } = useAssistantPanelResize();
  const [state, setState] = useState(initialAssistantState);
  const [draft, setDraft] = useState("");
  const [mobileTab, setMobileTab] = useState<"boards" | "chat">("chat");
  const [chatCollapsed, setChatCollapsed] = useState(false);
  const collapseButton = useRef<HTMLButtonElement>(null);
  const expandButton = useRef<HTMLButtonElement>(null);
  const moveToggleFocus = useRef(false);
  const toggleChat = (collapsed: boolean) => {
    moveToggleFocus.current = chatCollapsed !== collapsed;
    setChatCollapsed(collapsed);
    setMobileTab(collapsed ? "boards" : "chat");
  };
  useEffect(() => {
    if (!moveToggleFocus.current) return;
    moveToggleFocus.current = false;
    (chatCollapsed ? expandButton : collapseButton).current?.focus({
      preventScroll: true,
    });
  }, [chatCollapsed]);
  const [selection, setSelection] = useState<{
    conversationId: string;
    messageId: string;
    resultVersion: string | undefined;
  } | null>(null);
  const session = useRef<AssistantSession | null>(null);
  const chatScroll = useRef<HTMLDivElement>(null);
  const stickyChat = useRef(true);
  const composer = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const input = composer.current;
    // Mobile tabs hide this same mounted composer without changing the desktop
    // collapse flag. Measure only visible content, including after tab/resize.
    if (!input || input.clientWidth <= 0) return;
    input.style.height = "0px";
    input.style.height = `${Math.min(168, Math.max(28, input.scrollHeight))}px`;
  }, [draft, chatCollapsed, mobileTab, panelWidth, panelContainerWidth]);
  useEffect(() => {
    const controller = createAssistantSession({
      demo,
      transport: assistantApi,
      onChange: setState,
    });
    session.current = controller;
    void controller.start();
    return () => {
      controller.destroy();
      session.current = null;
    };
  }, [demo]);
  const messages = state.detail?.messages ?? [];
  const results = messages.filter(
    (message) => message.board && !isPending(message),
  );
  const chosen =
    (selection?.conversationId === state.detail?.id &&
    selection?.resultVersion === results.at(-1)?.id
      ? results.find((message) => message.id === selection?.messageId)
      : null) ?? results.at(-1);
  const latestAssistant = messages
    .filter((message) => message.role === "assistant")
    .at(-1);
  const pending = messages.find(isPending);
  // Classification happens on the server. Sending/planning/plain answers must
  // leave the existing board mounted, including its scroll and table selection.
  const processing = Boolean(pending && pending.response_kind === "analysis");
  const busy =
    state.loading || state.sending || Boolean(pending) || state.cancelling;
  const canSend =
    Boolean(state.capabilities?.enabled) && !busy && !state.retryable;
  const terminalIssue =
    !selection &&
    latestAssistant &&
    ["failed", "cancelled"].includes(latestAssistant.status)
      ? latestAssistant
      : null;
  useEffect(() => {
    const element = chatScroll.current;
    if (stickyChat.current && element && element.clientHeight > 0)
      element.scrollTop = element.scrollHeight;
  }, [state.detail, chatCollapsed, mobileTab, panelWidth, panelContainerWidth]);
  const onChatScroll = () => {
    const element = chatScroll.current;
    if (element && element.clientHeight > 0)
      stickyChat.current =
        element.scrollHeight - element.scrollTop - element.clientHeight < 90;
  };
  const ask = async (text: string) => {
    if (!canSend) return;
    stickyChat.current = true;
    const accepted = await session.current?.send(text);
    if (accepted)
      setDraft((current) => (current.trim() === text.trim() ? "" : current));
  };
  const chooseExample = (text: string) => {
    setDraft(text);
    setMobileTab("chat");
    composer.current?.focus();
  };
  const selectConversation = (id: string | null) => {
    setDraft("");
    setSelection(null);
    setMobileTab(id ? "boards" : "chat");
    stickyChat.current = true;
    void session.current?.select(id);
  };
  const viewBoard = (message: AssistantMessage) => {
    if (state.detail)
      setSelection({
        conversationId: state.detail.id,
        messageId: message.id,
        resultVersion: results.at(-1)?.id,
      });
    setMobileTab("boards");
  };
  const retryRequest = () => {
    void session.current?.retry();
  };
  return {
    layout: {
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
    },
    canvas: {
      demo,
      state,
      chatCollapsed,
      expandButton,
      toggleChat,
      results,
      chosen,
      pending,
      processing,
      terminalIssue,
      viewBoard,
      retryRequest,
    },
    chat: {
      demo,
      state,
      draft,
      setDraft,
      collapseButton,
      toggleChat,
      session,
      chatScroll,
      onChatScroll,
      composer,
      messages,
      chosen,
      pending,
      latestAssistant,
      processing,
      canSend,
      ask,
      chooseExample,
      selectConversation,
      viewBoard,
      retryRequest,
    },
  };
}

export type Workspace = ReturnType<typeof useAssistantWorkspace>;
