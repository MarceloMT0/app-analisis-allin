/** UI adapter of the shared text-search contract. Verified against Python/SQL fixtures. */
export function textSearch(
  query: string,
  options: { words?: boolean; ignoreAccents?: boolean } = {},
) {
  const normalize = (value: string) =>
    (options.ignoreAccents
      ? value.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      : value
    ).toUpperCase();
  const source = normalize(query.trim());
  const parts = [''];
  let wildcard = false;
  for (let index = 0; index < source.length; index++) {
    const char = source[index];
    if (char === '~' && index + 1 < source.length && '*~'.includes(source[index + 1]))
      parts[parts.length - 1] += source[++index];
    else if (char === '*') {
      wildcard = true;
      if (parts[parts.length - 1] || parts.length === 1) parts.push('');
    } else parts[parts.length - 1] += char;
  }
  const words = options.words && !wildcard ? parts[0].split(/\s+/).filter(Boolean) : null;
  const matches = (value: string | null | undefined) => {
    const text = normalize(value || '');
    if (!parts.some(Boolean)) return true;
    if (words) return words.every((word) => text.includes(word));
    if (!wildcard) return text.includes(parts[0]);
    let position = 0;
    for (let index = 0; index < parts.length; index++) {
      const part = parts[index];
      if (!part) continue;
      let found: number;
      if (index === 0) {
        if (!text.startsWith(part)) return false;
        found = 0;
      } else if (index === parts.length - 1) {
        found = text.length - part.length;
        if (found < position || !text.endsWith(part)) return false;
      } else {
        found = text.indexOf(part, position);
        if (found < 0) return false;
      }
      position = found + part.length;
    }
    return true;
  };
  return Object.assign(matches, {
    fields: (values: (string | null | undefined)[], joined = false) =>
      joined && !wildcard
        ? matches(values.map((value) => value || '').join(' '))
        : values.some(matches),
  });
}

export const searchHint =
  'Usa * para ignorar texto. Ej.: *aceite*motor* o 0108*. Sin * se conserva la búsqueda habitual.';
