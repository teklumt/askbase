"use client";

import { signIn } from "next-auth/react";
import { useState } from "react";
import { message, postJson } from "@/lib/api";

type Props = { demoEmail: string; demoPassword: string; allowSignup: boolean };

export function LoginForm({ demoEmail, demoPassword, allowSignup }: Props) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function enter(email: string, password: string) {
    const result = await signIn("credentials", { email, password, redirect: false });
    if (result?.ok && !result.error) {
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load picks up the new session
      window.location.assign("/chat");
      return;
    }
    throw new Error(
      !result?.error || result.error === "CredentialsSignin"
        ? "That email and password don't match."
        : result.error,
    );
  }

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (problem) {
      setError(message(problem));
      setBusy(false);
    }
  }

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    void run(async () => {
      if (mode === "signup") await postJson("/auth/signup", form);
      await enter(form.email!, form.password!);
    });
  }

  const signup = mode === "signup";
  return (
    <section
      aria-label={signup ? "Create an organization" : "Sign in"}
      className="flex w-full flex-col justify-center rounded-[2rem] bg-paper p-6 text-ink sm:p-9 lg:h-full lg:px-12"
    >
      <h2 className="text-3xl">Try the demo company</h2>
      <p className="mt-2 text-muted">
        You&apos;ll be a member of Trailhead Supply, an outdoor shop that doesn&apos;t exist. All of
        its data is made up. Questions are saved, so leave out personal details.
      </p>
      <button
        className="button mt-5 min-h-14 w-full text-lg"
        disabled={busy}
        onClick={() => void run(() => enter(demoEmail, demoPassword))}
      >
        Open the demo
      </button>
      <p role="alert" className="mt-3 font-semibold text-bad empty:hidden">
        {error}
      </p>

      <form onSubmit={submit} className="mt-8 space-y-4 border-t border-line pt-7">
        <h2>{signup ? "Create an organization" : "Sign in to your organization"}</h2>
        {signup && (
          <>
            <Field label="Organization" name="organization" autoComplete="organization" />
            <Field label="Your name" name="name" autoComplete="name" />
          </>
        )}
        <Field label="Email" name="email" type="email" autoComplete="email" />
        <Field
          label={signup ? "Password, at least 10 characters" : "Password"}
          name="password"
          type="password"
          minLength={signup ? 10 : undefined}
          autoComplete={signup ? "new-password" : "current-password"}
        />
        <button className="button-quiet w-full" disabled={busy}>
          {signup ? "Create organization" : "Sign in"}
        </button>
      </form>
      {allowSignup && (
        <button className="link mt-5 self-start" onClick={() => setMode(signup ? "signin" : "signup")}>
          {signup ? "Sign in instead" : "Create an organization"}
        </button>
      )}
    </section>
  );
}

function Field({ label, ...input }: { label: string } & React.ComponentProps<"input">) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{label}</span>
      <input className="field" required {...input} />
    </label>
  );
}
