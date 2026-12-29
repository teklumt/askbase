"use client";

import { useState } from "react";
import { Passage } from "@/components/passage";
import { message, postJson } from "@/lib/api";
import { ms, usd } from "@/lib/format";
import type { Answer, Citation, PendingAction, Turn } from "@/lib/types";
import { stepLabel, Trace } from "./trace";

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
      <h2 className="text-xl">{turn.question}</h2>
      <div className="mt-4 text-[1.05rem] leading-relaxed">
        {answer ? (
          <Passage text={answer.answer} />
        ) : turn.error ? (
          <p role="alert" className="font-semibold text-bad">
            {turn.error}
          </p>
        ) : (
          <>
            {turn.draft && (
              <div className="text-muted">
                <Passage text={turn.draft} />
              </div>
            )}
            <p role="status" className="mt-3 flex items-center gap-2.5 text-base text-muted">
              <span className="size-2.5 rounded-full bg-pen motion-safe:animate-pulse" />
              {turn.draft
                ? "Draft. Checking it against the sources"
                : steps.length
                  ? stepLabel(steps.at(-1)!)
                  : "Reading the question"}
            </p>
          </>
        )}
      </div>

      {answer && (
        <>
          <Status answer={answer} question={turn.question} onAsk={onAsk} />
          {answer.citations.length > 0 && (
            <ol aria-label="Sources" className="mt-5 border-t border-line">
              {answer.citations.map((citation) => (
                <li key={citation.number} className="border-b border-line">
                  <button
                    aria-pressed={selected === citation}
                    onClick={() => onSelect(citation)}
                    className="flex w-full gap-3 py-3 text-left hover:text-pen aria-pressed:text-pen"
                  >
                    <span className="font-bold">{citation.number}</span>
                    <span className="min-w-0">
                      <span className="block font-semibold">{citation.title}</span>
                      <span className="line-clamp-2 font-source text-[0.95rem] text-muted">
                        {citation.quote}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          )}
          {answer.pending_action && <Ticket action={answer.pending_action} />}
        </>
      )}
      {steps.length > 0 && (
        <Trace
          steps={steps}
          summary={
            answer
              ? `How this was answered: ${steps.length} ${steps.length === 1 ? "step" : "steps"}, ${ms(answer.latency_ms)}, ${usd(answer.cost_usd)}`
              : `Steps so far: ${steps.length}`
          }
        />
      )}
    </article>
  );
}

function Status(props: { answer: Answer; question: string; onAsk: Props["onAsk"] }) {
  const { answer, question, onAsk } = props;
  if (answer.status === "greeting" || answer.status === "off_topic") return null;
  if (answer.model === "offline" && answer.status === "answered") {
    return (
      <p className="mt-4 text-muted">
        No AI model is connected, so this is the best matching line from the sources, not a written
        answer.
      </p>
    );
  }
  if (answer.status === "answered") {
    return (
      <p className="mt-4 text-muted">
        {answer.verified && (
          <span className="font-semibold text-good">Checked against its sources. </span>
        )}
        {answer.confidence === "low" && "Low confidence, so read the source before you rely on it."}
        {answer.confidence === "medium" && "Medium confidence."}
        {answer.confidence === "high" && "High confidence."}
        {answer.cached && " Reused from an earlier identical question."}
      </p>
    );
  }
  if (answer.pending_action) return null;
  return (
    <button className="button-quiet mt-4" onClick={() => onAsk(`Please open a support ticket about this: ${question.slice(0, 1800)}`)}>
      Open a ticket for the team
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

  return (
    <section aria-label="Support ticket" className="sheet mt-5 p-5">
      <h3 className="font-bold">
        {state === "confirmed"
          ? `Ticket ${number} created`
          : state === "dismissed"
            ? "Ticket not created"
            : "Create this ticket?"}
      </h3>
      <p className="mt-2">{action.summary}</p>
      <p className="mt-1 text-muted">Priority: {action.priority}</p>
      {state === "pending" && (
        <div className="mt-4 flex flex-wrap gap-3">
          <button className="button" disabled={busy} onClick={() => void decide("confirm")}>
            Create ticket
          </button>
          <button className="button-quiet" disabled={busy} onClick={() => void decide("dismiss")}>
            Don&apos;t create it
          </button>
        </div>
      )}
      <p role="alert" className="font-semibold text-bad">
        {error}
      </p>
    </section>
  );
}
