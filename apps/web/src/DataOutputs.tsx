import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, PackageOpen, RefreshCw } from 'lucide-react';
import {
  appApi,
  date,
  type AnalysisOutput,
  type AnalysisOutputs,
  type AnalysisOutputDetail,
} from './api';
import { navigate, useLocation, useViewActive } from './navigation';
import { SiteLabels } from './SiteFilter';
import { siteDisplayName } from './siteDisplay';
import { usePublicationState } from './publicationState';
import { Empty, ErrorBox, Modal } from './ui';
import { PartsLink } from './FleetPartsNavigation';
import { DataOutputsNavigation } from './DataOutputsNavigation';
import { DataOutputFilters, DataOutputScope } from './DataOutputFilters';
import { DataOutputsList, OutputProductName, outputQuantity } from './DataOutputsList';
import {
  outputCalculationValid,
  outputDatesValid,
  outputDetailId,
  outputReaderRequest,
  readOutputFilters,
  type OutputFilterValues,
} from './dataOutputsRead';
import './styles/data-outputs.css';

function OutputSummary({ row }: { row: AnalysisOutput }) {
  return (
    <div className="data-output-summary">
      <dl className="data-output-hero">
        <dt>Cantidad registrada</dt>
        <dd>
          {outputQuantity.format(row.quantity)} <small>{row.unit || 'Sin unidad'}</small>
        </dd>
      </dl>
      <dl className="data-output-movement">
        <div>
          <dt>Fecha de salida</dt>
          <dd>{date(row.movement_date)}</dd>
        </div>
        <div>
          <dt>Orden de trabajo</dt>
          <dd>{row.work_order || 'Sin OT'}</dd>
        </div>
      </dl>
    </div>
  );
}

function OutputProduct({ row }: { row: AnalysisOutput }) {
  return (
    <section className="data-output-product" aria-label="Producto registrado">
      <h3>Producto registrado</h3>
      <OutputProductName description={row.description} />
      <SiteLabels sites={row.sites} />
      <span>{row.code || 'Sin código'}</span>
      {!row.component && <small className="muted">Sin clasificar</small>}
    </section>
  );
}

function OutputFacts({ row }: { row: AnalysisOutput }) {
  const { family, odometer_km: odometer } = row;
  if (!family && odometer == null) return null;
  return (
    <dl className="data-output-facts">
      {family && (
        <div>
          <dt>Familia</dt>
          <dd>{family}</dd>
        </div>
      )}
      {odometer != null && (
        <div>
          <dt>Kilometraje al registro</dt>
          <dd>{kilometers(odometer)} km</dd>
        </div>
      )}
    </dl>
  );
}

function OutputSiteSources({ row }: { row: AnalysisOutput }) {
  if (!row.site_attributions?.length) return null;
  return (
    <details>
      <summary>Detalle de sedes de la salida</summary>
      {row.site_attributions.map((a) => (
        <p key={a.site}>
          {siteDisplayName(a.site)} · {a.quantity} {row.unit}
          <small>Filas de origen: {a.source_rows.map((r) => r.row).join(', ')}</small>
        </p>
      ))}
    </details>
  );
}

function OutputDetailLinks({
  row,
  calculation,
  returnTo,
}: {
  row: AnalysisOutput;
  calculation: string;
  returnTo: string;
}) {
  const component = new URLSearchParams({
    entity_component: row.component || '',
    entity_system: row.system || '',
    outputsReturn: returnTo,
  });
  const bus = new URLSearchParams({ vehicleCalculation: calculation, outputsReturn: returnTo });
  return (
    <div className="data-output-detail-actions">
      {row.padron && (
        <PartsLink
          className="button secondary"
          href={`/app/flota/vehiculos/${encodeURIComponent(row.padron)}?${bus}`}
        >
          Abrir ficha del bus <ArrowUpRight size={15} />
        </PartsLink>
      )}
      {row.component && (
        <PartsLink className="text-button" href={'/app/catalogo/componentes/detalle?' + component}>
          Abrir componente <ArrowUpRight size={15} />
        </PartsLink>
      )}
    </div>
  );
}

function OutputDetail({
  id,
  calculation,
  returnTo,
  close,
}: {
  id: number;
  calculation: string;
  returnTo: string;
  close: () => void;
}) {
  const query = useQuery({
    queryKey: ['data-output', calculation, id],
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) =>
      appApi<AnalysisOutputDetail>(
        `/analisis/movimientos/${id}?` + new URLSearchParams({ calculation_id: calculation }),
        { signal },
      ),
  });
  const row = query.data?.item;
  return (
    <Modal
      open
      title={row?.component || 'Detalle de salida'}
      description={
        row
          ? [row.padron ? `Padrón ${row.padron}` : 'Sin padrón', row.system]
              .filter(Boolean)
              .join(' · ')
          : 'Movimiento ERP'
      }
      onClose={close}
      closeOnOutside
      returnFocusId={'data-output-' + id}
      className="data-output-modal"
    >
      <div className="data-output-body">
        {query.error ? (
          <ErrorBox error={query.error} retry={() => void query.refetch()} />
        ) : !row ? (
          <Empty title="Consultando salida…" />
        ) : (
          <>
            <OutputSummary row={row} />
            <OutputProduct row={row} />
            <OutputFacts row={row} />
            <OutputSiteSources row={row} />
            <OutputDetailLinks row={row} calculation={calculation} returnTo={returnTo} />
          </>
        )}
      </div>
    </Modal>
  );
}

