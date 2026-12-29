import { getToken } from "next-auth/jwt";
import type { NextRequest } from "next/server";
import { API_URL } from "@/lib/auth";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

/**
 * Passes browser requests on to the API and adds the token from the session cookie, so the
 * token never reaches the page. Streams both ways, which the chat needs.
 */
async function forward(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const session = await getToken({ req: request });
  if (!session && path.join("/") !== "auth/signup") {
    return Response.json({ detail: "Sign in to continue." }, { status: 401 });
  }

  const headers = new Headers();
  if (session) headers.set("Authorization", `Bearer ${session.api.token}`);
  const type = request.headers.get("content-type");
  if (type) headers.set("Content-Type", type);

  const target = `${API_URL}/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;
  const hasBody = request.method !== "GET" && request.body !== null;
  let response: Response;
  try {
    response = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      cache: "no-store",
      ...(hasBody ? { duplex: "half" } : {}),
    } as RequestInit);
  } catch {
    return Response.json({ detail: "The server can't be reached. Try again." }, { status: 502 });
  }
  return new Response(response.body, {
    status: response.status,
    headers: {
      "Content-Type": response.headers.get("content-type") ?? "application/json",
      "Cache-Control": "no-cache, no-transform",
    },
  });
}

export { forward as DELETE, forward as GET, forward as POST };
