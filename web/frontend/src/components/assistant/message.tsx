import {
  ArrowUpRightIcon,
  ChartBarIcon,
  CheckIcon,
  SparkleIcon,
  StopIcon,
} from "@phosphor-icons/react";
import {
  ActivityDetails,
  CompletionSummary,
  assistantStageNames as statusNames,
} from "../assistant-activity";
import { AssistantMessageContent } from "../assistant-message-content";
import { isPending } from "@/lib/assistant-session";
import type { AssistantMessage } from "@/lib/assistant-types";
import { formatDate } from "@/lib/api";

export function Message({
  message,
  active,
  canSend,
  question,
  viewBoard,
  ask,
}: {
  message: AssistantMessage;
  active: boolean;
  canSend: boolean;
  question?: string;
  viewBoard: () => void;
  ask: (text: string) => void;
}) {
  const pending = isPending(message);
  return (
    <article
      className={`ai-message ai-message-${message.role}`}
      aria-label={message.role === "user" ? "你的訊息" : "TIDE 的回覆"}
    >
      <div className="ai-message-label">
        {message.role === "assistant" ? (
          <>
            <SparkleIcon size={16} />
            TIDE 分析
          </>
        ) : (
          "你"
        )}
        <time dateTime={message.created_at}>
          {formatDate(message.created_at, true).split(" ").slice(-1).join(" ")}
        </time>
      </div>
      {message.role === "assistant" && <ActivityDetails message={message} />}
      {message.content && (
        <div className="ai-message-content">
          {message.role === "assistant" ? (
            <AssistantMessageContent content={message.content} />
          ) : (
            message.content
          )}
        </div>
      )}
      {message.role === "assistant" && pending && !message.activity?.length && (
        <p className="ai-message-status">
          <span className="ai-pending-dot" />
          {statusNames[message.status]}
        </p>
      )}
      {message.status === "failed" && (
        <div className="ai-message-failure">
          <p>{message.error || "這次未能完成分析，請稍後重試。"}</p>
          {question && (
            <button
              className="ai-subtle-link"
              disabled={!canSend}
              onClick={() => ask(question)}
            >
              重新分析
            </button>
          )}
        </div>
      )}
      {message.status === "cancelled" && (
        <p className="ai-message-status">
          <StopIcon size={14} />
          這次分析已停止。
          {question && (
            <button
              className="ai-subtle-link"
              disabled={!canSend}
              onClick={() => ask(question)}
            >
              重新分析
            </button>
          )}
        </p>
      )}
      {message.role === "assistant" && <CompletionSummary message={message} />}
      {message.board && !pending && (
        <button
          onClick={viewBoard}
          className={`ai-result-link ${active ? "selected" : ""}`}
        >
          <ChartBarIcon size={18} />
          <span>
            {active ? "正在查看這次結果" : "查看這次結果"}
            <small>
              {message.board.charts.length} 張圖表 · {message.board.kpis.length}{" "}
              個指標
              {!!message.board.statistics?.length &&
                ` · ${message.board.statistics.length} 項統計`}
            </small>
          </span>
          {active ? <CheckIcon size={17} /> : <ArrowUpRightIcon size={17} />}
        </button>
      )}
      {message.status === "completed" && message.followups.length > 0 && (
        <div className="ai-followups">
          {message.followups.map((text, index) => (
            <button disabled={!canSend} key={index} onClick={() => ask(text)}>
              {text}
              <ArrowUpRightIcon size={14} />
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
