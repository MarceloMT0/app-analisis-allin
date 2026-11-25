/** Validate the normalized destination while preserving the caller's query. */
export function safeReturnLocation(value: string | null, path: RegExp, origin: string) {
  if (!value?.startsWith('/app/') || /[\\\r\n]/.test(value)) return null;
  const url = new URL(value, origin);
  return !url.hash && path.test(url.pathname) ? value : null;
}
