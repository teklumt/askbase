import type { Metadata } from "next";
import { getSession } from "@/lib/auth";
import { Documents } from "./documents";

export const metadata: Metadata = { title: "Documents" };

export default async function DocumentsPage() {
  const session = await getSession();
  return <Documents isOwner={session?.role === "owner"} />;
}
