import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Logo } from "@/components/logo";
import { getSession } from "@/lib/auth";
import { LoginForm } from "./form";
import { SourceDemo } from "./source-demo";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage() {
  if (await getSession()) redirect("/chat");
  return (
    <main className="grid min-h-dvh bg-lamp lg:grid-cols-[minmax(0,1fr)_28rem] xl:grid-cols-[minmax(0,1fr)_32rem]">
      <header className="on-lamp bg-lamp px-5 pt-7 text-lamp-ink sm:px-10 lg:px-14 lg:pt-10">
        <Logo />
        <h1 className="mt-10 max-w-[15ch] text-[3.1rem] leading-[0.98] sm:text-7xl lg:mt-14 xl:text-[5.4rem]">
          Every answer shows you the line it came from
        </h1>
        <p className="mt-6 max-w-[56ch] text-lg text-lamp-muted">
          Ask about a company&apos;s policies, products and orders. Askbase answers from that
          company&apos;s own data, checks itself, and says so when it doesn&apos;t know.
        </p>
      </header>
      <div className="flex items-center bg-lamp px-5 py-9 sm:px-10 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:p-4 lg:pl-0">
        <LoginForm
          demoEmail={process.env.DEMO_MEMBER_EMAIL ?? "demo@trailhead.example"}
          demoPassword={process.env.DEMO_MEMBER_PASSWORD ?? "trailhead-demo"}
          allowSignup={process.env.ALLOW_SIGNUP !== "false"}
        />
      </div>
      <SourceDemo />
    </main>
  );
}
