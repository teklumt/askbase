// Starts the built server the way an MCP client does, against a small fake Askbase API.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { after, before, test } from "node:test";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const seen = [];
let api;
let client;

before(async () => {
  api = createServer(async (request, response) => {
    let body = "";
    for await (const part of request) body += part;
    seen.push({ url: request.url, auth: request.headers.authorization, body: JSON.parse(body) });
    const denied = body.includes("TH-0");
    response.writeHead(denied ? 401 : 200, { "Content-Type": "application/json" });
    response.end(JSON.stringify(denied ? { detail: "Key revoked" } : { sources: [{ id: "D1" }] }));
  });
  await new Promise((resolve) => api.listen(0, "127.0.0.1", resolve));
  client = new Client({ name: "test", version: "1" });
  await client.connect(
    new StdioClientTransport({
      command: process.execPath,
      args: ["dist/index.js"],
      env: {
        PATH: process.env.PATH,
        ASKBASE_API_URL: `http://127.0.0.1:${api.address().port}/`,
        ASKBASE_API_KEY: "ask_test",
      },
      stderr: "ignore",
    }),
  );
});

after(async () => {
  await client.close();
  api.close();
});

test("offers three read-only tools and no way to write", async () => {
  const { tools } = await client.listTools();
  assert.deepEqual(tools.map((tool) => tool.name).sort(), [
    "get_order",
    "query_catalog",
    "search_docs",
  ]);
  assert.ok(tools.every((tool) => tool.annotations.readOnlyHint));
});

test("passes calls and the key on to the API", async () => {
  const result = await client.callTool({ name: "search_docs", arguments: { query: "ropes" } });
  assert.match(result.content[0].text, /D1/);
  const last = seen.at(-1);
  assert.equal(last.url, "/tools/search_docs");
  assert.equal(last.auth, "Bearer ask_test");
});

test("fills in catalog defaults", async () => {
  await client.callTool({ name: "query_catalog", arguments: { category: "tents" } });
  assert.deepEqual(seen.at(-1).body, {
    text: null,
    category: "tents",
    brand: null,
    min_price: null,
    max_price: null,
    in_stock_only: false,
    specs: [],
    sort: "price_asc",
    limit: 10,
  });
});

test("reports API errors to the model", async () => {
  const result = await client.callTool({ name: "get_order", arguments: { order_id: "TH-0" } });
  assert.equal(result.isError, true);
  assert.match(result.content[0].text, /401: Key revoked/);
});
