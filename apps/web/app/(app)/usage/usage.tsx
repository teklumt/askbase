"use client";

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

/** The p95: how long all but the slowest 5% of answers took. */
const under = (time: number) => `95% under ${ms(time)}`;

export function Usage() {
  const [days, setDays] = useState(7);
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
    <main className="mx-auto w-full max-w-7xl px-5 py-8 sm:px-8 lg:py-11">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1>Usage</h1>
        <div role="group" aria-label="Period" className="flex rounded-full bg-line/70 p-1">
          {[7, 30, 90].map((option) => (
            <button
              key={option}
              aria-pressed={days === option}
              onClick={() => setDays(option)}
              className="min-h-10 rounded-full px-4 font-semibold text-muted transition-colors hover:text-ink aria-pressed:bg-chosen aria-pressed:text-ink aria-pressed:shadow-sheet"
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
  const mostAsked = Math.max(1, ...(data.top_questions ?? []).map((row) => row.times));
  return (
    <>
      <div className="mt-7 grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-5">
        <QuestionsChart days={data.daily} total={totals.questions} cached={totals.cached} />
        <Budget {...budget} />
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:mt-5 lg:gap-5 xl:grid-cols-4">
        <DailyBars
          pen="pen-sage"
          title="Cost"
          total={usd(totals.cost_usd)}
          note={`${usd(totals.cost_per_answer)} per new answer`}
          days={data.daily}
          value={(d) => d.cost_usd}
          format={usd}
        />
        <DailyBars
          pen="pen-peach"
          title="Answer time"
          total={totals.p50_ms === null ? "No data" : ms(totals.p50_ms)}
          note={totals.p95_ms === null ? "" : under(totals.p95_ms)}
          days={data.daily}
          value={(d) => d.p95_ms}
          format={under}
        />
        <DailyBars
          pen="pen-lilac"
          title="Tokens"
          total={tokens(data.daily.reduce((sum, d) => sum + d.tokens, 0))}
          note="read and written"
          days={data.daily}
          value={(d) => d.tokens}
          format={tokens}
        />
        <DailyBars
          pen="pen-pink"
          title="Didn't know"
          total={`${Math.round((totals.unknown / totals.questions) * 100)}%`}
          note={`${count(totals.unknown)} of ${count(totals.questions)} questions`}
          days={data.daily}
          value={(d) => d.unknown}
          format={count}
        />
      </div>

      <div className="mt-4 grid items-start gap-4 lg:mt-5 lg:grid-cols-2 lg:gap-5">
        <section className="sheet p-5 sm:p-7">
          <h2>Top questions</h2>
          {data.top_questions ? (
            <ol className="mt-4 space-y-2">
              {data.top_questions.map((row) => (
                <li key={row.question} className="relative overflow-hidden rounded-2xl bg-raised">
                  <div
                    aria-hidden
                    className="grow-x absolute inset-y-0 left-0 rounded-2xl bg-soft"
                    style={{ width: `${(row.times / mostAsked) * 100}%` }}
                  />
                  <div className="relative flex items-center gap-3 px-4 py-2.5">
                    <span className="min-w-0 flex-1 font-semibold leading-snug">
                      {row.question}
                    </span>
                    {row.unknown && (
                      <span
                        title="A document about this would help"
                        className="shrink-0 rounded-full bg-(--pink) px-2.5 py-0.5 text-sm font-semibold text-(--pen-ink)"
                      >
                        Not answered
                      </span>
                    )}
                    <span className="wide text-lg">{count(row.times)}</span>
                  </div>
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
        <section className="sheet min-w-0 p-5 sm:p-7">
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
              <tbody>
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
                    <td className="font-semibold">{usd(row.cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </>
  );
}

/** How much of the month's tokens are gone, as a ring that fills up. */
function Budget({ total, used }: { total: number; used: number }) {
  const percent = Math.min(100, (used / Math.max(1, total)) * 100);
  return (
    <section className="flex min-h-80 flex-col items-center rounded-3xl bg-lamp p-6 text-center text-lamp-ink">
      <h2>Token budget this month</h2>
      <div
        role="meter"
        aria-label="Tokens used this month"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(percent)}
        className="relative my-auto size-52"
      >
        <svg viewBox="0 0 120 120" className="size-full -rotate-90" aria-hidden>
          <circle cx="60" cy="60" r="50" fill="none" stroke="var(--lamp-raised)" strokeWidth="16" />
          {percent > 0 && (
            <circle
              cx="60"
              cy="60"
              r="50"
              fill="none"
              stroke="var(--lamp-ink)"
              strokeWidth="16"
              strokeLinecap="round"
              pathLength={100}
              strokeDasharray={`${percent} 100`}
            />
          )}
        </svg>
        <span className="wide absolute inset-0 flex items-center justify-center text-5xl">
          {percent > 0 && percent < 1 ? "<1" : Math.round(percent)}%
        </span>
      </div>
      <p className="mt-5 text-lamp-muted">
        {tokens(used)} of {tokens(total)} tokens used. Questions stop when it runs out.
      </p>
    </section>
  );
}
