function isProductField(value: unknown, limit: number): value is string {
  return typeof value === 'string' && value.trim() !== '' && [...value].length <= limit;
}

export function parseScheduleDemandProduct(raw: string | null) {
  if (!raw) return null;
  try {
    const value: { code?: unknown; unit?: unknown } | null = JSON.parse(raw);
    if (!value) return null;
    const { code, unit } = value;
    return isProductField(code, 200) && isProductField(unit, 50) ? { code, unit } : null;
  } catch {
    return null;
  }
}
