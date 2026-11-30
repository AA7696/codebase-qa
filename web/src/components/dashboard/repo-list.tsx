"use client";

import { MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/dashboard/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { api, isActive, repoName, type Job, type Repo } from "@/lib/client/api";
import { fullDate, timeAgo } from "@/lib/client/time";

type Props = {
  repos: Repo[] | undefined;
  jobs: Job[];
  error: string | undefined;
  /** The demo account (or /me not loaded yet): no Refresh or Delete. */
  readOnly: boolean;
  onJobStarted: () => void;
  onRepoDeleted: () => void;
};

export function RepoList({ repos, jobs, error, readOnly, onJobStarted, onRepoDeleted }: Props) {
  const [deleting, setDeleting] = useState<Repo | null>(null);
  const [busyDelete, setBusyDelete] = useState(false);

  if (error) return <p role="alert" className="text-sm font-medium">{error}</p>;
  if (!repos) return <p className="text-sm">Loading repositories…</p>;

  // Repos still being indexed for the first time have a job but no row yet.
  const firstIndexing = jobs.filter((j) => isActive(j) && j.repo_id === null);
  const updating = new Set(jobs.filter((j) => isActive(j) && j.repo_id !== null).map((j) => j.repo_id));

  async function refresh(repo: Repo) {
    try {
      await api<Job>(`repos/${repo.id}/refresh`, { method: "POST" });
      toast("Refresh started", { description: `Only code that changed in ${repo.name} is embedded again.` });
      onJobStarted();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not start the refresh.");
    }
  }

  async function confirmDelete() {
    if (!deleting) return;
    setBusyDelete(true);
    try {
      await api<void>(`repos/${deleting.id}`, { method: "DELETE" });
      toast("Repository deleted");
      setDeleting(null);
      onRepoDeleted();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not delete the repository.");
    }
    setBusyDelete(false);
  }

  if (repos.length === 0 && firstIndexing.length === 0) {
    return (
      <p className="border-t border-rule pt-4 text-sm">
        No repositories yet. Add one above, and you can ask about it once it is indexed.
      </p>
    );
  }

  return (
    <>
      <ul className="flex flex-col border-t border-rule">
        {firstIndexing.map((job) => (
          <li key={`job-${job.id}`} className="flex items-center gap-3 border-b border-rule py-3">
            <span className="min-w-0 flex-1 truncate font-mono text-sm">{repoName(job.url)}</span>
            <StatusBadge kind={job.status} />
            <span className="w-8" aria-hidden />
          </li>
        ))}

        {repos.map((repo) => {
          const busy = updating.has(repo.id);
          return (
            <li key={repo.id} className="flex items-center gap-3 border-b border-rule py-3">
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <Link
                  href={`/dashboard/repos/${repo.id}`}
                  className="truncate font-mono text-sm font-medium text-link underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-link"
                >
                  {repo.name}
                </Link>
                <span className="flex flex-wrap gap-x-3 text-xs">
                  <span>{repo.chunk_count} chunks</span>
                  {repo.commit_sha && repo.url && (
                    <a
                      href={`${repo.url}/commit/${repo.commit_sha}`}
                      target="_blank"
                      rel="noreferrer"
                      className="font-mono underline-offset-2 hover:underline"
                      title="Indexed commit, on GitHub"
                    >
                      {repo.commit_sha.slice(0, 7)}
                    </a>
                  )}
                  {timeAgo(repo.created_at) && (
                    <span title={fullDate(repo.created_at)}>added {timeAgo(repo.created_at)}</span>
                  )}
                </span>
              </div>
              <StatusBadge kind={busy ? "updating" : "ready"} />
              {!readOnly && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" size="sm" className="w-8 px-0" aria-label={`Actions for ${repo.name}`}>
                    <MoreHorizontal className="size-4" aria-hidden />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem disabled={busy || !repo.url} onSelect={() => void refresh(repo)}>
                    Refresh
                  </DropdownMenuItem>
                  <DropdownMenuItem disabled={busy} onSelect={() => setDeleting(repo)}>
                    Delete
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
              )}
            </li>
          );
        })}
      </ul>

      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        {deleting && (
          <DialogContent
            title={`Delete ${deleting.name}?`}
            description="Its indexed code is removed from Codebase Q&A. The repository on GitHub is not touched, and you can add it again later."
          >
            <div className="flex justify-end gap-2">
              <DialogClose asChild>
                <Button variant="secondary">Cancel</Button>
              </DialogClose>
              <Button onClick={() => void confirmDelete()} disabled={busyDelete}>
                {busyDelete ? "Deleting…" : "Delete"}
              </Button>
            </div>
          </DialogContent>
        )}
      </Dialog>
    </>
  );
}
