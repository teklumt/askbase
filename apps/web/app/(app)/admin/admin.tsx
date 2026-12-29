"use client";

import { Check, Copy, KeyRound, Ticket, Users, type LucideIcon } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, message, postJson } from "@/lib/api";
import { day } from "@/lib/format";

type Member = { id: string; name: string; email: string; role: string };
type ApiKey = {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
};
type TicketRow = {
  number: number;
  summary: string;
  priority: string;
  status: string;
  created_at: string;
  created_by: string;
};

type Tab = "tickets" | "keys" | "members";
const TABS: [Tab, string, LucideIcon][] = [
  ["tickets", "Tickets", Ticket],
  ["keys", "API keys", KeyRound],
  ["members", "Members", Users],
];

const mcpConfig = (apiUrl: string, key: string) =>
  JSON.stringify(
    {
      mcpServers: {
        askbase: {
          command: "node",
          args: ["/path/to/askbase/packages/mcp/dist/index.js"],
          env: { ASKBASE_API_URL: apiUrl, ASKBASE_API_KEY: key },
        },
      },
    },
    null,
    2,
  );

export function Admin({ apiUrl }: { apiUrl: string }) {
  const [tab, setTab] = useState<Tab>("tickets");
  const [members, setMembers] = useState<Member[]>([]);
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [tickets, setTickets] = useState<TicketRow[]>([]);
  const [newKey, setNewKey] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [people, apiKeys, open] = await Promise.all([
        api<Member[]>("/members"),
        api<ApiKey[]>("/api-keys"),
        api<TicketRow[]>("/tickets"),
      ]);
      setMembers(people);
      setKeys(apiKeys);
      setTickets(open);
    } catch (problem) {
      setError(message(problem));
    }
  }, []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch
    void load();
  }, [load]);

  async function run(work: () => Promise<void>) {
    setError("");
    try {
      await work();
      await load();
    } catch (problem) {
      setError(message(problem));
    }
  }

  const submit =
    (work: (values: Record<string, FormDataEntryValue>) => Promise<void>) =>
    (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const form = event.currentTarget;
      void run(async () => {
        await work(Object.fromEntries(new FormData(form)));
        form.reset();
      });
    };

  const amounts = { tickets: tickets.length, keys: keys.length, members: members.length };
  return (
    <main className="mx-auto w-full max-w-5xl px-5 py-8 sm:px-8 lg:py-11">
      <h1>Admin</h1>
      <div role="tablist" aria-label="Admin" className="mt-6 inline-flex max-w-full gap-1 rounded-full bg-line/70 p-1">
        {TABS.map(([id, label, Icon]) => (
          <button
            key={id}
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            aria-controls="panel"
            onClick={() => setTab(id)}
            className="flex min-h-11 items-center gap-2 whitespace-nowrap rounded-full px-3 font-semibold text-muted transition-colors hover:text-ink aria-selected:bg-chosen aria-selected:text-ink aria-selected:shadow-sheet sm:px-4"
          >
            <Icon size={18} className="max-sm:hidden" aria-hidden />
            {label}
            <span className="rounded-full bg-soft px-2 text-sm text-ink max-sm:hidden">
              {amounts[id]}
            </span>
          </button>
        ))}
      </div>
      <p role="alert" className="mt-4 font-semibold text-bad empty:hidden">
        {error}
      </p>
      <div role="tabpanel" id="panel" aria-labelledby={`tab-${tab}`} className="mt-7">
        {tab === "tickets" && <Tickets tickets={tickets} />}

        {tab === "keys" && (
          <div className="grid gap-8 lg:grid-cols-2">
            <section>
              <p className="text-muted">
                A key lets the MCP server or your own scripts search documents, products and orders.
                It can&apos;t change anything.
              </p>
              <form
                className="mt-5 flex gap-2"
                onSubmit={submit(async (values) => {
                  setNewKey((await postJson<{ key: string }>("/api-keys", values)).key);
                })}
              >
                <input
                  name="name"
                  required
                  maxLength={60}
                  aria-label="Key name"
                  placeholder="Name, such as Claude Desktop"
                  className="field"
                />
                <button className="button shrink-0">Create key</button>
              </form>
              {newKey && (
                <div role="status" className="mt-5 rounded-3xl bg-wait-soft p-5">
                  <p className="font-semibold">Copy this key now. It won&apos;t be shown again.</p>
                  <div className="mt-2 flex items-center gap-2">
                    <code className="min-w-0 flex-1 break-all">{newKey}</code>
                    <CopyButton text={newKey} label="Copy key" />
                  </div>
                </div>
              )}
              {keys.length > 0 && (
                <ul className="sheet mt-6 divide-y divide-line">
                  {keys.map((key) => (
                    <li key={key.id} className="flex items-center gap-4 px-5 py-3.5">
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-semibold">{key.name}</p>
                        <p className="text-sm text-muted">
                          {key.prefix}…,{" "}
                          {key.last_used_at ? `last used ${day(key.last_used_at)}` : "never used"}
                        </p>
                      </div>
                      <button
                        className="min-h-11 rounded-full px-4 font-semibold text-bad hover:bg-bad-soft"
                        aria-label={`Revoke ${key.name}`}
                        onClick={() =>
                          void run(() => api(`/api-keys/${key.id}`, { method: "DELETE" }))
                        }
                      >
                        Revoke
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="on-lamp self-start rounded-3xl bg-lamp p-6 text-lamp-ink sm:p-6">
              <div className="flex items-start justify-between gap-3">
                <h2>Connect Claude Desktop or Cursor</h2>
                <CopyButton text={mcpConfig(apiUrl, newKey || "ask_...")} label="Copy settings" />
              </div>
              <p className="mt-1.5 text-lamp-muted">
                Add this to the app&apos;s MCP settings.
                {newKey ? " It has your new key in it." : " Create a key to have it filled in."}
              </p>
              <pre className="mt-4 overflow-x-auto text-sm leading-relaxed">
                {mcpConfig(apiUrl, newKey || "ask_...")}
              </pre>
            </section>
          </div>
        )}

        {tab === "members" && (
          <div className="grid gap-8 lg:grid-cols-[3fr_2fr]">
            <ul className="sheet self-start divide-y divide-line">
              {members.map((member) => (
                <li key={member.id} className="flex items-center gap-4 px-5 py-3.5">
                  <span
                    aria-hidden
                    className="flex size-11 shrink-0 items-center justify-center rounded-full bg-(--peach) font-display text-lg font-bold text-(--pen-ink)"
                  >
                    {member.name.slice(0, 1).toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{member.name}</p>
                    <p className="truncate text-sm text-muted">{member.email}</p>
                  </div>
                  <span className="text-muted">{member.role === "owner" ? "Owner" : "Member"}</span>
                </li>
              ))}
            </ul>
            <form
              className="sheet space-y-4 p-6 sm:p-7"
              onSubmit={submit(async (values) => {
                await postJson("/members", values);
              })}
            >
              <h2>Add a member</h2>
              <label className="block">
                <span className="mb-1 block font-semibold">Name</span>
                <input name="name" required maxLength={80} className="field" />
              </label>
              <label className="block">
                <span className="mb-1 block font-semibold">Email</span>
                <input name="email" type="email" required className="field" />
              </label>
              <label className="block">
                <span className="mb-1 block font-semibold">First password</span>
                <input
                  name="password"
                  type="password"
                  minLength={10}
                  required
                  autoComplete="new-password"
                  className="field"
                />
              </label>
              <label className="block">
                <span className="mb-1 block font-semibold">Role</span>
                <select name="role" className="field">
                  <option value="member">Member: ask questions</option>
                  <option value="owner">Owner: also manage everything</option>
                </select>
              </label>
              <button className="button w-full">Add member</button>
            </form>
          </div>
        )}
      </div>
    </main>
  );
}

function Tickets({ tickets }: { tickets: TicketRow[] }) {
  if (tickets.length === 0) {
    return (
      <p className="text-lg text-muted">
        No tickets yet. They appear here when someone confirms one in a conversation.
      </p>
    );
  }
  return (
    <ul className="sheet divide-y divide-line">
      {tickets.map((ticket) => (
        <li key={ticket.number} className="flex flex-wrap gap-x-4 gap-y-2 px-5 py-4 sm:flex-nowrap sm:px-6">
          <span className="wide flex size-11 shrink-0 items-center justify-center rounded-full bg-(--pink) text-lg text-(--pen-ink)">{ticket.number}</span>
          <div className="min-w-0 flex-1 max-sm:basis-[calc(100%-4rem)]">
            <p className="font-semibold [overflow-wrap:anywhere]">{ticket.summary}</p>
            <p className="mt-0.5 text-sm text-muted">
              {ticket.created_by}, {day(ticket.created_at)}
            </p>
          </div>
          <span
            className={`self-start rounded-full px-3 max-sm:ml-15 py-1 text-sm font-semibold ${ticket.priority === "high" ? "bg-bad-soft" : "bg-soft"}`}
          >
            {ticket.priority === "high" ? "High" : ticket.priority === "low" ? "Low" : "Normal"}{" "}
            priority
          </span>
        </li>
      ))}
    </ul>
  );
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const Icon = copied ? Check : Copy;
  return (
    <button
      aria-label={label}
      title={label}
      className="inline-flex size-11 shrink-0 items-center justify-center rounded-full opacity-80 hover:opacity-100"
      onClick={() =>
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        })
      }
    >
      <Icon size={18} aria-hidden />
    </button>
  );
}
