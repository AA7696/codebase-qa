/**
 * Browser-side calls to the API, always through the /api/proxy route (which adds the token).
 * Types mirror the API's response models in app/main.py.
 */

export type Me = { id: number; email: string; is_demo: boolean };

export type Repo = {
  id: number;
  name: string;
  url: string | null;
  commit_sha: string | null;
  chunk_count: number;
  created_at: string;
};

export type JobStatus = "queued" | "running" | "done" | "failed";

export type Job = {
  id: number;
  url: string;
  status: JobStatus;
  error: string | null;
  summary: string | null;
  repo_id: number | null;
  created_at: string;
  finished_at: string | null;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** The API answers {detail}, the proxy answers {error}; either way, a sentence to show. */
async function errorMessage(response: Response): Promise<string> {
  const data = (await response.json().catch(() => null)) as { detail?: unknown; error?: unknown } | null;
  if (typeof data?.detail === "string") return data.detail;
  if (typeof data?.error === "string") return data.error;
  return "Something went wrong. Try again.";
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/proxy/${path}`, {
      ...init,
      headers: init?.body ? { "Content-Type": "application/json", ...init.headers } : init?.headers,
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Try again in a moment.");
  }
  if (response.status === 401) {
    // Session ended: send the person to log in, with a message saying why. A full page load
    // on purpose (this is not a component, and it clears cached data from memory).
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/login?reason=expired");
    throw new ApiError(401, "Your session has ended. Log in again.");
  }
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const fetcher = <T,>(path: string) => api<T>(path);

/** "owner/name" from a GitHub URL. */
export function repoName(url: string): string {
  return url.replace(/^https:\/\/github\.com\//, "");
}

export function isActive(job: Job): boolean {
  return job.status === "queued" || job.status === "running";
}
