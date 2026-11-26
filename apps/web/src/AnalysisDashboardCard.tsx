import { siteReaderApplies } from './SiteFilter';
import { useEffect, lazy, Suspense } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi, date, number } from './api';
import { navigate } from './navigation';
import { catalog, type Kind, type CardFilter, isHistorical } from './analysisCardCatalog';
import { Evolution, money, type Summary, type Counts } from './AnalysisEvolution';
import { ErrorBox } from './ui';
import {
  legacyDashboardOrigin,
  legacyDashboardRequest,
  type LegacyMetric,
} from './legacyDashboardReader';

type Rank = Counts & { component?: string; system?: string; padron?: string; family?: string };
type Aggregate = {
  value: number;
  excluded: number;
  attention: number;
  unresolved: number;
  cost: number | null;
  unpriced: number;
  context: string;
  rows: { label: string; value: number }[];
};
export type DashboardContext = {
  calculation: string;
  site?: string[];
  family: string[];
  padron: string[];
  from: string;
  to: string;
  location: string;
  ready: boolean;
};

type LegacyCardProps = {
  id: Kind;
  context: DashboardContext;
  filter: CardFilter;
  metric: LegacyMetric;
  view: 'bars' | 'line';
  height: number;
  editFilters: () => void;
};

type LegacyRead = Summary &
  Aggregate & {
    total: number;
    items: (Rank & { id?: number; severity?: string })[];
    unpriced_groups: number;
  };

type LegacyDrill = (extra?: Record<string, string>, month?: string) => void;

/** Identical scope keys keep one reader alive while any other card still observes it. */
function useLegacyCardReader(
  id: Kind,
  context: DashboardContext,
  filter: CardFilter,
  metric: LegacyMetric,
  supportsSite: boolean,
) {
  const client = useQueryClient();
  const { path, params } = legacyDashboardRequest(id, context, filter, metric, supportsSite);
  const queryKey = ['analysis-dashboard', path, params];
  const query = useQuery({
    queryKey,
    enabled: context.ready,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) => appApi<LegacyRead>(`${path}?${params}`, { signal }),
  });
  useEffect(
    () => () => {
      queueMicrotask(() => {
        const entry = client.getQueryCache().find({ queryKey, exact: true });
        if (entry && entry.getObserversCount() === 0)
          void client.cancelQueries({ queryKey, exact: true });
      });
    },
    [path, params, client],
  );
  return query;
}

function legacyComponentLabel(scope: string | undefined) {
  try {
    return scope ? (JSON.parse(scope) as string[]).join(' · ') : '';
  } catch {
    return 'Componente inválido';
  }
}

function legacyScopeLabel(
  id: Kind,
  filter: CardFilter,
  sites: string[] | undefined,
  supportsSite: boolean,
) {
  const site = sites?.length
    ? supportsSite
      ? ' · Sede de las salidas'
      : ' · Global · Sede no aplica'
    : '';
  if (isHistorical(id)) return 'Período seleccionado' + site;
  if (catalog[id].source === 'projection') return `Próximos ${filter.horizon || 90} días` + site;
  return 'Al corte' + site;
}

function legacyFilterLabels(filter: CardFilter) {
  return [
    legacyComponentLabel(filter.componentScope),
    filter.system !== undefined ? filter.system || 'Sin sistema' : '',
    filter.condition,
    filter.unit,
    filter.origin,
    ...(filter.caseTypes || []),
    ...(filter.severities || []),
    ...(filter.states || []),
  ].filter(Boolean);
}

function LegacyCardScope({
  id,
  filter,
  sites,
  supportsSite,
  edit,
}: {
  id: Kind;
  filter: CardFilter;
  sites: string[] | undefined;
  supportsSite: boolean;
  edit: () => void;
}) {
  const filters = legacyFilterLabels(filter);
  const label = filters.join(' · ');
  return (
    <div className="dashboard-card-scope">
      <small>{legacyScopeLabel(id, filter, sites, supportsSite)}</small>
      {filters.length > 0 && (
        <button onClick={edit} className="dashboard-local-chip" title={label}>
          {label}
        </button>
      )}
    </div>
  );
}

