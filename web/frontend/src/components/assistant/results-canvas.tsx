import Link from "next/link";
import { ClockIcon, InfoIcon, SidebarSimpleIcon } from "@phosphor-icons/react";
import { AnalysisProgress } from "../assistant-activity";
import { Board } from "./board";
import type { Workspace } from "./use-assistant-workspace";

export function ResultsCanvas({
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
}: Workspace["canvas"]) {
  return (
    <section className="ai-canvas" aria-label="分析圖表">
      <header className="ai-page-heading">
        <div>
          <h1>AI 分析</h1>
          <p>詢問量測結果，或比較不同日期與池別。</p>
        </div>
        <div className="ai-page-tools">
          <div className="ai-date-context">
            <ClockIcon size={17} />
            <span>
              {state.capabilities?.today ?? "讀取日期中"}
              <small>{state.capabilities?.timezone ?? "Asia/Taipei"}</small>
            </span>
          </div>
          {chatCollapsed && (
            <button
              type="button"
              className="ai-panel-toggle"
              ref={expandButton}
              onClick={() => toggleChat(false)}
              aria-label="展開對話"
              title="展開對話"
              aria-controls="ai-chat-panel"
              aria-expanded={false}
            >
              <SidebarSimpleIcon size={22} mirrored aria-hidden="true" />
              <span>展開對話</span>
            </button>
          )}
        </div>
      </header>
      {demo && (
        <div className="ai-demo-banner">
          <InfoIcon size={17} />
          <span>示範資料 · 問答仍使用已設定模型。</span>
          <Link href="/assistant">切換真實資料</Link>
        </div>
      )}
      <div
        className={`ai-canvas-content ${processing ? "ai-canvas-processing" : ""}`}
      >
        {processing ? (
          <>
            <AnalysisProgress
              message={pending}
              sendingStartedAt={state.sendingStartedAt}
              cancelling={state.cancelling}
            />
            {state.error && (
              <p className="ai-progress-warning">{state.error}</p>
            )}
          </>
        ) : state.loading ? (
          <div className="ai-empty-canvas" data-state="loading">
            <p>{state.detail ? "正在讀取對話…" : "正在連線…"}</p>
          </div>
        ) : (
          <>
            {state.retryable && (
              <div className="ai-error">
                <span>
                  尚未確認送出結果；重試會沿用同一請求，避免重複分析。
                </span>
                <button onClick={retryRequest}>重試同一請求</button>
              </div>
            )}
            {terminalIssue && (
              <div className="ai-result-notice" role="status">
                <InfoIcon size={19} />
                <div>
                  <strong>
                    {terminalIssue.status === "cancelled"
                      ? "這次分析已停止"
                      : "這次分析未完成"}
                  </strong>
                  <p>
                    {terminalIssue.error ||
                      (terminalIssue.status === "cancelled"
                        ? "可以修改問題後再送出。"
                        : "請從對話查看原因，或重新分析。")}
                  </p>
                  {chosen?.board && (
                    <p>
                      {chosen.id === terminalIssue.id
                        ? "以下保留這次已產生的圖表。"
                        : "下方顯示上一份已完成的結果。"}
                    </p>
                  )}
                </div>
              </div>
            )}
            {!!results.length && (
              <div className="ai-results-toolbar">
                <label>
                  分析結果
                  <select
                    value={chosen?.id ?? ""}
                    onChange={(event) => {
                      const result = results.find(
                        (message) => message.id === event.target.value,
                      );
                      if (result) viewBoard(result);
                    }}
                  >
                    {results.map((result, index) => (
                      <option key={result.id} value={result.id}>
                        {index + 1}. {result.board?.title}
                      </option>
                    ))}
                  </select>
                </label>
                <span>{results.length} 次結果可回看</span>
              </div>
            )}
            {chosen?.board ? (
              <Board key={chosen.board.id} board={chosen.board} />
            ) : !terminalIssue && !state.retryable ? (
              <div className="ai-empty-canvas" data-state="empty">
                <svg
                  className="ai-empty-icon"
                  viewBox="0 0 56 56"
                  fill="none"
                  aria-hidden="true"
                >
                  <rect
                    x="8"
                    y="8"
                    width="40"
                    height="40"
                    rx="11"
                    stroke="currentColor"
                    strokeWidth="1.5"
                  />
                  <path
                    d="M18 36V29M28 36V20M38 36V25"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                  <path
                    d="M18 41H38"
                    stroke="currentColor"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    opacity=".4"
                  />
                </svg>
                <p>提問後，這裡會顯示分析結果。</p>
              </div>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}
