const configuredOrigin = import.meta.env.VITE_API_BASE_URL
const localOrigin = import.meta.env.PROD ? '' : 'http://localhost:8000'

const normalizedOrigin = (configuredOrigin ?? localOrigin).replace(/\/$/, '')
export const API_ORIGIN = normalizedOrigin.endsWith('/api') ? normalizedOrigin.slice(0, -4) : normalizedOrigin
export const API_ROOT = `${API_ORIGIN}/api`
