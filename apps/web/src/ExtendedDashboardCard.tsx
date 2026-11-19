import { siteDomainApplies } from './SiteFilter';
import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { appApi } from './api';
import { navigate, updateDetailQuery } from './navigation';
import { ErrorBox, Modal } from './ui';
import {
  catalog,
  documentCatalog,
  parseCardFilters,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';
import type { DashboardContext } from './AnalysisDashboardCard';
import { DashboardGraphic, DashboardTable, formatCell, exportPage } from './dashboardVisuals';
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
  function origin() {
    const path = ['cases', 'liquids'].includes(spec.domain)
      ? '/app/datos/salidas/repeticiones'
      : spec.domain === 'outputs' || spec.domain === 'recurrence'
        ? '/app/datos/salidas'
        : spec.domain === 'historical' || spec.domain === 'life_reference'
          ? '/app/flota/estado-piezas/historico'
          : spec.domain === 'demand'
            ? '/app/mantenimiento/programacion/demanda'
            : '/app/flota/estado-piezas';
    const target = new URLSearchParams({ analysisReturn: context.location });
    context.site?.forEach((v) => target.append('site', v));
    if (path.includes('repeticiones')) target.set('repeatedCalculation', context.calculation);
    else if (path === '/app/datos/salidas') {
      target.set('outputsCalculation', context.calculation);
      target.set('view', 'movimientos');
    } else
      target.set(
        path.includes('programacion')
          ? 'scheduleCalculation'
          : path.endsWith('historico')
            ? 'historyCalculation'
            : 'partsCalculation',
        context.calculation,
      );
    const repeat = path.includes('repeticiones'),
      outputs = path === '/app/datos/salidas';
    context.family.forEach((v) => target.append(outputs ? 'outputsFamily' : 'family', v));
    context.padron.forEach((v) => target.append(outputs ? 'outputsPadron' : 'padron', v));
    if (filter.componentScope) target.set('componentScope', filter.componentScope);
    if (filter.condition) target.set(outputs ? 'outputsCondition' : 'condition', filter.condition);
    if (filter.system !== undefined)
      target.set(outputs ? 'outputsExactSystem' : 'exactSystem', filter.system);
    if (filter.query) target.set(outputs ? 'outputsQuery' : 'query', filter.query);
    if (path.endsWith('historico') && filter.componentScope) {
      const [component, system] = JSON.parse(filter.componentScope);
      target.set('component', component);
      target.set('system', system);
    }
    if (path.includes('programacion')) target.set('horizon', String(filter.horizon || 90));
    if (spec.time === 'period') {
      if (context.from) target.set(outputs ? 'outputsFrom' : 'dateFrom', context.from);
      if (context.to) target.set(outputs ? 'outputsTo' : 'dateTo', context.to);
    }
    if (repeat && filter.caseId) target.set('repeatedCase', String(filter.caseId));
    navigate(path + '?' + target, false);
  }
  const pager =
    data &&
    (spec.visual === 'table' || spec.visual === 'timeline') &&
    (data.total > 25 || data.offset > 0) ? (
      <div className="dashboard-pages">
        <button
          className="button secondary"
          disabled={!data.offset || query.isFetching}
          onClick={() => page(Math.max(0, data.offset - 25))}
        >
          Anterior
        </button>
        <span>
          {data.total ? data.offset + 1 : 0}–{Math.min(data.total, data.offset + 25)} de{' '}
          {data.total}
        </span>
        <button
          className="button secondary"
          disabled={data.offset + 25 >= data.total || query.isFetching}
          onClick={() => page(data.offset + 25)}
        >
          Siguiente
        </button>
      </div>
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
            <button className="text-button" onClick={() => setDetails(true)}>
              Ver datos
            </button>
          </footer>
          {pager}
        </div>
      )}
      <Modal
        open={details && !!data}
        title={catalog[id].title}
        description={data?.context || ''}
        onClose={() => setDetails(false)}
        closeOnOutside
        wide
        className={
          'dashboard-data-dialog' +
          (spec.domain === 'historical_demand' ? ' dashboard-historical' : '')
        }
      >
        {data && (
          <div className="dashboard-local-editor">
            <p>
              {data.sample} {sampleLabel} · {data.unit || 'Conteo'}
            </p>
            <div
              className="dashboard-dialog-content"
              role="region"
              aria-label={`Datos de ${catalog[id].title}`}
              tabIndex={0}
            >
              <DashboardTable data={data} />
              {data.warnings.map((w) => (
                <p key={w}>{w}</p>
              ))}
            </div>
            {pager}
            <div className="header-actions">
              {spec.domain === 'historical_demand' && (
                <HistoricalDemandEvidence params={params.toString()} />
              )}
              <button
                className="button secondary"
                onClick={() => exportPage(data, catalog[id].title)}
              >
                Descargar esta página CSV
              </button>
              {[
                'outputs',
                'recurrence',
                'historical',
                'life_reference',
                'cases',
                'liquids',
                'parts',
                'demand',
              ].includes(spec.domain) && (
                <button className="text-button" onClick={origin}>
                  Abrir consulta de origen
                </button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

function HistoricalDemandEvidence({ params }: { params: string }) {
  const [open, setOpen] = useState(false);
  const [offset, setOffset] = useState(0);
  const reader = new URLSearchParams(params);
  // These events explain the family's rate, rather than only the selected
  // destination's product history. Keep exact component/system and family.
  for (const key of ['origin', 'query', 'code', 'work_order', 'unit']) reader.delete(key);
  reader.set('evidence', 'true');
  reader.set('offset', String(offset));
  const query = useQuery({
    queryKey: ['analysis-dashboard', 'historical-evidence', reader.toString()],
    enabled: open,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) => appApi<VisualRead>('/analisis/panel/elemento?' + reader, { signal }),
  });
  return (
    <>
      <button
        className="text-button"
        onClick={() => {
          setOffset(0);
          setOpen(true);
        }}
      >
        Ver eventos de respaldo
      </button>
      <Modal
        open={open}
        title="Eventos del respaldo histórico"
        description="Ventana efectiva de la familia y componente; incluye nuevos y reparados."
        onClose={() => setOpen(false)}
        closeOnOutside
        wide
        className="dashboard-data-dialog dashboard-historical"
      >
        <div className="dashboard-local-editor">
          <div
            className="dashboard-dialog-content"
            role="region"
            aria-label="Eventos de respaldo"
            tabIndex={0}
          >
            {query.error ? (
              <ErrorBox error={query.error} retry={() => void query.refetch()} />
            ) : query.isPending ? (
              <p role="status">Consultando eventos…</p>
            ) : !query.data.available ? (
              <p>{query.data.reason}</p>
            ) : (
              <DashboardTable data={query.data} />
            )}
          </div>
          {query.data?.available && (
            <div className="dashboard-pages">
              <button
                className="button secondary"
                disabled={!offset || query.isFetching}
                onClick={() => setOffset(Math.max(0, offset - 25))}
              >
                Anterior
              </button>
              <span>
                {query.data.total ? offset + 1 : 0}–{Math.min(query.data.total, offset + 25)} de{' '}
                {query.data.total}
              </span>
              <button
                className="button secondary"
                disabled={offset + 25 >= query.data.total || query.isFetching}
                onClick={() => setOffset(offset + 25)}
              >
                Siguiente
              </button>
            </div>
          )}
        </div>
      </Modal>
    </>
  );
}
