"use client";
import { usePollingResource } from "@/lib/use-polling-resource";
import Link from "next/link";
import { useCallback, useMemo, useState } from "react";
import {
  UploadSimpleIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
} from "@phosphor-icons/react";
import { errorMessage, getJobs, getOverview } from "@/lib/api";
import { filteredDemoJobs } from "@/lib/demo";
import type { Filters } from "@/lib/types";
import { AppShell } from "@/components/app-shell";
import { FilterBar } from "@/components/filters";
import { initialFilters } from "@/lib/initial-filters";
import { JobTable } from "@/components/job-table";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui";
export function Recordings({ demo }: { demo: boolean }) {
  const [filters, setFilters] = useState<Filters>(() => initialFilters(demo));
  const [offset, setOffset] = useState(0);
  const [ponds, setPonds] = useState<string[]>([]);
  const samples = useMemo(() => filteredDemoJobs(filters), [filters]);
  const fetchData = useCallback((signal: AbortSignal) => Promise.allSettled([
    getJobs(filters, offset, signal),
    getOverview({}, signal),
  ]), [filters, offset]);
  const { data, error: requestError, loading, reload } = usePollingResource(fetchData, {
    enabled: !demo,
    refreshOnFocus: true,
    retryAfter: 15000,
    pollAfter: ([jobs, overview]) => {
      const activeJobs = jobs.status === "fulfilled" &&
        jobs.value.items.some((job) => job.status === "processing" || job.status === "queued");
      return activeJobs || (overview.status === "fulfilled" && overview.value.summary.processing > 0) ? 4000 : 15000;
    },
    onData: ([, overview]) => {
      if (overview.status === "fulfilled") setPonds([...overview.value.available_ponds].sort());
    },
  });
  const listing = data?.[0];
  const error = listing?.status === "rejected" ? errorMessage(listing.reason) : requestError;
  const pondsError = data?.[1].status === "rejected";
  const items = listing?.status === "fulfilled" ? listing.value.items : [];
  const total = listing?.status === "fulfilled" ? listing.value.total : 0;
  const count = demo ? samples.length : total;
  const jobs = demo ? samples.slice(offset, offset + 12) : items;
  return (
    <AppShell demo={demo}>
      <div className="page-heading">
        <div>
          <p className="page-kicker">每次觀察，都值得回看</p>
          <h1>影像記錄</h1>
          <p>找到影片，從畫面回到每一筆分析結果。</p>
        </div>
        <Link
          href={`/upload${demo ? "?demo=1" : ""}`}
          className="button button-dark"
        >
          <UploadSimpleIcon size={19} />
          新增分析
        </Link>
      </div>
      <FilterBar
        filters={filters}
        onChange={(next) => {
          setFilters(next);
          setOffset(0);
        }}
        ponds={demo ? ["A-01", "B-02"] : ponds}
        demo={demo}
      />
      {pondsError && !error && (
        <div className="notice" role="status">
          <p>池別選單暫時無法更新，系統會自動重試。</p>
          <button
            type="button"
            className="button button-small"
            onClick={reload}
          >
            重新讀取
          </button>
        </div>
      )}
      {!demo && loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} retry={reload} />
      ) : jobs.length === 0 ? (
        <EmptyState filtered={Object.values(filters).some(Boolean)} />
      ) : (
        <section className="recordings-panel">
          <div className="panel-heading">
            <h2>
              觀察清單<span className="count-label">{count} 段影片</span>
            </h2>
          </div>
          <JobTable jobs={jobs} demo={demo} />
          <div className="pagination">
            <span>
              第 {offset + 1} – {Math.min(offset + 12, count)} 筆，共 {count} 筆
            </span>
            <div>
              <button
                className="button button-small"
                disabled={offset === 0}
                onClick={() => setOffset(offset - 12)}
              >
                <ArrowLeftIcon size={16} />
                上一頁
              </button>
              <button
                className="button button-small"
                disabled={offset + 12 >= count}
                onClick={() => setOffset(offset + 12)}
              >
                下一頁
                <ArrowRightIcon size={16} />
              </button>
            </div>
          </div>
        </section>
      )}
    </AppShell>
  );
}
