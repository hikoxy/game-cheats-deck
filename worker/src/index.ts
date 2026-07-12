export interface MirrorEntry {
  id: string;
  game_name: string;
  trainer_name: string;
  origin: string;
  author?: string;
  version?: string;
  source_url: string;
  object_key?: string;
  sha256?: string;
  size?: number;
  mirrored_at?: string;
  custom_name_en?: string;
  custom_name_zh?: string;
  url?: string;
  extension?: string;
  live?: boolean;
}

interface Env {
  INDEX: {
    get(key: string): Promise<string | null>;
    put(key: string, value: string, options?: { expirationTtl?: number }): Promise<void>;
  };
}

interface TitleTranslation {
  en: string;
  zh?: string;
  aliases?: string[];
  pinyin?: string[];
  source?: string;
  status?: string;
}

interface FlingCacheResult {
  entries: MirrorEntry[];
  fetchedAt?: string;
}

const TITLE_TRANSLATIONS_KEY = "title-translations.json";
const romanNumeralWords: Record<string, string> = {
  ii: "2",
  iii: "3",
  iv: "4",
  vi: "6",
  vii: "7",
  viii: "8",
  ix: "9",
};
const romanNumeralPattern = /(^|[^a-z0-9])(viii|vii|vi|ix|iv|iii|ii)(?=$|[^a-z0-9])/gi;
const FLING_LISTING_URL = "https://flingtrainer.com/all-trainers/";
const FLING_ARCHIVE_URL = "https://archive.flingtrainer.com/";
const FLING_CACHE_KEY = "fling-main-cache-v1";
const FLING_ARCHIVE_CACHE_KEY = "fling-archive-cache-v1";
const FLING_CACHE_TTL_MS = 6 * 60 * 60 * 1000;
const FLING_DOWNLOAD_HOSTS = new Set(["flingtrainer.com", "www.flingtrainer.com"]);
const FLING_OFFICIAL_HOSTS = new Set([...FLING_DOWNLOAD_HOSTS, "archive.flingtrainer.com"]);
const MAX_REQUEST_BODY_BYTES = 1024;
const MAX_ID_LENGTH = 200;
const INDEX_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600";
const PRIVATE_NO_STORE = "private, no-store";
const MAX_REDIRECTS = 5;
const REDIRECT_STATUSES = new Set([301, 302, 303, 307, 308]);
const USER_AGENT = "Game-Cheats-Deck/0.1.0 (+SteamOS Decky)";

function isOfficialFlingUrl(value: string, allowedHosts = FLING_OFFICIAL_HOSTS): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "https:"
      && !url.username
      && !url.password
      && !url.port
      && allowedHosts.has(url.hostname.toLowerCase());
  } catch {
    return false;
  }
}

function requireOfficialFlingUrl(value: string, allowedHosts = FLING_OFFICIAL_HOSTS): URL {
  if (!isOfficialFlingUrl(value, allowedHosts)) throw new Error("unsupported FLiNG URL");
  return new URL(value);
}

async function fetchOfficialFling(
  value: string,
  allowedHosts: Set<string>,
  init: RequestInit,
): Promise<Response> {
  let current = requireOfficialFlingUrl(value, allowedHosts);
  const visited = new Set<string>([current.toString()]);
  for (let redirects = 0; ; redirects += 1) {
    const response = await fetch(current.toString(), { ...init, redirect: "manual" });
    if (response.url) requireOfficialFlingUrl(response.url, allowedHosts);
    if (!REDIRECT_STATUSES.has(response.status)) return response;
    if (redirects >= MAX_REDIRECTS) throw new Error("too many redirects for FLiNG");
    const location = response.headers.get("location");
    if (!location) throw new Error("invalid FLiNG redirect Location");
    let next: URL;
    try {
      next = requireOfficialFlingUrl(new URL(location, current).toString(), allowedHosts);
    } catch {
      throw new Error("unsupported FLiNG URL in redirect");
    }
    const normalized = next.toString();
    if (visited.has(normalized)) throw new Error("FLiNG redirect loop detected");
    visited.add(normalized);
    current = next;
  }
}

function json(data: unknown, init: ResponseInit = {}): Response {
  return new Response(JSON.stringify(data), {
    ...init,
    headers: {
      "content-type": "application/json; charset=utf-8",
      ...(init.headers ?? {}),
    },
  });
}

async function readTitleTranslations(env: Env): Promise<TitleTranslation[]> {
  const raw = await env.INDEX.get(TITLE_TRANSLATIONS_KEY);
  if (!raw) return [];
  const parsed = JSON.parse(raw);
  return Array.isArray(parsed) ? parsed : parsed.entries ?? [];
}

