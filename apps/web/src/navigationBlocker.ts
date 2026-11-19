const checks = new Set<() => boolean>();
let present: ((proceed: () => void) => void) | undefined;
export function registerDraft(check: () => boolean) {
  checks.add(check);
  return () => {
    checks.delete(check);
  };
}
export function hasDrafts() {
  return [...checks].some((check) => check());
}
export function presentNavigationGuard(handler: (proceed: () => void) => void) {
  present = handler;
  return () => {
    present = undefined;
  };
}
export function requestNavigation(proceed: () => void, force = false) {
  if (!force && hasDrafts() && present) present(proceed);
  else proceed();
}
