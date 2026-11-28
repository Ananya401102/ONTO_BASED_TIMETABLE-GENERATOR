export function getStoredUser() {
  try {
    const raw = localStorage.getItem('user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function isAdminUser(user = getStoredUser()) {
  return user?.role === 'admin';
}

export function getAccessToken() {
  return localStorage.getItem('access_token');
}

export function getRefreshToken() {
  return localStorage.getItem('refresh_token');
}

export function clearAuth() {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
}

function decodeJwtPayload(token) {
  try {
    const [, payload] = token.split('.');
    if (!payload) {
      return null;
    }

    const normalized = payload.replace(/-/g, '+').replace(/_/g, '/');
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, '=');
    return JSON.parse(window.atob(padded));
  } catch {
    return null;
  }
}

function isTokenExpired(token, bufferSeconds = 30) {
  if (!token) {
    return true;
  }

  const payload = decodeJwtPayload(token);
  if (!payload?.exp) {
    return true;
  }

  const nowInSeconds = Math.floor(Date.now() / 1000);
  return payload.exp <= nowInSeconds + bufferSeconds;
}

export function hasStoredSession() {
  const accessToken = getAccessToken();
  if (accessToken && !isTokenExpired(accessToken)) {
    return true;
  }

  const refreshToken = getRefreshToken();
  if (refreshToken && !isTokenExpired(refreshToken)) {
    return true;
  }

  clearAuth();
  return false;
}

async function refreshAccessToken() {
  const refreshToken = getRefreshToken();
  if (!refreshToken || isTokenExpired(refreshToken)) {
    clearAuth();
    return null;
  }

  const response = await fetch('/api/auth/refresh', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${refreshToken}`,
    },
  });

  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json')
    ? await response.json()
    : await response.text();

  if (!response.ok || !payload?.access_token) {
    clearAuth();
    return null;
  }

  localStorage.setItem('access_token', payload.access_token);
  return payload.access_token;
}

export async function ensureValidAccessToken() {
  const accessToken = getAccessToken();
  if (accessToken && !isTokenExpired(accessToken)) {
    return accessToken;
  }

  return refreshAccessToken();
}

export async function apiFetch(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = await ensureValidAccessToken();

  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(path, {
    ...options,
    headers,
  });

  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json')
    ? await response.json()
    : await response.text();

  if (
    response.status === 401 &&
    path !== '/api/auth/refresh' &&
    typeof payload !== 'string' &&
    payload?.error === 'Token has expired'
  ) {
    const nextToken = await refreshAccessToken();
    if (nextToken) {
      const retryHeaders = new Headers(options.headers || {});
      retryHeaders.set('Authorization', `Bearer ${nextToken}`);

      const retryResponse = await fetch(path, {
        ...options,
        headers: retryHeaders,
      });

      const retryContentType = retryResponse.headers.get('content-type') || '';
      const retryPayload = retryContentType.includes('application/json')
        ? await retryResponse.json()
        : await retryResponse.text();

      if (!retryResponse.ok) {
        const retryError = new Error(
          typeof retryPayload === 'string'
            ? retryPayload
            : retryPayload.error || retryPayload.message || `Request failed with status ${retryResponse.status}`
        );
        retryError.status = retryResponse.status;
        retryError.payload = retryPayload;
        throw retryError;
      }

      return retryPayload;
    }
  }

  if (!response.ok) {
    const error = new Error(
      response.status === 403
        ? 'Only administrators can perform this action.'
        : typeof payload === 'string'
        ? payload
        : payload.error || payload.message || `Request failed with status ${response.status}`
    );
    error.status = response.status;
    error.payload = payload;
    throw error;
  }

  return payload;
}
