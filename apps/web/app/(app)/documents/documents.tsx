"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, message, postJson } from "@/lib/api";
import { count, day } from "@/lib/format";
import type { DocumentRow } from "@/lib/types";

const STATUS = {
  queued: "Waiting",
  processing: "Reading",
  ready: "Ready",
  failed: "Failed",
} as const;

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

  const upload = (path: string, input: HTMLInputElement, done: (result: unknown) => string) => {
    const file = input.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.set("file", file);
    input.value = "";
    void run(async () => done(await api(path, { method: "POST", body: form })));
  };

  return (
    <main className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6">
      <h1>Documents</h1>
      <p className="mt-2 max-w-2xl text-lg text-muted">
        Answers come from these documents and the product catalog, and from nothing else.
      </p>

      {isOwner && (
        <section aria-label="Add a document" className="sheet mt-7 grid gap-5 p-5 md:grid-cols-2">
          <label className="block">
            <span className="mb-1 block font-semibold">Upload a PDF, Markdown or text file</span>
            <input
              type="file"
              accept=".pdf,.md,.markdown,.txt"
              disabled={busy}
              className="w-full file:mr-3 file:min-h-11 file:rounded-md file:border file:border-solid file:border-line file:bg-paper file:px-4 file:font-semibold"
              onChange={(event) =>
                upload("/documents/upload", event.target, () => "Uploaded. Reading it now.")
              }
            />
          </label>
          <form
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
            <label className="mb-1 block font-semibold" htmlFor="url">
              Add a web page
            </label>
            <div className="flex gap-2">
              <input
                id="url"
                name="url"
                type="url"
                required
                className="field"
                placeholder="https://"
              />
              <button className="button-quiet shrink-0" disabled={busy}>
                Add page
              </button>
            </div>
          </form>
          <p className="text-muted md:col-span-2">
            Uploading a file with the same name again replaces the old version.
          </p>
        </section>
      )}
      <p role="status" className="mt-3 min-h-6 font-semibold text-good">
        {notice}
      </p>
      <p role="alert" className="font-semibold text-bad">
        {error}
      </p>

      {documents?.length === 0 && (
        <p className="mt-6 text-lg">
          No documents yet. {isOwner ? "Add the first one above." : "Ask an owner to add some."}
        </p>
      )}
      {documents && documents.length > 0 && (
        <table className="table mt-4 w-full">
          <thead>
            <tr>
              <th>Title</th>
              <th>Status</th>
              <th className="hidden sm:table-cell">Sections</th>
              <th className="hidden sm:table-cell">Updated</th>
              {isOwner && (
                <th>
                  <span className="sr-only">Delete</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {documents.map((row) => (
              <tr key={row.id}>
                <td className="max-w-0 w-1/2 [overflow-wrap:anywhere]">
                  <Link className="font-semibold hover:text-pen" href={`/documents/${row.id}`}>
                    {row.title}
                  </Link>
                  {row.flagged && (
                    <p className="text-sm text-bad">
                      Has text that tries to give the assistant instructions. That part is left out
                      of answers.
                    </p>
                  )}
                  {row.error && <p className="text-sm text-bad">{row.error}</p>}
                </td>
                <td>{STATUS[row.status]}</td>
                <td className="hidden tabular-nums sm:table-cell">{row.chunk_count}</td>
                <td className="hidden sm:table-cell">{day(row.updated_at)}</td>
                {isOwner && (
                  <td className="text-right">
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
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <section className="mt-14">
        <h2 className="text-2xl">Product catalog</h2>
        {isOwner && (
          <label className="sheet mt-4 block p-5">
            <span className="mb-1 block font-semibold">
              Replace the catalog with a CSV file (sku, name, category, brand, description, specs, price, stock)
            </span>
            <input
              type="file"
              accept=".csv"
              disabled={busy}
              className="w-full file:mr-3 file:min-h-11 file:rounded-md file:border file:border-solid file:border-line file:bg-paper file:px-4 file:font-semibold"
              onChange={(event) =>
                upload(
                  "/catalog/import",
                  event.target,
                  (result) =>
                    `Catalog replaced with ${count((result as { products: number }).products)} products.`,
                )
              }
            />
          </label>
        )}
        {catalog.length > 0 && (
          <table className="table mt-4 w-full">
            <thead>
              <tr>
                <th>Category</th>
                <th>Products</th>
                <th>In stock</th>
                <th>Prices</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {catalog.map((row) => (
                <tr key={row.category}>
                  <td className="font-semibold">{row.category.replaceAll("_", " ")}</td>
                  <td>{row.products}</td>
                  <td>{row.in_stock}</td>
                  <td>
                    ${Math.round(row.min_price)} to ${Math.round(row.max_price)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}

/** Asks once more in place, because a delete can't be undone. */
function DeleteButton(props: { name: string; disabled: boolean; onDelete: () => void }) {
  const [asking, setAsking] = useState(false);
  return asking ? (
    <button
      autoFocus
      className="font-semibold text-bad"
      disabled={props.disabled}
      onBlur={() => setAsking(false)}
      onClick={props.onDelete}
    >
      Confirm delete
    </button>
  ) : (
    <button
      className="text-muted hover:text-bad"
      aria-label={`Delete ${props.name}`}
      onClick={() => setAsking(true)}
    >
      Delete
    </button>
  );
}
