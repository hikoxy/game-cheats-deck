import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";

import worker from "./src/index";

const freshTimestamp = new Date().toISOString();
const flingEntries = [
  {
    id: "fling-main-elden-ring-trainer",
    game_name: "Elden Ring",
    trainer_name: "Elden Ring Trainer",
    origin: "fling_main",
    author: "FLiNG",
    source_url: "https://flingtrainer.com/trainer/elden-ring-trainer/",
    url: "https://flingtrainer.com/trainer/elden-ring-trainer/",
    extension: ".zip",
    live: true,
  },
  {
    id: "fling-archive-alan-wake",
    game_name: "Alan Wake",
    trainer_name: "Alan Wake Trainer",
    origin: "fling_archive",
    author: "FLiNG",
    source_url: "https://archive.flingtrainer.com/Alan.Wake.Trainer-FLiNG.zip",
    url: "https://archive.flingtrainer.com/Alan.Wake.Trainer-FLiNG.zip",
    extension: ".zip",
    live: true,
  },
];

function env() {
  const values = new Map<string, string>([
    ["fling-main-cache-v1", JSON.stringify({ fetched_at: freshTimestamp, entries: [flingEntries[0]] })],
    ["fling-archive-cache-v1", JSON.stringify({ fetched_at: freshTimestamp, entries: [flingEntries[1]] })],
    ["title-translations.json", JSON.stringify({ entries: [] })],
  ]);
  return {
    INDEX: {
      get: vi.fn(async (key: string) => values.get(key) ?? null),
      put: vi.fn(async (key: string, value: string) => {
        values.set(key, value);
      }),
    },
  };
}

function envWithMainUrl(url: string) {
  const custom = env();
  const values = new Map<string, string>([
    ["fling-main-cache-v1", JSON.stringify({ fetched_at: freshTimestamp, entries: [{ ...flingEntries[0], url }] })],
    ["fling-archive-cache-v1", JSON.stringify({ fetched_at: freshTimestamp, entries: [] })],
    ["title-translations.json", JSON.stringify({ entries: [] })],
  ]);
  custom.INDEX.get = vi.fn(async (key: string) => values.get(key) ?? null);
  return custom;
}

afterEach(() => vi.unstubAllGlobals());

