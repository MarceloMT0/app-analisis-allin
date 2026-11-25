type NavigationModifiers = Pick<MouseEvent, 'ctrlKey' | 'metaKey' | 'shiftKey' | 'altKey'>;

export function hasNavigationModifier(event: NavigationModifiers) {
  return event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
}
