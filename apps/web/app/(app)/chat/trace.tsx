import { ms, tokens, usd } from "@/lib/format";
import type { Step } from "@/lib/types";

const TOOLS: Record<string, string> = {
  search_docs: "Search the documents",
  query_catalog: "Look up products",
  get_order: "Look up the order",
  create_ticket: "Prepare a ticket",
};
export const stepLabel = (step: Step) => TOOLS[step.label] ?? step.label;

function detail(step: Step): string {
  const parts = [];
  if (step.kind === "tool") parts.push(`Tool: ${step.label}`);
  if (step.model) parts.push(step.model);
  if (step.input_tokens || step.output_tokens) {
    const cached = step.cached_tokens ? ` (${tokens(step.cached_tokens)} from cache)` : "";
    parts.push(
      `${tokens(step.input_tokens ?? 0)} tokens in${cached}`,
      `${tokens(step.output_tokens ?? 0)} out`,
    );
  }
  if (step.cost_usd) parts.push(usd(step.cost_usd));
  return parts.join(", ");
}

/** The agent's work, step by step. Bar widths compare how long each step took. */
export function Trace({ steps, summary }: { steps: Step[]; summary: string }) {
  const longest = Math.max(1, ...steps.map((step) => step.ms));
  return (
    <details className="mt-5" data-testid="trace">
      <summary className="py-1 text-muted hover:text-ink">{summary}</summary>
      <ol className="sheet mt-3 divide-y divide-line px-4">
        {steps.map((step, index) => (
          <li key={index} className="py-3">
            <div className="flex justify-between gap-4">
              <span className="font-semibold">{stepLabel(step)}</span>
              <span className="shrink-0 tabular-nums">{ms(step.ms)}</span>
            </div>
            <div
              aria-hidden
              className="mt-1.5 h-1 rounded-r bg-pen"
              style={{ width: `${Math.max(0.5, (step.ms / longest) * 100)}%` }}
            />
            {detail(step) && <p className="mt-1.5 text-sm text-muted">{detail(step)}</p>}
            {step.arguments && (
              <pre className="mt-1.5 overflow-x-auto whitespace-pre-wrap text-sm text-muted">
                {JSON.stringify(
                  Object.fromEntries(
                    Object.entries(step.arguments).filter(
                      ([, value]) => value !== null && !(Array.isArray(value) && !value.length),
                    ),
                  ),
                )}
              </pre>
            )}
            {step.problems && step.problems.length > 0 && (
              <ul className="mt-1.5 list-disc pl-5 text-sm text-bad">
                {step.problems.map((problem) => (
                  <li key={problem}>{problem}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