type SummaryReading = { value: string; label?: string };
const summaryReadings: Partial<Record<Kind, (data: Summary) => SummaryReading>> = {
  outputs: ({ kpis }) => ({ value: number(kpis.outputs), label: 'movimientos' }),
  cost: ({ kpis }) => ({
    value: kpis.outputs ? money(kpis.estimated_cost) : 'Sin movimientos',
    label: kpis.unpriced_outputs ? `Parcial · ${kpis.unpriced_outputs} sin precio` : '',
  }),
  priceCoverage: ({ kpis }) => ({
    value: kpis.outputs
      ? number((kpis.priced_outputs / kpis.outputs) * 100) + ' %'
      : 'Sin movimientos',
    label: `${kpis.priced_outputs} con precio · ${kpis.unpriced_outputs} sin precio`,
  }),
  averageCost: ({ kpis }) => ({
    value: kpis.priced_outputs
      ? money(kpis.estimated_cost! / kpis.priced_outputs)
      : 'Sin precios disponibles',
    label: `${kpis.priced_outputs} salidas valorizadas${kpis.unpriced_outputs ? ' · Parcial' : ''}`,
  }),
  latest: ({ details }) => ({
    value: details?.latest ? date(String(details.latest)) : 'Sin salidas',
  }),
};

function summaryReading(id: Kind, data: Summary): SummaryReading {
  const format = summaryReadings[id];
  if (format) return format(data);
  return {
    value: number(Number(data.details?.[catalog[id].field] || 0)),
    label: id === 'componentCount' ? 'Identidades componente + sistema' : '',
  };
}

function LegacySummary({
  id,
  data,
  metric,
  view,
  open,
}: Pick<LegacyCardProps, 'id' | 'metric' | 'view'> & {
  data: LegacyRead;
  open: LegacyDrill;
}) {
  if (id === 'evolution')
    return (
      <Evolution
        data={data.evolution}
        metric={metric}
        view={view}
        open={(month) => open({}, month)}
      />
    );
  const { value, label } = summaryReading(id, data);
  return (
    <button className="dashboard-kpi" onClick={() => open()}>
      <strong>{value}</strong>
      {label && <span>{label}</span>}
    </button>
  );
}

function legacyRankIdentity(
  field: string,
  row: Rank,
  selected: string[],
): { title?: string; subtitle?: string; target: Record<string, string> | null } {
  if (field === 'component')
    return {
      title: row.component,
      subtitle: row.system,
      target: { componentScope: JSON.stringify([row.component, row.system || '']) },
    };
  if (field === 'padron')
    return {
      title: 'Padrón ' + row.padron,
      subtitle: row.family,
      target:
        !selected.length || selected.includes(row.padron!) ? { outputsPadron: row.padron! } : null,
    };
  if (field === 'family')
    return {
      title: row.family || 'Sin sistema',
      subtitle: '',
      target: { outputsFamily: row.family! },
    };
  return {
    title: row.system || 'Sin sistema',
    subtitle: '',
    target: { outputsExactSystem: row.system! },
  };
}

function LegacyRankRow({
  field,
  row,
  cost,
  maximum,
  selected,
  open,
}: {
  field: string;
  row: Rank;
  cost: boolean;
  maximum: number;
  selected: string[];
  open: LegacyDrill;
}) {
  const { title, subtitle, target } = legacyRankIdentity(field, row, selected);
  const value = cost ? row.estimated_cost : row.outputs;
  function drill() {
    if (target) open(target);
  }
  return (
    <button className="dashboard-ranking-row" onClick={drill}>
      <span>
        <strong>{title}</strong>
        <small>{subtitle}</small>
      </span>
      <b>{cost ? money(row.estimated_cost) : number(row.outputs)}</b>
      {cost && row.unpriced_outputs > 0 && <small>Parcial</small>}
      <i style={{ width: ((value || 0) / maximum) * 100 + '%' }} />
    </button>
  );
}

function LegacyRanking({
  data,
  id,
  metric,
  height,
  context,
  open,
}: Pick<LegacyCardProps, 'id' | 'metric' | 'height' | 'context'> & {
  data: LegacyRead;
  open: LegacyDrill;
}) {
  const rows = data.items || [];
  const count = Math.max(1, Math.min(10, Math.floor((height - 50) / 58)));
  const cost = metric === 'cost';
  const maximum = Math.max(1, ...rows.map((row) => (cost ? row.estimated_cost : row.outputs) || 0));
  return (
    <div className="dashboard-ranking">
      <small>Top {Math.min(count, rows.length)}</small>
      {!rows.length && (
        <p>{cost ? 'Sin costos disponibles.' : 'Sin movimientos en este período.'}</p>
      )}
      {rows.slice(0, count).map((row, index) => (
        <LegacyRankRow
          key={index}
          row={row}
          field={catalog[id].field}
          cost={cost}
          maximum={maximum}
          selected={context.padron}
          open={open}
        />
      ))}
      {cost && !!data.unpriced_groups && (
        <small>{data.unpriced_groups} grupos sin costo conocido</small>
      )}
    </div>
  );
}

