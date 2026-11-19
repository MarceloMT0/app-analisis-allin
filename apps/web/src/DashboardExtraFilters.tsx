import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { appApi, date } from './api';
import { InterventionPicker } from './InterventionPicker';
import { ErrorBox } from './ui';
import type { DashboardContext } from './AnalysisDashboardCard';
import { searchHint } from './textSearch';
import {
  sourceOf,
  hasUnit,
  hasMaintenance,
  hasCodeSearch,
  hasWorkOrderSearch,
  hasTopFilter,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';

function TextFilter({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  useEffect(() => {
    if (draft === value) return;
    const timer = setTimeout(() => onChange(draft), 250);
    return () => clearTimeout(timer);
  }, [draft, value, onChange]);
  return (
    <label>
      {label}
      <input
        type="search"
        aria-label={label}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        title={searchHint}
      />
    </label>
  );
}
export function DashboardExtraFilters({
  id,
  filter,
  calculation,
  change,
  units = [],
  maintenanceTypes = [],
  context,
}: {
  id: Kind;
  filter: CardFilter;
  calculation: string;
  change: (filter: CardFilter) => void;
  units?: string[];
  maintenanceTypes?: string[];
  context: DashboardContext;
}) {
  const domain = sourceOf(id),
    cases = ['cases', 'liquids'].includes(domain);
  const [search, setSearch] = useState(''),
    [page, setPage] = useState(0);
  const params = new URLSearchParams({
    calculation_id: calculation,
    include_events: 'false',
    limit: '50',
    offset: String(page),
    query: search,
    sort: 'priority',
  });
  context.family.forEach((v) => params.append('family', v));
  context.padron.forEach((v) => params.append('padron', v));
  if (context.from) params.set('date_from', context.from);
  if (context.to) params.set('date_to', context.to);
  if (filter.componentScope) params.set('component_scope', filter.componentScope);
  if (filter.system !== undefined) params.set('exact_system', filter.system);
  filter.severities?.forEach((v) => params.append('severity', v));
  if (domain !== 'liquids') filter.caseTypes?.forEach((v) => params.append('case_type', v));
  if (domain === 'liquids') params.append('case_type', 'LIQUID_OVERUSE');
  const query = useQuery({
    queryKey: ['dashboard-case-picker', params.toString()],
    enabled: cases && !!calculation,
    queryFn: ({ signal }) =>
      appApi<{
        total: number;
        items: {
          id: number;
          component: string;
          padron: string;
          end_date: string;
          severity: string;
        }[];
      }>('/analisis/salidas-repetidas?' + params, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  return (
    <>
      {hasMaintenance(id) && (
        <label>
          Tipo de MP
          <select
            aria-label="Tipo de MP"
            value={filter.maintenance || ''}
            onChange={(e) => change({ maintenance: e.target.value || undefined })}
          >
            <option value="">Todos los MP</option>
            {[
              ...new Set([
                ...(filter.maintenance ? [filter.maintenance] : []),
                ...maintenanceTypes,
              ]),
            ].map((mp) => (
              <option key={mp}>{mp}</option>
            ))}
          </select>
        </label>
      )}
      {hasUnit(id) && !['demand', 'cross', 'cross_parts', 'historical_demand'].includes(domain) && (
        <label>
          Unidad
          <select
            aria-label="Unidad"
            value={filter.unit === undefined ? '__all' : filter.unit}
            onChange={(e) =>
              change({ unit: e.target.value === '__all' ? undefined : e.target.value })
            }
          >
            <option value="__all">Todas las unidades</option>
            {[...new Set([...(filter.unit !== undefined ? [filter.unit] : []), ...units])].map(
              (u) => (
                <option key={u} value={u}>
                  {u || 'Sin unidad'}
                </option>
              ),
            )}
          </select>
        </label>
      )}
      <TextFilter
        label="Buscar en esta tarjeta"
        value={filter.query || ''}
        onChange={(query) => change({ query: query || undefined })}
      />
      {hasCodeSearch(id) && (
        <TextFilter
          label="Producto o código"
          value={filter.code || ''}
          onChange={(code) => change({ code: code || undefined })}
        />
      )}
      {hasWorkOrderSearch(id) && (
        <TextFilter
          label="Orden de trabajo"
          value={filter.workOrder || ''}
          onChange={(workOrder) => change({ workOrder: workOrder || undefined })}
        />
      )}
      {hasTopFilter(id) && (
        <label>
          Grupos del ranking
          <select
            aria-label="Grupos del ranking"
            value={filter.top || 10}
            onChange={(e) => change({ top: Number(e.target.value) })}
          >
            {[5, 10, 20, 30].map((n) => (
              <option key={n} value={n}>
                Top {n}
              </option>
            ))}
          </select>
        </label>
      )}
      {cases && (
        <>
          <TextFilter
            label="Buscar caso por componente o padrón"
            value={search}
            onChange={(value) => {
              setSearch(value);
              setPage(0);
            }}
          />
          {query.error ? (
            <ErrorBox error={query.error} retry={() => void query.refetch()} />
          ) : (
            <>
              <InterventionPicker
                label="Caso seleccionado"
                value={String(filter.caseId || '')}
                placeholder="Todos los casos"
                disabled={query.isPending}
                options={[
                  { value: '', label: 'Todos los casos' },
                  ...(filter.caseId && !query.data?.items.some((r) => r.id === filter.caseId)
                    ? [{ value: String(filter.caseId), label: 'Caso ' + filter.caseId }]
                    : []),
                  ...(query.data?.items || []).map((r) => ({
                    value: String(r.id),
                    label: r.component + ' · Padrón ' + r.padron,
                    detail: date(r.end_date) + ' · ' + r.severity,
                  })),
                ]}
                onChange={(value) => change({ caseId: value ? Number(value) : undefined })}
              />
              <div className="header-actions">
                <button
                  className="button secondary"
                  disabled={!page || query.isFetching}
                  onClick={() => setPage(Math.max(0, page - 50))}
                >
                  Casos anteriores
                </button>
                <small>
                  {query.data?.total ? page + 1 : 0}–{Math.min(page + 50, query.data?.total || 0)}{' '}
                  de {query.data?.total || 0}
                </small>
                <button
                  className="button secondary"
                  disabled={page + 50 >= (query.data?.total || 0) || query.isFetching}
                  onClick={() => setPage(page + 50)}
                >
                  Más casos
                </button>
              </div>
            </>
          )}
        </>
      )}
    </>
  );
}
