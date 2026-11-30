"use client"; // error pages must be client components

import Link from "next/link";

import { MessagePage, textLink } from "@/components/message-page";
import { Button } from "@/components/ui/button";

/** Shown when a page fails while loading, for example when the API cannot be reached. */
export default function Error({ retry }: { error: unknown; retry: () => void }) {
  return (
    <MessagePage title="Something went wrong">
      <p className="leading-7">The page could not load. If the server was busy, trying again usually works.</p>
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => retry()}>Try again</Button>
        <Link href="/" className={textLink}>
          Home
        </Link>
      </div>
    </MessagePage>
  );
}
