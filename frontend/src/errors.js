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
