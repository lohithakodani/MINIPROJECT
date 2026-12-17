import axios from 'axios';

axios.defaults.withCredentials = true;

let memoryCsrfToken = null;

export function getCookie(name) {
  if (typeof document === 'undefined') return null;
  const prefix = `${name}=`;
  const parts = document.cookie.split(';');
  for (let i = 0; i < parts.length; i += 1) {
    const item = parts[i].trim();
    if (item.startsWith(prefix)) {
      return decodeURIComponent(item.slice(prefix.length));
    }
  }
  return null;
}

export function setCsrfToken(token) {
  if (token) {
    memoryCsrfToken = token;
  }
}

export function getCsrfToken() {
  return getCookie('rs_csrf_token') || memoryCsrfToken || '';
}

export async function refreshCsrfToken() {
  const res = await axios.get('/api/auth/csrf-token');
  const token = res.data?.csrf_token || getCookie('rs_csrf_token') || '';
  if (token) setCsrfToken(token);
  return token;
}

export async function ensureCsrfToken() {
  const existing = getCsrfToken();
  if (existing) return existing;
  return refreshCsrfToken();
}

axios.interceptors.request.use((config) => {
  const method = (config.method || 'get').toLowerCase();
  if (['post', 'put', 'patch', 'delete'].includes(method)) {
    const token = getCsrfToken();
    if (token) {
      config.headers = config.headers || {};
      config.headers['X-CSRF-Token'] = token;
    }
  }
  return config;
});

axios.interceptors.response.use(
  (response) => response,
  async (error) => {
    const config = error?.config;
    const status = error?.response?.status;
    const msg = String(error?.response?.data?.message || '');
    if (
      config &&
      !config._csrfRetried &&
      status === 403 &&
      msg.toLowerCase().includes('csrf')
    ) {
      config._csrfRetried = true;
      const freshToken = await refreshCsrfToken();
      if (freshToken) {
        config.headers = config.headers || {};
        config.headers['X-CSRF-Token'] = freshToken;
      }
      return axios(config);
    }
    return Promise.reject(error);
  }
);
