import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, describe, expect, test } from 'vitest'
import { ApiError, apiRequest } from './client'
import type { components } from './schema'

type Problem = components['schemas']['Problem']
const server = setupServer()
beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const problem = (body: Problem, headers?: Record<string, string>) =>
  HttpResponse.json(body, { status: body.status, headers })

async function caught(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.catch((e: unknown) => e)
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

describe('apiRequest', () => {
  test('[TI-07] returns the JSON body and sends JSON', async () => {
    server.use(
      http.post('/api/v1/echo', async ({ request }) => HttpResponse.json({ got: await request.json() })),
    )
    await expect(apiRequest('/echo', { method: 'POST', body: { a: 1 } })).resolves.toEqual({ got: { a: 1 } })
  })

  test('[TI-07] 422 carries field errors keyed without "body"', async () => {
    server.use(
      http.post('/api/v1/campaigns', () =>
        problem({
          type: 'about:blank',
          title: 'Validation failed',
          status: 422,
          code: 'validation_error',
          errors: [
            { loc: ['body', 'name'], msg: 'Field required' },
            { loc: ['body', 'party', 0, 'level'], msg: 'too high' },
          ],
          request_id: 'req-422',
        }),
      ),
    )

    const error = await caught(apiRequest('/campaigns', { method: 'POST', body: {} }))

    expect(error).toMatchObject({ status: 422, code: 'validation_error', requestId: 'req-422' })
    expect(error.fieldErrors()).toEqual({ name: 'Field required', 'party.0.level': 'too high' })
  })

  test('[TI-07] 409 pending_choice', async () => {
    server.use(
      http.post('/api/v1/campaigns/c/turns', () =>
        problem({ type: 'about:blank', title: 'A choice is pending', status: 409, code: 'pending_choice', request_id: 'r1' }),
      ),
    )
    const error = await caught(apiRequest('/campaigns/c/turns', { method: 'POST', body: {} }))
    expect(error).toMatchObject({ status: 409, code: 'pending_choice', title: 'A choice is pending', errors: [] })
  })

  test('[TI-07] 503 ai_unavailable takes the request id from the header when the body has none', async () => {
    server.use(
      http.get('/api/v1/ai/health', () =>
        problem({ type: 'about:blank', title: 'AI unavailable', status: 503, code: 'ai_unavailable' }, { 'X-Request-ID': 'hdr-1' }),
      ),
    )
    const error = await caught(apiRequest('/ai/health'))
    expect(error).toMatchObject({ status: 503, code: 'ai_unavailable', requestId: 'hdr-1' })
  })

  test('[TI-07] a network failure becomes network_error with status 0', async () => {
    server.use(http.get('/api/v1/health', () => HttpResponse.error()))
    const error = await caught(apiRequest('/health'))
    expect(error).toMatchObject({ status: 0, code: 'network_error', requestId: null })
  })

  test('[TI-07] a non-Problem error page still becomes an ApiError', async () => {
    server.use(http.get('/api/v1/health', () => new HttpResponse('<html>bad gateway</html>', { status: 502 })))
    const error = await caught(apiRequest('/health'))
    expect(error).toMatchObject({ status: 502, code: 'internal_error' })
  })

  test('[TI-07] an abort rejects with the AbortError, not an ApiError', async () => {
    server.use(http.get('/api/v1/health', () => new Promise(() => {})))
    const controller = new AbortController()
    const pending = apiRequest('/health', { signal: controller.signal })
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })
})
