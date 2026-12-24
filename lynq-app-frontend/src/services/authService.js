// Auth service — talks to the lynq-iam auth API through the lynq-bff gateway,
// which relays these endpoints verbatim under the same paths. lynq-iam has no
// public route of its own, so the browser has a single origin (see
// utils/apiBaseUrl).
// Spec: lynq-iam/iam_openapi.yaml

import apiBaseUrl from '../utils/apiBaseUrl';
import requestUuidUtil from '../utils/requestUuid';

/**
 * Shared login request against the lynq-iam auth endpoints. All login endpoints
 * accept a JSON body, require the `lynq-request-uuid` correlation header, and
 * return the same UserRestResponse payload, so this centralizes that contract.
 *
 * @param {string} path - Endpoint path relative to the gateway base URL.
 * @param {object} body - JSON request body for the endpoint.
 * @param {string} [requestUuid] - Correlation id for the `lynq-request-uuid`
 *   header; defaults to a fresh id. Pass a shared id to trace a multi-call
 *   functionality across services.
 * @param {boolean} [remember] - Keep the refresh cookie across browser restarts.
 * @returns {Promise<object>} The parsed UserRestResponse payload.
 * @throws {Error} On a non-OK response. Carries `status` and `reason`.
 */
const login = async (path, body, requestUuid = requestUuidUtil.newRequestUuid(), remember = false) => {
  const response = await fetch(apiBaseUrl.url(`${path}?remember=${remember}`), {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'lynq-request-uuid': requestUuid,
    },
    body: JSON.stringify(body),
  });

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(
      payload?.reason ?? `Login failed with status ${response.status}`
    );
    error.status = response.status;
    error.reason = payload?.reason;
    throw error;
  }

  // Success responses wrap the payload in a GlobalRestResponse ({ success, data });
  // unwrap so callers receive the flat UserRestResponse.
  return payload?.data;
}

/**
 * Authenticate a user with their username and password.
 *
 * Calls POST /auth/login/username (operationId: loginByUsername).
 *
 * @param {string} username - Unique username (3–20 chars).
 * @param {string} password - User password (min 8 chars).
 * @returns {Promise<{
 *   id: string,
 *   username: string,
 *   email: string,
 *   creationDate: string,
 *   accessToken: string,
 * }>} The authenticated user with an access token. The refresh token is set as
 *   the HttpOnly `lynq_refresh` cookie, never returned to scripts.
 * @throws {Error} If credentials are invalid or the request fails. The thrown
 *   error carries `status` (HTTP code) and `reason` (server-provided message).
 */
const user_authenticate = async (username, password, requestUuid, remember) =>
  login('/auth/login/username', { username, password }, requestUuid, remember);

/**
 * Authenticate a user with their email and password.
 *
 * Calls POST /auth/login/email (operationId: loginByEmail).
 *
 * @param {string} email - Unique email address (max 100 chars).
 * @param {string} password - User password (min 8 chars).
 * @returns {Promise<{
 *   id: string,
 *   username: string,
 *   email: string,
 *   creationDate: string,
 *   accessToken: string,
 * }>} The authenticated user with an access token. The refresh token is set as
 *   the HttpOnly `lynq_refresh` cookie, never returned to scripts.
 * @throws {Error} If credentials are invalid or the request fails. The thrown
 *   error carries `status` (HTTP code) and `reason` (server-provided message).
 */
const email_authenticate = async (email, password, requestUuid, remember) =>
  login('/auth/login/email', { email, password }, requestUuid, remember);

/**
 * Register a new user.
 *
 * Calls POST /auth/register (operationId: createUser).
 *
 * @param {object} userInfo - New user details (CreateUserRequest).
 * @param {string} userInfo.username - Unique username (3–20 chars).
 * @param {string} userInfo.password - User password (min 8 chars).
 * @param {string} userInfo.email - Unique email address (max 100 chars).
 * @param {'R_CANDIDATE' | 'R_COMPANY'} userInfo.role - Role the user registers
 *   with. Required: it is the claim every service authorizes against, and the
 *   only place the candidate/company choice is recorded.
 * @param {string} [requestUuid] - Correlation id for the `lynq-request-uuid`
 *   header; defaults to a fresh id. Registration passes a shared id so the IAM
 *   call and the subsequent backend profile/company call share one trace.
 * @returns {Promise<{
 *   id: string,
 *   username: string,
 *   email: string,
 *   creationDate: string,
 *   accessToken: string,
 * }>} The newly created user with an access token. The refresh token is set as
 *   the HttpOnly `lynq_refresh` session cookie.
 * @throws {Error} On invalid fields (400) or duplicate username/email (409).
 *   The thrown error carries `status` (HTTP code) and `reason` (server message).
 */
const user_register = async (userInfo, requestUuid = requestUuidUtil.newRequestUuid()) => {
  const response = await fetch(apiBaseUrl.url('/auth/register'), {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'lynq-request-uuid': requestUuid,
    },
    body: JSON.stringify(userInfo),
  });

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(
      payload?.reason ?? `Registration failed with status ${response.status}`
    );
    error.status = response.status;
    error.reason = payload?.reason;
    throw error;
  }

  // Unwrap the GlobalRestResponse envelope ({ success, data }) so callers get the
  // flat UserRestResponse with the new user's id and access token.
  return payload?.data;
}

