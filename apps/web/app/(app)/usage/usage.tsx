"use client";

import { Coins, HelpCircle, type LucideIcon, MessageSquareText, Timer } from "lucide-react";
import { useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import { count, ms, tokens, usd } from "@/lib/format";
import { DailyBars, QuestionsChart } from "./bars";

export type Day = {
  day: string;
  questions: number;
  unknown: number;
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
    <main className="mx-auto w-full max-w-6xl px-5 py-8 sm:px-8 lg:py-11">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1>Usage</h1>
        <div role="group" aria-label="Period" className="flex rounded-xl bg-line/60 p-1">
          {[7, 30, 90].map((option) => (
            <button
              key={option}
              aria-pressed={days === option}
              onClick={() => setDays(option)}
              className="min-h-10 rounded-lg px-3.5 font-semibold text-muted transition-colors hover:text-ink aria-pressed:bg-paper aria-pressed:text-ink aria-pressed:shadow-sheet"
            >
              {option} days
            </button>
          ))}
        </div>
      </div>
      <p role="alert" className="mt-3 font-semibold text-bad empty:hidden">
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
  const stats: [LucideIcon, string, string, string][] = [
    [
      MessageSquareText,
      "Questions",
      count(totals.questions),
      `${count(totals.cached)} reused from cache`,
    ],
    [Coins, "Total cost", usd(totals.cost_usd), `${usd(totals.cost_per_answer)} per new answer`],
    [
      Timer,
      "Typical wait",
      totals.p50_ms === null ? "No data" : ms(totals.p50_ms),
      totals.p95_ms === null ? "" : `95% are faster than ${ms(totals.p95_ms)}`,
    ],
    [
      HelpCircle,
      "Didn't know",
      `${Math.round((totals.unknown / totals.questions) * 100)}%`,
      `${count(totals.unknown)} of ${count(totals.questions)} questions`,
    ],
  ];
  const mostAsked = Math.max(1, ...(data.top_questions ?? []).map((row) => row.times));
  return (
    <>
      <dl className="sheet mt-7 grid grid-cols-2 lg:grid-cols-4 lg:divide-x lg:divide-line">
        {stats.map(([Icon, label, value, note]) => (
          <div key={label} className="p-5 sm:p-6">
            <dt className="flex items-center gap-2 font-semibold text-muted">
              <Icon size={18} className="text-action" aria-hidden />
              {label}
            </dt>
            <dd className="wide mt-2.5 text-3xl sm:text-4xl">{value}</dd>
            <dd className="mt-1.5 text-muted">{note}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <QuestionsChart days={data.daily} />
        <section className="on-lamp flex flex-col rounded-[3px] bg-lamp p-6 text-lamp-ink">
          <h2>Token budget this month</h2>
          <p className="wide mt-auto pt-8 text-5xl">{used < 1 && used > 0 ? "<1" : Math.round(used)}%</p>
          <div
            role="meter"
            aria-label="Tokens used this month"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(used)}
            className="mt-4 h-3 overflow-hidden rounded-sm bg-lamp-raised"
          >
            <div className="h-full bg-marker" style={{ width: `${used}%` }} />
          </div>
          <p className="mt-3 text-lamp-muted">
            {tokens(budget.used)} of {tokens(budget.total)} tokens used. Questions stop when it runs
            out.
          </p>
        </section>
      </div>

      <div className="mt-6 grid gap-6 md:grid-cols-3">
        <DailyBars title="Cost per day" days={data.daily} value={(d) => d.cost_usd} format={usd} />
        <DailyBars
          title="Tokens per day"
          days={data.daily}
          value={(d) => d.tokens}
          format={tokens}
        />
        <DailyBars
          title="p95 answer time"
          days={data.daily}
          value={(d) => d.p95_ms}
          format={ms}
        />
      </div>

      <div className="mt-12 grid gap-12 lg:grid-cols-2">
        <section>
          <h2>Where the money goes</h2>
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
              <tbody className="">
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
            <ol className="mt-4 space-y-4">
              {data.top_questions.map((row) => (
                <li key={row.question}>
                  <div className="flex justify-between gap-5">
                    <span className="font-semibold">{row.question}</span>
                    <span className=" text-muted">{count(row.times)}</span>
                  </div>
                  <div
                    aria-hidden
                    className="mt-1.5 h-2 rounded-r-sm"
                    style={{
                      width: `${(row.times / mostAsked) * 100}%`,
                      background: row.unknown ? "var(--series-3)" : "var(--series-1)",
                    }}
                  />
                  {row.unknown && (
                    <p className="mt-1 text-sm text-muted">
                      Not answered. A document about this would help.
                    </p>
                  )}
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-3 max-w-prose text-muted">
              Only owners can read what people asked. Everything else on this page is the same for
              members.
            </p>
          )}
        </section>
      </div>
    </>
  );
}
