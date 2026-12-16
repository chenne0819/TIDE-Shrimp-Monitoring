import { PlusIcon } from "@phosphor-icons/react";
import type {
  AssistantCapabilities,
  ChartKind,
  StatisticalMethod,
} from "@/features/assistant/types";
import { chartNames } from "./chart-names";

const templateDescriptions: Record<ChartKind, string> = {
  line: "看每日的體型變化",
  area: "看一段時間的數量起伏",
  bar: "並排比較各池或不同期間",
  stacked_bar: "看各池的公母或水色組成",
  histogram: "看長度、寬度或重量分布",
  scatter: "看兩項體型數值的關係",
  boxplot: "比較各池體型是否集中",
  heatmap: "找出日期與池別的變化",
  donut: "看各種分類占多少",
  table: "逐欄查看精確數值",
};
const templateQuestions: Record<ChartKind, string> = {
  line: "用折線圖查看本月每天的平均估計長度，並與上月比較。",
  area: "用面積圖查看本月每天的追蹤個體數。",
  bar: "用分組長條圖比較各池本月和上月的平均估計長度。",
  stacked_bar: "用堆疊長條圖查看本月各池追蹤個體的公母與未知分類。",
  histogram: "用直方圖查看本月蝦隻的估計長度分布。",
  scatter: "用散佈圖查看本月每隻蝦的估計長度與寬度關係。",
  boxplot: "用箱型圖比較本月各池蝦隻的估計長度分布。",
  heatmap: "用熱圖查看本月各池每天的追蹤個體數。",
  donut: "用環圈圖查看本月影片的水色分類比例。",
  table: "用資料表比較本月與上月各池的平均估計長度、寬度與重量。",
};
const statisticsQuestions: Record<StatisticalMethod, string> = {
  descriptive: "整理本月各池寬度的最大值、最小值、中位數和標準差。",
  pearson: "用 Pearson 分析本月估計長度與重量的相關程度，並顯示散佈圖。",
  spearman: "用 Spearman 分析本月估計長度與重量的等級相關。",
  welch_t: "用 Welch t 檢定比較本月與上月的平均估計寬度，以影片平均值為單位。",
  anova:
    "用 Welch 單因子 ANOVA 比較本月各池的平均估計寬度，以影片平均值為單位。",
};

export function ChatExamples({
  capabilities,
  disabled,
  choose,
}: {
  capabilities: AssistantCapabilities | null;
  disabled: boolean;
  choose: (text: string) => void;
}) {
  const templates =
    capabilities?.templates ??
    Object.keys(chartNames).map((type) => ({ type: type as ChartKind }));
  return (
    <details className="ai-chat-examples">
      <summary title="選擇圖表範例" aria-label="選擇圖表範例">
        <PlusIcon size={22} />
      </summary>
      <div>
        <p>選擇範例，會帶入輸入框。</p>
        <button
          type="button"
          disabled={disabled}
          onClick={(event) => {
            choose(
              "整理本月的關鍵指標：完成影片、追蹤個體數、平均估計長度、寬度與重量，並與上月比較。",
            );
            event.currentTarget.closest("details")?.removeAttribute("open");
          }}
        >
          <strong>關鍵指標</strong>
          <span>快速查看這次的數值</span>
        </button>
        {templates.map((template) => (
          <button
            type="button"
            disabled={disabled}
            key={template.type}
            onClick={(event) => {
              choose(templateQuestions[template.type]);
              event.currentTarget.closest("details")?.removeAttribute("open");
            }}
          >
            <strong>{chartNames[template.type]}</strong>
            <span>{templateDescriptions[template.type]}</span>
          </button>
        ))}
        {(capabilities?.statistical_methods ?? []).map((method) => (
          <button
            type="button"
            disabled={disabled}
            key={method.method}
            onClick={(event) => {
              choose(statisticsQuestions[method.method]);
              event.currentTarget.closest("details")?.removeAttribute("open");
            }}
          >
            <strong>{method.label}</strong>
            <span>{method.description}</span>
          </button>
        ))}
      </div>
    </details>
  );
}
