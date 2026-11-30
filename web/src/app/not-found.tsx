import type { Metadata } from "next";
import Link from "next/link";

import { MessagePage, primaryLink, textLink } from "@/components/message-page";

export const metadata: Metadata = { title: "Page not found · Codebase Q&A" };

export default function NotFound() {
  return (
    <MessagePage title="Page not found">
      <p className="leading-7">There is nothing at this address. It may have been moved or deleted.</p>
      <div className="flex flex-wrap items-center gap-3">
        <Link href="/dashboard" className={primaryLink}>
          Your repositories
        </Link>
        <Link href="/" className={textLink}>
          Home
        </Link>
      </div>
    </MessagePage>
  );
}
