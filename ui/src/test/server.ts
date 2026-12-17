/** A tiny fetch stand-in: register handlers by "METHOD /path" and inspect the calls made. */
type Handler = (req: Request) => Response | Promise<Response>;

export interface MockServer {
  on(route: string, handler: Handler | unknown, status?: number): void;
  calls: { method: string; path: string; body: unknown }[];
}

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

export function mockServer(): MockServer {
  const routes = new Map<string, Handler>();
  const calls: MockServer["calls"] = [];
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    const path = new URL(req.url).pathname;
    const text = req.method === "GET" ? "" : await req.clone().text();
    let body: unknown = text;
    try { body = text ? JSON.parse(text) : undefined; } catch { /* multipart */ }
    calls.push({ method: req.method, path, body });
    const handler = routes.get(`${req.method} ${path}`);
    if (!handler) return json({ detail: `no mock for ${req.method} ${path}` }, 404);
    return handler(req);
  }) as typeof fetch;
  return {
    calls,
    on(route, handler, status = 200) {
      routes.set(route, typeof handler === "function" ? (handler as Handler) : () => json(handler, status));
    },
  };
}
