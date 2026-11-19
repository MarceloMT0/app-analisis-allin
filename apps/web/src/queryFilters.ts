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

/** Previous rows may be retained for paging only, never under a new publication or filter. */
export function sameReadScope(previous: unknown, current: string) {
  if (typeof previous !== 'string') return false;
  const scope = (raw: string) => {
    const p = new URLSearchParams(raw);
    p.delete('offset');
    p.delete('limit');
    return [...p.entries()]
      .sort(([a, x], [b, y]) => a.localeCompare(b) || x.localeCompare(y))
      .map((pair) => JSON.stringify(pair))
      .join('|');
  };
  return scope(previous) === scope(current);
}
