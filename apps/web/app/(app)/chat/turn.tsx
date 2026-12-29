"use client";

import {
  Check,
  CircleHelp,
  Copy,
  Highlighter,
  RotateCcw,
  ShieldCheck,
  Ticket as TicketIcon,
  Unplug,
} from "lucide-react";
import { useState } from "react";
import { Passage } from "@/components/passage";
import { message, postJson } from "@/lib/api";
import type { Answer, Citation, PendingAction, Turn } from "@/lib/types";
import { Progress, Trace } from "./trace";

type Props = {
  turn: Turn;
  selected: Citation | null;
  onSelect: (citation: Citation) => void;
  onAsk: (question: string) => void;
};

export function TurnView({ turn, selected, onSelect, onAsk }: Props) {
  const { answer, steps } = turn;
  return (
    <article>
      <h2 className="text-3xl leading-[1.12] text-balance">{turn.question}</h2>
      {!answer && !turn.error && <Progress steps={steps} draft={turn.draft} />}
      <div className="mt-5 text-[1.1rem] leading-relaxed">
        {answer ? (
          <Passage text={answer.answer} />
        ) : turn.error ? (
          <div role="alert" className="rounded-3xl bg-bad-soft p-4">
            <p className="font-semibold">{turn.error}</p>
            <button className="button-quiet mt-3" onClick={() => onAsk(turn.question)}>
              <RotateCcw size={17} aria-hidden />
              Ask again
            </button>
          </div>
        ) : (
          turn.draft && (
            <div className="text-muted">
              <Passage text={turn.draft} />
            </div>
          )
        )}
      </div>

      {answer && (
        <>
          <Status answer={answer} question={turn.question} onAsk={onAsk} />
          {answer.citations.length > 0 && (
            <ol aria-label="Sources" className="mt-6 space-y-2">
              {answer.citations.map((citation) => {
                const active = selected === citation;
                return (
                  <li key={citation.number}>
                    <button
                      aria-pressed={active}
                      data-selected={active || undefined}
                      onClick={() => onSelect(citation)}
                      className="group flex w-full items-start gap-3.5 rounded-3xl border-2 border-transparent bg-paper p-4 text-left transition-colors hover:border-action aria-pressed:border-action"
                    >
                      <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-soft font-bold group-aria-pressed:bg-marker group-aria-pressed:text-[#15163a]">
                        {citation.number}
                      </span>
                      <span className="min-w-0">
                        <span className="block font-semibold">{citation.title}</span>
                        <span className="mt-0.5 line-clamp-2 font-source text-muted">
                          {citation.quote}
                        </span>
                      </span>
                      <Highlighter
                        size={18}
                        className="ml-auto mt-1 shrink-0 text-muted lg:hidden"
                        aria-hidden
                      />
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
          {answer.pending_action && <Ticket action={answer.pending_action} />}
          {steps.length > 0 && <Trace steps={steps} answer={answer} />}
        </>
      )}
    </article>
  );
}

function Status(props: { answer: Answer; question: string; onAsk: Props["onAsk"] }) {
  const { answer, question, onAsk } = props;
  if (answer.status === "greeting" || answer.status === "off_topic") return null;
  if (answer.model === "offline" && answer.status === "answered") {
    return (
      <p className="mt-4 flex items-start gap-2 text-muted">
        <Unplug size={18} className="mt-1 shrink-0" aria-hidden />
        No AI model is connected, so this is the best matching line from the sources, not a written
        answer.
      </p>
    );
  }
  if (answer.status === "answered") {
    return (
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-muted">
        {answer.verified && (
          <span className="flex items-center gap-1.5 font-semibold text-good">
            <ShieldCheck size={18} aria-hidden />
            Checked against its sources
          </span>
        )}
        <span>
          {
            {
              high: "High confidence",
              medium: "Medium confidence",
              low: "Low confidence. Read the source before you rely on it",
            }[answer.confidence]
          }
        </span>
        {answer.cached && <span>Reused from an earlier identical question</span>}
        <CopyButton text={answer.answer} />
      </div>
    );
  }
  if (answer.pending_action) return null;
  return (
    <button
      className="button mt-5"
      onClick={() => onAsk(`Please open a support ticket about this: ${question.slice(0, 1800)}`)}
    >
      <TicketIcon size={18} aria-hidden />
      Open a ticket for the team
    </button>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      className="ml-auto flex min-h-11 items-center gap-1.5 px-1 hover:text-ink"
      onClick={() =>
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        })
      }
    >
      {copied ? <Check size={16} aria-hidden /> : <Copy size={16} aria-hidden />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

function Ticket({ action }: { action: PendingAction }) {
  const [state, setState] = useState(action.state ?? "pending");
  const [number, setNumber] = useState(action.ticket_number ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function decide(choice: "confirm" | "dismiss") {
    setBusy(true);
    setError("");
    try {
      const result = await postJson<{ ticket_number: number } | undefined>(
        `/actions/${action.id}/${choice}`,
      );
      setNumber(result?.ticket_number ?? null);
      setState(choice === "confirm" ? "confirmed" : "dismissed");
    } catch (problem) {
      setError(message(problem));
    }
    setBusy(false);
  }

  const Icon = state === "confirmed" ? Check : state === "dismissed" ? CircleHelp : TicketIcon;
  return (
    <section
      aria-label="Support ticket"
      className="mt-6 grid overflow-hidden rounded-3xl bg-paper shadow-sheet sm:grid-cols-[4.5rem_1fr]"
    >
      <div
        className={`flex items-center justify-center p-3 max-sm:justify-start max-sm:pl-5 sm:border-r-2 sm:border-dashed ${state === "confirmed" ? "border-line bg-action text-on-action" : "border-white/70 bg-(--pink) text-(--pen-ink)"}`}
      >
        <Icon size={24} aria-hidden />
      </div>
      <div className="p-5">
        <h3 className="font-display text-xl font-bold">
          {state === "confirmed"
            ? `Ticket ${number} created`
            : state === "dismissed"
              ? "Ticket not created"
              : "Create this ticket?"}
        </h3>
        <p className="mt-1.5">{action.summary}</p>
        <p className="mt-1 text-muted">Priority: {action.priority}</p>
        {state === "pending" && (
          <div className="mt-4 flex flex-wrap gap-2.5">
            <button className="button" disabled={busy} onClick={() => void decide("confirm")}>
              Create ticket
            </button>
            <button className="button-quiet" disabled={busy} onClick={() => void decide("dismiss")}>
              Don&apos;t create it
            </button>
          </div>
        )}
        <p role="alert" className="mt-2 font-semibold text-bad empty:hidden">
          {error}
        </p>
      </div>
    </section>
  );
}
