import { http } from './index'

export function listTools() {
  return http.get('/tools/').then((res) => res.data)
}

export function executeTool(name, argumentsPayload = {}) {
  return http.post('/tools/execute', { name, arguments: argumentsPayload }).then((res) => res.data)
}

export function updateTool(name, patch) {
  return http.patch(`/tools/${encodeURIComponent(name)}`, patch).then((res) => res.data)
}

export function getDocumentFulltext(params = {}) {
  return http.get('/tools/document-fulltext', { params, timeout: 120000 }).then((res) => res.data)
}
