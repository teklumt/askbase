import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getSession } from "@/lib/auth";
import { Admin } from "./admin";

export const metadata: Metadata = { title: "Admin" };

export default async function AdminPage() {
  // The API checks the role again on every call. This only avoids showing an empty page.
  if ((await getSession())?.role !== "owner") redirect("/chat");
  return <Admin />;
}
