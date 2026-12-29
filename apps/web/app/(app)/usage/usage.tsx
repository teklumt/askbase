"use client";

import { useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import { count, ms, tokens, usd } from "@/lib/format";
import { DailyBars } from "./bars";

export type Day = {
  day: string;
  questions: number;
  cost_usd: number;
  tokens: number;
  p95_ms: number | null;
};

type UsageData = {
  totals: {
    questions: number;
    cost_usd: number;
    cost_per_answer: number;
    p50_ms: number | null;
    p95_ms: number | null;
    unknown: number;
    cached: number;
  };
  daily: Day[];
  models: {
    model: string;
    purpose: string;
    calls: number;
    input_tokens: number;
    cached_tokens: number;
    output_tokens: number;
    cost_usd: number;
  }[];
  top_questions: { question: string; times: number; unknown: boolean }[] | null;
  budget: { total: number; used: number };
};

const PURPOSE: Record<string, string> = {
  route: "Sort the question",
  agent: "Write the answer",
  verify: "Check the answer",
  rerank: "Rank passages",
};

export function Usage() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<UsageData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    api<UsageData>(`/usage?days=${days}`)
      .then((loaded) => current && setData(loaded))
      .catch((problem) => current && setError(message(problem)));
    return () => {
      current = false;
    };
  }, [days]);

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1>Usage</h1>
        <div role="group" aria-label="Period" className="flex gap-1">
          {[7, 30, 90].map((option) => (
            <button
              key={option}
              aria-pressed={days === option}
              onClick={() => setDays(option)}
              className="min-h-11 rounded-md px-3 font-semibold text-muted hover:text-ink aria-pressed:bg-ink aria-pressed:text-white"
            >
              {option} days
            </button>
          ))}
        </div>
      </div>
      <p role="alert" className="font-semibold text-bad">
        {error}
      </p>
      {data && <Report data={data} />}
    </main>
  );
}

function Report({ data }: { data: UsageData }) {
  const { totals, budget } = data;
  if (totals.questions === 0) {
    return <p className="mt-6 text-lg">No questions in this period yet. Ask one to see data.</p>;
  }
  const used = Math.min(100, (budget.used / Math.max(1, budget.total)) * 100);
  const stats: [string, string, string][] = [
    ["Questions", count(totals.questions), `${count(totals.cached)} reused from cache`],
    ["Total cost", usd(totals.cost_usd), `${usd(totals.cost_per_answer)} per new answer`],
    [
      "Typical wait",
      totals.p50_ms === null ? "No data" : ms(totals.p50_ms),
      totals.p95_ms === null ? "" : `95% are faster than ${ms(totals.p95_ms)}`,
    ],
    [
      "Didn't know",
      `${Math.round((totals.unknown / totals.questions) * 100)}%`,
      `${count(totals.unknown)} of ${count(totals.questions)} questions`,
    ],
  ];
  return (
    <>
      <dl className="mt-7 grid grid-cols-2 gap-x-6 gap-y-7 lg:grid-cols-4">
        {stats.map(([label, value, note]) => (
          <div key={label}>
            <dt className="font-semibold">{label}</dt>
            <dd className="mt-1 text-3xl font-bold tracking-tight">{value}</dd>
            <dd className="mt-0.5 text-muted">{note}</dd>
          </div>
        ))}
      </dl>

      <section className="mt-9">
        <h2>Token budget this month</h2>
        <div
          role="meter"
          aria-label="Tokens used this month"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(used)}
          className="mt-3 h-2.5 overflow-hidden rounded bg-[#cdd8f6]"
        >
          <div className="h-full rounded-r bg-pen" style={{ width: `${used}%` }} />
        </div>
        <p className="mt-2 text-muted">
          {tokens(budget.used)} of {tokens(budget.total)} tokens used. Questions stop when it runs
          out.
        </p>
      </section>

      <div className="mt-11 grid gap-6 lg:grid-cols-3">
        <DailyBars title="Cost per day" days={data.daily} value={(d) => d.cost_usd} format={usd} />
        <DailyBars
          title="Tokens per day"
          days={data.daily}
          value={(d) => d.tokens}
          format={tokens}
        />
        <DailyBars
          title="Slowest 5% start at"
          days={data.daily}
          value={(d) => d.p95_ms}
          format={ms}
        />
      </div>

      <div className="mt-12 grid gap-12 lg:grid-cols-2">
        <section>
          <h2>Models</h2>
          <div className="overflow-x-auto">
            <table className="table mt-2 w-full">
              <thead>
                <tr>
                  <th>Work</th>
                  <th>Calls</th>
                  <th>Tokens in / out</th>
                  <th>Cost</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {data.models.map((row) => (
                  <tr key={row.model + row.purpose}>
                    <td>
                      <span className="font-semibold">{PURPOSE[row.purpose] ?? row.purpose}</span>
                      <span className="block text-sm text-muted">{row.model}</span>
                    </td>
                    <td>{count(row.calls)}</td>
                    <td>
                      {tokens(row.input_tokens)} / {tokens(row.output_tokens)}
                      {row.cached_tokens > 0 && (
                        <span className="block text-sm text-muted">
                          {Math.round((row.cached_tokens / row.input_tokens) * 100)}% from cache
                        </span>
                      )}
                    </td>
                    <td>{usd(row.cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section>
          <h2>Top questions</h2>
          {data.top_questions ? (
            <table className="table mt-2 w-full">
              <thead>
                <tr>
                  <th>Question</th>
                  <th>Asked</th>
                </tr>
              </thead>
              <tbody>
                {data.top_questions.map((row) => (
                  <tr key={row.question}>
                    <td>
                      {row.question}
                      {row.unknown && (
                        <span className="block text-sm text-bad">
                          Not answered. A document about this would help.
                        </span>
                      )}
                    </td>
                    <td className="tabular-nums">{count(row.times)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="mt-3 text-muted">
              Only owners can read what people asked. Everything else on this page is the same for
              members.
            </p>
          )}
        </section>
      </div>
    </>
  );
}
