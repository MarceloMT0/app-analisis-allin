import { siteDomainApplies } from './SiteFilter';
import { useEffect, useId, useRef, useState } from 'react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { appApi } from './api';
import { navigate, updateDetailQuery } from './navigation';
import { ErrorBox } from './ui';
import {
  catalog,
  documentCatalog,
  parseCardFilters,
  type CardFilter,
  type DocumentCard,
  type Kind,
} from './analysisCardCatalog';
import type { DashboardContext } from './AnalysisDashboardCard';
import { dashboardOrigin, hasDashboardOrigin } from './dashboardOrigin';
import { DashboardPager, dashboardPageSize } from './DashboardPager';
import { DashboardGraphic, DashboardTable, formatCell } from './dashboardVisuals';
import { ExtendedCardDataDialog } from './ExtendedCardDataDialog';
import { HistoricalDemandEvidence } from './HistoricalDemandEvidence';
import {
  extendedCardRequest,
  extendedCardSampleLabel,
  extendedCardTimeLabel,
  isExtendedTabular,
} from './extendedDashboardReader';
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

function useReadInViewport() {
  const root = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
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
  return { root, visible };
}

function ExtendedCardScopeTime({
  spec,
  filter,
  data,
  historical,
}: {
  spec: DocumentCard;
  filter: CardFilter;
  data?: VisualRead;
  historical: boolean;
}) {
  return (
    <small>
      {extendedCardTimeLabel(spec, filter)}
      {data?.unit && !historical && <span> · {data.unit}</span>}
      {data?.cutoff && spec.time === 'cutoff' ? ' · ' + data.cutoff : ''}
    </small>
  );
}

function ExtendedCardScope({
  spec,
  filter,
  data,
  historical,
  siteSelected,
  supportsSite,
  editFilters,
}: {
  spec: DocumentCard;
  filter: CardFilter;
  data?: VisualRead;
  historical: boolean;
  siteSelected: boolean;
  supportsSite: boolean;
  editFilters: () => void;
}) {
  return (
    <div className="dashboard-card-scope">
      {siteSelected && (
        <span>
          {supportsSite ? 'Con salidas en las sedes seleccionadas' : 'Global · Sede no aplica'}
        </span>
      )}
      <ExtendedCardScopeTime spec={spec} filter={filter} data={data} historical={historical} />
      {Object.keys(filter).some((key) => key !== 'offset' && key !== 'top') && (
        <button className="dashboard-local-chip" onClick={editFilters}>
          Filtros locales
        </button>
      )}
    </div>
  );
}

function ExtendedIndicator({ data }: { data: VisualRead }) {
  return (
    <div className="dashboard-kpi">
      <strong>{formatCell(data.value, data.unit)}</strong>
      {data.leader && <span>{data.leader}</span>}
      {data.unit && data.unit !== 'PEN' && <small>{data.unit}</small>}
    </div>
  );
}

function ExtendedVisual({
  data,
  visual,
  title,
}: {
  data: VisualRead;
  visual: string;
  title: string;
}) {
  if (visual === 'indicator') return <ExtendedIndicator data={data} />;
  if (isExtendedTabular(visual))
    return <DashboardTable data={data} timeline={visual === 'timeline'} />;
  return <DashboardGraphic data={data} visual={visual} title={title} />;
}

function ExtendedCardReadout({
  spec,
  query,
  ready,
  title,
  editFilters,
}: {
  spec: DocumentCard;
  query: UseQueryResult<VisualRead>;
  ready: boolean;
  title: string;
  editFilters: () => void;
}) {
  const { data, error, isPending, refetch } = query;
  if (error) return <ErrorBox error={error} retry={() => void refetch()} />;
  if (!ready || isPending)
    return (
      <div className="dashboard-loading" role="status" aria-label="Consultando tarjeta">
        <span />
        <span />
      </div>
    );
  if (!data?.available)
    return (
      <div className="dashboard-unavailable" role="status">
        <strong>Datos no disponibles para esta consulta</strong>
        <p>{data?.reason}</p>
        <button className="text-button" onClick={editFilters}>
          Revisar filtros
        </button>
      </div>
    );
  return (
    <>
      <ExtendedVisual data={data} visual={spec.visual} title={title} />
      {spec.measure === 'cost' && data.unpriced > 0 && (
        <small className="dashboard-coverage-note">
          Costo conocido parcial · {data.unpriced} observaciones sin precio
        </small>
      )}
      {data.warnings.slice(0, 2).map((warning) => (
        <small className="dashboard-coverage-note" key={warning}>
          {warning}
        </small>
      ))}
    </>
  );
}

