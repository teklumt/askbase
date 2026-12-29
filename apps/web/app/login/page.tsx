import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Passage } from "@/components/passage";
import { getSession } from "@/lib/auth";
import { LoginForm } from "./form";

export const metadata: Metadata = { title: "Sign in" };

// A real passage from the demo documents (data/seed/docs/returns-policy.md).
const PASSAGE =
  "You can return most items within 45 days of delivery. The 45 days start on the day the " +
  "carrier marks the parcel as delivered, not the day you placed the order. Items must be " +
  "unused, with tags attached and in the original packaging.";
const QUOTE =
  "The 45 days start on the day the carrier marks the parcel as delivered, not the day you " +
  "placed the order.";

export default async function LoginPage() {
  if (await getSession()) redirect("/chat");
  return (
    <main className="mx-auto grid min-h-dvh max-w-6xl items-center gap-12 px-5 py-10 lg:grid-cols-[1.25fr_1fr] lg:gap-20">
      <section>
        <p className="text-xl font-bold">Askbase</p>
        <h1 className="mt-6 max-w-xl text-4xl leading-[1.1] sm:text-5xl">
          Every answer shows you the line it came from
        </h1>
        <p className="mt-5 max-w-lg text-lg text-muted">
          Ask about a company&apos;s policies, products and orders. Askbase answers from that
          company&apos;s own data, checks itself, and says so when it doesn&apos;t know.
        </p>
        <figure className="sheet mt-9 max-w-xl p-5 sm:p-7">
          <figcaption className="font-bold">
            I ordered on the 1st and got it on the 6th. When does my return period start?
          </figcaption>
          <div className="mt-4 font-source text-[1.05rem] leading-relaxed">
            <Passage text={PASSAGE} quote={QUOTE} />
          </div>
          <p className="mt-4 text-sm text-muted">From Returns Policy, Return window</p>
        </figure>
      </section>
      <LoginForm
        demoEmail={process.env.DEMO_MEMBER_EMAIL ?? "demo@trailhead.example"}
        demoPassword={process.env.DEMO_MEMBER_PASSWORD ?? "trailhead-demo"}
        allowSignup={process.env.ALLOW_SIGNUP !== "false"}
      />
    </main>
  );
}
