const units: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 365 * 24 * 3600],
  ["month", 30 * 24 * 3600],
  ["day", 24 * 3600],
  ["hour", 3600],
  ["minute", 60],
];

const relative = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
const absolute = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

/** Milliseconds, or null for a missing or unreadable date (so one bad value never breaks a page). */
function parse(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const ms = new Date(iso).getTime();
  return Number.isNaN(ms) ? null : ms;
}

/** "2 minutes ago", "yesterday", "just now"; "" if the date is missing. */
export function timeAgo(iso: string | null | undefined, now: number = Date.now()): string {
  const ms = parse(iso);
  if (ms === null) return "";
  const seconds = Math.round((ms - now) / 1000);
  for (const [unit, size] of units) {
    if (Math.abs(seconds) >= size) return relative.format(Math.round(seconds / size), unit);
  }
  return "just now";
}

/** "30 Nov 2026, 17:58", for a tooltip next to the relative time; "" if the date is missing. */
export function fullDate(iso: string | null | undefined): string {
  const ms = parse(iso);
  return ms === null ? "" : absolute.format(ms);
}
