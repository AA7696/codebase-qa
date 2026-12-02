"use client";

import { useRef } from "react";
import useSWR from "swr";

import { ActivityList } from "@/components/dashboard/activity-list";
import { AddRepoForm } from "@/components/dashboard/add-repo-form";
import { RepoList } from "@/components/dashboard/repo-list";
import { fetcher, isActive, type Job, type Me, type Repo } from "@/lib/client/api";

/** Jobs are checked every 5 seconds, but only while one is waiting or indexing. */
const POLL_MS = 5000;

export function Dashboard() {
  const me = useSWR<Me>("me", fetcher);
  const isDemo = me.data?.is_demo ?? false;
  const repos = useSWR<Repo[]>("repos", fetcher);
  const hadActive = useRef(false);
  const jobs = useSWR<Job[]>("jobs", fetcher, {
    refreshInterval: (latest) => (latest?.some(isActive) ? POLL_MS : 0),
    onSuccess: (latest) => {
      const active = latest.some(isActive);
      // A job just finished: its repo was added, updated or failed, so reload the list.
      if (hadActive.current && !active) void repos.mutate();
      hadActive.current = active;
    },
  });

  // Starting a job: show it at once and begin polling.
  const onJobStarted = () => void jobs.mutate();
  const onRepoDeleted = () => {
    void repos.mutate();
    void jobs.mutate();
  };

  return (
    <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <section aria-labelledby="repos-heading" className="flex min-w-0 flex-col gap-6">
        <div className="flex flex-col gap-1">
          <h1 id="repos-heading" className="text-2xl font-semibold">
            Repositories
          </h1>
          {!isDemo && <p className="text-sm">Public GitHub repositories in Python, JavaScript, TypeScript, Go or Java, up to 5.</p>}
        </div>
        {isDemo ? (
          <p className="max-w-[65ch] rounded-md border border-edge px-3 py-2 text-sm leading-6">
            This is a shared demo account. You can ask questions about its repositories, but not add, refresh or
            delete them.
          </p>
        ) : (
          // Shown only once /me has loaded, so the demo account never sees it flash.
          me.data && <AddRepoForm onJobStarted={onJobStarted} />
        )}
        <RepoList
          repos={repos.data}
          jobs={jobs.data ?? []}
          error={repos.error?.message}
          readOnly={isDemo || !me.data}
          onJobStarted={onJobStarted}
          onRepoDeleted={onRepoDeleted}
        />
      </section>

      <section aria-labelledby="activity-heading" className="flex min-w-0 flex-col gap-4">
        <h2 id="activity-heading" className="text-lg font-semibold">
          Recent activity
        </h2>
        <ActivityList jobs={jobs.data} error={jobs.error?.message} />
      </section>
    </div>
  );
}
