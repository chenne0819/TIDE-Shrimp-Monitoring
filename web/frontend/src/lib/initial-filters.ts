import type { Filters } from "./types";

export function initialFilters(demo: boolean): Filters {
  const end = demo
    ? "2026-09-20"
    : new Intl.DateTimeFormat("en-CA", {
        timeZone: "Asia/Taipei",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).format(new Date());
  const start = new Date(`${end}T12:00:00+08:00`);
  start.setUTCDate(start.getUTCDate() - 6);
  return { start_date: start.toISOString().slice(0, 10), end_date: end };
}
