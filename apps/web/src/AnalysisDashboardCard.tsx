import { siteReaderApplies } from './SiteFilter';
import { useEffect, lazy, Suspense } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi, date, number } from './api';
import { navigate } from './navigation';
import {
  catalog,
  type Kind,
  type CardFilter,
  isHistorical,
  hasComponent,
} from './analysisCardCatalog';
import { Evolution, money, type Summary, type Counts } from './AnalysisEvolution';
import { ErrorBox } from './ui';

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

/** Every visible card subscribes to its scope; identical scopes share one reader. */
function LegacyDashboardCard({
  id,
  context,
  filter,
  metric,
  view,
  height,
  editFilters,
}: {
  id: Kind;
  context: DashboardContext;
  filter: CardFilter;
  metric: 'outputs' | 'cost';
  view: 'bars' | 'line';
  height: number;
  editFilters: () => void;
}) {
  const spec = catalog[id],
    client = useQueryClient();
  const reader = new URLSearchParams({ calculation_id: context.calculation });
  const supportsSite = siteReaderApplies(spec.source);
  if (supportsSite) context.site?.forEach((v) => reader.append('site', v));
  context.family.forEach((f) => reader.append('family', f));
  context.padron.forEach((p) => reader.append('padron', p));
  if (isHistorical(id)) {
    if (context.from) reader.set('date_from', context.from);
    if (context.to) reader.set('date_to', context.to);
  }
  if (hasComponent(id)) {
    if (filter.componentScope) reader.set('component_scope', filter.componentScope);
    if (filter.system !== undefined) reader.set('system', filter.system);
  }
  if (filter.condition) reader.set('condition', filter.condition);
  if (filter.unit !== undefined) reader.set('unit', filter.unit);
  if (filter.origin) reader.set('origin', filter.origin);
  filter.caseTypes?.forEach((v) => reader.append('case_type', v));
  filter.severities?.forEach((v) => reader.append('severity', v));
  if (filter.states?.length) filter.states.forEach((s) => reader.append('states', s));
  if (spec.source === 'projection') reader.set('horizon', String(filter.horizon || 90));
  let path = '/analisis/panel/';
  if (spec.source === 'summary') path += 'resumen';
  else if (spec.source === 'ranking') {
    path += 'ranking';
    reader.set('dimension', spec.field);
    reader.set('metric', metric);
  } else if (spec.source === 'repeated') {
    path = '/analisis/salidas-repetidas';
    reader.set('include_events', 'false');
    reader.set('sort', 'priority');
    reader.set('limit', '5');
  } else {
    path += 'tarjeta';
    reader.set('domain', spec.source);
  }
  const queryKey = ['analysis-dashboard', path, reader.toString()];
  const query = useQuery({
    queryKey,
    enabled: context.ready,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) =>
      appApi<
        Summary &
          Aggregate & {
            total: number;
            items: (Rank & { id?: number; severity?: string })[];
            unpriced_groups: number;
          }
      >(path + '?' + reader, { signal }),
  });
  useEffect(
    () => () => {
      // Let observers detach first; a shared reader stays alive for its other cards.
      queueMicrotask(() => {
        const entry = client.getQueryCache().find({ queryKey, exact: true });
        if (entry && entry.getObserversCount() === 0)
          void client.cancelQueries({ queryKey, exact: true });
      });
    },
    [path, reader.toString(), client],
  );
  function open(extra: Record<string, string> = {}, month?: string) {
    const repeat = spec.source === 'repeated';
    const target = new URLSearchParams({
      analysisReturn: context.location,
      ...(repeat
        ? { repeatedCalculation: context.calculation }
        : { view: 'movimientos', outputsCalculation: context.calculation }),
    });
    context.site?.forEach((v) => target.append('site', v));
    let from = context.from,
      to = context.to;
    if (month) {
      const [y, m] = month.split('-').map(Number),
        last = new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10);
      from = from && from > month + '-01' ? from : month + '-01';
      to = to && to < last ? to : last;
    }
    if (from) target.set(repeat ? 'dateFrom' : 'outputsFrom', from);
    if (to) target.set(repeat ? 'dateTo' : 'outputsTo', to);
    context.family.forEach((f) => target.append(repeat ? 'family' : 'outputsFamily', f));
    context.padron.forEach((p) => target.append(repeat ? 'padron' : 'outputsPadron', p));
    if (filter.componentScope) target.set('componentScope', filter.componentScope);
    if (filter.system !== undefined)
      target.set(repeat ? 'exactSystem' : 'outputsExactSystem', filter.system);
    if (filter.condition) target.set('outputsCondition', filter.condition);
    filter.caseTypes?.forEach((v) => target.append('caseType', v));
    filter.severities?.forEach((v) => target.append('severity', v));
    Object.entries(extra).forEach(([k, v]) => {
      target.delete(k);
      target.set(k, v);
    });
    navigate('/app/datos/salidas' + (repeat ? '/repeticiones' : '') + '?' + target, false);
  }
  const data = query.data;
  let scopeText = '';
  try {
    if (filter.componentScope)
      scopeText = (JSON.parse(filter.componentScope) as string[]).join(' · ');
  } catch {
    scopeText = 'Componente inválido';
  }
  const siteLabel = context.site?.length
    ? supportsSite
      ? ' · Sede de las salidas'
      : ' · Global · Sede no aplica'
    : '';
  const scopeLabel = isHistorical(id)
    ? 'Período seleccionado' + siteLabel
    : spec.source === 'projection'
      ? `Próximos ${filter.horizon || 90} días` + siteLabel
      : 'Al corte' + siteLabel;
  const filters = [
    scopeText,
    filter.system !== undefined ? filter.system || 'Sin sistema' : '',
    filter.condition,
    filter.unit,
    filter.origin,
    ...(filter.caseTypes || []),
    ...(filter.severities || []),
    ...(filter.states || []),
  ].filter(Boolean);
  let body;
  if (query.error) body = <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  else if (!context.ready || query.isPending)
    body = (
      <div role="status" aria-label="Consultando tarjeta" className="dashboard-loading">
        <span />
        <span />
      </div>
    );
  else if (spec.source === 'summary') {
    const kpi = data!.kpis;
    if (id === 'evolution')
      body = (
        <Evolution
          data={data!.evolution}
          metric={metric}
          view={view}
          open={(month) => open({}, month)}
        />
      );
    else {
      let value: string,
        label = '';
      if (id === 'outputs') {
        value = number(kpi.outputs);
        label = 'movimientos';
      } else if (id === 'cost') {
        value = kpi.outputs ? money(kpi.estimated_cost) : 'Sin movimientos';
        label = kpi.unpriced_outputs ? `Parcial · ${kpi.unpriced_outputs} sin precio` : '';
      } else if (id === 'priceCoverage') {
        value = kpi.outputs
          ? number((kpi.priced_outputs / kpi.outputs) * 100) + ' %'
          : 'Sin movimientos';
        label = `${kpi.priced_outputs} con precio · ${kpi.unpriced_outputs} sin precio`;
      } else if (id === 'averageCost') {
        value = kpi.priced_outputs
          ? money(kpi.estimated_cost! / kpi.priced_outputs)
          : 'Sin precios disponibles';
        label = `${kpi.priced_outputs} salidas valorizadas${kpi.unpriced_outputs ? ' · Parcial' : ''}`;
      } else if (id === 'latest')
        value = data?.details?.latest ? date(String(data.details.latest)) : 'Sin salidas';
      else {
        value = number(Number(data?.details?.[spec.field] || 0));
        label = id === 'componentCount' ? 'Identidades componente + sistema' : '';
      }
      body = (
        <button className="dashboard-kpi" onClick={() => open()}>
          <strong>{value}</strong>
          {label && <span>{label}</span>}
        </button>
      );
    }
  } else if (spec.source === 'ranking') {
    const rows = data?.items || [],
      count = Math.max(1, Math.min(10, Math.floor((height - 50) / 58)));
    const maximum = Math.max(
      1,
      ...rows.map((r) => (metric === 'cost' ? r.estimated_cost : r.outputs) || 0),
    );
    body = (
      <div className="dashboard-ranking">
        <small>Top {Math.min(count, rows.length)}</small>
        {!rows.length && (
          <p>
            {metric === 'cost' ? 'Sin costos disponibles.' : 'Sin movimientos en este período.'}
          </p>
        )}
        {rows.slice(0, count).map((row, i) => (
          <button
            key={i}
            className="dashboard-ranking-row"
            onClick={() => {
              if (spec.field === 'component')
                open({ componentScope: JSON.stringify([row.component, row.system || '']) });
              else if (spec.field === 'padron') {
                if (!context.padron.length || context.padron.includes(row.padron!))
                  open({ outputsPadron: row.padron! });
              } else if (spec.field === 'family') open({ outputsFamily: row.family! });
              else open({ outputsExactSystem: row.system! });
            }}
          >
            <span>
              <strong>
                {spec.field === 'component'
                  ? row.component
                  : spec.field === 'padron'
                    ? 'Padrón ' + row.padron
                    : row[spec.field as 'family' | 'system'] || 'Sin sistema'}
              </strong>
              <small>
                {spec.field === 'component'
                  ? row.system
                  : spec.field === 'padron'
                    ? row.family
                    : ''}
              </small>
            </span>
            <b>{metric === 'cost' ? money(row.estimated_cost) : number(row.outputs)}</b>
            {metric === 'cost' && row.unpriced_outputs > 0 && <small>Parcial</small>}
            <i
              style={{
                width:
                  (((metric === 'cost' ? row.estimated_cost : row.outputs) || 0) / maximum) * 100 +
                  '%',
              }}
            />
          </button>
        ))}
        {metric === 'cost' && !!data?.unpriced_groups && (
          <small>{data.unpriced_groups} grupos sin costo conocido</small>
        )}
      </div>
    );
  } else if (spec.source === 'repeated') {
    body = (
      <div>
        <button className="dashboard-kpi" onClick={() => open()}>
          <strong>{number(data?.total)}</strong>
          <span>casos detectados</span>
        </button>
        {height > 170 &&
          data?.items?.map((r) => (
            <button
              key={r.id}
              className="dashboard-ranking-row"
              onClick={() => open({ repeatedCase: String(r.id) })}
            >
              {r.component} · Padrón {r.padron}
              <small>{r.severity}</small>
            </button>
          ))}
      </div>
    );
  } else if (spec.field === 'rows') {
    const rows = data?.rows || [],
      max = Math.max(1, ...rows.map((r) => r.value));
    body = (
      <div className="dashboard-ranking">
        <small>
          {number(data?.value)} {id === 'parts' ? 'posiciones padrón–componente' : 'buses'}
        </small>
        {!rows.length && <p>Sin coincidencias.</p>}
        {rows.map((r) => (
          <div className="dashboard-ranking-row" key={r.label}>
            <strong>{r.label}</strong>
            <b>{number(r.value)}</b>
            <i style={{ width: (r.value / max) * 100 + '%' }} />
          </div>
        ))}
      </div>
    );
  } else {
    const value = data?.[spec.field as keyof Aggregate];
    body = (
      <div className="dashboard-kpi">
        <strong>
          {id === 'demandCost'
            ? money(data?.cost ?? null)
            : number(typeof value === 'number' ? value : 0)}
        </strong>
        <span>
          {id === 'historical'
            ? 'Intervalos finalizados en el período'
            : id === 'excluded'
              ? 'No incluidos en el cálculo histórico'
              : id === 'attention'
                ? 'Vencidos, próximos o por revisar'
                : 'Necesidades del siguiente MP'}
        </span>
        {id === 'demandCost' && (!!data?.unpriced || !!data?.unresolved) && (
          <small>
            Parcial · {data?.unpriced || 0} sin precio · {data?.unresolved || 0} por resolver
          </small>
        )}
        {spec.source === 'projection' && <small>{data?.context}</small>}
      </div>
    );
  }
  return (
    <>
      <div className="dashboard-card-scope">
        <small>{scopeLabel}</small>
        {filters.length > 0 && (
          <button
            onClick={editFilters}
            className="dashboard-local-chip"
            title={filters.join(' · ')}
          >
            {filters.join(' · ')}
          </button>
        )}
      </div>
      {body}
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
