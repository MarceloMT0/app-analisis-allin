/** Repeated query parameters preserve each selected value, including names with commas. */
export function queryParams(values: Record<string, string | readonly string[]> = {}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    for (const entry of typeof value === 'string' ? [value] : value) {
      if (entry) params.append(key, entry);
    }
  }
  return params;
}
