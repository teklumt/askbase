"use client";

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

export function Admin() {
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

  return (
    <main className="mx-auto w-full max-w-5xl space-y-14 px-4 py-8 sm:px-6">
      <div>
        <h1>Admin</h1>
        <p role="alert" className="mt-2 font-semibold text-bad">
          {error}
        </p>
      </div>

      <section>
        <h2 className="text-2xl">Tickets</h2>
        {tickets.length === 0 ? (
          <p className="mt-3 text-muted">
            No tickets yet. They appear here when someone confirms one in a conversation.
          </p>
        ) : (
          <table className="table mt-3 w-full">
            <thead>
              <tr>
                <th>No.</th>
                <th>Summary</th>
                <th>Priority</th>
                <th className="hidden sm:table-cell">From</th>
                <th className="hidden sm:table-cell">Created</th>
              </tr>
            </thead>
            <tbody>
              {tickets.map((ticket) => (
                <tr key={ticket.number}>
                  <td className="font-semibold">{ticket.number}</td>
                  <td>{ticket.summary}</td>
                  <td>{ticket.priority}</td>
                  <td className="hidden sm:table-cell">{ticket.created_by}</td>
                  <td className="hidden sm:table-cell">{day(ticket.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section>
        <h2 className="text-2xl">API keys</h2>
        <p className="mt-2 max-w-2xl text-muted">
          A key lets the MCP server or your own scripts search documents, products and orders. It
          can&apos;t change anything.
        </p>
        <form
          className="mt-4 flex max-w-lg gap-2"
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
          <button className="button-quiet shrink-0">Create key</button>
        </form>
        {newKey && (
          <div role="status" className="sheet mt-4 p-4">
            <p className="font-semibold">Copy this key now. It won&apos;t be shown again.</p>
            <code className="mt-2 block break-all">{newKey}</code>
          </div>
        )}
        {keys.length > 0 && (
          <table className="table mt-4 w-full">
            <thead>
              <tr>
                <th>Name</th>
                <th>Starts with</th>
                <th>Last used</th>
                <th>
                  <span className="sr-only">Revoke</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {keys.map((key) => (
                <tr key={key.id}>
                  <td className="font-semibold">{key.name}</td>
                  <td>{key.prefix}</td>
                  <td>{key.last_used_at ? day(key.last_used_at) : "Never"}</td>
                  <td className="text-right">
                    <button
                      className="text-muted hover:text-bad"
                      aria-label={`Revoke ${key.name}`}
                      onClick={() =>
                        void run(() => api(`/api-keys/${key.id}`, { method: "DELETE" }))
                      }
                    >
                      Revoke
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section>
        <h2 className="text-2xl">Members</h2>
        <table className="table mt-3 w-full">
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
            </tr>
          </thead>
          <tbody>
            {members.map((member) => (
              <tr key={member.id}>
                <td className="font-semibold">{member.name}</td>
                <td className="[overflow-wrap:anywhere]">{member.email}</td>
                <td>{member.role === "owner" ? "Owner" : "Member"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <form
          className="sheet mt-5 grid gap-4 p-5 sm:grid-cols-2"
          onSubmit={submit(async (values) => {
            await postJson("/members", values);
          })}
        >
          <h3 className="font-bold sm:col-span-2">Add a member</h3>
          <label>
            <span className="mb-1 block font-semibold">Name</span>
            <input name="name" required maxLength={80} className="field" />
          </label>
          <label>
            <span className="mb-1 block font-semibold">Email</span>
            <input name="email" type="email" required className="field" />
          </label>
          <label>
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
          <label>
            <span className="mb-1 block font-semibold">Role</span>
            <select name="role" className="field">
              <option value="member">Member: ask questions</option>
              <option value="owner">Owner: also manage documents and people</option>
            </select>
          </label>
          <button className="button-quiet sm:col-span-2 sm:justify-self-start">Add member</button>
        </form>
      </section>
    </main>
  );
}
