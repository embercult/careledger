import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type ValueView = Schemas["ValueView"];
export type ReviewItem = Schemas["ReviewItem"];
export type DocumentRow = Schemas["DocumentRow"];
export type Patient = Schemas["Patient"];
export type TimelinePoint = Schemas["TimelinePoint"];
export type Brief = Schemas["Brief"];

let onUnauthorized: (() => void) | null = null;

/** The router registers this so any 401 (expired session) sends the user to login and back. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

const unauthorized: Middleware = {
  onResponse({ request, response }) {
    if (response.status === 401 && !new URL(request.url).pathname.endsWith("/api/login")) onUnauthorized?.();
    return response;
  },
};

export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "http://localhost" : window.location.origin,
  credentials: "include",
  fetch: (input: Request) => globalThis.fetch(input),
});
api.use(unauthorized);

/** Throw on any non-2xx so TanStack Query sees errors; keep the status for callers that care (409). */
export class ApiError extends Error {
  constructor(public status: number, public body: unknown) {
    super(`API ${status}`);
  }
}

export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (!result.response.ok) throw new ApiError(result.response.status, result.error);
  return result.data as T;
}
