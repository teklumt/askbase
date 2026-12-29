import type { Metadata } from "next";
import { Chat } from "./chat";

export const metadata: Metadata = { title: "Ask" };

export default function ChatPage() {
  return <Chat />;
}
