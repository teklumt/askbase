"use client";

import {
  CircleAlert,
  CircleCheck,
  FileText,
  Globe,
  LoaderCircle,
  Search,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, message, postJson } from "@/lib/api";
import { count, day } from "@/lib/format";
import type { DocumentRow } from "@/lib/types";

type Category = {
  category: string;
  products: number;
  in_stock: number;
  min_price: number;
  max_price: number;
};

export function Documents({ isOwner }: { isOwner: boolean }) {
  const [documents, setDocuments] = useState<DocumentRow[] | null>(null);
  const [catalog, setCatalog] = useState<Category[]>([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [rows, categories] = await Promise.all([
        api<DocumentRow[]>("/documents"),
        api<Category[]>("/catalog"),
      ]);
      setDocuments(rows);
      setCatalog(categories);
    } catch (problem) {
      setError(message(problem));
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch
    void load();
  }, [load]);

  // While the worker has something to do, keep the status column up to date.
  const working = documents?.some((row) => row.status === "queued" || row.status === "processing");
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => void load(), 1500);
    return () => clearInterval(timer);
  }, [working, load]);

  async function run(work: () => Promise<string>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setNotice(await work());
      await load();
    } catch (problem) {
      setError(message(problem));
    }
    setBusy(false);
  }

  const send = async <T,>(path: string, file: File) => {
    const form = new FormData();
    form.set("file", file);
    return api<T>(path, { method: "POST", body: form });
  };

  const sections = documents?.reduce((sum, row) => sum + row.chunk_count, 0) ?? 0;
  const products = catalog.reduce((sum, row) => sum + row.products, 0);
  const visible = documents?.filter((row) =>
    row.title.toLowerCase().includes(filter.trim().toLowerCase()),
  );

  return (
    <main className="mx-auto w-full max-w-6xl px-5 py-8 sm:px-8 lg:py-11">
      <h1>Documents</h1>
      <p className="mt-3 max-w-2xl text-lg text-muted">
        Answers come from these documents, the product catalog and orders, and from nothing else.
        {documents && documents.length > 0 && (
          <>
            {" "}
            Right now that is {count(documents.length)} documents in {count(sections)} sections, and{" "}
            {count(products)} products.
          </>
        )}
      </p>

      {isOwner && (
        <section aria-label="Add a document" className="mt-8 grid gap-4 md:grid-cols-[3fr_2fr]">
          <DropZone
            label="Upload a PDF, Markdown or text file"
            note="The same file name again replaces the old version."
            accept=".pdf,.md,.markdown,.txt"
            disabled={busy}
            onFile={(file) =>
              void run(async () => {
                await send("/documents/upload", file);
                return "Uploaded. Reading it now.";
              })
            }
          />
          <form
            className="tile pen-lilac flex flex-col justify-center p-6"
            onSubmit={(event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const url = new FormData(form).get("url");
              void run(async () => {
                await postJson("/documents/url", { url });
                form.reset();
                return "Added. Reading the page now.";
              });
            }}
          >
            <label className="mb-2 block font-semibold" htmlFor="url">
              Add a web page
            </label>
            <div className="flex gap-2">
              <input
                id="url"
                name="url"
                type="url"
                required
                className="field border-transparent"
                placeholder="https://"
              />
              <button className="button-quiet shrink-0" disabled={busy}>
                Add page
              </button>
            </div>
          </form>
        </section>
      )}
      <p role="status" className="mt-4 font-semibold text-good empty:hidden">
        {notice}
      </p>
      <p role="alert" className="mt-4 font-semibold text-bad empty:hidden">
        {error}
      </p>

      {documents?.length === 0 && (
        <p className="mt-8 text-lg">
          No documents yet. {isOwner ? "Add the first one above." : "Ask an owner to add some."}
        </p>
      )}
      {visible && documents && documents.length > 0 && (
        <section className="sheet mt-8">
          <div className="flex items-center gap-3 border-b border-line px-5 sm:px-6">
            <Search size={18} className="shrink-0 text-muted" aria-hidden />
            <input
              type="search"
              aria-label="Find a document"
              placeholder="Find a document"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              className="min-h-14 w-full bg-transparent outline-none placeholder:text-muted"
            />
          </div>
          <ul className="divide-y divide-line">
            {visible.map((row) => (
              <li
                key={row.id}
                data-document={row.title}
                className="flex items-start gap-2 px-5 py-3.5 sm:gap-4 transition-colors hover:bg-raised sm:items-center sm:px-6"
              >
                <span className="hidden size-11 shrink-0 items-center justify-center rounded-full bg-(--sage) text-(--pen-ink) sm:flex">
                  {row.source_type === "url" ? (
                    <Globe size={19} aria-hidden />
                  ) : (
                    <FileText size={19} aria-hidden />
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <Link
                    className="font-semibold [overflow-wrap:anywhere] hover:text-action"
                    href={`/documents/${row.id}`}
                  >
                    {row.title}
                  </Link>
                  <p className="text-sm text-muted">
                    {row.source_type === "pdf" ? "PDF, " : row.source_type === "url" ? "Web page, " : ""}
                    {row.chunk_count} {row.chunk_count === 1 ? "section" : "sections"}, updated{" "}
                    {day(row.updated_at)}
                  </p>
                  {row.flagged && (
                    <p className="mt-1 flex items-start gap-1.5 text-sm text-bad">
                      <ShieldAlert size={16} className="mt-0.5 shrink-0" aria-hidden />
                      Has text that tries to give the assistant instructions. That part is left out
                      of answers.
                    </p>
                  )}
                  {row.error && <p className="mt-1 text-sm text-bad">{row.error}</p>}
                </div>
                <Status status={row.status} />
                {isOwner && (
                  <DeleteButton
                    disabled={busy}
                    name={row.title}
                    onDelete={() =>
                      void run(async () => {
                        await api(`/documents/${row.id}`, { method: "DELETE" });
                        return `Deleted ${row.title}.`;
                      })
                    }
                  />
                )}
              </li>
            ))}
            {visible.length === 0 && (
              <li className="px-6 py-8 text-center text-muted">No document has that in its title.</li>
            )}
          </ul>
        </section>
      )}

      {(catalog.length > 0 || isOwner) && (
        <section className="mt-16">
          <h2 className="text-3xl">Product catalog</h2>
          {isOwner && (
            <div className="mt-4">
              <DropZone
                label="Replace the catalog with a CSV file"
                note="Columns: sku, name, category, brand, description, specs, price, stock"
                accept=".csv"
                disabled={busy}
                onFile={(file) =>
                  void run(async () => {
                    const result = await send<{ products: number }>("/catalog/import", file);
                    return `Catalog replaced with ${count(result.products)} products.`;
                  })
                }
              />
            </div>
          )}
          <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {catalog.map((row) => (
              <li key={row.category} className="sheet p-5">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-semibold first-letter:uppercase">
                    {row.category.replaceAll("_", " ")}
                  </span>
                  <span className="text-muted">
                    ${Math.round(row.min_price)} to ${Math.round(row.max_price)}
                  </span>
                </div>
                <div className="mt-3 h-3 overflow-hidden rounded-full bg-soft" aria-hidden>
                  <div
                    className="h-full rounded-full bg-series-1"
                    style={{ width: `${(row.in_stock / Math.max(1, row.products)) * 100}%` }}
                  />
                </div>
                <p className="mt-1.5 text-sm text-muted">
                  {row.in_stock} of {row.products} in stock
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

function Status({ status }: { status: DocumentRow["status"] }) {
  const look = "flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-sm font-semibold";
  if (status === "ready") {
    return (
      <span className={`${look} text-good`}>
        <CircleCheck size={16} aria-hidden />
        <span className="max-sm:sr-only">Ready</span>
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className={`${look} bg-bad-soft`}>
        <CircleAlert size={16} aria-hidden />
        Failed
      </span>
    );
  }
  return (
    <span className={`${look} bg-wait-soft`}>
      <LoaderCircle size={16} className="motion-safe:animate-spin" aria-hidden />
      {status === "queued" ? "Waiting" : "Reading"}
    </span>
  );
}

type DropZoneProps = {
  label: string;
  note: string;
  accept: string;
  disabled: boolean;
  onFile: (file: File) => void;
};

function DropZone({ label, note, accept, disabled, onFile }: DropZoneProps) {
  const [over, setOver] = useState(false);
  return (
    <label
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        const file = event.dataTransfer.files[0];
        if (file && !disabled) onFile(file);
      }}
      className={`flex cursor-pointer items-center gap-4 rounded-3xl border-2 border-dashed p-6 transition-colors focus-within:border-action hover:border-action ${over ? "border-action bg-soft" : "border-action/45 bg-paper"}`}
    >
      <span className="flex size-14 shrink-0 items-center justify-center rounded-full bg-action text-on-action">
        <Upload size={21} aria-hidden />
      </span>
      <span>
        <span className="block font-semibold">{label}</span>
        <span className="block text-muted">{note}</span>
      </span>
      <input
        type="file"
        aria-label={label}
        accept={accept}
        disabled={disabled}
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) onFile(file);
        }}
      />
    </label>
  );
}

/** Asks once more in place, because a delete can't be undone. */
function DeleteButton(props: { name: string; disabled: boolean; onDelete: () => void }) {
  const [asking, setAsking] = useState(false);
  return asking ? (
    <button
      autoFocus
      className="min-h-11 shrink-0 rounded-full bg-bad-soft px-4 font-semibold"
      disabled={props.disabled}
      onBlur={() => setAsking(false)}
      onClick={props.onDelete}
    >
      Confirm delete
    </button>
  ) : (
    <button
      className="icon-button hover:bg-bad-soft"
      aria-label={`Delete ${props.name}`}
      onClick={() => setAsking(true)}
    >
      <Trash2 size={18} aria-hidden />
    </button>
  );
}
