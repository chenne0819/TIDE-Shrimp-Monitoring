import type { ChartKind } from "@/features/assistant/types";

export const chartNames: Record<ChartKind, string> = {
  line: "折線圖",
  area: "面積圖",
  bar: "分組長條圖",
  stacked_bar: "堆疊長條圖",
  histogram: "直方圖",
  scatter: "散佈圖",
  boxplot: "箱型圖",
  heatmap: "熱圖",
  donut: "環圈圖",
  table: "資料表",
};
