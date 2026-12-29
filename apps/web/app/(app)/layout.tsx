import { redirect } from "next/navigation";
import { Suspense } from "react";
import { Shell } from "@/components/shell";
import { getSession } from "@/lib/auth";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const session = await getSession();
  if (!session) redirect("/login");
  return (
    <Suspense>
      <Shell
        organization={session.organization}
        name={session.user?.name ?? ""}
        isOwner={session.role === "owner"}
      >
        {children}
      </Shell>
    </Suspense>
  );
}
