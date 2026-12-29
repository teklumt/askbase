"use client";

import { ChartColumn, Table2 } from "lucide-react";
import { useState } from "react";
import { count, day as formatDay } from "@/lib/format";
import type { Day } from "./usage";

function Frame(props: {
  title: string;
  asTable: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  const Icon = props.asTable ? ChartColumn : Table2;
  const label = props.asTable ? "Show chart" : "Show table";
  return (
    <section className="sheet flex min-w-0 flex-col p-5 sm:p-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg">{props.title}</h2>
        <button
          className="icon-button -my-2 -mr-2"
          aria-label={`${label}: ${props.title}`}
          title={label}
          onClick={props.onToggle}
        >
          <Icon size={18} aria-hidden />
        </button>
      </div>
      {props.children}
    </section>
  );
}

const ends = (days: Day[]) => (
  <div className="mt-2 flex justify-between text-sm text-muted">
    <span>{formatDay(days[0]!.day)}</span>
    <span>{formatDay(days.at(-1)!.day)}</span>
  </div>
);

/** A round number at or above the highest day, so the grid lines are easy to read. */
function ceiling(highest: number): number {
  const size = 10 ** Math.floor(Math.log10(Math.max(4, highest)));
  return [1, 2, 4, 5, 10].map((step) => step * size).find((top) => top >= highest && top % 2 === 0)!;
}

/** Questions per day, split into answered and not. */
export function QuestionsChart({ days }: { days: Day[] }) {
  const [active, setActive] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const top = ceiling(Math.max(...days.map((day) => day.questions)));
  const shown = active === null ? null : days[active]!;
  return (
    <Frame title="Questions per day" asTable={asTable} onToggle={() => setAsTable(!asTable)}>
      <ul className="mt-1 flex flex-wrap gap-x-5 text-sm text-muted">
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm bg-series-1" />
          Answered
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm bg-series-3" />
          Didn&apos;t know
        </li>
        <li className="ml-auto text-ink" aria-live="polite">
          {shown &&
            `${formatDay(shown.day)}: ${shown.questions - shown.unknown} answered, ${shown.unknown} not`}
        </li>
      </ul>
      {asTable ? (
        <div className="mt-4 h-60 overflow-y-auto">
          <table className="table w-full">
            <thead>
              <tr>
                <th>Day</th>
                <th>Answered</th>
                <th>Didn&apos;t know</th>
              </tr>
            </thead>
            <tbody className="">
              {days.map((day) => (
                <tr key={day.day}>
                  <td>{formatDay(day.day)}</td>
                  <td>{day.questions - day.unknown}</td>
                  <td>{day.unknown}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="mt-5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3">
          <div className="flex h-52 flex-col justify-between text-right text-sm leading-none text-muted">
            <span className="-translate-y-1/2">{count(top)}</span>
            <span>{count(top / 2)}</span>
            <span className="translate-y-1/2">0</span>
          </div>
          <div
            className="relative flex h-52 border-b border-field"
            onPointerLeave={() => setActive(null)}
            role="img"
            aria-label={`Questions per day for ${days.length} days`}
          >
            <span aria-hidden className="absolute inset-x-0 top-0 border-t border-line" />
            <span aria-hidden className="absolute inset-x-0 top-1/2 border-t border-line" />
            {days.map((day, index) => (
              <div
                key={day.day}
                onPointerEnter={() => setActive(index)}
                onPointerDown={() => setActive(index)}
                className={`relative flex flex-1 flex-col items-center justify-end gap-0.5 px-px ${active === index ? "bg-soft" : ""}`}
              >
                {day.unknown > 0 && (
                  <div
                    className="w-full max-w-7 rounded-t bg-series-3"
                    style={{ height: `${(day.unknown / top) * 100}%` }}
                  />
                )}
                {day.questions > day.unknown && (
                  <div
                    className={`w-full max-w-7 bg-series-1 ${day.unknown ? "" : "rounded-t"}`}
                    style={{ height: `${((day.questions - day.unknown) / top) * 100}%` }}
                  />
                )}
              </div>
            ))}
          </div>
          <div className="col-start-2">{ends(days)}</div>
        </div>
      )}
    </Frame>
  );
}

type Props = {
  title: string;
  days: Day[];
  value: (day: Day) => number | null;
  format: (value: number) => string;
};

/** One measure per chart, each on its own scale, with the same days underneath. */
export function DailyBars({ title, days, value, format }: Props) {
  const [active, setActive] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const top = Math.max(...days.map((day) => value(day) ?? 0));
  const shown = active === null ? null : days[active];
  const read = (day: Day) => {
    const found = value(day);
    return found === null ? "No data" : format(found);
  };

  return (
    <Frame title={title} asTable={asTable} onToggle={() => setAsTable(!asTable)}>
      {asTable ? (
        <div className="mt-3 h-40 overflow-y-auto">
          <table className="table w-full text-sm">
            <tbody className="">
              {days.map((day) => (
                <tr key={day.day}>
                  <td>{formatDay(day.day)}</td>
                  <td className="text-right">{read(day)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <p className="mt-0.5 text-sm text-muted" aria-live="polite">
            {shown ? `${formatDay(shown.day)}: ${read(shown)}` : `Highest: ${format(top)}`}
          </p>
          <div
            className="mt-4 flex h-24 border-b border-field"
            onPointerLeave={() => setActive(null)}
            role="img"
            aria-label={`${title}, ${days.length} days, highest ${format(top)}`}
          >
            {days.map((day, index) => {
              const amount = value(day) ?? 0;
              return (
                <div
                  key={day.day}
                  className={`flex flex-1 items-end justify-center px-px ${active === index ? "bg-soft" : ""}`}
                  onPointerEnter={() => setActive(index)}
                  onPointerDown={() => setActive(index)}
                >
                  <div
                    className="w-full max-w-6 rounded-t bg-series-1"
                    style={{ height: amount && top ? `max(2px, ${(amount / top) * 100}%)` : 0 }}
                  />
                </div>
              );
            })}
          </div>
          {ends(days)}
        </>
      )}
    </Frame>
  );
}
