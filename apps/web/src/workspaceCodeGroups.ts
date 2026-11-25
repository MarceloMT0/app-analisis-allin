import type { ControlledComponentDetail } from './api';
import type { CompatibilityPolicy, ComponentVariant } from './technicalApi';
import { textSearch } from './textSearch';

export const directWorkspaceScope = 'component';
type CodeRow = ControlledComponentDetail['codes'][number];

function codeScope(policy: CompatibilityPolicy | undefined) {
  if (policy?.association_conflict) return directWorkspaceScope;
  return policy?.variant_id ?? directWorkspaceScope;
}

function matchesCode(matches: ReturnType<typeof textSearch>, code: string, row?: CodeRow) {
  return matches.fields(
    [
      code,
      row?.item.erp_name,
      ...(row?.erp_descriptions.map(({ description }) => description) ?? []),
    ],
    true,
  );
}

export function groupWorkspaceCodes(
  codes: readonly string[],
  sourceByCode: ReadonlyMap<string, CodeRow>,
  policyByCode: ReadonlyMap<string, CompatibilityPolicy>,
  variants: readonly ComponentVariant[],
  query: string,
) {
  const matches = textSearch(query);
  const matchingVariants = new Set(
    variants.filter(({ name }) => matches(name)).map(({ id }) => id),
  );
  const grouped = new Map<string, string[]>();
  for (const code of codes) {
    const scope = codeScope(policyByCode.get(code));
    if (!matchingVariants.has(scope) && !matchesCode(matches, code, sourceByCode.get(code)))
      continue;
    const group = grouped.get(scope);
    if (group) group.push(code);
    else grouped.set(scope, [code]);
  }
  return grouped;
}