describe("public FLiNG v1 API", () => {
  it("uses only the Game Cheats Deck identity in active Worker code", () => {
    const source = readFileSync(new URL("./src/index.ts", import.meta.url), "utf8");

    expect(source).toContain("Game-Cheats-Deck/0.1.0 (+SteamOS Decky)");
    expect(source).not.toMatch(/gcm/i);
  });

  it("returns the cached FLiNG index without authentication or upstream fetch", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await worker.fetch(new Request("https://mirror.local/v1/fling-index?refresh=1"), env());
    const body = (await response.json()) as { entries: Array<{ id: string }> };

    expect(response.status).toBe(200);
    expect(response.headers.get("cache-control")).toBe("public, max-age=300, stale-while-revalidate=3600");
    expect(body.entries.map((entry) => entry.id)).toEqual([
      "fling-archive-alan-wake",
      "fling-main-elden-ring-trainer",
    ]);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("uses the exact product User-Agent for both uncached listing fetches", async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => (
      new Response("<html></html>")
    ));
    vi.stubGlobal("fetch", fetchMock);
    const uncached = env();
    uncached.INDEX.get = vi.fn(async (key: string) => (
      key === "title-translations.json" ? JSON.stringify({ entries: [] }) : null
    ));

    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-index"),
      uncached,
    );

    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      "https://flingtrainer.com/all-trainers/",
      "https://archive.flingtrainer.com/",
    ]);
    expect(fetchMock.mock.calls.map(([, init]) => new Headers(init?.headers).get("user-agent"))).toEqual([
      "Game-Cheats-Deck/0.1.0 (+SteamOS Decky)",
      "Game-Cheats-Deck/0.1.0 (+SteamOS Decky)",
    ]);
  });

  it("resolves a cached main-site entry by id without authentication", async () => {
    const upstreamFetch = vi.fn(async () => new Response(`
      <a href="https://flingtrainer.com/downloads/Elden.Ring.Trainer-FLiNG.zip" target="_self">Download</a>
    `));
    vi.stubGlobal("fetch", upstreamFetch);

    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    );

    expect(response.status).toBe(200);
    expect(upstreamFetch).toHaveBeenCalledWith(
      "https://flingtrainer.com/trainer/elden-ring-trainer/",
      expect.objectContaining({
        headers: expect.objectContaining({
          "user-agent": "Game-Cheats-Deck/0.1.0 (+SteamOS Decky)",
        }),
      }),
    );
    expect(response.headers.get("cache-control")).toBe("private, no-store");
    await expect(response.json()).resolves.toEqual({
      url: "https://flingtrainer.com/downloads/Elden.Ring.Trainer-FLiNG.zip",
      source: "fling_official",
    });
  });

  it("rejects deceptive download hosts containing the FLiNG domain as text", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(`
      <a href="https://evil.example/path/flingtrainer.com/payload.zip" target="_self">Path spoof</a>
      <a href="https://flingtrainer.com.evil.example/payload.zip" target="_self">Host suffix spoof</a>
    `)));

    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    );

    expect(response.status).toBe(502);
    await expect(response.json()).resolves.toEqual({ error: "FLiNG download link not found" });
  });

  it.each([
    "http://flingtrainer.com/payload.zip",
    "https://user:pass@flingtrainer.com/payload.zip",
    "https://flingtrainer.com:444/payload.zip",
    "https://flingtrainer.com.evil.example/payload.zip",
  ])("rejects unsafe official-looking download URL %s", async (unsafeUrl) => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(`
      <a href="${unsafeUrl}" target="_self">Download</a>
    `)));

    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    );

    expect(response.status).toBe(502);
  });

  it("rejects a trainer-page redirect to a non-official host", async () => {
    const redirected = new Response("<a href=\"https://flingtrainer.com/payload.zip\">Download</a>");
    Object.defineProperty(redirected, "url", { value: "https://evil.example/redirected" });
    vi.stubGlobal("fetch", vi.fn(async () => redirected));

    await expect(worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    )).rejects.toThrow(/unsupported FLiNG URL/i);
  });

  it("never requests an untrusted trainer-page redirect hop", async () => {
    const requested: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      requested.push(url);
      if (url === "https://flingtrainer.com/trainer/elden-ring-trainer/") {
        return new Response(null, { status: 302, headers: { location: "https://evil.example/payload" } });
      }
      throw new Error(`untrusted hop requested: ${url}`);
    }));

    await expect(worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    )).rejects.toThrow(/unsupported FLiNG URL/i);

    expect(requested).toEqual(["https://flingtrainer.com/trainer/elden-ring-trainer/"]);
  });

  it("follows at most five validated redirects and detects loops", async () => {
    const requested: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      requested.push(url);
      const hop = Number(new URL(url).searchParams.get("hop") ?? "0");
      return new Response(null, {
        status: 302,
        headers: { location: `https://flingtrainer.com/trainer/elden-ring-trainer/?hop=${hop + 1}` },
      });
    }));

    await expect(worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    )).rejects.toThrow(/too many redirects/i);
    expect(requested).toHaveLength(6);

    requested.length = 0;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      requested.push(url);
      return new Response(null, { status: 302, headers: { location: url } });
    }));
    await expect(worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    )).rejects.toThrow(/redirect loop/i);
    expect(requested).toHaveLength(1);
  });

  it("resolves and validates a relative redirect Location", async () => {
    const requested: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      requested.push(url);
      if (requested.length === 1) {
        return new Response(null, { status: 302, headers: { location: "/trainer/redirected/" } });
      }
      return new Response('<a href="/payload.zip" target="_self">Download</a>');
    }));

    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      env(),
    );

    expect(response.status).toBe(200);
    expect(requested).toEqual([
      "https://flingtrainer.com/trainer/elden-ring-trainer/",
      "https://flingtrainer.com/trainer/redirected/",
    ]);
  });

  it.each([
    "http://flingtrainer.com/trainer/example/",
    "https://user@flingtrainer.com/trainer/example/",
    "https://flingtrainer.com:444/trainer/example/",
    "https://flingtrainer.com.evil.example/trainer/example/",
  ])("rejects unsafe cached trainer page URL %s", async (unsafePageUrl) => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-elden-ring-trainer" }),
      }),
      envWithMainUrl(unsafePageUrl),
    );

    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("returns a cached archive download URL directly", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-archive-alan-wake" }),
      }),
      env(),
    );

    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({
      url: "https://archive.flingtrainer.com/Alan.Wake.Trainer-FLiNG.zip",
      source: "fling_archive",
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects client-supplied URLs and extra JSON fields", async () => {
    for (const body of [
      { url: "https://flingtrainer.com/trainer/elden-ring-trainer/" },
      { id: "fling-main-elden-ring-trainer", url: "https://attacker.example/file.zip" },
      { id: "fling-main-elden-ring-trainer", extra: true },
    ]) {
      const response = await worker.fetch(
        new Request("https://mirror.local/v1/fling-download-url", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify(body),
        }),
        env(),
      );
      expect(response.status).toBe(400);
      expect(response.headers.get("cache-control")).toBe("private, no-store");
    }
  });

  it("rejects empty and overlong ids", async () => {
    for (const id of ["", "   ", "x".repeat(201)]) {
      const response = await worker.fetch(
        new Request("https://mirror.local/v1/fling-download-url", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ id }),
        }),
        env(),
      );
      expect(response.status).toBe(400);
    }
  });

  it("rejects oversized request bodies", async () => {
    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "x".repeat(1025) }),
      }),
      env(),
    );

    expect(response.status).toBe(413);
  });

  it("returns 404 for unknown ids", async () => {
    const response = await worker.fetch(
      new Request("https://mirror.local/v1/fling-download-url", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: "fling-main-unknown" }),
      }),
      env(),
    );

    expect(response.status).toBe(404);
    expect(response.headers.get("cache-control")).toBe("private, no-store");
  });

  it.each([
    ["GET", "/index.json"],
    ["GET", "/source-index.json"],
    ["GET", "/search?q=elden"],
    ["GET", "/source-search?q=elden"],
    ["GET", "/fling-search?q=elden"],
    ["GET", "/fling-index"],
    ["POST", "/download-url"],
    ["POST", "/source-download-url"],
    ["POST", "/fling-download-url"],
    ["POST", "/report"],
    ["GET", "/download/elden-ring?token=legacy"],
  ])("returns 404 for retired %s %s", async (method, path) => {
    const response = await worker.fetch(
      new Request(`https://mirror.local${path}`, {
        method,
        headers: method === "POST" ? { "content-type": "application/json" } : undefined,
        body: method === "POST" ? "{}" : undefined,
      }),
      env(),
    );

    expect(response.status).toBe(404);
  });
});
