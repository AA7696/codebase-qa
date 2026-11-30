"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, type Job } from "@/lib/client/api";

export function AddRepoForm({ onJobStarted }: { onJobStarted: () => void }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api<Job>("repos", { method: "POST", body: JSON.stringify({ url: url.trim() }) });
      setUrl("");
      toast("Repository added", { description: "Indexing has started. It shows as ready when done." });
      onJobStarted();
    } catch (e) {
      // The API's own message, for example "You already added this repo".
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    }
    setBusy(false);
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-1.5">
      <Label htmlFor="repo-url">Repository URL</Label>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Input
          id="repo-url"
          name="url"
          type="url"
          inputMode="url"
          required
          maxLength={300}
          placeholder="https://github.com/owner/name"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          aria-describedby="repo-url-error"
        />
        <Button type="submit" disabled={busy} className="shrink-0">
          {busy ? "Adding…" : "Add repository"}
        </Button>
      </div>
      <p id="repo-url-error" role="alert" className="min-h-5 text-sm font-medium">
        {error}
      </p>
    </form>
  );
}
