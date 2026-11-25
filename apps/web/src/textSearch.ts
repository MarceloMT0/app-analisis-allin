function searchPattern(source: string) {
  const parts = [''];
  let wildcard = false;
  for (let index = 0; index < source.length; index++) {
    const char = source[index];
    const next = source[index + 1];
    if (char === '~' && (next === '*' || next === '~')) {
      parts[parts.length - 1] += next;
      index++;
    } else if (char === '*') {
      wildcard = true;
      if (parts[parts.length - 1] || parts.length === 1) parts.push('');
    } else parts[parts.length - 1] += char;
  }
  return { parts, wildcard };
}

function matchWildcard(text: string, parts: string[]) {
  const prefix = parts[0];
  const suffix = parts[parts.length - 1];
  if (!text.startsWith(prefix) || !text.endsWith(suffix)) return false;

  // A fragment starts after the preceding one and cannot overlap the final anchor.
  let position = prefix.length;
  for (let index = 1; index < parts.length - 1; index++) {
    const part = parts[index];
    const found = text.indexOf(part, position);
    if (found < 0) return false;
    position = found + part.length;
  }
  return position <= text.length - suffix.length;
}

function searchMatcher({ parts, wildcard }: ReturnType<typeof searchPattern>, words?: boolean) {
  if (wildcard) return (text: string) => matchWildcard(text, parts);
  const [literal] = parts;
  if (!words) return (text: string) => text.includes(literal);
  const terms = literal.split(/\s+/).filter(Boolean);
  return (text: string) => terms.every((term) => text.includes(term));
}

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
  const pattern = searchPattern(normalize(query.trim()));
  const match = searchMatcher(pattern, options.words);
  const unrestricted = !pattern.parts.some(Boolean);
  const matches = (value: string | null | undefined) =>
    unrestricted || match(normalize(value ?? ''));
  return Object.assign(matches, {
    fields: (values: (string | null | undefined)[], joined = false) =>
      joined && !pattern.wildcard ? matches(values.join(' ')) : values.some(matches),
  });
}

export const searchHint =
  'Usa * para ignorar texto. Ej.: *aceite*motor* o 0108*. Sin * se conserva la búsqueda habitual.';
