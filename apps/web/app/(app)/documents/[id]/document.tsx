"use client";

import { ArrowLeft, ShieldAlert } from "lucide-react";
import Link from "next/link";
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
      <main className="mx-auto w-full max-w-3xl px-5 py-10">
        <p role="alert" className="text-lg font-semibold text-bad">
          {error}
        </p>
      </main>
    );
  }
  if (!document_) return <main className="px-4 py-10 text-center text-muted">Opening…</main>;
  const headed = document_.chunks.filter((chunk) => chunk.heading);
  return (
    <main className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-6 sm:px-8 lg:py-10 xl:grid-cols-[minmax(0,1fr)_15rem]">
      <div>
        <Link href="/documents" className="mb-4 inline-flex min-h-11 items-center gap-2 text-muted hover:text-ink">
          <ArrowLeft size={18} aria-hidden />
          All documents
        </Link>
        <article className="sheet px-6 py-8 sm:px-14 sm:py-14">
          <h1>{document_.title}</h1>
          <p className="mt-3 text-muted [overflow-wrap:anywhere]">
            {document_.source_key}, updated {day(document_.updated_at)}
          </p>
          {document_.chunks.map((chunk) => (
            <section key={chunk.id} id={chunk.id} className="mt-9 scroll-mt-8">
              {chunk.heading && <h2 className="mb-2.5">{chunk.heading}</h2>}
              {chunk.flagged && (
                <p className="mb-3 flex items-start gap-2 rounded-2xl bg-bad-soft p-3">
                  <ShieldAlert size={19} className="mt-0.5 shrink-0" aria-hidden />
                  Part of this section tries to give the assistant instructions, so that part is
                  left out of answers.
                </p>
              )}
              <div className="max-w-[68ch] font-source text-[1.09rem] leading-[1.7]">
                <Passage text={chunk.content} quote={quote} />
              </div>
            </section>
          ))}
        </article>
      </div>
      {headed.length > 1 && (
        <nav aria-label="Sections" className="sticky top-10 hidden self-start pt-15 xl:block">
          <ul className="border-l-2 border-line">
            {headed.map((chunk) => (
              <li key={chunk.id}>
                <a
                  href={`#${chunk.id}`}
                  className="-ml-0.5 block border-l-2 border-transparent py-1.5 pl-4 text-muted hover:border-action hover:text-ink"
                >
                  {chunk.heading}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </main>
  );
}
