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
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_27rem] xl:grid-cols-[minmax(0,1fr)_31rem]">
      <header className="on-lamp bg-lamp px-5 pt-7 text-lamp-ink sm:px-10 lg:px-14 lg:pt-10">
        <Logo />
        <h1 className="mt-10 max-w-[17ch] text-[2.6rem] leading-[1.03] sm:text-6xl lg:mt-14 xl:text-7xl">
          Every answer shows you the line it came from
        </h1>
        <p className="mt-6 max-w-[56ch] text-lg text-lamp-muted">
          Ask about a company&apos;s policies, products and orders. Askbase answers from that
          company&apos;s own data, checks itself, and says so when it doesn&apos;t know.
        </p>
      </header>
      <div className="flex items-center bg-lamp px-5 py-9 sm:px-10 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:bg-ground lg:px-12">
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
