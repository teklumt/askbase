export type Citation = {
  number: number;
  kind: "document" | "product" | "order";
  title: string;
  quote: string;
  document_id: string | null;
  chunk_id: string | null;
};

export type PendingAction = {
  id: string;
  summary: string;
  priority: "low" | "normal" | "high";
  state?: "pending" | "confirmed" | "dismissed";
  ticket_number?: number | null;
};

export type Answer = {
  request_id: string;
  status: "answered" | "not_found" | "unverified" | "off_topic" | "greeting";
  answer: string;
  citations: Citation[];
  confidence: "high" | "medium" | "low";
  actions_taken: string[];
  pending_action: PendingAction | null;
  verified: boolean;
  cached: boolean;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  latency_ms: number;
};

export type Step = {
  type: "step";
  kind: "route" | "llm" | "tool" | "verify" | "guardrail" | "fallback" | "cache";
  label: string;
  ms: number;
  model?: string;
  input_tokens?: number;
  cached_tokens?: number;
  output_tokens?: number;
  cost_usd?: number;
  arguments?: Record<string, unknown>;
  problems?: string[];
};

export type ChatEvent =
  | { type: "start"; conversation_id: string }
  | { type: "draft"; text: string }
  | { type: "draft_reset" }
  | { type: "result"; result: Answer }
  | { type: "error"; message: string }
  | Step;

export type Turn = {
  question: string;
  draft: string;
  steps: Step[];
  answer: Answer | null;
  error: string | null;
};

export type StoredMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  result: { answer: Answer; trace: Step[] } | null;
};

export type Conversation = { id: string; title: string; updated_at: string };

export type DocumentRow = {
  id: string;
  title: string;
  source_type: string;
  source_key: string;
  status: "queued" | "processing" | "ready" | "failed";
  error: string | null;
  chunk_count: number;
  flagged: boolean;
  updated_at: string;
};

export type DocumentDetail = DocumentRow & {
  chunks: { id: string; heading: string; content: string; flagged: boolean }[];
};
