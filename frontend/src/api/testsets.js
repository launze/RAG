import { http } from './index'

export function listTestsets() {
  return http.get('/testsets/').then((res) => res.data)
}

export function generateTestsets(params = {}) {
  return http.post('/testsets/generate', null, { params }).then((res) => res.data)
}

export function evaluateTestsets(params = {}) {
  return http.post('/testsets/evaluate', null, { params }).then((res) => res.data)
}

export function evaluationResults() {
  return http.get('/testsets/evaluate/results').then((res) => res.data)
}
