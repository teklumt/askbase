"use client";

import { ChartColumn, Table2 } from "lucide-react";
import { useState } from "react";
import { count, day as formatDay } from "@/lib/format";
import type { Day } from "./usage";

function Toggle(props: { title: string; asTable: boolean; onToggle: () => void }) {
  const Icon = props.asTable ? ChartColumn : Table2;
  const label = props.asTable ? "Show chart" : "Show table";
  return (
    <button
      className="icon-button -my-2 -mr-2"
      aria-label={`${label}: ${props.title}`}
      title={label}
      onClick={props.onToggle}
    >
      <Icon size={18} aria-hidden />
    </button>
  );
}

/** Every day of a week gets a label. A longer period only shows where it starts and ends. */
function DayLabels({ days, all = false }: { days: Day[]; all?: boolean }) {
  const everyDay = all && days.length <= 7;
  const shown = everyDay ? days : [days[0]!, days.at(-1)!];
  return (
    <div className={`mt-2 flex text-sm opacity-75 ${everyDay ? "" : "justify-between"}`}>
      {shown.map((item) => (
        <span key={item.day} className={everyDay ? "flex-1 whitespace-nowrap text-center max-sm:text-xs max-sm:even:invisible" : ""}>
          {formatDay(item.day)}
        </span>
      ))}
    </div>
  );
}

/** A round number at or above the highest day, so the grid lines are easy to read. */
function ceiling(highest: number): number {
  const size = 10 ** Math.floor(Math.log10(Math.max(4, highest)));
  return [1, 2, 4, 5, 10].map((step) => step * size).find((top) => top >= highest && top % 2 === 0)!;
}

/** Questions per day, split into answered and not. */
export function QuestionsChart(props: { days: Day[]; total: number; cached: number }) {
  const { days, total, cached } = props;
  const [active, setActive] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const top = ceiling(Math.max(...days.map((day) => day.questions)));
  const shown = active === null ? null : days[active]!;
  return (
    <section className="sheet flex min-w-0 flex-col p-5 sm:p-7">
      <div className="flex items-center justify-between gap-3">
        <h2>Questions</h2>
        <Toggle title="Questions per day" asTable={asTable} onToggle={() => setAsTable(!asTable)} />
      </div>
      <p className="mt-1 flex flex-wrap items-baseline gap-x-3">
        <span className="wide text-6xl">{count(total)}</span>
        <span className="text-muted">{count(cached)} reused from cache</span>
      </p>
      <ul className="mt-3 flex flex-wrap gap-x-5 text-sm text-muted">
        <li className="flex items-center gap-1.5">
          <span className="size-3 rounded-full bg-series-1" />
          Answered
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-3 rounded-full bg-series-3" />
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
            <tbody>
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
                className={`relative flex flex-1 flex-col items-center justify-end gap-0.5 px-px ${active === index ? "rounded-t-xl bg-soft" : ""}`}
              >
                {day.questions === 0 && (
                  <div className="h-1.5 w-full max-w-12 rounded-full bg-line" />
                )}
                {day.unknown > 0 && (
                  <div
                    className="grow-y w-full max-w-12 rounded-lg bg-series-3"
                    style={{ height: `${(day.unknown / top) * 100}%` }}
                  />
                )}
                {day.questions > day.unknown && (
                  <div
                    className="grow-y w-full max-w-12 rounded-lg bg-series-1"
                    style={{ height: `${((day.questions - day.unknown) / top) * 100}%` }}
                  />
                )}
              </div>
            ))}
          </div>
          <div className="col-start-2">
            <DayLabels days={days} all />
          </div>
        </div>
      )}
    </section>
  );
}

type Props = {
  pen: string;
  title: string;
  total: string;
  note: string;
  days: Day[];
  value: (day: Day) => number | null;
  format: (value: number) => string;
};

/** One number and its days on a colored tile. Each tile has its own scale. */
export function DailyBars({ pen, title, total, note, days, value, format }: Props) {
  const [active, setActive] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const top = Math.max(...days.map((day) => value(day) ?? 0));
  const shown = active === null ? null : days[active];
  const read = (day: Day) => {
    const found = value(day);
    return found === null ? "No data" : format(found);
  };

  return (
    <section className={`tile ${pen} flex min-w-0 flex-col p-5 sm:p-6`}>
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg">{title}</h2>
        <Toggle title={title} asTable={asTable} onToggle={() => setAsTable(!asTable)} />
      </div>
      <p className="wide mt-1 text-5xl">{total}</p>
      <p className="mt-1.5 min-h-6 text-[0.95rem]" aria-live="polite">
        {shown ? `${formatDay(shown.day)}: ${read(shown)}` : note}
      </p>
      {asTable ? (
        <div className="mt-4 h-28 overflow-y-auto">
          <table className="w-full text-sm">
            <tbody>
              {days.map((day) => (
                <tr key={day.day}>
                  <td className="py-1">{formatDay(day.day)}</td>
                  <td className="py-1 text-right font-semibold">{read(day)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="mt-4">
          <div
            className="flex h-20"
            onPointerLeave={() => setActive(null)}
            role="img"
            aria-label={`${title} per day, ${days.length} days, highest ${format(top)}`}
          >
            {days.map((day, index) => {
              const amount = value(day) ?? 0;
              return (
                <div
                  key={day.day}
                  className={`flex flex-1 items-end justify-center px-px ${active === index ? "rounded-lg bg-white/45" : ""}`}
                  onPointerEnter={() => setActive(index)}
                  onPointerDown={() => setActive(index)}
                >
                  {/* A day with nothing keeps a faint stub, so the row of days stays visible. */}
                  <div
                    className={`grow-y w-full max-w-9 rounded-md bg-(--pen-deep) ${amount ? "" : "opacity-20"}`}
                    style={{ height: amount && top ? `max(6px, ${(amount / top) * 100}%)` : 6 }}
                  />
                </div>
              );
            })}
          </div>
          <DayLabels days={days} />
        </div>
      )}
    </section>
  );
}