function LegacyCases({
  data,
  height,
  open,
}: {
  data: LegacyRead;
  height: number;
  open: LegacyDrill;
}) {
  return (
    <div>
      <button className="dashboard-kpi" onClick={() => open()}>
        <strong>{number(data.total)}</strong>
        <span>casos detectados</span>
      </button>
      {height > 170 &&
        data.items?.map((item) => (
          <button
            key={item.id}
            className="dashboard-ranking-row"
            onClick={() => open({ repeatedCase: String(item.id) })}
          >
            {item.component} · Padrón {item.padron}
            <small>{item.severity}</small>
          </button>
        ))}
    </div>
  );
}

function AggregateRanking({ data, id }: { data: LegacyRead; id: Kind }) {
  const rows = data.rows || [];
  const max = Math.max(1, ...rows.map((row) => row.value));
  return (
    <div className="dashboard-ranking">
      <small>
        {number(data.value)} {id === 'parts' ? 'posiciones padrón–componente' : 'buses'}
      </small>
      {!rows.length && <p>Sin coincidencias.</p>}
      {rows.map((row) => (
        <div className="dashboard-ranking-row" key={row.label}>
          <strong>{row.label}</strong>
          <b>{number(row.value)}</b>
          <i style={{ width: (row.value / max) * 100 + '%' }} />
        </div>
      ))}
    </div>
  );
}

const aggregateReadingLabels: Partial<Record<Kind, string>> = {
  historical: 'Intervalos finalizados en el período',
  excluded: 'No incluidos en el cálculo histórico',
  attention: 'Vencidos, próximos o por revisar',
};

function DemandCostNote({ data }: { data: LegacyRead }) {
  if (!data.unpriced && !data.unresolved) return null;
  return (
    <small>
      Parcial · {data.unpriced || 0} sin precio · {data.unresolved || 0} por resolver
    </small>
  );
}

function AggregateReading({ data, id }: { data: LegacyRead; id: Kind }) {
  const spec = catalog[id];
  const field = data[spec.field as keyof Aggregate];
  const demandCost = id === 'demandCost';
  return (
    <div className="dashboard-kpi">
      <strong>
        {demandCost ? money(data.cost ?? null) : number(typeof field === 'number' ? field : 0)}
      </strong>
      <span>{aggregateReadingLabels[id] || 'Necesidades del siguiente MP'}</span>
      {demandCost && <DemandCostNote data={data} />}
      {spec.source === 'projection' && <small>{data.context}</small>}
    </div>
  );
}

function LegacyContent({
  props,
  data,
  open,
}: {
  props: LegacyCardProps;
  data: LegacyRead;
  open: LegacyDrill;
}) {
  const { id, metric, view, height, context } = props;
  const spec = catalog[id];
  if (spec.source === 'summary')
    return <LegacySummary id={id} data={data} metric={metric} view={view} open={open} />;
  if (spec.source === 'ranking')
    return (
      <LegacyRanking
        id={id}
        data={data}
        metric={metric}
        height={height}
        context={context}
        open={open}
      />
    );
  if (spec.source === 'repeated') return <LegacyCases data={data} height={height} open={open} />;
  if (spec.field === 'rows') return <AggregateRanking data={data} id={id} />;
  return <AggregateReading data={data} id={id} />;
}

function LegacyReadout({
  props,
  query,
  open,
}: {
  props: LegacyCardProps;
  query: ReturnType<typeof useLegacyCardReader>;
  open: LegacyDrill;
}) {
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (!props.context.ready || query.isPending || !query.data)
    return (
      <div role="status" aria-label="Consultando tarjeta" className="dashboard-loading">
        <span />
        <span />
      </div>
    );
  return <LegacyContent props={props} data={query.data} open={open} />;
}

function LegacyDashboardCard(props: LegacyCardProps) {
  const { id, context, filter, metric, editFilters } = props;
  const supportsSite = siteReaderApplies(catalog[id].source);
  const query = useLegacyCardReader(id, context, filter, metric, supportsSite);
  const open: LegacyDrill = (extra, month) =>
    navigate(legacyDashboardOrigin(id, context, filter, extra, month), false);
  return (
    <>
      <LegacyCardScope
        id={id}
        filter={filter}
        sites={context.site}
        supportsSite={supportsSite}
        edit={editFilters}
      />
      <LegacyReadout props={props} query={query} open={open} />
    </>
  );
}
const AdvancedCard = lazy(() => import('./ExtendedDashboardCard'));
export function AnalysisDashboardCard(props: Parameters<typeof LegacyDashboardCard>[0]) {
  if (catalog[props.id].source === 'extended')
    return (
      <Suspense fallback={<div role="status">Consultando tarjeta…</div>}>
        <AdvancedCard {...props} />
      </Suspense>
    );
  return <LegacyDashboardCard {...props} />;
}
