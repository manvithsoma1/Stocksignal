const TOKEN_KEY = 'stocksignal_token';

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export function clearStoredToken() {
  localStorage.removeItem(TOKEN_KEY);
}

let interceptorInstalled = false;

/**
 * Installs a fetch wrapper for API_BASE requests so all workspace components
 * automatically include the authenticated Bearer token and handle 401 expiry.
 */
export function installAuthFetchInterceptor(apiBase, onUnauthorized) {
  if (interceptorInstalled || typeof window === 'undefined') return;
  interceptorInstalled = true;

  const originalFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input?.url || '';
    const isApiCall = url.startsWith(apiBase);
    const isPublicAuth =
      url.includes('/auth/login') ||
      url.includes('/auth/password-reset/request') ||
      url.includes('/auth/password-reset/confirm');

    let nextInit = { ...init };
    if (isApiCall && !isPublicAuth) {
      const token = getStoredToken();
      if (token) {
        const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
        if (!headers.has('Authorization')) {
          headers.set('Authorization', `Bearer ${token}`);
        }
        nextInit.headers = headers;
      }
    }

    const response = await originalFetch(input, nextInit);
    if (isApiCall && !isPublicAuth && response.status === 401) {
      clearStoredToken();
      if (typeof onUnauthorized === 'function') {
        onUnauthorized();
      }
    }
    return response;
  };
}
