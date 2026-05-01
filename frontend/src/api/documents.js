import { http } from './index'

export function listDocuments(params = {}) {
  return http.get('/documents/', { params }).then((res) => res.data)
}

export function listSourceFiles(params = {}) {
  return http.get('/documents/source-files', { params }).then((res) => res.data)
}

export function listSourceFilePaths(params = {}) {
  return http.get('/documents/source-files/paths', { params }).then((res) => res.data)
}

export function sourceFileIngestionRun(relativePath) {
  return http
    .get('/documents/source-files/ingestion-run', { params: { relative_path: relativePath } })
    .then((res) => res.data)
}

export function documentStats() {
  return http.get('/documents/stats').then((res) => res.data)
}

export function batchProcess(params = {}) {
  return http.post('/documents/batch-process', null, { params }).then((res) => res.data)
}

export function llmIngest(params = {}) {
  return http.post('/documents/llm-ingest', null, { params, timeout: 600000 }).then((res) => res.data)
}

export function llmIngestFile(relativePath, params = {}) {
  return http
    .post('/documents/llm-ingest-file', null, { params: { relative_path: relativePath, ...params }, timeout: 600000 })
    .then((res) => res.data)
}

export function llmIngestSelected(relativePaths, params = {}) {
  return http
    .post('/documents/llm-ingest-selected', { relative_paths: relativePaths }, { params, timeout: 3600000 })
    .then((res) => res.data)
}

export function uploadIngest(file, params = {}) {
  const formData = new FormData()
  formData.append('file', file)
  return http
    .post('/documents/upload-ingest', formData, {
      params,
      timeout: 600000,
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    .then((res) => res.data)
}

export function clearIngestedData() {
  return http.post('/documents/clear-ingested-data', null, { timeout: 120000 }).then((res) => res.data)
}

export function initializeSourceFiles() {
  return http.post('/documents/initialize-source-files', null, { timeout: 120000 }).then((res) => res.data)
}

export function pipelineStatus() {
  return http.get('/documents/pipeline-status').then((res) => res.data)
}

export function deleteDocument(id) {
  return http.delete(`/documents/${id}`).then((res) => res.data)
}

export function reprocessDocument(id) {
  return http.post(`/documents/${id}/reprocess`).then((res) => res.data)
}
