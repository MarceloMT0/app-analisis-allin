const tabs = [
  { value: 'products', section: 'productos', label: 'Productos y uso' },
  { value: 'frequencies', section: 'frecuencias', label: 'Frecuencias' },
  { value: 'plan', section: 'plan-preventivo', label: 'Plan preventivo' },
  {
    value: 'consumption',
    section: 'control-salidas',
    label: 'Consumo',
    pageLabel: 'Control de salidas',
  },
  { value: 'configuration', section: 'configuracion', label: 'Configuración' },
] as const;

type WorkspaceTab = (typeof tabs)[number];
const defaultTab = tabs[0];
const bySection = new Map<string, WorkspaceTab>(tabs.map((tab) => [tab.section, tab]));
const byValue = new Map<string, WorkspaceTab>(tabs.map((tab) => [tab.value, tab]));
const localOptions = tabs.map(({ value, label }) => ({ value, label }));
const pageOptions = tabs.map((tab) => ({
  value: tab.value,
  label: 'pageLabel' in tab ? tab.pageLabel : tab.label,
}));

export function workspaceTab(section: string, frequencyCode: string) {
  if (frequencyCode) return 'frequencies';
  return (bySection.get(section) ?? defaultTab).value;
}

export function workspaceTabOptions(page: boolean) {
  return page ? pageOptions : localOptions;
}

export function workspaceSectionDestination(current: string, value: string, code?: string) {
  const url = new URL(current);
  const tab = byValue.get(value) ?? defaultTab;
  url.searchParams.set('section', tab.section);
  url.searchParams.delete('frequencyCode');
  url.searchParams.delete('frequencyFamily');
  if (code) url.searchParams.set('frequencyCode', code);
  return url.pathname + url.search;
}
