export type DemandProduct = {
  code: string;
  component: string;
  description: string;
  unit: string;
  quantity: number;
  events: number;
  buses: number;
  known_cost: number;
  missing_price_events: number;
};

export type DemandNeed = {
  need_id: string;
  padron: string;
  family: string;
  maintenance_type: string;
  projected_date: string;
  original_code: string;
  component: string;
  quantity: number | null;
  unit: string;
  selection_origin: 'padron' | 'flota' | 'unresolved';
  selection_evidence: {
    date: string | null;
    work_order: string;
    padron: string;
    code: string;
    description: string;
  };
  issues: string[];
};

export type DemandPage<T> = {
  items: T[];
  total: number;
};

export type DemandScope = { calculationId: string; period: number };

export const demandReaders = {
  products: {
    path: '',
    size: 50,
    pending: 'Cargando productos previstos…',
    empty: 'No hay productos previstos para este período.',
    pager: 'Productos previstos',
  },
  unresolved: {
    path: '/por-resolver',
    size: 25,
    pending: 'Cargando casos por resolver…',
    empty: 'No hay necesidades por resolver en este período.',
    pager: 'Casos por resolver',
  },
  breakdown: {
    path: '/necesidades',
    size: 25,
    pending: 'Cargando buses…',
    empty: 'Sin necesidades para este período.',
    pager: 'Necesidades del producto',
  },
};

export type DemandListView = 'products' | 'unresolved';
export type DemandReader = keyof typeof demandReaders;
export type DemandSelection =
  { kind: DemandListView; query: string } | { kind: 'breakdown'; code: string; unit: string };

export function readDemandListView(raw: string) {
  return raw === 'unresolved' ? 'unresolved' : 'products';
}

export function demandReaderRequest(
  scope: DemandScope,
  selection: DemandSelection,
  offset: number,
) {
  const reader = demandReaders[selection.kind];
  const params = new URLSearchParams({
    calculation_id: scope.calculationId,
    period_days: String(scope.period),
    offset: String(offset),
    limit: String(reader.size),
  });
  if (selection.kind === 'breakdown') {
    params.set('code', selection.code);
    params.set('unit', selection.unit);
  } else params.set('query', selection.query);
  return `/proyeccion/preventiva/demanda${reader.path}?${params}`;
}
