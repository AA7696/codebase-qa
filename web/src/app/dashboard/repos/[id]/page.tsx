import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AppHeader } from "@/components/app-header";
import { Chat } from "@/components/chat/chat";
import { getCurrentUser } from "@/lib/server/session";

export const metadata: Metadata = { title: "Chat · Codebase Q&A" };

/** Session check and the id from the URL, both read at request time inside Suspense. */
async function SignedInChat({ params }: { params: Promise<{ id: string }> }) {
  await getCurrentUser();
  const { id } = await params;
  const repoId = Number(id);
  if (!Number.isInteger(repoId) || repoId < 1) notFound();
  return <Chat repoId={repoId} />;
}

export default function ChatPage({ params }: PageProps<"/dashboard/repos/[id]">) {
  return (
    <>
      <AppHeader />
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 focus:outline-none">
        <Suspense fallback={<p className="text-sm">Loading…</p>}>
          <SignedInChat params={params} />
        </Suspense>
      </main>
    </>
  );
}
