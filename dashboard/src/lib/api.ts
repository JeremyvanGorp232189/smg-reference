// Client-side API helper. Every call is same-origin to the FastAPI service and
// carries the bearer token the user pastes once (kept only in this browser's
// localStorage). Nothing renders without it.

const TOKEN_KEY = "smg_token";

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setToken(value: string): void {
  localStorage.setItem(TOKEN_KEY, value.trim());
}

function headers(json = false): Record<string, string> {
  const h: Record<string, string> = { Authorization: `Bearer ${getToken()}` };
  if (json) h["Content-Type"] = "application/json";
  return h;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function parse(res: Response): Promise<any> {
  if (!res.ok) throw new ApiError(res.status, `request failed (${res.status})`);
  return res.json();
}

export const api = {
  hasToken: () => getToken().length > 0,

  search: (query: string, topK = 10, minCosine = 0) =>
    fetch("/search", {
      method: "POST",
      headers: headers(true),
      body: JSON.stringify({ query, top_k: topK, min_cosine: minCosine }),
    }).then(parse),

  graphStats: () => fetch("/graph/stats", { headers: headers() }).then(parse),

  exploreEntity: (name: string) =>
    fetch(`/graph/entity/${encodeURIComponent(name)}`, { headers: headers() }).then(parse),

  connect: (a: string, b: string) =>
    fetch(`/graph/connect?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`, {
      headers: headers(),
    }).then(parse),

  provenance: (chunkId: string) =>
    fetch(`/admin/provenance/${encodeURIComponent(chunkId)}`, { headers: headers() }).then(parse),

  audit: (limit = 25) =>
    fetch(`/admin/audit?limit=${limit}`, { headers: headers() }).then(parse),

  indexStatus: () => fetch("/admin/index/status", { headers: headers() }).then(parse),

  ingest: (filename: string, content: string, topic: string, extract: boolean) =>
    fetch("/ingest", {
      method: "POST",
      headers: headers(true),
      body: JSON.stringify({ filename, content, topic, extract }),
    }).then(parse),
};
