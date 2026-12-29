"use client";

import { useState } from "react";
import { day as formatDay } from "@/lib/format";
import type { Day } from "./usage";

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
    <section className="sheet flex flex-col p-5">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-base">{title}</h2>
        <button className="text-sm text-muted hover:text-ink" onClick={() => setAsTable(!asTable)}>
          {asTable ? "Show chart" : "Show table"}
        </button>
      </div>
      {asTable ? (
        <div className="mt-3 h-44 overflow-y-auto">
          <table className="table w-full text-sm">
            <tbody className="tabular-nums">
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
        <div className="mt-1">
          <p className="h-6 text-sm text-muted tabular-nums" aria-live="polite">
            {shown ? `${formatDay(shown.day)}: ${read(shown)}` : `Highest: ${format(top)}`}
          </p>
          <div
            className="flex h-32 border-b border-ink/40"
            onPointerLeave={() => setActive(null)}
            role="img"
            aria-label={`${title}, ${days.length} days, highest ${format(top)}`}
          >
            {days.map((day, index) => {
              const amount = value(day) ?? 0;
              return (
                <div
                  key={day.day}
                  className="flex flex-1 items-end justify-center px-px"
                  onPointerEnter={() => setActive(index)}
                  onPointerDown={() => setActive(index)}
                >
                  <div
                    className={`w-full max-w-6 rounded-t ${active === null || active === index ? "bg-pen" : "bg-[#9fb1ea]"}`}
                    style={{ height: amount && top ? `max(2px, ${(amount / top) * 100}%)` : 0 }}
                  />
                </div>
              );
            })}
          </div>
          <div className="mt-1.5 flex justify-between text-sm text-muted">
            <span>{formatDay(days[0]!.day)}</span>
            <span>{formatDay(days.at(-1)!.day)}</span>
          </div>
        </div>
      )}
    </section>
  );
}
