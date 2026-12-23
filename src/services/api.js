import axios from 'axios';

const isStandaloneViteDev =
  import.meta.env.DEV &&
  typeof window !== 'undefined' &&
  window.location.port === '5173';

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (isStandaloneViteDev ? 'http://localhost:8000/api/v1' : '/api/v1');

const MUTATING_METHODS = new Set(['post', 'put', 'patch', 'delete']);

export function getCookieValue(name) {
  if (typeof document === 'undefined') return '';
  const prefix = `${name}=`;
  const parts = document.cookie.split(';');
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return '';
}

function extractApiErrorMessage(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => item?.msg || 'Validation error')
      .join(' ');
  }
  if (error?.code === 'ECONNABORTED') {
    return 'The server took too long to respond. Please check backend logs and try again.';
  }
  if (error?.code === 'ERR_NETWORK') {
    return 'Unable to reach the SmartNews backend server. Please verify the API is running.';
  }
  return 'Unable to complete the request right now. Please try again.';
}

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  const method = (config.method || 'get').toLowerCase();
  if (MUTATING_METHODS.has(method)) {
    const csrfToken = getCookieValue('smartnews_csrf');
    if (csrfToken) {
      config.headers['X-CSRF-Token'] = csrfToken;
    }
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const wrapped = new Error(extractApiErrorMessage(error));
    wrapped.status = error?.response?.status ?? 0;
    wrapped.detail = error?.response?.data?.detail;
    return Promise.reject(wrapped);
  }
);

export default apiClient;
