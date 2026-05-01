import { http } from './index'

export function searchDebug(payload) {
  return http.post('/retrieval/search-debug', payload, { timeout: 120000 }).then((res) => res.data)
}

export function singlePath(path, payload) {
  return http.post('/retrieval/single-path', payload, { params: { path } }).then((res) => res.data)
}

export function retrievalLogs(params = {}) {
  return http.get('/retrieval/logs', { params }).then((res) => res.data)
}

export function reindexSearch() {
  return http.post('/retrieval/reindex', null, { timeout: 600000 }).then((res) => res.data)
}

export function reindexVectors() {
  return http.post('/retrieval/reindex-vectors', null, { timeout: 1200000 }).then((res) => res.data)
}
