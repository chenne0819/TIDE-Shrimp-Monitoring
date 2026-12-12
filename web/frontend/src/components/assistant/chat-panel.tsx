import {
  ArrowUpRightIcon,
  ArrowUpIcon,
  InfoIcon,
  ClockCounterClockwiseIcon,
  PencilSimpleLineIcon,
  SparkleIcon,
  SidebarSimpleIcon,
  StopIcon,
} from "@phosphor-icons/react";
import { assistantStageNames as statusNames } from "../assistant-activity";
import { ChatExamples } from "./chat-examples";
import { Message } from "./message";
import type { Workspace } from "./use-assistant-workspace";

export function ChatPanel({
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
}: Workspace["chat"]) {
  return (
    <aside className="ai-chat" id="ai-chat-panel" aria-label="AI 分析對話">
      <header className="ai-chat-header">
        <div>
          <button
            type="button"
            className="ai-icon-button"
            ref={collapseButton}
            onClick={() => toggleChat(true)}
            aria-label="收合對話"
            title="收合對話"
            aria-controls="ai-chat-panel"
            aria-expanded={true}
          >
            <SidebarSimpleIcon size={22} mirrored aria-hidden="true" />
          </button>
          <h2>
            TIDE <span>資料助理</span>
          </h2>
        </div>
        <div className="ai-chat-tools">
          <details className="ai-history">
            <summary aria-label="對話記錄" title="對話記錄">
              <ClockCounterClockwiseIcon size={22} />
            </summary>
            <div className="ai-history-menu">
              <p>最近對話</p>
              {!state.conversations.length && <span>還沒有對話記錄。</span>}
              {state.conversations.map((conversation) => (
                <button
                  key={conversation.id}
                  aria-current={
                    state.detail?.id === conversation.id ? "true" : undefined
                  }
                  disabled={
                    !state.capabilities ||
                    state.loading ||
                    state.sending ||
                    state.cancelling
                  }
                  onClick={(event) => {
                    selectConversation(conversation.id);
                    event.currentTarget
                      .closest("details")
                      ?.removeAttribute("open");
                  }}
                >
                  {conversation.title}
                </button>
              ))}
            </div>
          </details>
          <button
            className="ai-icon-button"
            onClick={() => selectConversation(null)}
            disabled={
              !state.capabilities ||
              state.loading ||
              state.sending ||
              state.cancelling
            }
            title="開啟新對話"
            aria-label="開啟新對話"
          >
            <PencilSimpleLineIcon size={22} />
          </button>
        </div>
      </header>
      <div
        className="ai-chat-messages"
        ref={chatScroll}
        onScroll={onChatScroll}
      >
        {state.capabilities && !state.capabilities.enabled && (
          <div className="ai-service-note" role="status">
            <InfoIcon size={20} />
            <div>
              <strong>AI 分析尚未啟用</strong>
              <p>
                {state.capabilities.reason ||
                  "請先完成後端 AI 服務設定。已有對話和圖表仍可查看。"}
              </p>
            </div>
          </div>
        )}
        {state.error && (
          <div className="ai-error" role="alert">
            <span>{state.error}</span>
            {state.retryable ? (
              <button onClick={retryRequest} disabled={state.sending}>
                重試同一請求
              </button>
            ) : (
              <button
                onClick={() => {
                  void (state.detail
                    ? session.current?.refresh()
                    : session.current?.start());
                }}
                disabled={state.loading}
              >
                重新整理
              </button>
            )}
          </div>
        )}
        {!messages.length && (
          <div className="ai-chat-intro">
            <div className="ai-chat-intro-mark">
              <SparkleIcon size={30} />
            </div>
            <h3>想了解哪些量測結果？</h3>
            <p>可以查數值、比較池別，或一起看圖表。</p>
            <button
              disabled={!canSend}
              onClick={() =>
                chooseExample("比較本月和上月的平均估計長度、寬度與重量。")
              }
            >
              比較本月與上月
              <ArrowUpRightIcon size={15} />
            </button>
            <button
              disabled={!canSend}
              onClick={() => chooseExample("今天的量測結果怎麼樣？")}
            >
              今天的量測結果
              <ArrowUpRightIcon size={15} />
            </button>
          </div>
        )}
        {messages.map((message, index) => (
          <Message
            key={message.id}
            message={message}
            active={!processing && chosen?.id === message.id}
            canSend={canSend}
            question={
              messages
                .slice(0, index)
                .reverse()
                .find((item) => item.role === "user")?.content
            }
            viewBoard={() => viewBoard(message)}
            ask={(text) => {
              void ask(text);
            }}
          />
        ))}
        {state.sending && (
          <p className="ai-chat-sending" role="status">
            正在送出問題…
          </p>
        )}
      </div>
      <form
        className="ai-composer"
        onSubmit={(event) => {
          event.preventDefault();
          void ask(draft);
        }}
      >
        <label className="sr-only" htmlFor="ai-question">
          輸入分析問題
        </label>
        <textarea
          ref={composer}
          id="ai-question"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          maxLength={2000}
          rows={1}
          disabled={!state.capabilities?.enabled || state.loading}
          placeholder="詢問量測結果…"
          onKeyDown={(event) => {
            if (
              event.key === "Enter" &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing &&
              event.keyCode !== 229
            ) {
              event.preventDefault();
              if (canSend) void ask(draft);
            }
          }}
        />
        <div className="ai-composer-actions">
          <ChatExamples
            capabilities={state.capabilities}
            disabled={!state.capabilities?.enabled || state.loading}
            choose={chooseExample}
          />
          <span className="ai-composer-count">
            {draft.length > 1600
              ? `${draft.length}/2000`
              : "Shift + Enter 換行"}
          </span>
          {pending ? (
            <button
              type="button"
              className="ai-stop-button"
              onClick={() => {
                void session.current?.cancel();
              }}
              disabled={state.cancelling || state.sending}
            >
              <StopIcon size={17} weight="fill" />
              {state.cancelling ? "正在停止" : "停止"}
            </button>
          ) : (
            <button
              type="submit"
              className="ai-send-button"
              disabled={!canSend || !draft.trim()}
              aria-label="送出分析問題"
            >
              <ArrowUpIcon size={23} weight="bold" />
            </button>
          )}
        </div>
      </form>
      <div className="ai-chat-context">
        {state.capabilities?.earliest_date &&
        state.capabilities?.latest_date ? (
          <span>
            資料 {state.capabilities.earliest_date} —{" "}
            {state.capabilities.latest_date}
          </span>
        ) : (
          <span>以已完成的影片量測為準</span>
        )}
        {demo && <span> · 示範模式</span>}
      </div>
      <span className="sr-only" role="status" aria-live="polite">
        {state.cancelling
          ? "正在停止分析"
          : pending
            ? statusNames[pending.status]
            : latestAssistant
              ? statusNames[latestAssistant.status]
              : ""}
      </span>
    </aside>
  );
}
