"use client";

import { ExternalLink, FileText, Package, Truck, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Passage } from "@/components/passage";
import { api } from "@/lib/api";
import type { Citation, DocumentDetail } from "@/lib/types";

type Props = { citation: Citation | null; open: boolean; onClose: () => void };

/**
 * The document behind a citation, opened at the quoted words. It sits beside the answer on a
 * wide screen and slides over it on a phone.
 */
export function Evidence({ citation, open, onClose }: Props) {
  const [loaded, setLoaded] = useState<DocumentDetail | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const documentId = citation?.document_id;

  useEffect(() => {
    if (!documentId) return;
    let current = true;
    api<DocumentDetail>(`/documents/${documentId}`)
      .then((found) => current && setLoaded(found))
      // The document may be gone since. The quote itself is still shown.
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [documentId]);

  const source = loaded?.id === documentId ? loaded : null;
  const found = source?.chunks.some((chunk) => chunk.id === citation?.chunk_id) ?? false;

  // Scrolls only the sheet. scrollIntoView would also move the conversation.
  useEffect(() => {
    const box = scroller.current;
    const mark = box?.querySelector("mark");
    if (!box || !mark) return;
    const offset = mark.getBoundingClientRect().top - box.getBoundingClientRect().top;
    box.scrollTop += offset - box.clientHeight / 3;
  }, [citation, source, open]);

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open, onClose]);

  if (!citation) {
    return (
      <aside className="hidden items-center justify-center p-10 lg:flex">
        <p className="max-w-[30ch] rounded-3xl border-2 border-dashed border-field/50 p-8 text-center text-muted">
          The source opens here, at the words the answer is based on.
        </p>
      </aside>
    );
  }
  const Icon = { document: FileText, product: Package, order: Truck }[citation.kind];
  const origin = {
    document: "From your documents",
    product: "From the product catalog",
    order: "From the order system",
  }[citation.kind];

  return (
    <>
      {open && (
        <div className="fixed inset-0 z-20 bg-black/45 lg:hidden" onClick={onClose} aria-hidden />
      )}
      <aside
        id="source"
        aria-label="Source"
        className={`${open ? "sheet-in flex" : "hidden"} fixed inset-x-0 bottom-0 z-30 max-h-[80dvh] flex-col overflow-hidden rounded-t-[2rem] bg-paper shadow-sheet lg:static lg:z-0 lg:my-5 lg:mr-5 lg:flex lg:max-h-none lg:min-h-0 lg:animate-none lg:rounded-3xl ${citation.kind === "document" ? "" : "lg:self-start"}`}
      >
        <div className="flex items-center gap-3 border-b border-line py-2.5 pl-5 pr-2.5">
          <Icon size={19} className="shrink-0 text-action" aria-hidden />
          <p className="min-w-0 flex-1 truncate font-semibold">{origin}</p>
          {documentId && (
            <Link
              className="icon-button"
              aria-label="Read the whole document"
              title="Read the whole document"
              href={`/documents/${documentId}?quote=${encodeURIComponent(citation.quote)}#${citation.chunk_id}`}
            >
              <ExternalLink size={18} aria-hidden />
            </Link>
          )}
          <button className="icon-button lg:hidden" aria-label="Close" onClick={onClose}>
            <X size={20} aria-hidden />
          </button>
        </div>
        <div
          ref={scroller}
          key={`${citation.number} ${citation.quote}`}
          className="min-h-0 overflow-y-auto px-6 py-7 lg:px-10 lg:py-9"
        >
          <h2 className="text-2xl">{source?.title ?? citation.title}</h2>
          {found ? (
            source!.chunks.map((chunk) => (
              <section key={chunk.id} className="mt-6">
                {chunk.heading && <h3 className="mb-1.5 font-semibold">{chunk.heading}</h3>}
                <div className="font-source text-[1.03rem] leading-relaxed">
                  <Passage
                    text={chunk.content}
                    quote={chunk.id === citation.chunk_id ? citation.quote : undefined}
                  />
                </div>
              </section>
            ))
          ) : (
            <div className="mt-5 font-source text-[1.03rem] leading-relaxed">
              <Passage text={citation.quote} quote={citation.quote} />
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
