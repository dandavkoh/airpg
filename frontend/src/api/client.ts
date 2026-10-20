import type { components } from './schema'

type Problem = components['schemas']['Problem']
/** Backend codes plus `network_error` for a request that never got an answer. */
export type ErrorCode = Problem['code'] | 'network_error'

export interface FieldError {
  loc: (string | number)[]
  msg: string
  /** Stable kind (pydantic type or rule code) for translation; `msg` is the English fallback. */
  type?: string
}

export class ApiError extends Error {
  readonly status: number
  readonly code: ErrorCode
  readonly title: string
  /** Backend detail, e.g. `quest_offer: …`; its part before the colon is a stable code. */
  readonly detail: string | null
  readonly errors: FieldError[]
  readonly requestId: string | null

  constructor(init: {
    status: number
    code: ErrorCode
    title: string
    detail?: string | null
    errors?: FieldError[]
    requestId?: string | null
  }) {
    super(init.title)
    this.name = 'ApiError'
    this.status = init.status
    this.code = init.code
    this.title = init.title
    this.detail = init.detail ?? null
    this.errors = init.errors ?? []
    this.requestId = init.requestId ?? null
  }

  /** 422 field errors keyed by their path without the leading `body`, e.g. `{"name": "…"}`. */
  fieldErrors(): Record<string, string> {
    return Object.fromEntries(
      this.errors.map((e) => [e.loc.filter((part, i) => i > 0 || part !== 'body').join('.'), e.msg]),
    )
  }
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null

function toFieldErrors(value: unknown): FieldError[] {
  if (!Array.isArray(value)) return []
  return value.filter(isRecord).map((e) => ({
    loc: Array.isArray(e.loc) ? e.loc.filter((p) => typeof p === 'string' || typeof p === 'number') : [],
    msg: typeof e.msg === 'string' ? e.msg : '',
    type: typeof e.type === 'string' ? e.type : undefined,
  }))
}

async function toApiError(response: Response): Promise<ApiError> {
  const headerId = response.headers.get('X-Request-ID')
  const body: unknown = await response.json().catch(() => null)
  if (isRecord(body) && typeof body.code === 'string' && typeof body.title === 'string') {
    return new ApiError({
      status: response.status,
      code: body.code as Problem['code'], // ponytail: unknown future codes pass through; UI falls back to `title`
      title: body.title,
      detail: typeof body.detail === 'string' ? body.detail : null,
      errors: toFieldErrors(body.errors),
      requestId: typeof body.request_id === 'string' ? body.request_id : headerId,
    })
  }
  // Not a Problem document (e.g. a proxy error page).
  return new ApiError({
    status: response.status,
    code: response.status >= 500 ? 'internal_error' : 'http_error',
    title: response.statusText || `HTTP ${response.status}`,
    requestId: headerId,
  })
}

export const API_BASE = '/api/v1'

/** A request the caller aborted (leaving the page, a cancel button). By name: fetch's DOMException may
 * come from another realm than the page's (tests, workers). */
export const isAbort = (error: unknown) => error instanceof Error && error.name === 'AbortError'

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  /** JSON, or a `Blob` sent as it is (an upload) with its own `type` as `Content-Type`. */
  body?: unknown
  signal?: AbortSignal
}

/** The one way to call the backend; `path` is relative to `API_BASE`. Throws `ApiError`; an abort rethrows the `AbortError`. */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, signal } = options
  let response: Response
  try {
    const raw = body instanceof Blob
    response = await fetch(API_BASE + path, {
      method,
      signal,
      headers: body === undefined ? undefined : { 'Content-Type': raw ? body.type : 'application/json' },
      body: body === undefined ? undefined : raw ? body : JSON.stringify(body),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError({ status: 0, code: 'network_error', title: String(error) })
  }
  if (!response.ok) throw await toApiError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}
