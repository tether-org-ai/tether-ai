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

  constructor(init: { status: number; code: string; message: string; requestId?: string; retryAfter?: number }) {
    super(init.message);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.requestId = init.requestId;
    this.retryAfter = init.retryAfter;
  }
}

function text(value: unknown): string | undefined {
  return typeof value === "string" && value !== "" ? value : undefined;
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
