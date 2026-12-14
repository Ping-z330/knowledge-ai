/** SSE 流式请求公用模块。封装 fetch → ReadableStream → 逐行解析，
 *  调用方只需 `for await` 迭代事件，无需关心底层流处理细节。
 */
import router from '../router'
import { clearToken } from './authStorage'

export interface SSEEvent {
  type: string
  [key: string]: unknown
}

export async function* streamSSE(
  url: string,
  body: Record<string, unknown>,
  token?: string,
  signal?: AbortSignal,
): AsyncGenerator<SSEEvent> {
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
    signal,
  })

  if (!response.ok) {
    if (response.status === 401) {
      clearToken()
      router.replace({
        path: '/login',
        query: { redirect: router.currentRoute.value.fullPath },
      })
      throw new Error('登录已过期，请重新登录')
    }
    const errorBody = await response.json().catch(() => null)
    throw new Error(errorBody?.detail || `HTTP ${response.status}`)
  }

  const reader = response.body?.getReader()
  if (!reader) throw new Error('Stream not supported')

  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        try {
          yield JSON.parse(line.slice(6))
        } catch {
          /* skip malformed SSE frame */
        }
      }
    }
  } finally {
    reader.releaseLock()
  }
}
