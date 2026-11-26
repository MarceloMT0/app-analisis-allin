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

export type ViewQueryPatch = Record<string, string | readonly string[] | null>;
export type ViewValue = string | string[] | number | null;

export function readViewParameter<T extends ViewValue>(
  params: URLSearchParams,
  key: string,
  initial: T,
): T {
  if (!params.has(key)) return initial;
  if (Array.isArray(initial)) return params.getAll(key).filter(Boolean) as T;
  if (typeof initial === 'number') {
    const value = Number(params.get(key));
    return (Number.isFinite(value) && value >= 0 ? value : initial) as T;
  }
  return params.get(key) as T;
}

function keepsEmptyList(result: ViewValue, initial: ViewValue) {
  return Array.isArray(result) && !result.length && Array.isArray(initial) && initial.length > 0;
}

export function writeViewParameter<T extends ViewValue>(
  params: URLSearchParams,
  key: string,
  result: T,
  initial: T,
  defaults: string,
) {
  params.delete(key);
  if (keepsEmptyList(result, initial)) {
    params.append(key, '');
    return;
  }
  if (result === null || result === '' || JSON.stringify(result) === defaults) return;
  const values = Array.isArray(result) ? result : [result];
  values.forEach((item) => params.append(key, String(item)));
}

export function applyViewQuery(
  params: URLSearchParams,
  values: ViewQueryPatch,
  clear: readonly string[] = [],
) {
  for (const key of clear) params.delete(key);
  for (const [key, value] of Object.entries(values)) {
    if (typeof value === 'string') {
      params.set(key, value);
      continue;
    }
    params.delete(key);
    value?.forEach((entry) => params.append(key, entry));
  }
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
