import type { Tile } from './analysisDashboardLayout';

/** Curated presentations only: values and scopes still come from published readers. */
export const dashboardViews = {
  fleet: {
    title: 'Flota y componentes',
    description: 'Vencimientos, buses afectados y prioridades por componente.',
    tiles: [
      { id: 'doc_05_buses', x: 0, y: 0, w: 3, h: 3 },
      { id: 'doc_05_state_Vencido', x: 3, y: 0, w: 3, h: 3 },
      { id: 'doc_05_state_Proximo', x: 6, y: 0, w: 3, h: 3 },
      { id: 'doc_05_state_Sin_registro', x: 9, y: 0, w: 3, h: 3 },
      { id: 'doc_06_state_family', x: 0, y: 3, w: 6, h: 5 },
      { id: 'doc_05_overdue_component_component', x: 6, y: 3, w: 6, h: 5 },
      { id: 'doc_05_priorities', x: 0, y: 8, w: 12, h: 6 },
    ] satisfies Tile[],
  },
  maintenance: {
    title: 'Mantenimiento',
    description: 'Buses por atender, próximos MP y programación estimada.',
    tiles: [
      { id: 'attention', x: 0, y: 0, w: 3, h: 3 },
      { id: 'doc_07_vencido', x: 3, y: 0, w: 3, h: 3 },
      { id: 'doc_07_proximo', x: 6, y: 0, w: 3, h: 3 },
      { id: 'doc_07_revisar', x: 9, y: 0, w: 3, h: 3 },
      { id: 'doc_07_states_family', x: 0, y: 3, w: 6, h: 5 },
      { id: 'doc_07_dates_week', x: 6, y: 3, w: 6, h: 5 },
      { id: 'doc_07_vehicles', x: 0, y: 8, w: 12, h: 6 },
    ] satisfies Tile[],
  },
  supplies: {
    title: 'Repuestos',
    description: 'Demanda preventiva e histórica, costos conocidos y casos por resolver.',
    tiles: [
      { id: 'demand', x: 0, y: 0, w: 3, h: 4 },
      { id: 'demandCost', x: 3, y: 0, w: 3, h: 4 },
      { id: 'unresolved', x: 6, y: 0, w: 3, h: 4 },
      { id: 'doc_12_buses', x: 9, y: 0, w: 3, h: 4 },
      { id: 'doc_12_cost', x: 0, y: 4, w: 6, h: 5 },
      { id: 'doc_12_events_week', x: 6, y: 4, w: 6, h: 5 },
      { id: 'doc_12_total', x: 0, y: 9, w: 12, h: 6 },
      { id: 'doc_12_unresolved', x: 0, y: 15, w: 12, h: 5 },
    ] satisfies Tile[],
  },
};
export type DashboardView = keyof typeof dashboardViews;
export function dashboardView(value: string | null): DashboardView | null {
  return value && Object.hasOwn(dashboardViews, value) ? (value as DashboardView) : null;
}
