export class ApiError extends Error {
  constructor(message, status = 0, errors = []) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.errors = errors;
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
    throw new ApiError(data.message || (data.errors?.length ? 'Some inputs are invalid. Review the details below.' : 'The request failed.'),
      response.status, data.errors || []);
  }
  return data;
}
