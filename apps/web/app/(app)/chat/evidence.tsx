"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Passage } from "@/components/passage";
import { api } from "@/lib/api";
import type { Citation, DocumentDetail } from "@/lib/types";

type Section = { chunkId: string; heading: string; content: string };

/**
 * The passage behind a citation, with the quoted words marked. It sits beside the answer on a
 * wide screen and slides over it on a phone.
 */
export function Evidence({
  citation,
  open,
  onClose,
}: {
  citation: Citation | null;
  open: boolean;
  onClose: () => void;
}) {
  const [section, setSection] = useState<Section | null>(null);
  const documentId = citation?.document_id;
  const chunkId = citation?.chunk_id;

  useEffect(() => {
    if (!documentId || !chunkId) return;
    let current = true;
    api<DocumentDetail>(`/documents/${documentId}`)
      .then((document) => {
        const chunk = document.chunks.find((item) => item.id === chunkId);
        if (current && chunk) setSection({ chunkId, ...chunk });
      })
      // The document may be gone since. The quote itself is still shown.
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [documentId, chunkId]);

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open, onClose]);

  if (!citation) return <aside className="hidden lg:block" />;
  const loaded = section?.chunkId === chunkId ? section : null;
  return (
    <aside
      aria-label="Source"
      className={`${open ? "block" : "hidden"} fixed inset-x-0 bottom-0 z-10 max-h-[75dvh] overflow-y-auto border-t-3 border-ink bg-paper p-5 lg:sticky lg:top-0 lg:z-0 lg:block lg:max-h-dvh lg:self-start lg:border-0 lg:bg-transparent lg:px-6 lg:py-8`}
    >
      <div className="lg:rounded-sm lg:border lg:border-line lg:bg-paper lg:p-6" key={`${citation.number}-${citation.quote}`}>
        <div className="flex items-start justify-between gap-4">
          <h2>{citation.title}</h2>
          <button className="link shrink-0 lg:hidden" onClick={onClose}>
            Close
          </button>
        </div>
        <div className="mt-4 font-source leading-relaxed">
          {loaded ? (
            <Passage text={loaded.content} quote={citation.quote} />
          ) : (
            <Passage text={citation.quote} quote={citation.quote} />
          )}
        </div>
        {documentId && (
          <Link
            className="link mt-5 inline-block"
            href={`/documents/${documentId}?quote=${encodeURIComponent(citation.quote)}#${chunkId}`}
          >
            Read the whole document
          </Link>
        )}
        {!documentId && (
          <p className="mt-5 text-muted">
            {citation.kind === "order" ? "From the order system." : "From the product catalog."}
          </p>
        )}
      </div>
    </aside>
  );
}