/**
 * Update the authenticated user's password.
 *
 * Calls PATCH /auth/update-password (operationId: updatePassword). The endpoint
 * is secured, so a valid access token is required; on success it returns the
 * user with a freshly generated access token, and the rotated refresh token in
 * the HttpOnly `lynq_refresh` cookie.
 *
 * Goes through the caller's `authFetch` (see useApi) so an expired access token
 * is refreshed and the request retried once. Like every other secured call it
 * takes a path relative to the gateway, which relays it to lynq-iam.
 *
 * @param {(path: string, options?: object) => Promise<object>} authFetch - The
 *   secured fetcher (useApi's authFetch).
 * @param {string} currentPassword - The password being replaced.
 * @param {string} newPassword - The new password (min 8 chars).
 * @param {boolean} [remember] - Whether the session was remembered, so the
 *   rotated refresh cookie keeps the same lifetime.
 * @returns {Promise<{
 *   id: string,
 *   username: string,
 *   email: string,
 *   creationDate: string,
 *   accessToken: string,
 * }>} The user with the newly generated access token.
 * @throws {Error} On invalid fields (400), missing/invalid token (401), wrong
 *   current password (403), or account locked after too many failures (429). The thrown error carries `status` and `reason`.
 */
const user_update_password = async (authFetch, currentPassword, newPassword, remember = false) => {
  const payload = await authFetch(`/auth/update-password?remember=${remember}`, {
    method: 'PATCH',
    credentials: 'include',
    body: JSON.stringify({ currentPassword, newPassword }),
  });

  // Unwrap the GlobalRestResponse envelope ({ success, data }).
  return payload?.data;
}

/**
 * Generate a new access token from the refresh cookie.
 *
 * Calls POST /auth/refresh (operationId: generateNewAccessToken). The refresh
 * token travels in the HttpOnly `lynq_refresh` cookie the gateway set at login,
 * so the request is sent with credentials and carries no Authorization header
 * and no body.
 *
 * @returns {Promise<string>} The newly generated access token.
 * @throws {Error} On a missing refresh cookie (401) or an invalid/expired
 *   refresh token (403). The thrown error carries `status` and `reason`.
 */
const refresh_access_token = async (requestUuid = requestUuidUtil.newRequestUuid()) => {
  const response = await fetch(apiBaseUrl.url('/auth/refresh'), {
    method: 'POST',
    credentials: 'include',
    headers: {
      'lynq-request-uuid': requestUuid,
    },
  });

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(
      payload?.reason ?? `Token refresh failed with status ${response.status}`
    );
    error.status = response.status;
    error.reason = payload?.reason;
    throw error;
  }

  // AccessTokenRefreshedResponse is wrapped in a GlobalRestResponse ({ data }).
  return payload?.data?.accessToken;
}

/**
 * Check whether a username has a valid format and is still available.
 *
 * Calls GET /auth/check-username?username=<username> (operationId: checkUsername).
 * Public endpoint — no bearer token required. Used by the registration form to
 * flag a taken username as the user leaves the field, before submitting.
 *
 * @param {string} username - The username to check.
 * @param {string} [requestUuid] - Correlation id for the `lynq-request-uuid`
 *   header; defaults to a fresh id.
 * @returns {Promise<{ valid: boolean, reason: string | null }>} Whether the
 *   username is valid/available and, when not, the reason.
 * @throws {Error} On a non-OK response. Carries `status` and `reason`.
 */
const check_username = async (username, requestUuid = requestUuidUtil.newRequestUuid()) => {
  const query = new URLSearchParams({ username });
  const response = await fetch(apiBaseUrl.url(`/auth/check-username?${query}`), {
    method: 'GET',
    headers: {
      'lynq-request-uuid': requestUuid,
    },
  });

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(
      payload?.reason ?? `Username check failed with status ${response.status}`
    );
    error.status = response.status;
    error.reason = payload?.reason;
    throw error;
  }

  // Unwrap the GlobalRestResponse envelope ({ success, data }).
  return payload?.data;
}

/**
 * Check whether an email has a valid format and is still available.
 *
 * Calls GET /auth/check-email?email=<email> (operationId: checkEmail). Public
 * endpoint — no bearer token required. Used by the registration form to flag a
 * taken email as the user leaves the field, before submitting.
 *
 * @param {string} email - The email to check.
 * @param {string} [requestUuid] - Correlation id for the `lynq-request-uuid`
 *   header; defaults to a fresh id.
 * @returns {Promise<{ valid: boolean, reason: string | null }>} Whether the
 *   email is valid/available and, when not, the reason.
 * @throws {Error} On a non-OK response. Carries `status` and `reason`.
 */
const check_email = async (email, requestUuid = requestUuidUtil.newRequestUuid()) => {
  const query = new URLSearchParams({ email });
  const response = await fetch(apiBaseUrl.url(`/auth/check-email?${query}`), {
    method: 'GET',
    headers: {
      'lynq-request-uuid': requestUuid,
    },
  });

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(
      payload?.reason ?? `Email check failed with status ${response.status}`
    );
    error.status = response.status;
    error.reason = payload?.reason;
    throw error;
  }

  // Unwrap the GlobalRestResponse envelope ({ success, data }).
  return payload?.data;
}

/**
 * End the session server-side.
 *
 * Calls POST /auth/logout, which clears the HttpOnly `lynq_refresh` cookie and
 * revokes both tokens, so a copy of either stops working. Best-effort: it never
 * throws, because the local session is dropped regardless.
 *
 * @param {string} [accessToken] - The session's access token, to be revoked.
 */
const end_session = async (accessToken, requestUuid = requestUuidUtil.newRequestUuid()) => {
  try {
    await fetch(apiBaseUrl.url('/auth/logout'), {
      method: 'POST',
      credentials: 'include',
      headers: {
        'lynq-request-uuid': requestUuid,
        ...(accessToken && { Authorization: `Bearer ${accessToken}` }),
      },
    });
  } catch {
    return;
  }
}

export default {
  user_authenticate,
  email_authenticate,
  user_register,
  user_update_password,
  refresh_access_token,
  end_session,
  check_username,
  check_email,
};
