/**
 * The API answers every error with an RFC 9457 problem document and a stable `code` (SDD 11.1). `ApiError` is the one
 * error type the screens deal with: they look at `code` and `status`, and show `message` to the person.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | undefined;
  /** Seconds to wait before trying again, from `Retry-After` (sign-in back-off). */
  readonly retryAfter: number | undefined;
  /** What was wrong with each field of a request, by field name (`password`, `username`...). */
  readonly fieldErrors: Readonly<Record<string, string>>;
  /** The files a refused change names (`errors: [{path}]`): the ones that changed since, for a conflict. */
  readonly files: readonly string[];

  constructor(init: {
    status: number;
    code: string;
    message: string;
    requestId?: string;
    retryAfter?: number;
    fieldErrors?: Record<string, string>;
    files?: string[];
  }) {
    super(init.message);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.requestId = init.requestId;
    this.retryAfter = init.retryAfter;
    this.fieldErrors = init.fieldErrors ?? {};
    this.files = init.files ?? [];
  }
}

function text(value: unknown): string | undefined {
  return typeof value === "string" && value !== "" ? value : undefined;
}

/** `errors: [{loc: ["body", "password"], message}]` of a problem document, as `{password: message}`. */
function fieldErrorsOf(problem: Record<string, unknown>): Record<string, string> {
  const out: Record<string, string> = {};
  if (!Array.isArray(problem.errors)) return out;
  for (const item of problem.errors as unknown[]) {
    if (typeof item !== "object" || item === null) continue;
    const { loc, message } = item as { loc?: unknown; message?: unknown };
    const path: unknown[] = Array.isArray(loc) ? (loc as unknown[]) : [];
    const field = path[path.length - 1];
    if (typeof field === "string" && typeof message === "string" && !(field in out)) out[field] = message;
  }
  return out;
}

/** `errors: [{path}]` of a problem document: the files a refused change names. */
function filesOf(problem: Record<string, unknown>): string[] {
  if (!Array.isArray(problem.errors)) return [];
  return (problem.errors as unknown[]).flatMap((item) => {
    const path = typeof item === "object" && item !== null ? (item as { path?: unknown }).path : undefined;
    return typeof path === "string" ? [path] : [];
  });
}

/** Make an `ApiError` from whatever the server sent: a problem document, some other body, or nothing. */
export function toApiError(status: number, body: unknown, response?: Response): ApiError {
  const problem = typeof body === "object" && body !== null ? (body as Record<string, unknown>) : {};
  const retry = Number(response?.headers.get("retry-after"));
  return new ApiError({
    status,
    code: text(problem.code) ?? (status >= 500 ? "INTERNAL_ERROR" : "REQUEST_FAILED"),
    message: text(problem.detail) ?? text(problem.title) ?? `The server answered ${String(status)}.`,
    requestId: text(problem.request_id),
    retryAfter: Number.isFinite(retry) && retry > 0 ? retry : undefined,
    fieldErrors: fieldErrorsOf(problem),
    files: filesOf(problem),
  });
}

/** The shape openapi-fetch returns, as far as `unwrap` needs it. */
interface Answered<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** The data of a successful answer, or an `ApiError` thrown for a failed one (and for a network failure upstream). */
export function unwrap<T>(answer: Answered<T>): T {
  if (answer.error !== undefined || !answer.response.ok)
    throw toApiError(answer.response.status, answer.error, answer.response);
  return answer.data as T;
}

/** For calls that answer 204 No Content: only the failure matters. */
export function unwrapEmpty(answer: Answered<unknown>): void {
  if (answer.error !== undefined || !answer.response.ok)
    throw toApiError(answer.response.status, answer.error, answer.response);
}

/** A person-readable sentence for any error a screen caught. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof TypeError) return "Tether.ai could not be reached. Is it still running?";
  return "Something went wrong.";
}
