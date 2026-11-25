import { kilometers } from './distanceFormat';
import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowUpRight,
  ChevronRight,
  ListFilter,
  PackageOpen,
  RefreshCw,
  Search,
} from 'lucide-react';
import {
  appApi,
  date,
  number,
  type AnalysisOutput,
  type AnalysisOutputs,
  type AnalysisOutputDetail,
} from './api';
import { navigate, useLocation, useViewActive } from './navigation';
import { SiteFilter, SiteLabels } from './SiteFilter';
import { siteDisplayName } from './siteDisplay';
import { MultiSelectFilter } from './MultiSelectFilter';
import { usePublicationState } from './publicationState';
import { Empty, ErrorBox, Modal } from './ui';
import { PartsLink } from './FleetPartsNavigation';
import { DataOutputsNavigation } from './DataOutputsNavigation';
import { AnalysisScopeFilter } from './AnalysisScopeFilter';
import { searchHint } from './textSearch';
import './styles/data-outputs.css';

const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i;
const offsetOf = (value: string | null) =>
  Number.isSafeInteger(Number(value)) && Number(value) >= 0 ? Number(value) : 0;
const validDate = (value: string) => !value || /^\d{4}-\d{2}-\d{2}$/.test(value);
const quantity = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });

function Product({ description }: { description: string }) {
  const [main, ...rest] = description.split('|');
  return (
    <>
      <strong>{main.trim() || 'Descripción no disponible'}</strong>
      {rest.length > 0 && <small>{rest.join(' | ').trim()}</small>}
    </>
  );
}

