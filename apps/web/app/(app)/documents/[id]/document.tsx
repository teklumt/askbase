"use client";

import { useEffect, useState } from "react";
import { Passage } from "@/components/passage";
import { api, message } from "@/lib/api";
import { day } from "@/lib/format";
import type { DocumentDetail } from "@/lib/types";

export function DocumentView({ id, quote }: { id: string; quote?: string }) {
  const [document_, setDocument] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<DocumentDetail>(`/documents/${id}`)
      .then(setDocument)
      .catch((problem) => setError(message(problem)));
  }, [id]);

  // The sections arrive after the page, so the browser can't jump to the #section by itself.
  useEffect(() => {
    if (!document_) return;
    const target = document.getElementById(window.location.hash.slice(1));
    (target?.querySelector("mark") ?? target)?.scrollIntoView({ block: "center" });
  }, [document_]);

  if (error) {
    return (
      <main className="mx-auto w-full max-w-3xl px-4 py-10">
        <p role="alert" className="text-lg font-semibold text-bad">
          {error}
        </p>
      </main>
    );
  }
  if (!document_) return <main className="px-4 py-10 text-center text-muted">Opening…</main>;
  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
      <article className="sheet px-5 py-7 sm:px-12 sm:py-12">
        <h1>{document_.title}</h1>
        <p className="mt-2 text-muted [overflow-wrap:anywhere]">
          {document_.source_key}, updated {day(document_.updated_at)}
        </p>
        {document_.chunks.map((chunk) => (
          <section key={chunk.id} id={chunk.id} className="mt-8">
            {chunk.heading && <h2 className="mb-2 text-xl">{chunk.heading}</h2>}
            {chunk.flagged && (
              <p className="mb-3 font-semibold text-bad">
                Part of this section tries to give the assistant instructions, so that part is left
                out of answers.
              </p>
            )}
            <div className="font-source text-[1.05rem] leading-relaxed">
              <Passage text={chunk.content} quote={quote} />
            </div>
          </section>
        ))}
      </article>
    </main>
  );
}
