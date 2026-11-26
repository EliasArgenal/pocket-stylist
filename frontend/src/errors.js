// Turns a DRF validation error body ({ field: ["message", ...] }) into a flat
// list of "Field: message" strings. Non-field bodies ({ detail: "..." }) work too.
export function extractFieldErrors(data) {
  if (!data || typeof data !== "object") return [];
  return Object.entries(data).flatMap(([field, messages]) => {
    const list = Array.isArray(messages) ? messages : [messages];
    const label = field === "detail" || field === "non_field_errors" ? "" : `${field.charAt(0).toUpperCase()}${field.slice(1)}: `;
    return list.map((msg) => `${label}${msg}`);
  });
}

// A friendly sentence for a failed page load, based on what went wrong.
// `what` is the thing that failed to load, e.g. "your closet".
export function loadErrorMessage(err, what) {
  const status = err?.response?.status;
  if (!err?.response) {
    return `Can't reach the server, so ${what} couldn't be loaded. Check that the backend is running, then retry.`;
  }
  if (status === 401 || status === 403) {
    return `You're not signed in, so ${what} couldn't be loaded. Check VITE_API_TOKEN in your .env (see src/api/client.js), then retry.`;
  }
  if (status >= 500) {
    return `The server hit a problem loading ${what}. Try again in a moment.`;
  }
  return `Couldn't load ${what}. Try again.`;
}

// Same idea for a failed save/action (not a page load).
export function actionErrorMessage(err, what) {
  if (!err?.response) return `Can't reach the server, so ${what} didn't work. Check that the backend is running and try again.`;
  if (err.response.status === 401 || err.response.status === 403) {
    return `You're not signed in, so ${what} didn't work. Check VITE_API_TOKEN in your .env (see src/api/client.js).`;
  }
  return `Something went wrong ${what}. Try again.`;
}
