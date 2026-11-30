"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";

export function LogoutButton() {
  const [busy, setBusy] = useState(false);

  async function logOut() {
    setBusy(true);
    try {
      const response = await fetch("/api/auth/logout", { method: "POST" });
      if (!response.ok) throw new Error();
      // A full page load on purpose: it drops all cached repository data from memory,
      // so the next person to log in on this tab never sees the previous person's data.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/login");
    } catch {
      toast.error("Could not log out. Try again.");
      setBusy(false);
    }
  }

  return (
    <Button variant="ghost" size="sm" onClick={logOut} disabled={busy}>
      Log out
    </Button>
  );
}