function updateOutputsQuery(values: Record<string, string | string[]>, replace = false) {
  const next = new URLSearchParams(window.location.search);
  next.set('view', 'movimientos');
  for (const [key, value] of Object.entries(values)) {
    next.delete(key);
    if (Array.isArray(value)) value.forEach((entry) => next.append(key, entry));
    else if (value) next.set(key, value);
  }
  navigate('/app/datos/salidas?' + next, false, replace);
}

function filterOutputs(values: Record<string, string | string[]>, replace = false) {
  updateOutputsQuery({ outputsOffset: '', output: '', ...values }, replace);
}

function useOutputsList(values: OutputFilterValues, enabled: boolean) {
  const { query, calculation } = values;
  const [search, setSearch] = useState(query);
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const reader = outputReaderRequest(values, search).toString();
  const list = useQuery({
    queryKey: ['data-outputs', reader],
    enabled,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) => appApi<AnalysisOutputs>(`/analisis/movimientos?${reader}`, { signal }),
  });
  const published = list.data?.calculation_id;
  useEffect(() => {
    if (!calculation && published) updateOutputsQuery({ outputsCalculation: published }, true);
  }, [calculation, published]);
  return { list, searchPending: query !== search, resolved: calculation || published };
}

function useOutputsPublication(values: OutputFilterValues, refetchList: () => Promise<unknown>) {
  const { calculation, offset } = values;
  const active = useViewActive();
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<Error | null>(null);
  const publication = usePublicationState();
  const latest = publication.data?.publications?.preventive_status?.calculation_id;

  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const current = await appApi<AnalysisOutputs>('/analisis/movimientos?limit=1');
      if (!active.current) return;
      const next = current.calculation_id;
      if (next !== calculation) filterOutputs({ outputsCalculation: next });
      else {
        filterOutputs({});
        if (!offset) await refetchList();
      }
      void publication.refetch();
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  return { latest, refreshing, refreshError, refresh };
}

function OutputBookmark({
  selected,
  calculation,
  invalidCalculation,
  returnTo,
}: {
  selected: string;
  calculation: string | undefined;
  invalidCalculation: boolean;
  returnTo: string;
}) {
  if (!selected) return null;
  const id = outputDetailId(selected);
  if (id === null)
    return <ErrorBox error={new Error('El identificador de la salida no es válido.')} />;
  if (!calculation || invalidCalculation) return null;
  return (
    <OutputDetail
      key={`${calculation}:${id}`}
      id={id}
      calculation={calculation}
      returnTo={returnTo}
      close={() => updateOutputsQuery({ output: '' })}
    />
  );
}

function OutputPublicationNotice({
  latest,
  calculation,
  refreshing,
  refresh,
}: {
  latest: string | null | undefined;
  calculation: string;
  refreshing: boolean;
  refresh: () => Promise<void>;
}) {
  if (!latest || !calculation || latest === calculation) return null;
  return (
    <p className="data-output-new-version" role="status">
      Hay una versión más reciente.{' '}
      <button className="text-button" onClick={() => void refresh()} disabled={refreshing}>
        Actualizar datos
      </button>
    </p>
  );
}

function outputFilterError(values: OutputFilterValues, invalidCalculation: boolean) {
  if (invalidCalculation) return 'La versión indicada no es válida. Abre la versión actual.';
  if (!outputDatesValid(values.from, values.to))
    return 'Revisa el período: las fechas deben ser válidas y Desde no puede superar Hasta.';
  return null;
}

export default function DataOutputs() {
  const location = useLocation();
  const values = readOutputFilters(new URL(location, window.location.origin).searchParams);
  const invalidCalculation = !outputCalculationValid(values.calculation);
  const filterError = outputFilterError(values, invalidCalculation);
  const { list, searchPending, resolved } = useOutputsList(values, !filterError);
  const { latest, refreshing, refreshError, refresh } = useOutputsPublication(values, list.refetch);
  const busy = list.isFetching || searchPending || refreshing;
  return (
    <section className="data-outputs" aria-label="Salidas ERP">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <PackageOpen size={25} />
          </span>
          <div>
            <h1>Salidas ERP</h1>
            <p>Consulta los movimientos registrados por bus y producto.</p>
          </div>
        </div>
        <button className="button secondary" disabled={busy} onClick={() => void refresh()}>
          <RefreshCw size={17} />
          Actualizar datos
        </button>
      </header>
      <DataOutputsNavigation />
      <OutputPublicationNotice
        latest={latest}
        calculation={values.calculation}
        refreshing={refreshing}
        refresh={refresh}
      />
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
      <DataOutputFilters values={values} options={list.data?.options} filter={filterOutputs} />
      <DataOutputScope values={values} filter={filterOutputs} />
      <DataOutputsList
        list={list}
        filterError={filterError}
        offset={values.offset}
        busy={busy}
        selected={values.selected}
        open={(id) => updateOutputsQuery({ output: String(id) })}
        onPage={(offset) => filterOutputs({ outputsOffset: offset === null ? '' : String(offset) })}
      />
      {(invalidCalculation || list.error) && (
        <button
          className="button secondary data-output-current"
          onClick={() => void refresh()}
          disabled={refreshing}
        >
          Abrir versión actual
        </button>
      )}
      <OutputBookmark
        selected={values.selected}
        calculation={resolved}
        invalidCalculation={invalidCalculation}
        returnTo={location}
      />
    </section>
  );
}
