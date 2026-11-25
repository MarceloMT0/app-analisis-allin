import { siteDomainApplies } from './SiteFilter';
import { useEffect, useId, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { appApi } from './api';
import { navigate, updateDetailQuery } from './navigation';
import { ErrorBox } from './ui';
import {
  catalog,
  documentCatalog,
  parseCardFilters,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';
import type { DashboardContext } from './AnalysisDashboardCard';
import { dashboardOrigin, hasDashboardOrigin } from './dashboardOrigin';
import { DashboardPager, dashboardPageSize } from './DashboardPager';
import { DashboardGraphic, DashboardTable, formatCell } from './dashboardVisuals';
import { ExtendedCardDataDialog } from './ExtendedCardDataDialog';
import { HistoricalDemandEvidence } from './HistoricalDemandEvidence';
import './styles/dashboard-visuals.css';

export type VisualRow = {
  label?: string;
  value?: number | string | null;
  x?: number | string | null;
  cumulative?: number | null;
  n?: number;
  series?: { label: string; value: number | string | null }[];
  low?: number | null;
  q1?: number | null;
  q3?: number | null;
  high?: number | null;
  [key: string]: unknown;
};
export type VisualRead = {
  available: boolean;
  reason: string | null;
  value: number | string | null;
  leader?: string;
  unit: string;
  rows: VisualRow[];
  columns: string[];
  sample: number;
  total: number;
  warnings: string[];
  offset: number;
  limit: number;
  priced: number;
  unpriced: number;
  context: string;
  cutoff: string | null;
  x_unit?: string;
};

export default function ExtendedDashboardCard({
  id,
  context,
  filter,
  editFilters,
}: {
  id: Kind;
  context: DashboardContext;
  filter: CardFilter;
  editFilters: () => void;
}) {
  const spec = documentCatalog[id],
    root = useRef<HTMLDivElement>(null);
  const domain = spec.domain;
  const detailsTrigger = useId();
  const [visible, setVisible] = useState(false),
    [details, setDetails] = useState(false);
  useEffect(() => {
    const node = root.current;
    if (!node) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: '500px' },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const params = new URLSearchParams({ calculation_id: context.calculation, card: id });
  const supportsSite = siteDomainApplies(spec.domain);
  if (supportsSite) context.site?.forEach((v) => params.append('site', v));
  context.family.forEach((f) => params.append('family', f));
  context.padron.forEach((p) => params.append('padron', p));
  if (spec.time === 'period' || spec.domain === 'cross') {
    if (context.from) params.set('date_from', context.from);
    if (context.to) params.set('date_to', context.to);
  }
  for (const [key, value] of Object.entries(filter)) {
    if (value === undefined) continue;
    const name =
      (
        {
          componentScope: 'component_scope',
          caseTypes: 'case_type',
          severities: 'severity',
          caseId: 'case_id',
          workOrder: 'work_order',
        } as Record<string, string>
      )[key] || key;
    if (Array.isArray(value)) value.forEach((v) => params.append(name, v));
    else params.set(name, String(value));
  }
  const query = useQuery({
    queryKey: ['analysis-dashboard', 'extended', params.toString()],
    enabled: visible && context.ready,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) => appApi<VisualRead>('/analisis/panel/elemento?' + params, { signal }),
  });
  const data = query.data;
  function page(offset: number) {
    const url = new URL(location.href),
      locals = parseCardFilters(url.searchParams.get('cardFilters'));
    locals[id] = { ...filter, offset };
    updateDetailQuery({ cardFilters: JSON.stringify(locals) });
  }
  const pager =
    data &&
    (spec.visual === 'table' || spec.visual === 'timeline') &&
    (data.total > dashboardPageSize || data.offset > 0) ? (
      <DashboardPager
        total={data.total}
        offset={data.offset}
        busy={query.isFetching}
        onPage={page}
      />
    ) : null;
  const sampleLabel =
    spec.operation === 'events'
      ? 'movimientos de evidencia'
      : (
          {
            outputs: 'salidas',
            recurrence: 'intervalos ERP',
            historical: 'intervalos válidos',
            parts: 'posiciones',
            demand: 'necesidades',
            historical_demand: 'necesidades / respaldos',
            cases: 'casos',
            liquids: 'casos',
            preventive: 'buses',
            fleet: 'buses',
          } as Record<string, string>
        )[spec.domain] || 'observaciones';
  return (
    <div
      className={
        'dashboard-extended' +
        (spec.domain === 'historical_demand'
          ? ' dashboard-historical' +
            (spec.visual === 'indicator' ? ' dashboard-historical-indicator' : '')
          : '')
      }
      ref={root}
    >
      <div className="dashboard-card-scope">
        {!!context.site?.length && (
          <span>
            {supportsSite ? 'Con salidas en las sedes seleccionadas' : 'Global · Sede no aplica'}
          </span>
        )}
        <small>
          {spec.domain === 'historical_demand'
            ? `${filter.horizon || 90} días · respaldo 12/24 meses`
            : spec.time === 'period'
              ? 'Período seleccionado'
              : spec.time === 'horizon'
                ? `Próximos ${filter.horizon || 90} días`
                : 'Al corte'}
          {data?.unit && spec.domain !== 'historical_demand' && <span> · {data.unit}</span>}
          {data?.cutoff && spec.time === 'cutoff' ? ' · ' + data.cutoff : ''}
        </small>
        {Object.keys(filter).some((k) => k !== 'offset' && k !== 'top') && (
          <button className="dashboard-local-chip" onClick={editFilters}>
            Filtros locales
          </button>
        )}
      </div>
      <div
        className="dashboard-card-content"
        role="region"
        aria-label={`Contenido de ${catalog[id].title}`}
        tabIndex={0}
      >
        {query.error ? (
          <ErrorBox error={query.error} retry={() => void query.refetch()} />
        ) : !context.ready || query.isPending ? (
          <div className="dashboard-loading" role="status" aria-label="Consultando tarjeta">
            <span />
            <span />
          </div>
        ) : !data?.available ? (
          <div className="dashboard-unavailable" role="status">
            <strong>Datos no disponibles para esta consulta</strong>
            <p>{data?.reason}</p>
            <button className="text-button" onClick={editFilters}>
              Revisar filtros
            </button>
          </div>
        ) : (
          <>
            {spec.visual === 'indicator' ? (
              <div className="dashboard-kpi">
                <strong>{formatCell(data.value, data.unit)}</strong>
                {data.leader && <span>{data.leader}</span>}
                {data.unit && data.unit !== 'PEN' && <small>{data.unit}</small>}
              </div>
            ) : spec.visual === 'table' || spec.visual === 'timeline' ? (
              <DashboardTable data={data} timeline={spec.visual === 'timeline'} />
            ) : (
              <DashboardGraphic data={data} visual={spec.visual} title={catalog[id].title} />
            )}
            {spec.measure === 'cost' && data.unpriced > 0 && (
              <small className="dashboard-coverage-note">
                Costo conocido parcial · {data.unpriced} observaciones sin precio
              </small>
            )}
            {data.warnings.slice(0, 2).map((w) => (
              <small className="dashboard-coverage-note" key={w}>
                {w}
              </small>
            ))}
          </>
        )}
      </div>
      {data?.available && !query.error && (
        <div className="dashboard-card-bottom">
          <footer className="dashboard-visual-footer">
            <small>
              {data.sample} {sampleLabel}
              {data.total > data.rows.length
                ? ` · ${data.rows.length} de ${data.total} grupos/filas`
                : ''}
            </small>
            <button id={detailsTrigger} className="text-button" onClick={() => setDetails(true)}>
              Ver datos
            </button>
          </footer>
          {pager}
        </div>
      )}
      <ExtendedCardDataDialog
        open={details}
        onClose={() => setDetails(false)}
        query={query}
        triggerId={detailsTrigger}
        title={catalog[id].title}
        sampleLabel={sampleLabel}
        historical={domain === 'historical_demand'}
        pager={pager}
        evidence={
          domain === 'historical_demand' ? (
            <HistoricalDemandEvidence params={params.toString()} />
          ) : undefined
        }
        onOrigin={
          hasDashboardOrigin(domain)
            ? () => navigate(dashboardOrigin(domain, spec.time, context, filter), false)
            : undefined
        }
      />
    </div>
  );
}
