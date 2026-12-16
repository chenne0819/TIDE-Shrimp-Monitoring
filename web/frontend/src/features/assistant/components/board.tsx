import Link from "next/link";
import { useState } from "react";
import {
  ArrowUpRightIcon,
  ChartBarIcon,
  ClockIcon,
  DownloadSimpleIcon,
  FileTextIcon,
  InfoIcon,
  PlusIcon,
} from "@phosphor-icons/react";
import { AnalysisDataTable, AnalysisVisualization } from "./charts";
import { StatisticalCard } from "./statistics";
import type { AnalysisBoard, AnalysisChart } from "@/features/assistant/types";
import { downloadChartCsv } from "@/features/assistant/chart-utils";
import { formatDate, formatNumber } from "@/lib/api";
import { chartNames } from "./chart-names";

function ChartCard({ chart }: { chart: AnalysisChart }) {
  const [view, setView] = useState<"chart" | "data">("chart");
  return (
    <section
      className={`ai-chart-card ${chart.type === "heatmap" || chart.type === "table" ? "ai-chart-wide" : ""}`}
    >
      <header className="ai-chart-heading">
        <div>
          <span className="ai-chart-kind">{chartNames[chart.type]}</span>
          <h3>{chart.title}</h3>
        </div>
        <button
          className="ai-icon-button"
          onClick={() => downloadChartCsv(chart)}
          title="下載本圖資料 CSV"
          aria-label={`下載${chart.title}資料 CSV`}
        >
          <DownloadSimpleIcon size={20} />
        </button>
      </header>
      {chart.description && (
        <p className="ai-chart-description">{chart.description}</p>
      )}
      <div className="ai-card-toolbar">
        <div
          className="ai-switch"
          role="group"
          aria-label={`${chart.title}顯示方式`}
        >
          <button
            aria-pressed={view === "chart"}
            onClick={() => setView("chart")}
          >
            <ChartBarIcon size={15} />
            圖表
          </button>
          <button
            aria-pressed={view === "data"}
            onClick={() => setView("data")}
          >
            <FileTextIcon size={15} />
            資料
          </button>
        </div>
        <span>{formatNumber(chart.sample_count, 0)} 筆樣本</span>
      </div>
      {view === "chart" ? (
        <AnalysisVisualization chart={chart} />
      ) : (
        <AnalysisDataTable chart={chart} />
      )}
      {chart.note && (
        <p className="ai-chart-note">
          <InfoIcon size={16} />
          {chart.note}
        </p>
      )}
    </section>
  );
}

