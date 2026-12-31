import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, session, tokenStore } from "./api";

const json = (body: unknown, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
const proxyPage = () => new Response("<h1>504</h1>", { status: 504, headers: { "Content-Type": "text/html" } });

describe("api", () => {
  let calls: string[];
  const answer = (handler: (path: string, n: number) => Response) => {
    calls = [];
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      calls.push(path);
      return handler(path, calls.filter((c) => c === path).length);
    }));
  };
  beforeEach(() => tokenStore.set(null));
  afterEach(() => vi.unstubAllGlobals());

  it("waits for a sleeping server and repeats a read", async () => {
    answer((path, n) => (path === "/api/health" ? json({ status: "ok" }) : n === 1 ? proxyPage() : json({ total: 5 })));
    await expect(api("/api/insights/overview")).resolves.toEqual({ total: 5 });
    expect(calls).toEqual(["/api/insights/overview", "/api/health", "/api/insights/overview"]);
  });

  it("never repeats a POST that could save an expense twice", async () => {
    answer(() => proxyPage());
    await expect(api("/api/expenses", { method: "POST", json: {} })).rejects.toThrow("didn't answer in time");
    expect(calls).toEqual(["/api/expenses"]);
  });

  it("does not treat the API's own 503 as a sleeping server", async () => {
    answer(() => json({ detail: "The database can't be reached" }, 503));
    await expect(api("/api/expenses")).rejects.toThrow("The database can't be reached");
    expect(calls).toHaveLength(1);
  });

  it("explains a rate limit", async () => {
    answer(() => json({}, 429, { "Retry-After": "600" }));
    await expect(api("/api/expenses")).rejects.toThrow("Too many requests. Try again in 10 minutes.");
  });

  it("ends the session on 401, but not on a server problem", async () => {
    session.onExpired = vi.fn();
    tokenStore.set("t");
    answer(() => json({ detail: "x" }, 503));
    await expect(api("/api/auth/me")).rejects.toThrow();
    expect(tokenStore.get()).toBe("t");
    answer(() => json({ detail: "expired" }, 401));
    await expect(api("/api/auth/me")).rejects.toThrow();
    expect(tokenStore.get()).toBeNull();
    expect(session.onExpired).toHaveBeenCalledOnce();
  });
});
