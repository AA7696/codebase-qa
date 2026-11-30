import { StatusBadge } from "@/components/dashboard/status-badge";
import { repoName, type Job } from "@/lib/client/api";
import { fullDate, timeAgo } from "@/lib/client/time";

export function ActivityList({ jobs, error }: { jobs: Job[] | undefined; error: string | undefined }) {
  if (error) return <p role="alert" className="text-sm font-medium">{error}</p>;
  if (!jobs) return <p className="text-sm">Loading activity…</p>;
  if (jobs.length === 0) {
    return <p className="border-t border-rule pt-4 text-sm">Nothing yet. Indexing jobs show up here.</p>;
  }

  return (
    <ul className="flex flex-col border-t border-rule">
      {jobs.map((job) => {
        const when = job.finished_at ?? job.created_at;
        return (
          <li key={job.id} className="flex flex-col gap-1 border-b border-rule py-3">
            <div className="flex items-center justify-between gap-2">
              <span className="min-w-0 truncate font-mono text-sm">{repoName(job.url)}</span>
              <StatusBadge kind={job.status} />
            </div>
            {(job.error ?? job.summary) && (
              <p className="font-mono text-xs leading-5">{job.error ?? job.summary}</p>
            )}
            <time dateTime={when} title={fullDate(when)} className="text-xs">
              {timeAgo(when)}
            </time>
          </li>
        );
      })}
    </ul>
  );
}
