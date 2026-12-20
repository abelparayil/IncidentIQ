/** Mirrors the backend error payload: {"error": {"code", "message", "details"}}. */
interface ErrorBody {
  error: { code: string; message: string; details: Record<string, string> };
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly details: Record<string, string> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function isErrorBody(body: unknown): body is ErrorBody {
  return typeof body === "object" && body !== null && "error" in body;
}

const CODE_KEY = "incidentiq-access-code";

/**
 * A shared link ends in #code=... Remember the code and remove it from the address bar.
 * Browsers never send the part after # to a server, so the code stays out of request logs.
 */
export function saveAccessCodeFromLink(): void {
  const code = new URLSearchParams(location.hash.slice(1)).get("code");
  if (!code) return;
  localStorage.setItem(CODE_KEY, code);
  history.replaceState(null, "", location.pathname + location.search);
}

/** T is a compile-time promise only: like a C# cast that is never checked at runtime. */
export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const code = localStorage.getItem(CODE_KEY);
  if (code) headers.set("X-Access-Code", code);
  const response = await fetch(`/api${path}`, { ...init, headers }).catch(() => null);
  const body: unknown = await response?.json().catch(() => null);

  if (response?.ok && body) return body as T;
  if (isErrorBody(body)) {
    throw new ApiError(body.error.message, body.error.code, body.error.details);
  }
  throw new ApiError("The API is not responding. Check that the backend is running.", "UNAVAILABLE");
}