function compact(value: string): string {
  return value
    .toLowerCase()
    .replace(/&/g, "and")
    .replace(romanNumeralPattern, (_match, prefix: string, roman: string) => `${prefix}${romanNumeralWords[roman.toLowerCase()]}`)
    .replace(/[^\p{Letter}\p{Number}]+/gu, "");
}

function translationTermsForEntry(entry: MirrorEntry, translations: TitleTranslation[]): string[] {
  const entryGame = compact(entry.game_name);
  const trainerGame = compact(entry.trainer_name.replace(/\s+trainer$/i, ""));
  const terms: string[] = [];

  for (const translation of translations) {
    const translatedGame = compact(translation.en);
    if (translatedGame !== entryGame && translatedGame !== trainerGame) continue;
    terms.push(
      translation.zh ?? "",
      ...(translation.aliases ?? []),
      ...(translation.pinyin ?? []),
    );
  }
  return terms.filter(Boolean);
}

function matches(entry: MirrorEntry, query: string, translations: TitleTranslation[] = []): boolean {
  const terms = [
    entry.game_name,
    entry.trainer_name,
    entry.origin,
    entry.author,
    entry.custom_name_en,
    entry.custom_name_zh,
    ...translationTermsForEntry(entry, translations),
  ].filter(Boolean) as string[];
  const rawQuery = query.toLowerCase();
  const compactQuery = compact(query);
  if (!rawQuery && !compactQuery) return false;

  return terms.some((term) => {
    const rawTerm = term.toLowerCase();
    return rawTerm.includes(rawQuery) || compact(term).includes(compactQuery);
  });
}

