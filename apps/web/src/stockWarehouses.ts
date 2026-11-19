import registry from '../../../packages/allin_contracts/src/allin_contracts/site_registry.json';
const names = Object.fromEntries(
  Object.entries(registry.warehouses).flatMap(([name, codes]) => codes.map((code) => [code, name])),
);
export function stockWarehouseLabel(code: string) {
  return names[code] ? `${names[code]} · ${code}` : code;
}

export function stockSiteLabel(
  code: string,
  mapping = registry.warehouses as Record<string, string[]>,
) {
  return Object.entries(mapping).find(([, codes]) => codes.includes(code))?.[0] || code;
}

/** One visible location filter. Unknown ERP warehouses remain individual options. */
export function stockSiteOptions(warehouses: string[], mapping?: Record<string, string[]>) {
  const groups = Object.entries(mapping || {}).filter(([, codes]) =>
    codes.some((code) => warehouses.includes(code)),
  );
  const mapped = new Set(groups.flatMap(([, codes]) => codes));
  return [
    ...groups.map(([name]) => ({ value: name, label: name })),
    ...warehouses
      .filter((code) => !mapped.has(code))
      .map((code) => ({ value: code, label: stockSiteLabel(code, mapping) })),
  ].sort((a, b) => a.label.localeCompare(b.label, 'es'));
}