function OutputSummary({ row }: { row: AnalysisOutput }) {
  return (
    <div className="data-output-summary">
      <dl className="data-output-hero">
        <dt>Cantidad registrada</dt>
        <dd>
          {quantity.format(row.quantity)} <small>{row.unit || 'Sin unidad'}</small>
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
      <Product description={row.description} />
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

export default function DataOutputs() {
  const active = useViewActive();
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const calculation = params.get('outputsCalculation') || '',
    query = params.get('outputsQuery') || '';
  const from = params.get('outputsFrom') || '',
    to = params.get('outputsTo') || '';
  const family = params.getAll('outputsFamily'),
    system = params.getAll('outputsSystem'),
    component = params.getAll('outputsComponent'),
    padron = params.getAll('outputsPadron');
  const sort = params.get('outputsSort') === 'date_asc' ? 'date_asc' : 'date_desc',
    offset = offsetOf(params.get('outputsOffset'));
  const selected = params.get('output') || '',
    id = Number(selected);
  const [search, setSearch] = useState(query),
    [refreshing, setRefreshing] = useState(false),
    [refreshError, setRefreshError] = useState<Error | null>(null);
  const [more, setMore] = useState(
    Boolean(params.getAll('site').length || family.length || system.length || sort === 'date_asc'),
  );
  const publication = usePublicationState();
  function update(values: Record<string, string | string[]>, replace = false) {
    const next = new URLSearchParams(window.location.search);
    next.set('view', 'movimientos');
    Object.entries(values).forEach(([key, value]) => {
      next.delete(key);
      if (Array.isArray(value)) value.forEach((v) => next.append(key, v));
      else if (value) next.set(key, value);
    });
    navigate('/app/datos/salidas?' + next, false, replace);
  }
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const invalidCalculation = Boolean(calculation && !uuid.test(calculation));
  const invalidDates = !validDate(from) || !validDate(to) || Boolean(from && to && from > to);
  const readerParams = new URLSearchParams({
    query: search,
    offset: String(offset),
    limit: '25',
    sort,
  });
  params.getAll('site').forEach((v) => readerParams.append('site', v));
  if (calculation) readerParams.set('calculation_id', calculation);
  if (params.has('outputsCondition'))
    readerParams.set('condition', params.get('outputsCondition')!);
  if (params.has('outputsExactSystem'))
    readerParams.set('exact_system', params.get('outputsExactSystem')!);
  if (params.has('componentScope'))
    readerParams.set('component_scope', params.get('componentScope')!);
  if (from) readerParams.set('date_from', from);
  if (to) readerParams.set('date_to', to);
  for (const [name, values] of [
    ['family', family],
    ['system', system],
    ['component', component],
    ['padron', padron],
  ] as const)
    values.forEach((v) => readerParams.append(name, v));
  const list = useQuery({
    queryKey: ['data-outputs', readerParams.toString()],
    enabled: !invalidCalculation && !invalidDates,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryFn: ({ signal }) =>
      appApi<AnalysisOutputs>('/analisis/movimientos?' + readerParams, { signal }),
  });
  const data = list.data,
    resolved = calculation || data?.calculation_id || '';
  useEffect(() => {
    if (!calculation && data?.calculation_id)
      update({ outputsCalculation: data.calculation_id }, true);
  }, [calculation, data?.calculation_id]);
  const busy = list.isFetching || query !== search || refreshing;
  const latest = publication.data?.publications?.preventive_status?.calculation_id;
  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const current = await appApi<AnalysisOutputs>('/analisis/movimientos?limit=1');
      if (!active.current) return;
      if (current.calculation_id !== calculation)
        update({ outputsCalculation: current.calculation_id, outputsOffset: '', output: '' });
      else {
        update({ outputsOffset: '', output: '' });
        if (!offset) await list.refetch();
      }
      void publication.refetch();
    } catch (error) {
      setRefreshError(error as Error);
    } finally {
      setRefreshing(false);
    }
  }
  function filter(values: Record<string, string | string[]>, replace = false) {
    update({ outputsOffset: '', output: '', ...values }, replace);
  }
  const options = data?.options;
  const hasExtra =
    params.getAll('site').length + family.length + system.length + (sort === 'date_asc' ? 1 : 0);
  function open(row: AnalysisOutput) {
    if (!busy) update({ output: String(row.id) });
  }
  const currentOutput = selected && Number.isSafeInteger(id) && id > 0;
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
      {latest && calculation && latest !== calculation && (
        <p className="data-output-new-version" role="status">
          Hay una versión más reciente.{' '}
          <button className="text-button" onClick={() => void refresh()} disabled={refreshing}>
            Actualizar datos
          </button>
        </p>
      )}
      {refreshError && <ErrorBox error={refreshError} retry={() => void refresh()} />}
      <section className="data-output-panel" aria-label="Filtros de salidas">
        <div className="data-output-filters">
          <label className="data-output-search">
            Buscar
            <span>
              <Search size={17} />
              <input
                value={query}
                maxLength={200}
                placeholder="Producto, componente, padrón u OT…"
                title={searchHint}
                onChange={(e) => filter({ outputsQuery: e.target.value }, true)}
              />
            </span>
          </label>
          <label>
            Desde
            <input
              type="date"
              value={from}
              aria-label="Desde"
              onChange={(e) => filter({ outputsFrom: e.target.value })}
            />
          </label>
          <label>
            Hasta
            <input
              type="date"
              value={to}
              aria-label="Hasta"
              onChange={(e) => filter({ outputsTo: e.target.value })}
            />
          </label>
          <MultiSelectFilter
            label="Componente"
            emptyLabel="Todos"
            options={(options?.components || []).map((value) => ({ value, label: value }))}
            selected={component}
            onChange={(v) => filter({ outputsComponent: v })}
          />
          <MultiSelectFilter
            label="Padrón"
            emptyLabel="Todos"
            options={(options?.padrones || []).map((value) => ({ value, label: value }))}
            selected={padron}
            onChange={(v) => filter({ outputsPadron: v })}
          />
          <button
            className="button secondary data-output-more"
            aria-expanded={more}
            onClick={() => setMore(!more)}
          >
            <ListFilter size={17} />
            Más filtros{hasExtra > 0 && <span>{hasExtra}</span>}
          </button>
          <button
            className="text-button data-output-clear"
            onClick={() =>
              filter({
                outputsQuery: '',
                outputsFrom: '',
                outputsTo: '',
                outputsComponent: [],
                outputsPadron: [],
                site: [],
                outputsFamily: [],
                outputsSystem: [],
                outputsSort: '',
                componentScope: '',
                outputsCondition: '',
                outputsExactSystem: '',
              })
            }
          >
            Limpiar
          </button>
        </div>
        {more && (
          <div className="data-output-extra">
            <SiteFilter
              calculation={calculation}
              selected={params.getAll('site')}
              options={options?.sites || []}
              available={options?.sites_available}
              onChange={(v) => filter({ site: v })}
            />
            <MultiSelectFilter
              label="Familia"
              emptyLabel="Todas"
              options={(options?.families || []).map((value) => ({ value, label: value }))}
              selected={family}
              onChange={(v) => filter({ outputsFamily: v })}
            />
            <MultiSelectFilter
              label="Sistema"
              emptyLabel="Todos"
              options={(options?.systems || []).map((value) => ({ value, label: value }))}
              selected={system}
              onChange={(v) => filter({ outputsSystem: v })}
            />
            <label>
              Ordenar
              <select
                aria-label="Ordenar salidas"
                value={sort}
                onChange={(e) => filter({ outputsSort: e.target.value })}
              >
                <option value="date_desc">Más recientes primero</option>
                <option value="date_asc">Más antiguas primero</option>
              </select>
            </label>
          </div>
        )}
      </section>
      {(params.has('outputsCondition') || params.has('outputsExactSystem')) && (
        <div className="analysis-scope-filter">
          {params.has('outputsCondition') && (
            <button onClick={() => filter({ outputsCondition: '' })}>
              {params.get('outputsCondition')} ×
            </button>
          )}
          {params.has('outputsExactSystem') && (
            <button onClick={() => filter({ outputsExactSystem: '' })}>
              Sistema: {params.get('outputsExactSystem') || 'Sin sistema'} ×
            </button>
          )}
        </div>
      )}
      <AnalysisScopeFilter
        value={params.get('componentScope')}
        clear={() => filter({ componentScope: '' })}
      />
      {invalidCalculation || invalidDates ? (
        <ErrorBox
          error={
            new Error(
              invalidCalculation
                ? 'La versión indicada no es válida. Abre la versión actual.'
                : 'Revisa el período: las fechas deben ser válidas y Desde no puede superar Hasta.',
            )
          }
        />
      ) : list.error ? (
        <ErrorBox error={list.error} retry={() => void list.refetch()} />
      ) : !data ? (
        <Empty title="Consultando salidas…" />
      ) : (
        <section className="data-output-panel" aria-label="Movimientos ERP">
          <p className="data-output-count" role="status">
            {number(data.total)} {data.total === 1 ? 'movimiento' : 'movimientos'}
            {busy ? ' · Actualizando…' : ''}
            <small>Salidas netas</small>
          </p>
          {!data.items.length ? (
            <Empty
              title={
                data.total ? 'Esta página no tiene movimientos' : 'Sin salidas para esta consulta'
              }
            />
          ) : (
            <div className="table-scroll">
              <table className="data-output-table">
                <thead>
                  <tr>
                    <th>Fecha / OT</th>
                    <th>Producto</th>
                    <th>Bus</th>
                    <th>Cantidad</th>
                    <th aria-label="Detalle" />
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row) => (
                    <tr
                      key={row.id}
                      onClick={() => open(row)}
                      className={selected === String(row.id) ? 'selected' : ''}
                    >
                      <td>
                        {date(row.movement_date)}
                        <small>{row.work_order ? 'OT ' + row.work_order : 'Sin OT'}</small>
                      </td>
                      <td>
                        <button
                          id={'data-output-' + row.id}
                          className="data-output-row-trigger"
                          aria-label={`Abrir salida de ${row.description || row.code} del padrón ${row.padron}`}
                          disabled={busy}
                          onClick={(event) => {
                            event.stopPropagation();
                            open(row);
                          }}
                        >
                          <Product description={row.description} />
                          {!row.component && <small className="muted">Sin clasificar</small>}
                          <SiteLabels sites={row.sites} />
                        </button>
                      </td>
                      <td>{row.padron ? 'Padrón ' + row.padron : 'Sin padrón'}</td>
                      <td className="data-output-quantity">
                        {quantity.format(row.quantity)} {row.unit || 'Sin unidad'}
                      </td>
                      <td>
                        <ChevronRight size={18} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <nav className="data-output-pages" aria-label="Páginas de salidas">
            <span>
              {data.total && data.items.length
                ? `${offset + 1}–${Math.min(offset + 25, data.total)} de ${number(data.total)}`
                : '0 resultados'}
            </span>
            <div>
              {offset >= data.total && offset > 0 && (
                <button
                  className="text-button"
                  onClick={() => update({ outputsOffset: '', output: '' })}
                >
                  Primera página
                </button>
              )}
              <button
                className="button secondary"
                disabled={!offset || busy}
                onClick={() =>
                  update({ outputsOffset: String(Math.max(0, offset - 25)), output: '' })
                }
              >
                Anterior
              </button>
              <button
                className="button secondary"
                disabled={offset + 25 >= data.total || busy}
                onClick={() => update({ outputsOffset: String(offset + 25), output: '' })}
              >
                Siguiente
              </button>
            </div>
          </nav>
        </section>
      )}
      {(invalidCalculation || list.error) && (
        <button
          className="button secondary data-output-current"
          onClick={() => void refresh()}
          disabled={refreshing}
        >
          Abrir versión actual
        </button>
      )}
      {selected && !currentOutput && (
        <ErrorBox error={new Error('El identificador de la salida no es válido.')} />
      )}
      {currentOutput && resolved && !invalidCalculation && (
        <OutputDetail
          key={resolved + ':' + id}
          id={id}
          calculation={resolved}
          returnTo={location}
          close={() => update({ output: '' })}
        />
      )}
    </section>
  );
}
