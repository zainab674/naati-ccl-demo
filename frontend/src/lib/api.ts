export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Shown when no answer came back at all (no internet, server restarting). */
const UNREACHABLE = "We could not reach the server. Check your internet connection and try again.";
const SERVER_ERROR = "Something went wrong on our side. Please try again in a moment.";

type FieldError = { loc?: (string | number)[]; msg?: string; type?: string; ctx?: { min_length?: number; max_length?: number } };

/** "dialogue_ids.0" -> "Dialogue 1", "first_name" -> "First name" */
function fieldName(loc: (string | number)[] = []): string {
  return loc.filter((p) => p !== "body" && p !== "query")
    .map((p) => (typeof p === "number" ? String(p + 1) : p.replace(/_ids?$/, "").replace(/_/g, " ")))
    .join(" ").replace(/^./, (c) => c.toUpperCase());
}

/** Our own words for the validation errors staff and students can meet in a form; anything else keeps the server's text. */
function fieldProblem(d: FieldError): string | undefined {
  switch (d.type) {
    case "missing": return "please fill this in";
    case "string_too_short": return (d.ctx?.min_length ?? 1) <= 1 ? "please fill this in" : `use at least ${d.ctx?.min_length} characters`;
    case "string_too_long": return `use ${d.ctx?.max_length} characters or fewer`;
    case "string_pattern_mismatch":
      return d.loc?.at(-1) === "key" ? "use lowercase letters, numbers, - and _ only (at least 2 characters)" : "this is not in the right format";
    case "uuid_parsing": case "enum": case "literal_error": return "please choose one from the list";
    default: return d.msg;
  }
}

function errorMessage(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // A mistyped or cut-off link: the id in the address is not valid.
    if (detail.some((d: FieldError) => d.loc?.[0] === "path")) return "We could not find what this link points to. Check the address, or go back and open it again.";
    // FastAPI validation errors: "Email: value is not a valid email address"
    return detail.map((d: FieldError) => {
      const field = fieldName(d.loc);
      return field ? `${field}: ${fieldProblem(d)}` : d.msg;
    }).join("; ");
  }
  return fallback;
}

/** Same-origin call to the FastAPI backend (Next rewrites /api/* to it), so the httpOnly session cookie is sent. */
export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown; noAuthRedirect?: boolean } = {}): Promise<T> {
  const { json, headers, noAuthRedirect, ...rest } = init;
  const res = await fetch(`/api${path}`, {
    credentials: "same-origin",
    cache: "no-store",
    ...rest,
    headers: json !== undefined ? { "Content-Type": "application/json", ...headers } : headers,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  }).catch((e) => { throw (e as Error).name === "AbortError" ? e : new ApiError(0, UNREACHABLE); });
  if (!res.ok) {
    // The host rejects oversized requests itself, with a plain-text body and often no status text.
    let msg = res.status === 413 ? "That file is too large for this server. Please use a smaller file." : res.status >= 500 ? SERVER_ERROR : res.statusText;
    try {
      const data = await res.json();
      msg = errorMessage(data.detail, msg);
    } catch {}
    if (res.status === 401 && !noAuthRedirect && typeof window !== "undefined" && !path.startsWith("/auth") && !path.startsWith("/public")) {
      const next = encodeURIComponent(window.location.pathname + window.location.search);
      // Outside React (plain fetch helper), so no router is available here.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.href = `${window.location.origin}/login?next=${next}`;
    }
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;  // done, nothing to send back (e.g. a delete)
  return res.json() as Promise<T>;
}

// ---------- types

export type User = {
  id: string; email: string; first_name: string; last_name: string; name: string; role: "student" | "teacher" | "admin";
  subscription_status: "Active" | "Trial" | "Expired" | "Inactive"; has_active_plan: boolean;
  target_exam_date: string | null; access_expires_at: string | null; language: string | null;
  teacher: string | null;  // the student's teacher, if they have one
};

/** A community language (LOTE); every one is paired with English. */
export type Language = { code: string; name: string; native_name: string };

let languagesCache: Promise<Language[]> | null = null;
export function fetchLanguages() {
  languagesCache ??= api<Language[]>("/public/languages").catch((e) => { languagesCache = null; throw e; });
  return languagesCache;
}

/** The languages a student can choose: those with published dialogues, plus the one they already have. */
export const fetchOfferedLanguages = (keep = "") => api<Language[]>(`/public/languages?offered=true&keep=${encodeURIComponent(keep)}`);

/** Admins and teachers open the staff area (/admin); teachers only see its student and review screens. */
export const isStaff = (u: Pick<User, "role">) => u.role === "admin" || u.role === "teacher";

// ---------- formatting

export function fmtDate(iso: string) {
  return new Date(iso).toLocaleDateString("en-AU", { day: "numeric", month: "short", year: "numeric" });
}

export function fmtDateTime(iso: string) {
  return new Date(iso).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

/** Only allow same-site relative redirects after login (no open redirect). */
export function safeNext(next: string | null, fallback: string) {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : fallback;
}
