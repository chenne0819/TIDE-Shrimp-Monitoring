import type { Job, JobStatus } from "./types";

export const modeLabels: Record<Job["mode"], string> = {
  general: "個體追蹤",
  head_tail: "頭尾追蹤",
  predict: "單幀分析",
};

export const jobStatusLabels: Record<JobStatus, string> = {
  queued: "等待分析",
  processing: "分析中",
  completed: "已完成",
  stopped: "已停止",
  failed: "分析失敗",
};
