import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { CardFilter } from './analysisCardCatalog';
import type { DashboardContext } from './AnalysisDashboardCard';
import { appApi, date } from './api';
import { DashboardFilterSearch } from './DashboardFilterSearch';
import { DashboardPager } from './DashboardPager';
import { InterventionPicker } from './InterventionPicker';
import { applyViewQuery } from './queryFilters';
import { ErrorBox } from './ui';

const pageSize = 50;
const emptyCase = { value: '', label: 'Todos los casos' };
type CaseDomain = 'cases' | 'liquids';
type CaseRow = {
  id: number;
  component: string;
  padron: string;
  end_date: string;
  severity: string;
};
type CasePage = { total: number; items: CaseRow[] };

export function isDetailedCaseDomain(domain: string): domain is CaseDomain {
  return domain === 'cases' || domain === 'liquids';
}

function readerScope(
  domain: CaseDomain,
  context: DashboardContext,
  filter: CardFilter,
  search: string,
) {
  const params = new URLSearchParams({
    calculation_id: context.calculation,
    include_events: 'false',
    limit: String(pageSize),
    query: search,
    sort: 'priority',
  });
  applyViewQuery(params, {
    site: context.site ?? null,
    family: context.family,
    padron: context.padron,
    date_from: context.from || null,
    date_to: context.to || null,
    component_scope: filter.componentScope || null,
    system: filter.system ?? null,
    severity: filter.severities ?? null,
    case_type: domain === 'liquids' ? ['LIQUID_OVERUSE'] : (filter.caseTypes ?? null),
  });
  return params.toString();
}

function caseOptions(items: CaseRow[], selected?: number) {
  const choices = items.map((row) => ({
    value: String(row.id),
    label: row.component + ' · Padrón ' + row.padron,
    detail: date(row.end_date) + ' · ' + row.severity,
  }));
  const retained =
    selected && !items.some((row) => row.id === selected)
      ? [{ value: String(selected), label: 'Caso ' + selected }]
      : [];
  return [emptyCase, ...retained, ...choices];
}

function CaseResults({
  scope,
  ready,
  value,
  onChange,
}: {
  scope: string;
  ready: boolean;
  value: number | undefined;
  onChange: (value: number | undefined) => void;
}) {
  const [offset, setOffset] = useState(0);
  const request = scope + '&offset=' + offset;
  const query = useQuery({
    queryKey: ['dashboard-case-picker', request],
    enabled: ready,
    queryFn: ({ signal }) => appApi<CasePage>('/analisis/salidas-repetidas?' + request, { signal }),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  return (
    <>
      <InterventionPicker
        label="Caso seleccionado"
        value={String(value ?? '')}
        placeholder="Todos los casos"
        disabled={query.isPending}
        options={caseOptions(query.data?.items ?? [], value)}
        onChange={(selected) => onChange(selected ? Number(selected) : undefined)}
      />
      <DashboardPager
        total={query.data?.total ?? 0}
        offset={offset}
        busy={query.isFetching}
        onPage={setOffset}
        pageSize={pageSize}
        previousLabel="Casos anteriores"
        nextLabel="Más casos"
        compact
      />
    </>
  );
}

export function DashboardCasePicker({
  domain,
  context,
  filter,
  onChange,
}: {
  domain: CaseDomain;
  context: DashboardContext;
  filter: CardFilter;
  onChange: (value: number | undefined) => void;
}) {
  const [search, setSearch] = useState('');
  const scope = readerScope(domain, context, filter, search);
  return (
    <>
      <DashboardFilterSearch
        label="Buscar caso por componente o padrón"
        value={search}
        onChange={setSearch}
      />
      <CaseResults
        key={scope}
        scope={scope}
        ready={Boolean(context.calculation)}
        value={filter.caseId}
        onChange={onChange}
      />
    </>
  );
}
