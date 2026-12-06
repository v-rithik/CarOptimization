export class ApiError extends Error {
  constructor(message, status = 0, errors = [], fieldErrors = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.errors = errors;
    this.fieldErrors = fieldErrors;
  }
}

export async function apiRequest(path, body, signal) {
  let response;
  try {
    response = await fetch(path, {
      method: body === undefined ? 'GET' : 'POST',
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError('Unable to reach the API. Check that Flask is running and the development proxy is configured.');
  }
  let data;
  try { data = await response.json(); }
  catch { throw new ApiError('The API returned an unreadable response.', response.status); }
  if (!response.ok) {
    const fieldErrors = data.field_errors && typeof data.field_errors === 'object' ? data.field_errors : {};
    const errors = data.errors || [];
    const fallbackMessage = (errors.length || Object.keys(fieldErrors).length)
      ? 'Please correct the following inputs:'
      : 'The request failed.';
    throw new ApiError(data.message || fallbackMessage, response.status, errors, fieldErrors);
  }
  return data;
}