function decodeHtml(value: string): string {
  const named: Record<string, string> = {
    amp: "&",
    apos: "'",
    lt: "<",
    gt: ">",
    nbsp: " ",
    quot: '"',
  };
  return value
    .replace(/&#x([0-9a-f]+);/gi, (_, hex: string) => String.fromCodePoint(Number.parseInt(hex, 16)))
    .replace(/&#(\d+);/g, (_, decimal: string) => String.fromCodePoint(Number.parseInt(decimal, 10)))
    .replace(/&([a-z]+);/gi, (entity, name: string) => named[name.toLowerCase()] ?? entity)
    .replace(/\s+/g, " ")
    .trim();
}

function stripTags(value: string): string {
  return value.replace(/<[^>]+>/g, "");
}

function slug(value: string): string {
  return value
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function trainerTitleForGame(gameName: string): string {
  return /\btrainer$/i.test(gameName) ? gameName : `${gameName} Trainer`;
}

function hrefFromAttributes(attributes: string): string | null {
  const match = attributes.match(/\bhref\s*=\s*(["'])(.*?)\1/i) ?? attributes.match(/\bhref\s*=\s*([^\s>]+)/i);
  return match ? decodeHtml(match[2] ?? match[1]) : null;
}

function parseFlingListing(html: string, fetchedAt: string): MirrorEntry[] {
  const seen = new Set<string>();
  const entries: MirrorEntry[] = [];
  const anchorPattern = /<a\b([^>]*)>([\s\S]*?)<\/a>/gi;
  for (const match of html.matchAll(anchorPattern)) {
    const href = hrefFromAttributes(match[1]);
    const trainerName = decodeHtml(stripTags(match[2]));
    if (!href || !/\/trainer\//i.test(href) || !/\btrainer$/i.test(trainerName)) continue;

    const url = new URL(href, FLING_LISTING_URL).toString();
    if (!isOfficialFlingUrl(url, FLING_DOWNLOAD_HOSTS)) continue;
    const key = url.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);

    entries.push({
      id: `fling-main-${slug(trainerName)}`,
      game_name: trainerName.replace(/\s+trainer$/i, ""),
      trainer_name: trainerName,
      origin: "fling_main",
      author: "FLiNG",
      source_url: url,
      url,
      extension: ".zip",
      live: true,
      mirrored_at: fetchedAt,
    });
  }
  return entries;
}

function parseFlingArchiveGameName(rawName: string): string {
  return decodeHtml(rawName)
    .replace(/\\/g, "/")
    .split("/")
    .pop()!
    .replace(/\.(zip|rar|7z|exe)$/i, "")
    .replace(/-?fling$/i, "")
    .replace(/[._]+/g, " ")
    .replace(/\s+/g, " ")
    .replace(/\s+v\d[\s\S]*$/i, "")
    .replace(/\s+\d+\.\d+\.\d+[\s\S]*$/i, "")
    .replace(/\s+plus\s+\d+[\s\S]*$/i, "")
    .replace(/\s+build\s+\d+[\s\S]*$/i, "")
    .replace(/\s+update\s+\d+[\s\S]*$/i, "")
    .replace(/\s+\(update\s[\s\S]*$/i, "")
    .replace(/\s+early access\s[\s\S]*$/i, "")
    .replace(/\s+trainer[\s\S]*$/i, "")
    .trim();
}

function parseFlingArchiveListing(html: string, fetchedAt: string): MirrorEntry[] {
  const seen = new Set<string>();
  const entries: MirrorEntry[] = [];
  const anchorPattern = /<a\b([^>]*)>([\s\S]*?)<\/a>/gi;
  for (const match of html.matchAll(anchorPattern)) {
    const attributes = match[1];
    if (!/\btarget\s*=\s*(["'])_self\1/i.test(attributes)) continue;

    const href = hrefFromAttributes(attributes);
    if (!href) continue;
    const url = new URL(href, FLING_ARCHIVE_URL).toString();
    if (!isOfficialFlingUrl(url, new Set(["archive.flingtrainer.com"]))) continue;
    const key = url.toLowerCase();
    if (seen.has(key)) continue;

    const rawName = stripTags(match[2]) || href;
    const gameName = parseFlingArchiveGameName(rawName);
    if (!gameName) continue;
    seen.add(key);

    entries.push({
      id: `fling-archive-${slug(gameName)}`,
      game_name: gameName,
      trainer_name: trainerTitleForGame(gameName),
      origin: "fling_archive",
      author: "FLiNG",
      source_url: url,
      url,
      extension: url.toLowerCase().endsWith(".rar") ? ".rar" : ".zip",
      live: true,
      mirrored_at: fetchedAt,
    });
  }
  return entries;
}

async function readCachedFlingEntries(
  env: Env,
  cacheKey: string,
  listingUrl: string,
  parseListing: (html: string, fetchedAt: string) => MirrorEntry[],
  errorLabel: string,
): Promise<FlingCacheResult> {
  const cached = await env.INDEX.get(cacheKey);
  let stale: FlingCacheResult | null = null;
  if (cached) {
    const parsed = JSON.parse(cached) as { fetched_at?: string; entries?: MirrorEntry[] };
    if (Array.isArray(parsed.entries)) {
      stale = { entries: parsed.entries, fetchedAt: parsed.fetched_at };
    }
    const fetchedAt = parsed.fetched_at ? Date.parse(parsed.fetched_at) : 0;
    if (stale && Date.now() - fetchedAt < FLING_CACHE_TTL_MS) return stale;
  }

  try {
    const response = await fetchOfficialFling(listingUrl, FLING_OFFICIAL_HOSTS, {
      headers: {
        "user-agent": USER_AGENT,
        accept: "text/html",
      },
    });
    if (!response.ok) throw new Error(`${errorLabel} returned ${response.status}`);

    const fetchedAt = new Date().toISOString();
    const entries = parseListing(await response.text(), fetchedAt);
    await env.INDEX.put(
      cacheKey,
      JSON.stringify({ fetched_at: fetchedAt, entries }),
    );
    return { entries, fetchedAt };
  } catch (error) {
    if (stale) return stale;
    throw error;
  }
}

function mergeFlingEntries(mainEntries: MirrorEntry[], archiveEntries: MirrorEntry[]): MirrorEntry[] {
  const byGame = new Map<string, MirrorEntry>();
  for (const entry of archiveEntries) byGame.set(compact(entry.game_name), entry);
  for (const entry of mainEntries) byGame.set(compact(entry.game_name), entry);
  return [...byGame.values()];
}

function newestFetchedAt(...values: Array<string | undefined>): string | undefined {
  return values
    .filter(Boolean)
    .sort((left, right) => Date.parse(right as string) - Date.parse(left as string))[0];
}

async function readFlingIndex(env: Env): Promise<{ entries: MirrorEntry[]; fetched_at?: string }> {
  let main: FlingCacheResult = { entries: [] };
  let archive: FlingCacheResult = { entries: [] };
  let firstError: unknown = null;

  try {
    main = await readCachedFlingEntries(
      env,
      FLING_CACHE_KEY,
      FLING_LISTING_URL,
      parseFlingListing,
      "FLiNG listing",
    );
  } catch (error) {
    firstError = error;
  }

  try {
    archive = await readCachedFlingEntries(
      env,
      FLING_ARCHIVE_CACHE_KEY,
      FLING_ARCHIVE_URL,
      parseFlingArchiveListing,
      "FLiNG archive listing",
    );
  } catch (error) {
    if (!main.entries.length) firstError = firstError ?? error;
  }

  if (!main.entries.length && !archive.entries.length && firstError) throw firstError;
  return {
    entries: mergeFlingEntries(main.entries, archive.entries),
    fetched_at: newestFetchedAt(main.fetchedAt, archive.fetchedAt),
  };
}

async function readFlingEntries(env: Env): Promise<MirrorEntry[]> {
  return (await readFlingIndex(env)).entries;
}

async function resolveFlingDownloadUrl(pageUrl: string): Promise<string | null> {
  requireOfficialFlingUrl(pageUrl, FLING_DOWNLOAD_HOSTS);
  const response = await fetchOfficialFling(pageUrl, FLING_DOWNLOAD_HOSTS, {
    headers: {
      "user-agent": USER_AGENT,
      accept: "text/html",
    },
  });
  if (!response.ok) throw new Error(`FLiNG trainer page returned ${response.status}`);

  const html = await response.text();
  const candidates: string[] = [];
  const anchorPattern = /<a\b([^>]*)>/gi;
  for (const match of html.matchAll(anchorPattern)) {
    const attributes = match[1];
    const href = hrefFromAttributes(attributes);
    if (!href) continue;
    const candidateUrl = new URL(href, pageUrl);
    const absolute = candidateUrl.toString();
    const lower = absolute.toLowerCase();
    if (!isOfficialFlingUrl(absolute, FLING_DOWNLOAD_HOSTS)) continue;
    if (lower === pageUrl.toLowerCase()) continue;
    if (/\.zip(?:[?#]|$)/i.test(lower)) candidates.unshift(absolute);
    else if (/\btarget\s*=\s*(["'])_self\1/i.test(attributes)) candidates.push(absolute);
  }
  return candidates[0] ?? null;
}

async function handleFlingDownloadUrl(request: Request, env: Env): Promise<Response> {
  const declaredLength = Number(request.headers.get("content-length") ?? "0");
  if (declaredLength > MAX_REQUEST_BODY_BYTES) {
    return json({ error: "request body too large" }, { status: 413, headers: { "cache-control": PRIVATE_NO_STORE } });
  }
  const rawBody = await request.arrayBuffer();
  if (rawBody.byteLength > MAX_REQUEST_BODY_BYTES) {
    return json({ error: "request body too large" }, { status: 413, headers: { "cache-control": PRIVATE_NO_STORE } });
  }

  let body: unknown;
  try {
    body = JSON.parse(new TextDecoder().decode(rawBody));
  } catch {
    return json({ error: "invalid JSON" }, { status: 400, headers: { "cache-control": PRIVATE_NO_STORE } });
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return json({ error: "body must contain only id" }, { status: 400, headers: { "cache-control": PRIVATE_NO_STORE } });
  }
  const keys = Object.keys(body);
  const id = (body as { id?: unknown }).id;
  if (keys.length !== 1 || keys[0] !== "id" || typeof id !== "string" || !id.trim() || id.length > MAX_ID_LENGTH) {
    return json({ error: "body must contain only a non-empty id" }, { status: 400, headers: { "cache-control": PRIVATE_NO_STORE } });
  }

  const pageUrl = (await readFlingEntries(env)).find((entry) => entry.id === id)?.url;
  if (!pageUrl) {
    return json({ error: "FLiNG trainer not found" }, { status: 404, headers: { "cache-control": PRIVATE_NO_STORE } });
  }

  if (!isOfficialFlingUrl(pageUrl)) {
    return json({ error: "unsupported FLiNG URL" }, { status: 400, headers: { "cache-control": PRIVATE_NO_STORE } });
  }
  const host = new URL(pageUrl).hostname.toLowerCase();
  if (host === "archive.flingtrainer.com") {
    return json({ url: pageUrl, source: "fling_archive" }, { headers: { "cache-control": PRIVATE_NO_STORE } });
  }
  if (host !== "flingtrainer.com" && host !== "www.flingtrainer.com") {
    return json({ error: "unsupported FLiNG URL" }, { status: 400, headers: { "cache-control": PRIVATE_NO_STORE } });
  }

  const downloadUrl = await resolveFlingDownloadUrl(pageUrl);
  if (!downloadUrl) {
    return json({ error: "FLiNG download link not found" }, { status: 502, headers: { "cache-control": PRIVATE_NO_STORE } });
  }
  return json({ url: downloadUrl, source: "fling_official" }, { headers: { "cache-control": PRIVATE_NO_STORE } });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/v1/fling-index") {
      return json(await readFlingIndex(env), { headers: { "cache-control": INDEX_CACHE_CONTROL } });
    }
    if (request.method === "POST" && url.pathname === "/v1/fling-download-url") {
      return handleFlingDownloadUrl(request, env);
    }

    return json({ error: "not found" }, { status: 404, headers: { "cache-control": PRIVATE_NO_STORE } });
  },
};
