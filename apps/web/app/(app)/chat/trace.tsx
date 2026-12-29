import {
  Check,
  ChevronRight,
  CircleX,
  LoaderCircle,
  type LucideIcon,
  Search,
  Sparkles,
  ShieldCheck,
} from "lucide-react";
import { ms, tokens, usd } from "@/lib/format";
import type { Answer, Step } from "@/lib/types";

const TOOLS: Record<string, string> = {
  search_docs: "Search the documents",
  query_catalog: "Look up products",
  get_order: "Look up the order",
  create_ticket: "Prepare a ticket",
};
const stepLabel = (step: Step) => TOOLS[step.label] ?? step.label;

type Kind = { name: string; color: string; icon: LucideIcon };
const MODEL: Kind = { name: "Model", color: "var(--series-1)", icon: Sparkles };
const LOOKUP: Kind = { name: "Lookup", color: "var(--series-2)", icon: Search };
const CHECK: Kind = { name: "Check", color: "var(--series-3)", icon: ShieldCheck };
const kindOf = (step: Step): Kind =>
  step.kind === "tool" || step.kind === "cache"
    ? LOOKUP
    : step.kind === "verify" || step.kind === "guardrail"
      ? CHECK
      : MODEL;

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

function given(step: Step): string {
  const filled = Object.entries(step.arguments ?? {}).filter(
    ([, value]) => value !== null && !(Array.isArray(value) && !value.length),
  );
  return filled.map(([name, value]) => `${name}: ${JSON.stringify(value)}`).join(", ");
}

/** The agent's work on one timeline: each bar starts when the step before it ended. */
export function Trace({ steps, answer }: { steps: Step[]; answer: Answer }) {
  const total = Math.max(
    1,
    steps.reduce((sum, step) => sum + step.ms, 0),
  );
  const rows = steps.map((step, index) => ({
    step,
    start: steps.slice(0, index).reduce((sum, earlier) => sum + earlier.ms, 0),
  }));
  return (
    <details className="group mt-5" data-testid="trace">
      <summary className="-mx-2 flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-muted transition-colors hover:text-ink">
        <ChevronRight
          size={18}
          className="shrink-0 transition-transform group-open:rotate-90"
          aria-hidden
        />
        <span>
          How this was answered: {steps.length} {steps.length === 1 ? "step" : "steps"},{" "}
          {ms(answer.latency_ms)}, {usd(answer.cost_usd)}
        </span>
      </summary>
      <div className="mt-2 rounded-xl bg-raised p-4 sm:p-5">
        <ul className="mb-3 flex gap-5 text-sm text-muted">
          {[MODEL, LOOKUP, CHECK].map((kind) => (
            <li key={kind.name} className="flex items-center gap-1.5">
              <span className="size-2.5 rounded-sm" style={{ background: kind.color }} />
              {kind.name}
            </li>
          ))}
        </ul>
        <ol className="space-y-4">
          {rows.map(({ step, start }, index) => {
            const kind = kindOf(step);
            return (
              <li key={index}>
                <div className="flex items-center gap-2.5">
                  <kind.icon
                    size={17}
                    className="shrink-0"
                    style={{ color: kind.color }}
                    aria-hidden
                  />
                  <span className="min-w-0 flex-1 font-semibold">{stepLabel(step)}</span>
                  <span className="">{ms(step.ms)}</span>
                </div>
                <div aria-hidden className="mt-2 h-2 rounded-sm bg-line/60">
                  <div
                    className="grow-x h-full rounded-sm"
                    style={{
                      background: kind.color,
                      marginLeft: `${(start / total) * 99}%`,
                      width: `max(3px, ${(step.ms / total) * 99}%)`,
                    }}
                  />
                </div>
                {detail(step) && <p className="mt-1.5 text-sm text-muted">{detail(step)}</p>}
                {step.arguments && (
                  <p className="text-sm text-muted [overflow-wrap:anywhere]">{given(step)}</p>
                )}
                {step.problems && step.problems.length > 0 && (
                  <ul className="mt-1.5 list-disc pl-5 text-sm text-bad">
                    {step.problems.map((problem) => (
                      <li key={problem}>{problem}</li>
                    ))}
                  </ul>
                )}
              </li>
            );
          })}
        </ol>
      </div>
    </details>
  );
}

const STAGES = ["Understand", "Look up", "Write", "Check"];

/** Where the agent is right now, while the person waits. */
export function Progress({ steps, draft }: { steps: Step[]; draft: string }) {
  const last = steps.at(-1);
  let stage = 0;
  if (last?.label === "Write the draft") stage = 3;
  else if (draft || last?.kind === "tool") stage = 2;
  else if (last) stage = last.kind === "verify" ? 2 : 1;
  const failed = last?.kind === "verify" && Boolean(last.problems?.length);
  return (
    <div className="mt-5">
      <ol className="grid grid-cols-4 gap-2">
        {STAGES.map((name, index) => (
          <li key={name} aria-current={index === stage ? "step" : undefined}>
            <span
              className={`block h-1.5 rounded-sm ${index < stage ? "bg-action" : index === stage ? "bg-action motion-safe:animate-pulse" : "bg-line"}`}
            />
            <span
              className={`mt-2 flex items-center gap-1.5 text-sm ${index === stage ? "font-semibold" : "text-muted"}`}
            >
              {index < stage && <Check size={15} className="text-action" aria-hidden />}
              {index === stage && (
                <LoaderCircle size={15} className="motion-safe:animate-spin" aria-hidden />
              )}
              {name}
            </span>
          </li>
        ))}
      </ol>
      <p role="status" className="mt-3 flex items-center gap-2 text-muted">
        {failed && <CircleX size={16} className="text-bad" aria-hidden />}
        {failed
          ? "A claim didn't match the sources. Trying once more"
          : stage === 3
            ? "This is a draft. Checking every claim against the sources"
            : last
              ? stepLabel(last)
              : "Reading the question"}
      </p>
    </div>
  );
}
