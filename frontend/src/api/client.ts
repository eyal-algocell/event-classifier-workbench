/** Same-origin API client (spec §3): relative URLs only, the error envelope as ApiError. */
export interface Envelope {
  code: string;
  message: string;
  action: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly action: string;
  constructor(status: number, env: Envelope) {
    super(env.message);
    this.status = status;
    this.code = env.code;
    this.action = env.action;
  }
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

export interface Client {
  get<T>(path: string, params?: Record<string, string | number | boolean | undefined>): Promise<T>;
  post<T>(path: string, body?: unknown): Promise<T>;
  put<T>(path: string, body?: unknown): Promise<T>;
  del<T>(path: string): Promise<T>;
  upload<T>(path: string, file: Blob, params: Record<string, string>): Promise<T>;
  text(path: string, params?: Record<string, string | number | boolean | undefined>): Promise<string>;
}

function query(params?: Record<string, string | number | boolean | undefined>): string {
  if (!params) return "";
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined) q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

async function parse<T>(res: Response): Promise<T> {
  const ctype = res.headers.get("content-type") ?? "";
  const body: unknown = ctype.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    const env = (body as { error?: Envelope } | null)?.error;
    throw new ApiError(res.status, env ?? {
      code: "http_error",
      message: `The server answered ${res.status}.`,
      action: "Retry; if it keeps failing, save your session.",
    });
  }
  return body as T;
}

export function createClient(fetchImpl: FetchLike): Client {
  const send = <T>(method: string, path: string, body?: unknown): Promise<T> =>
    fetchImpl(path, {
      method,
      headers: body === undefined ? {} : { "content-type": "application/json" },
      body: body === undefined ? null : JSON.stringify(body),
    }).then((r) => parse<T>(r));
  return {
    get: (path, params) => fetchImpl(path + query(params)).then((r) => parse(r)),
    post: (path, body) => send("POST", path, body ?? {}),
    put: (path, body) => send("PUT", path, body ?? {}),
    del: (path) => send("DELETE", path),
    upload: (path, file, params) =>
      fetchImpl(path + query(params), {
        method: "POST",
        headers: { "content-type": "application/octet-stream" },
        body: file,
      }).then((r) => parse(r)),
    text: (path, params) =>
      fetchImpl(path + query(params)).then(async (r) => {
        if (!r.ok) await parse(r);
        return r.text();
      }),
  };
}

// eslint-disable-next-line no-restricted-globals -- the one place that may call fetch
export const api: Client = createClient((input, init) => fetch(input, init));
