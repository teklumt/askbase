import type { Metadata } from "next";
import { DocumentView } from "./document";

export const metadata: Metadata = { title: "Document" };

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ quote?: string | string[] }>;
};

export default async function DocumentPage({ params, searchParams }: Props) {
  const { id } = await params;
  const { quote } = await searchParams;
  return <DocumentView id={id} quote={typeof quote === "string" ? quote : undefined} />;
}
