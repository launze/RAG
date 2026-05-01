import { http } from './index'

export function listChatModels() {
  return http.get('/chat/models').then((res) => res.data)
}

export function chat(payload) {
  return http.post('/chat/completions', payload).then((res) => res.data)
}

export async function streamChatDebug(payload, onEvent) {
  const token = localStorage.getItem('guanwen_auth_token')
  const response = await fetch('/api/v1/chat/debug-stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify(payload)
  })
  if (!response.ok || !response.body) {
    throw new Error(`调试流请求失败：${response.status}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const chunks = buffer.split(/\r?\n\r?\n/)
    buffer = chunks.pop() || ''
    chunks.forEach((chunk) => {
      const event = parseSseEvent(chunk)
      if (event) onEvent(event)
    })
  }
  if (buffer.trim()) {
    const event = parseSseEvent(buffer)
    if (event) onEvent(event)
  }
}

function parseSseEvent(chunk) {
  const lines = chunk.split(/\r?\n/)
  const eventName = lines.find((line) => line.startsWith('event:'))?.slice(6).trim() || 'message'
  const data = lines
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart())
    .join('\n')
  if (!data) return null
  try {
    return { event: eventName, data: JSON.parse(data) }
  } catch (error) {
    console.warn('SSE 事件解析失败', { chunk, data, error })
    return null
  }
}
