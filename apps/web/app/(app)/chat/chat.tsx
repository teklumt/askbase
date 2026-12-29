"use client";

import {
  ArrowUp,
  FileText,
  HelpCircle,
  PackageSearch,
  Truck,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Connector } from "@/components/connector";
import { api, message, streamChat } from "@/lib/api";
import { conversationsChanged, useConversations } from "@/lib/conversations";
import type { ChatEvent, Citation, StoredMessage, Turn } from "@/lib/types";
import { Evidence } from "./evidence";
import { TurnView } from "./turn";

const EXAMPLES: [LucideIcon, string, string, string][] = [
  [FileText, "Who pays for return shipping if I live in Hawaii?", "Looks in the documents", "pen-sage"],
  [PackageSearch, "What's your cheapest 4-season tent in stock?", "Filters the catalog", "pen-peach"],
  [Truck, "Where is order TH-10190?", "Reads the order", "pen-lilac"],
  [HelpCircle, "Are dogs allowed in your store?", "Isn't in the documents", "pen-pink"],
];

const newTurn = (question: string): Turn => ({
  question,
  draft: "",
  steps: [],
  answer: null,
  error: null,
});

function apply(turn: Turn, event: ChatEvent): Turn {
  switch (event.type) {
    case "step":
      return { ...turn, steps: [...turn.steps, event] };
    case "draft":
      return { ...turn, draft: turn.draft + event.text };
    case "draft_reset":
      return { ...turn, draft: "" };
    case "result":
      return { ...turn, answer: event.result };
    case "error":
      return { ...turn, error: event.message };
    default:
      return turn;
  }
}

function toTurns(messages: StoredMessage[]): Turn[] {
  const turns: Turn[] = [];
  for (const item of messages) {
    if (item.role === "user") turns.push(newTurn(item.content));
    else {
      const last = turns.at(-1);
      if (last && item.result) {
        last.answer = item.result.answer;
        last.steps = item.result.trace;
      }
    }
  }
  return turns;
}

