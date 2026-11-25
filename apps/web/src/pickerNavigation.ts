type PickerAction = { position: number } | 'select' | null;

export function pickerAction(
  key: string,
  current: number,
  count: number,
  useBoundaries: boolean,
): PickerAction {
  if (key === 'Enter') return 'select';
  if (useBoundaries && key === 'Home') return { position: 0 };
  if (useBoundaries && key === 'End') return { position: Math.max(0, count - 1) };
  if (key !== 'ArrowDown' && key !== 'ArrowUp') return null;
  const next = current + (key === 'ArrowDown' ? 1 : -1);
  return { position: Math.max(0, Math.min(count - 1, next)) };
}

export function startsPickerSearch(
  event: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey'>,
) {
  return (
    event.key.length === 1 && event.key !== ' ' && !event.ctrlKey && !event.metaKey && !event.altKey
  );
}

export function pickerInitialQuery(
  event: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey'>,
) {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') return '';
  return startsPickerSearch(event) ? event.key : undefined;
}
