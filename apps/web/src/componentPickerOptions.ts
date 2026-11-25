import { textSearch } from './textSearch';

export function componentPickerOptions(options: string[], query: string, selected: string) {
  const matches = textSearch(query, { words: true, ignoreAccents: true });
  const preferred = query.trim().toUpperCase() || selected;
  return [...new Set(options)]
    .filter(matches)
    .sort(
      (left, right) =>
        Number(right === preferred) - Number(left === preferred) || left.localeCompare(right, 'es'),
    );
}
