const API_BASE = ''

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem('mv_access_token')
  const headers = new Headers(options.headers || {})
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json')
  }

  let res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  })

  if (res.status === 401 && path !== '/api/auth/refresh' && !path.startsWith('/api/auth/')) {
    const ref = await fetch(`${API_BASE}/api/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
    })
    if (ref.ok) {
      const refData = await ref.json()
      if (refData.access_token) {
        localStorage.setItem('mv_access_token', refData.access_token)
        headers.set('Authorization', `Bearer ${refData.access_token}`)
      }
      res = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: 'include' })
    }
  }

  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try {
      const errJson = await res.json()
      msg = errJson.detail || errJson.message || msg
    } catch {
      // ignore
    }
    throw new ApiError(res.status, msg)
  }

  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) {
    return (await res.json()) as T
  }
  return (await res.text()) as unknown as T
}
