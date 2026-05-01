import { http } from './index'

export const AUTH_TOKEN_KEY = 'guanwen_auth_token'

export function login(password) {
  return http.post('/auth/login', { password }).then((res) => res.data)
}

export function getAuthToken() {
  return localStorage.getItem(AUTH_TOKEN_KEY)
}

export function setAuthToken(token) {
  localStorage.setItem(AUTH_TOKEN_KEY, token)
}

export function clearAuthToken() {
  localStorage.removeItem(AUTH_TOKEN_KEY)
}

export function isAuthenticated() {
  return Boolean(getAuthToken())
}