function extendedCardPager(
  data: VisualRead | undefined,
  visual: string,
  busy: boolean,
  onPage: (offset: number) => void,
) {
  if (!data || !isExtendedTabular(visual)) return null;
  if (!(data.total > dashboardPageSize || data.offset > 0)) return null;
  return <DashboardPager total={data.total} offset={data.offset} busy={busy} onPage={onPage} />;
}

function ExtendedCardFooter({
  data,
  error,
  sampleLabel,
  detailsTrigger,
  open,
  pager,
}: {
  data?: VisualRead;
  error: Error | null;
  sampleLabel: string;
  detailsTrigger: string;
  open: () => void;
  pager: ReturnType<typeof extendedCardPager>;
}) {
  if (!data?.available || error) return null;
  return (
    <div className="dashboard-card-bottom">
      <footer className="dashboard-visual-footer">
        <small>
          {data.sample} {sampleLabel}
          {data.total > data.rows.length
            ? ` · ${data.rows.length} de ${data.total} grupos/filas`
            : ''}
        </small>
        <button id={detailsTrigger} className="text-button" onClick={open}>
          Ver datos
        </button>
      </footer>
      {pager}
    </div>
  );
}

function extendedCardClass(historical: boolean, visual: string) {
  if (!historical) return 'dashboard-extended';
  if (visual === 'indicator')
    return 'dashboard-extended dashboard-historical dashboard-historical-indicator';
  return 'dashboard-extended dashboard-historical';
}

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
  const spec = documentCatalog[id];
  const { domain, visual } = spec;
  const { root, visible } = useReadInViewport();
  const detailsTrigger = useId();
  const [details, setDetails] = useState(false);
  const supportsSite = siteDomainApplies(domain);
  const params = extendedCardRequest(id, spec, context, filter, supportsSite).toString();
  const query = useQuery({
    queryKey: ['analysis-dashboard', 'extended', params],
    enabled: visible && context.ready,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
    queryFn: ({ signal }) => appApi<VisualRead>('/analisis/panel/elemento?' + params, { signal }),
  });
  function page(offset: number) {
    const url = new URL(location.href);
    const locals = parseCardFilters(url.searchParams.get('cardFilters'));
    locals[id] = { ...filter, offset };
    updateDetailQuery({ cardFilters: JSON.stringify(locals) });
  }
  const { data } = query;
  const pager = extendedCardPager(data, visual, query.isFetching, page);
  const title = catalog[id].title;
  const sampleLabel = extendedCardSampleLabel(spec);
  const historical = domain === 'historical_demand';
  return (
    <div className={extendedCardClass(historical, visual)} ref={root}>
      <ExtendedCardScope
        spec={spec}
        filter={filter}
        data={data}
        historical={historical}
        siteSelected={Boolean(context.site?.length)}
        supportsSite={supportsSite}
        editFilters={editFilters}
      />
      <div
        className="dashboard-card-content"
        role="region"
        aria-label={`Contenido de ${title}`}
        tabIndex={0}
      >
        <ExtendedCardReadout
          spec={spec}
          query={query}
          ready={context.ready}
          title={title}
          editFilters={editFilters}
        />
      </div>
      <ExtendedCardFooter
        data={data}
        error={query.error}
        sampleLabel={sampleLabel}
        detailsTrigger={detailsTrigger}
        open={() => setDetails(true)}
        pager={pager}
      />
      <ExtendedCardDataDialog
        open={details}
        onClose={() => setDetails(false)}
        query={query}
        triggerId={detailsTrigger}
        title={title}
        sampleLabel={sampleLabel}
        historical={historical}
        pager={pager}
        evidence={historical ? <HistoricalDemandEvidence params={params} /> : undefined}
        onOrigin={
          hasDashboardOrigin(domain)
            ? () => navigate(dashboardOrigin(domain, spec.time, context, filter), false)
            : undefined
        }
      />
    </div>
  );
}
