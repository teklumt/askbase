import { getServerSession, type NextAuthOptions } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

type ApiSession = {
  token: string;
  name: string;
  email: string;
  role: "owner" | "member";
  organization: string;
};

declare module "next-auth" {
  interface Session {
    role: "owner" | "member";
    organization: string;
  }
  interface User {
    api: ApiSession;
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    api: ApiSession;
  }
}

export const authOptions: NextAuthOptions = {
  pages: { signIn: "/login" },
  // Matches JWT_TTL_HOURS in the API, so both sessions end together.
  session: { strategy: "jwt", maxAge: 12 * 60 * 60, updateAge: 12 * 60 * 60 },
  providers: [
    CredentialsProvider({
      name: "Email",
      credentials: { email: {}, password: {} },
      async authorize(credentials) {
        const response = await fetch(`${API_URL}/auth/login`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: credentials?.email, password: credentials?.password }),
          cache: "no-store",
        });
        if (response.status === 401 || response.status === 422) return null;
        if (!response.ok) {
          const body = (await response.json().catch(() => null)) as { detail?: string } | null;
          throw new Error(body?.detail ?? "Sign-in isn't working right now. Try again soon.");
        }
        const api = (await response.json()) as ApiSession;
        return { id: api.email, email: api.email, name: api.name, api };
      },
    }),
  ],
  callbacks: {
    // The API token lives in the encrypted, HTTP-only session cookie. The browser's
    // JavaScript only ever sees the fields added in `session` below.
    jwt({ token, user }) {
      if (user) token.api = user.api;
      return token;
    },
    session({ session, token }) {
      session.role = token.api.role;
      session.organization = token.api.organization;
      return session;
    },
  },
};

export const getSession = () => getServerSession(authOptions);