export function Chat() {
  const wanted = useSearchParams().get("c");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Citation | null>(null);
  // On a phone the source opens as a sheet, so it only opens when asked for.
  const [sheetOpen, setSheetOpen] = useState(false);
  const shown = useRef<string | null>(null);
  // Counts up when another conversation opens, so a late answer isn't added to it.
  const run = useRef(0);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  // The address holds the conversation. The sidebar changes it, and so does a first question.
  useEffect(() => {
    if (wanted === shown.current) return;
    shown.current = wanted;
    const mine = ++run.current;
    const show = (loaded: Turn[], problem = "") => {
      if (mine !== run.current) return;
      setTurns(loaded);
      setSelected(loaded.at(-1)?.answer?.citations[0] ?? null);
      setSheetOpen(false);
      setBusy(false);
      setError(problem);
    };
    if (!wanted) {
      show([]);
      return;
    }
    api<StoredMessage[]>(`/conversations/${wanted}`)
      .then((messages) => show(toTurns(messages)))
      .catch((problem) => show([], message(problem)));
  }, [wanted]);

  useEffect(() => {
    if (turns.length) bottom.current?.scrollIntoView({ block: "end" });
  }, [turns]);

  async function ask(text: string) {
    const asked = text.trim();
    if (!asked || busy) return;
    const mine = run.current;
    setBusy(true);
    setError("");
    setQuestion("");
    setSelected(null);
    setSheetOpen(false);
    setTurns((all) => [...all, newTurn(asked)]);
    const update = (event: ChatEvent) =>
      setTurns((all) => [...all.slice(0, -1), apply(all.at(-1)!, event)]);
    let finished = false;
    try {
      for await (const event of streamChat(asked, shown.current)) {
        if (mine !== run.current) return;
        if (event.type === "start" && shown.current !== event.conversation_id) {
          shown.current = event.conversation_id;
          window.history.replaceState(null, "", `/chat?c=${event.conversation_id}`);
        }
        if (event.type === "result") setSelected(event.result.citations[0] ?? null);
        if (event.type === "result" || event.type === "error") finished = true;
        update(event);
      }
      if (!finished) throw new Error("The connection dropped. Ask again.");
    } catch (problem) {
      if (mine !== run.current) return;
      update({ type: "error", message: message(problem) });
    }
    setBusy(false);
    input.current?.focus({ preventScroll: true });
    conversationsChanged();
  }

  const composer = (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void ask(question);
      }}
    >
      <div className="flex items-end gap-2 rounded-[1.75rem] border border-field bg-paper p-2 shadow-sheet focus-within:border-action focus-within:ring-3 focus-within:ring-action/20">
        <textarea
          ref={input}
          aria-label="Your question"
          placeholder={turns.length ? "Ask a follow-up" : "Ask about a policy, a product or an order"}
          className="field-sizing-content max-h-44 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 text-[1.05rem] outline-none placeholder:text-muted"
          rows={1}
          maxLength={2000}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              void ask(question);
            }
          }}
        />
        <button
          aria-label="Ask"
          className="button size-11 px-0"
          disabled={busy || !question.trim()}
        >
          <ArrowUp size={21} strokeWidth={2.5} aria-hidden />
        </button>
      </div>
    </form>
  );

  if (turns.length === 0) {
    return (
      <main className="mx-auto flex min-h-full max-w-4xl flex-col justify-center px-5 py-10 sm:px-8">
        <h1 className="text-5xl sm:text-6xl">What do you need to know?</h1>
        <p className="mb-8 mt-4 text-lg text-muted">
          Answers come from your documents, catalog and orders, each with its source.
        </p>
        {composer}
        <p role="alert" className="mt-3 font-semibold text-bad empty:hidden">
          {error}
        </p>
        <ul className="mt-8 grid gap-3 sm:grid-cols-2 sm:gap-4">
          {EXAMPLES.map(([Icon, example, note, pen]) => (
            <li key={example}>
              <button
                className={`tile ${pen} flex h-full w-full items-start gap-4 p-4 text-left transition-transform motion-safe:hover:-translate-y-0.5 sm:min-h-36 sm:flex-col sm:justify-between sm:p-5`}
                onClick={() => void ask(example)}
              >
                <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-white/60">
                  <Icon size={20} aria-hidden />
                </span>
                <span>
                  <span className="block text-lg font-semibold leading-snug">
                    {example}
                  </span>
                  <span className="mt-0.5 block opacity-80">{note}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
        <Earlier />
      </main>
    );
  }

  return (
    <div className="grid h-full lg:grid-cols-[minmax(0,1fr)_minmax(20rem,42%)]">
      <main className="relative flex min-h-0 min-w-0 flex-col overflow-y-auto">
        <div className="mx-auto w-full max-w-2xl flex-1 space-y-14 px-5 pb-8 pt-7 sm:px-8 lg:pt-11">
          {turns.map((turn, index) => (
            <TurnView
              key={index}
              turn={turn}
              selected={selected}
              onSelect={(citation) => {
                setSelected(citation);
                setSheetOpen(true);
              }}
              onAsk={(text) => void ask(text)}
            />
          ))}
        </div>
        <div className="sticky bottom-0 bg-linear-to-t from-ground from-70% to-transparent pb-4 pt-6">
          <div className="mx-auto max-w-2xl px-4 sm:px-8">{composer}</div>
        </div>
        <div ref={bottom} />
      </main>
      <Evidence citation={selected} open={sheetOpen} onClose={() => setSheetOpen(false)} />
      {selected && (
        <Connector
          key={`${selected.number} ${selected.quote}`}
          from="[data-selected]"
          to="#source mark"
          within="#source"
        />
      )}
    </div>
  );
}

/** On a wide screen these are in the sidebar. */
function Earlier() {
  const conversations = useConversations();
  if (conversations.length === 0) return null;
  return (
    <section className="mt-8 lg:hidden">
      <h2>Earlier</h2>
      <ul className="mt-2">
        {conversations.slice(0, 10).map((item) => (
          <li key={item.id} className="border-t border-line">
            <Link href={`/chat?c=${item.id}`} className="block truncate py-3 text-muted">
              {item.title}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