export function Board({ board }: { board: AnalysisBoard }) {
  const sourcesId = `ai-sources-${board.id.replace(/[^a-zA-Z0-9_-]/g, "")}`;
  return (
    <div className="ai-board">
      <header className="ai-board-heading">
        <div>
          <p className="ai-eyebrow">這次分析</p>
          <h2>{board.title}</h2>
        </div>
        <a className="ai-subtle-link" href={`#${sourcesId}`}>
          <FileTextIcon size={16} />
          查看資料來源
        </a>
      </header>
      <div className="ai-query-chips">
        {board.query.periods.map((period) => (
          <span key={period.id}>
            <ClockIcon size={15} />
            <strong>{period.label}</strong>
            {period.start_date} — {period.end_date}
          </span>
        ))}
        <span>
          {board.query.ponds.length ? board.query.ponds.join("、") : "所有池別"}
        </span>
      </div>
      {board.demo && (
        <p className="ai-small ai-demo-label">
          示範資料 · AI 回答根據合成資料生成。
        </p>
      )}
      {!!board.kpis?.length && (
        <div className="ai-kpis">
          {board.kpis.map((kpi, index) => (
            <section key={`${kpi.label}-${index}`} className="ai-kpi">
              <h3>{kpi.label}</h3>
              <p className="ai-kpi-value">
                {formatNumber(kpi.value, 2)}
                <span>{kpi.unit}</span>
              </p>
              {kpi.previous_value != null && (
                <p className="ai-kpi-comparison">
                  前期 {formatNumber(kpi.previous_value, 2)} {kpi.unit}
                  {kpi.delta_pct != null && (
                    <span>
                      {kpi.delta_pct > 0 ? "+" : ""}
                      {formatNumber(kpi.delta_pct, 1)}%
                    </span>
                  )}
                </p>
              )}
            </section>
          ))}
        </div>
      )}
      {!!board.warnings.length && (
        <div className="ai-notices" role="note">
          <InfoIcon size={19} />
          <div>
            {board.warnings.map((warning, index) => (
              <p key={index}>{warning}</p>
            ))}
          </div>
        </div>
      )}
      <div className="ai-chart-grid">
        {(board.statistics ?? []).map((result) => (
          <StatisticalCard key={`${board.id}-${result.id}`} result={result} />
        ))}
        {board.charts.map((saved, index) => {
          if (!("type" in saved)) {
            return <p key={index} className="ai-chart-description">{saved.description}</p>;
          }
          const chart: AnalysisChart = {
            ...saved,
            id: saved.id ?? String(index),
            description: saved.description ?? "",
            x_key: saved.x_key ?? "label",
            series: saved.series ?? [],
            note: saved.note ?? "",
          };
          return <ChartCard key={chart.id} chart={chart} />;
        })}
      </div>
      {!board.charts.length && !board.statistics?.length && (
        <p className="ai-chart-empty">
          這次回答沒有附加圖表，可從右側繼續提問。
        </p>
      )}
      <details className="ai-sources" id={sourcesId}>
        <summary>
          <FileTextIcon size={19} />
          <span>
            資料來源與計算範圍
            <small>
              {formatNumber(board.total_jobs, 0)} 部影片 ·{" "}
              {formatNumber(board.total_tracks, 0)} 筆追蹤個體
            </small>
          </span>
          <PlusIcon size={19} />
        </summary>
        <div className="ai-source-body">
          <dl>
            <div>
              <dt>資料彙整</dt>
              <dd>{board.query.aggregation}</dd>
            </div>
            <div>
              <dt>時間基準</dt>
              <dd>
                {board.timezone ?? "Asia/Taipei"}
                {board.generated_at && <> · {formatDate(board.generated_at, true)} 產生</>}
              </dd>
            </div>
            <div>
              <dt>池別</dt>
              <dd>
                {board.query.ponds.length
                  ? board.query.ponds.join("、")
                  : "所有池別"}
              </dd>
            </div>
          </dl>
          <div
            className="ai-table-scroll"
            tabIndex={0}
            role="region"
            aria-label="各期間有效樣本"
          >
            <table className="ai-data-table">
              <thead>
                <tr>
                  <th>期間</th>
                  <th>天數</th>
                  <th>影片</th>
                  <th>個體</th>
                  <th>有效長度</th>
                  <th>有效寬度</th>
                  <th>有效重量</th>
                </tr>
              </thead>
              <tbody>
                {board.period_summaries?.map((period) => (
                  <tr key={period.id}>
                    <th scope="row">{period.label}</th>
                    {[
                      period.days,
                      period.videos,
                      period.tracks,
                      period.valid_length,
                      period.valid_width,
                      period.valid_weight,
                    ].map((value, index) => (
                      <td className="ai-number" key={index}>
                        {formatNumber(value, 0)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="ai-small">
            來源影片清單：{board.sources.length} 部
            {board.sources.length < board.total_jobs
              ? `（本次共 ${board.total_jobs} 部，清單僅列出部分來源）`
              : ""}
            。跨影片的個體 ID 不代表已去除重複蝦隻。
          </p>
          <ul className="ai-source-list">
            {board.sources.map((source) => (
              <li key={source.id}>
                {board.demo ? (
                  <div className="ai-demo-source">
                    <span>
                      {source.filename}
                      <small>
                        {source.pond} · {formatDate(source.recorded_at)} ·
                        合成示範來源
                      </small>
                    </span>
                  </div>
                ) : (
                  <Link href={`/recordings/${encodeURIComponent(source.id)}`}>
                    <span>
                      {source.filename}
                      <small>
                        {source.pond} · {formatDate(source.recorded_at)}
                      </small>
                    </span>
                    <ArrowUpRightIcon size={17} />
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </div>
      </details>
    </div>
  );
}
