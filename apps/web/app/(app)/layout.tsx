import { redirect } from "next/navigation";
import { Nav } from "@/components/nav";
import { getSession } from "@/lib/auth";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const session = await getSession();
  if (!session) redirect("/login");
  return (
    <div className="flex min-h-dvh flex-col">
      <Nav organization={session.organization} isOwner={session.role === "owner"} />
      {children}
    </div>
  );
}
