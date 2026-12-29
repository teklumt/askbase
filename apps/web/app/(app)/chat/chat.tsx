"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, message, streamChat } from "@/lib/api";
import type { ChatEvent, Citation, Conversation, StoredMessage, Turn } from "@/lib/types";
import { Evidence } from "./evidence";
import { TurnView } from "./turn";

const EXAMPLES = [
  "Who pays for return shipping if I live in Hawaii?",
  "What's your cheapest 4-season tent in stock?",
  "Where is order TH-10190?",
  "Are dogs allowed in your store?",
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
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Citation | null>(null);
  // On a phone the source opens as a sheet, so it only opens when asked for.
  const [sheetOpen, setSheetOpen] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const loadConversations = useCallback(
    () =>
      api<Conversation[]>("/conversations")
        .then(setConversations)
        .catch(() => undefined),
    [],
  );
  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    if (turns.length) bottom.current?.scrollIntoView({ block: "nearest" });
  }, [turns]);

  async function ask(text: string) {
    const asked = text.trim();
    if (!asked || busy) return;
    setBusy(true);
    setError("");
    setQuestion("");
    setSelected(null);
    setTurns((all) => [...all, newTurn(asked)]);
    const update = (event: ChatEvent) =>
      setTurns((all) => [...all.slice(0, -1), apply(all.at(-1)!, event)]);
    let finished = false;
    try {
      for await (const event of streamChat(asked, conversationId)) {
        if (event.type === "start") setConversationId(event.conversation_id);
        if (event.type === "result") setSelected(event.result.citations[0] ?? null);
        if (event.type === "result" || event.type === "error") finished = true;
        update(event);
      }
      if (!finished) throw new Error("The connection dropped. Ask again.");
    } catch (problem) {
      update({ type: "error", message: message(problem) });
    }
    setBusy(false);
    input.current?.focus({ preventScroll: true });
    void loadConversations();
  }

  async function open(id: string) {
    setError("");
    try {
      const loaded = toTurns(await api<StoredMessage[]>(`/conversations/${id}`));
      setTurns(loaded);
      setConversationId(id);
      setSelected(loaded.at(-1)?.answer?.citations[0] ?? null);
      setSheetOpen(false);
    } catch (problem) {
      setError(message(problem));
    }
  }

  function startOver() {
    setTurns([]);
    setConversationId(null);
    setSelected(null);
    setSheetOpen(false);
    setError("");
    input.current?.focus();
  }

  function choose(citation: Citation) {
    setSelected(citation);
    setSheetOpen(true);
  }

  const history = (
    <ul>
      {conversations.map((item) => (
        <li key={item.id}>
          <button
            disabled={busy}
            aria-current={item.id === conversationId ? "true" : undefined}
            onClick={() => void open(item.id)}
            className="w-full truncate border-l-3 border-transparent px-3 py-2 text-left text-muted hover:text-ink aria-[current]:border-pen aria-[current]:font-semibold aria-[current]:text-ink"
          >
            {item.title}
          </button>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="mx-auto grid w-full max-w-7xl flex-1 lg:grid-cols-[13rem_minmax(0,1fr)_24rem]">
      <aside className="hidden py-6 pl-3 lg:block">
        <button className="button-quiet mx-3 mb-5" onClick={startOver} disabled={busy}>
          New question
        </button>
        {conversations.length > 0 && <h2 className="px-3 pb-1 text-base">Earlier</h2>}
        {history}
      </aside>

      <main className="flex min-w-0 flex-col px-4 sm:px-8">
        <div className="flex-1 py-6 sm:py-8">
          {turns.length > 0 || conversations.length > 0 ? (
            <div className="mb-6 flex items-start gap-3 lg:hidden">
              {turns.length > 0 && (
                <button className="button-quiet" onClick={startOver} disabled={busy}>
                  New question
                </button>
              )}
              {conversations.length > 0 && (
                <details className="min-w-0 flex-1">
                  <summary className="py-2.5 font-semibold">Earlier</summary>
                  {history}
                </details>
              )}
            </div>
          ) : null}
          {turns.length === 0 ? (
            <div className="max-w-2xl lg:pt-10">
              <h1>What do you need to know?</h1>
              <p className="mt-3 text-lg text-muted">
                Ask about policies, products or an order. Each answer comes with its sources.
              </p>
              <ul className="mt-8 border-t border-line">
                {EXAMPLES.map((example) => (
                  <li key={example} className="border-b border-line">
                    <button
                      className="w-full py-3.5 text-left text-lg hover:text-pen"
                      onClick={() => void ask(example)}
                    >
                      {example}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="max-w-2xl space-y-12">
              {turns.map((turn, index) => (
                <TurnView
                  key={index}
                  turn={turn}
                  selected={selected}
                  onSelect={choose}
                  onAsk={(text) => void ask(text)}
                />
              ))}
            </div>
          )}
          <div ref={bottom} />
        </div>

        <form
          className="sticky bottom-0 bg-ground pb-4 pt-2"
          onSubmit={(event) => {
            event.preventDefault();
            void ask(question);
          }}
        >
          <p role="alert" className="font-semibold text-bad">
            {error}
          </p>
          <div className="flex max-w-2xl items-end gap-2 rounded-lg border border-[#8290aa] bg-paper p-1.5 focus-within:border-pen">
            <textarea
              ref={input}
              aria-label="Your question"
              placeholder="Ask a question"
              className="field-sizing-content max-h-40 min-h-11 flex-1 resize-none bg-transparent px-2.5 py-2.5 outline-none"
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
            <button className="button" disabled={busy || !question.trim()}>
              Ask
            </button>
          </div>
        </form>
      </main>

      <Evidence citation={selected} open={sheetOpen} onClose={() => setSheetOpen(false)} />
    </div>
  );
}
