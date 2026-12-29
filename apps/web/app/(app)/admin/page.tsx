import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { API_URL, getSession } from "@/lib/auth";
import { Admin } from "./admin";

export const metadata: Metadata = { title: "Admin" };

export default async function AdminPage() {
  // The API checks the role again on every call. This only avoids showing an empty page.
  if ((await getSession())?.role !== "owner") redirect("/chat");
  // Inside Docker the API has a name that only works there.
  const publicUrl = process.env.PUBLIC_API_URL ?? API_URL.replace("//api:", "//localhost:");
  return <Admin apiUrl={publicUrl} />;
}
