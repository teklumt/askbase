"use client";

import { useEffect, useState } from "react";
import { api } from "./api";
import type { Conversation } from "./types";

const CHANGED = "askbase:conversations";

/** The chat calls this after each answer, so the list in the sidebar is up to date. */
export const conversationsChanged = () => window.dispatchEvent(new Event(CHANGED));

export function useConversations(): Conversation[] {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  useEffect(() => {
    const load = () =>
      void api<Conversation[]>("/conversations")
        .then(setConversations)
        .catch(() => undefined);
    load();
    window.addEventListener(CHANGED, load);
    return () => window.removeEventListener(CHANGED, load);
  }, []);
  return conversations;
}
