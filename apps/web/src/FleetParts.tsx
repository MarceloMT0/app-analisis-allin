import { kilometers } from './distanceFormat';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  ArrowUpRight,
  Boxes,
  ChevronLeft,
  ChevronRight,
  Cog,
  RefreshCw,
  Search,
} from 'lucide-react';
import {
  appApi,
  date,
  number,
  type FichaComponentPanel,
  type FichaComponentDetail,
  type FichaComponentVehicle,
} from './api';
import { useLocation, navigate, useViewActive } from './navigation';
import { historicalLifeTitle } from './reorganization';
import { queryParams } from './queryFilters';
import { FilterToolbar } from './FilterToolbar';
import { MultiSelectFilter } from './MultiSelectFilter';
import { Badge, Empty, ErrorBox } from './ui';
import { searchHint } from './textSearch';
import { fichaStateLabel as stateLabel } from './fichaLabels';
import { ComponentSheetDetail, CodeUsageDetail, codeUsageLabel } from './ComponentEvidence';
import { PartsLink } from './FleetPartsNavigation';
import { usePublicationState } from './publicationState';
import './styles/fleet-parts.css';

const base = '/app/flota/estado-piezas';
const size = 25;
const km = (value: number | null | undefined) => (value == null ? '—' : `${kilometers(value)} km`);
const offsetValue = (value: string | null) =>
  Number.isFinite(Number(value)) ? Math.max(0, Math.floor(Number(value))) : 0;

function Pager({
  offset,
  total,
  busy,
  onChange,
}: {
  offset: number;
  total: number;
  busy: boolean;
  onChange: (offset: number) => void;
}) {
  return (
    <nav className="pagination" aria-label="Paginación de Estado de piezas">
      <span>
        {total && offset < total
          ? `${offset + 1}–${Math.min(offset + size, total)} de ${number(total)}`
          : '0 resultados'}
      </span>
      {total > size && (
        <div>
          <button
            className="button secondary"
            disabled={!offset || busy}
            onClick={() => onChange(Math.max(0, offset - size))}
          >
            <ChevronLeft size={16} />
            Anterior
          </button>
          <button
            className="button secondary"
            disabled={offset + size >= total || busy}
            onClick={() => onChange(offset + size)}
          >
            Siguiente
            <ChevronRight size={16} />
          </button>
        </div>
      )}
    </nav>
  );
}
function Life({ item }: { item: FichaComponentVehicle }) {
  const progress = item.progress;
  if (progress.percent == null)
    return (
      <span className="parts-unknown">
        {progress.frequency_km == null
          ? 'Sin frecuencia definida'
          : !progress.evidence
            ? 'Sin cambio registrado'
            : 'Recorrido no calculable'}
      </span>
    );
  return (
    <div className="parts-life">
      <strong>{number(progress.percent)} %</strong>
    </div>
  );
}

export default function FleetParts() {
  const active = useViewActive();
  const location = useLocation();
  const url = new URL(location, window.location.origin),
    params = url.searchParams;
  const selected = url.pathname.endsWith('/detalle');
  const component = params.get('entity_component') ?? '',
    system = params.get('entity_system') ?? '';
  const query = params.get('query') ?? '',
    systems = params.getAll('system');
  const family = params.getAll('family'),
    state = params.getAll('state'),
    code = params.get('code') ?? '';
  const offset = offsetValue(params.get('offset')),
    calculation = params.get('partsCalculation') ?? '';
  const [search, setSearch] = useState(query);
  const client = useQueryClient();
  const resultsStart = useRef<HTMLDivElement>(null);
  const publication = usePublicationState();
  function update(patch: Record<string, string | string[] | null>, reset = true, push = false) {
    const target = new URL(window.location.href);
    for (const [key, value] of Object.entries(patch)) {
      target.searchParams.delete(key);
      if (value != null)
        for (const entry of Array.isArray(value) ? value : [value])
          if (entry !== '') target.searchParams.append(key, entry);
    }
    if (reset) {
      target.searchParams.delete('offset');
      target.searchParams.delete('pieceVehicle');
    }
    navigate(target.pathname + target.search, false, !push);
  }
  useEffect(() => {
    setSearch(query);
  }, [query]);
  useEffect(() => {
    if (selected || search === query) return;
    const timer = setTimeout(() => update({ query: search }), 250);
    return () => clearTimeout(timer);
  }, [search, query, selected]);
  const indexKey = ['fleet-parts', 'index', calculation, query, systems, offset];
  const detailKey = [
    'fleet-parts',
    'detail',
    calculation,
    component,
    system,
    family,
    state,
    code,
    offset,
  ];
  const panel = useQuery({
    queryKey: indexKey,
    enabled: !selected,
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaComponentPanel>(
        '/ficha/componentes?' +
          queryParams({
            query,
            system: systems,
            offset: String(offset),
            limit: String(size),
            search_codes: 'true',
            calculation_id: calculation,
          }),
        { signal },
      ),
    placeholderData: (previous, prior) =>
      prior?.queryKey[2] === calculation ? previous : undefined,
  });
  const detail = useQuery({
    queryKey: detailKey,
    enabled: selected && !!component,
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      appApi<FichaComponentDetail>(
        '/ficha/componentes/detalle?' +
          queryParams({
            component,
            system,
            code,
            family,
            state,
            offset: String(offset),
            limit: String(size),
            calculation_id: calculation,
          }),
        { signal },
      ),
    placeholderData: (previous, prior) =>
      prior?.queryKey[2] === calculation ? previous : undefined,
  });
  const result = selected ? detail : panel;
  const data = selected ? detail.data : panel.data;
  useEffect(() => {
    if (calculation || !data?.calculation_id || result.isPlaceholderData) return;
    const key = selected ? detailKey : indexKey;
    client.setQueryData(
      key.map((value, index) => (index === 2 ? data.calculation_id : value)),
      data,
    );
    update({ partsCalculation: data.calculation_id }, false);
  }, [calculation, data?.calculation_id, result.isPlaceholderData]);
  const latest = publication.data?.publications.preventive_status;
  const newer = Boolean(
    calculation && latest?.calculation_id && latest.calculation_id !== calculation,
  );
  const busy = result.isFetching || result.isPlaceholderData || (!selected && search !== query);
  const [refreshing, setRefreshing] = useState(false);
  async function refresh() {
    setRefreshing(true);
    try {
      const status = await publication.refetch();
      const id = status.data?.publications.preventive_status?.calculation_id;
      if (!active.current) return;
      if (id && id !== calculation) update({ partsCalculation: id });
      else await client.invalidateQueries({ queryKey: ['fleet-parts'] });
    } finally {
      setRefreshing(false);
    }
  }
  function indexLocation() {
    const target = new URL(window.location.href);
    const listOffset = target.searchParams.get('listOffset');
    for (const key of [
      'entity_component',
      'entity_system',
      'family',
      'state',
      'code',
      'pieceVehicle',
      'offset',
      'listOffset',
    ])
      target.searchParams.delete(key);
    if (listOffset && listOffset !== '0') target.searchParams.set('offset', listOffset);
    return base + '?' + target.searchParams;
  }
  function selectPart(name: string, partSystem: string, codes: string[]) {
    const target = new URLSearchParams(window.location.search);
    target.set('entity_component', name);
    target.set('entity_system', partSystem);
    target.set('listOffset', String(offset));
    target.delete('offset');
    for (const key of ['family', 'state', 'code', 'pieceVehicle']) target.delete(key);
    if (codes.length === 1 && panel.data?.code_search_available) target.set('code', codes[0]);
    navigate(base + '/detalle?' + target, false);
  }
  const returnTo = url.pathname + url.search;
  function linked(path: string, values: Record<string, string>) {
    return path + '?' + new URLSearchParams({ ...values, partsReturn: returnTo });
  }
  const catalogLink = linked('/app/catalogo/componentes/detalle', {
    entity_component: component,
    entity_system: system,
    section: 'frecuencias',
  });
  const selectedVehicle = detail.data?.items.find(
    (item) => item.padron === params.get('pieceVehicle'),
  );
  const vehicleLink = (padron: string) =>
    linked('/app/flota/vehiculos/' + encodeURIComponent(padron), {});
  function actions(item: FichaComponentVehicle): ReactNode {
    return (
      <div className="parts-evidence-actions">
        <PartsLink className="button secondary" href={vehicleLink(item.padron)}>
          Abrir ficha del bus
          <ArrowUpRight size={15} />
        </PartsLink>
        <PartsLink
          className="text-button"
          href={linked('/app/datos/salidas', {
            view: 'componente',
            component,
            system,
            padron: item.padron,
          })}
        >
          Historial de salidas
          <ArrowUpRight size={15} />
        </PartsLink>
        <PartsLink className="text-button" href={catalogLink}>
          Configurar componente
          <ArrowUpRight size={15} />
        </PartsLink>
      </div>
    );
  }
  return (
    <section className="fleet-parts" aria-label="Estado de piezas">
      <header className="parts-heading">
        <div className="parts-heading-title">
          <span className="parts-icon">
            <Boxes size={25} />
          </span>
          <div>
            {selected && (
              <PartsLink className="text-button parts-back" href={indexLocation()}>
                <ArrowLeft size={15} />
                Volver a Estado de piezas
              </PartsLink>
            )}
            <h1>{selected ? component : 'Estado de piezas'}</h1>
            <p>
              {selected
                ? system || 'Sin sistema'
                : 'Consulta el último cambio y la vida de cada componente en la flota.'}
            </p>
          </div>
        </div>
        <div className="parts-actions">
          {selected && system && (
            <PartsLink
              className="text-button"
              href={linked('/app/flota/estado-piezas/historico', {
                component,
                system,
                historyCalculation: calculation,
              })}
            >
              {historicalLifeTitle}
              <ArrowUpRight size={15} />
            </PartsLink>
          )}
          {selected && (
            <PartsLink className="button secondary" href={catalogLink}>
              Configurar componente
              <ArrowUpRight size={15} />
            </PartsLink>
          )}
          <button
            className="button secondary"
            onClick={() => void refresh()}
            disabled={refreshing || result.isFetching}
          >
            <RefreshCw size={16} className={refreshing ? 'spin' : ''} />
            Actualizar datos
          </button>
        </div>
      </header>
      {newer && (
        <div className="notice parts-new-publication">
          <span>Hay nuevos resultados publicados. Actualiza para consultarlos.</span>
          <button className="text-button" onClick={() => void refresh()} disabled={refreshing}>
            Actualizar resultados
          </button>
        </div>
      )}
      <div className="parts-content">
        {!selected ? (
          <>
            <FilterToolbar className="parts-index-filters">
              <label className="parts-search">
                Buscar componente o código
                <div className="input-icon">
                  <Search size={17} />
                  <input
                    aria-label="Buscar componente o código"
                    title={searchHint}
                    placeholder="Componente o código ERP…"
                    value={search}
                    maxLength={100}
                    onChange={(event) => setSearch(event.target.value)}
                  />
                </div>
              </label>
              <MultiSelectFilter
                label="Sistema"
                emptyLabel="Todos"
                options={(panel.data?.systems ?? []).map((value) => ({ value, label: value }))}
                selected={systems}
                onChange={(value) => update({ system: value })}
              />
              <button
                className="text-button"
                onClick={() => {
                  setSearch('');
                  update({ query: null, system: null });
                }}
              >
                Limpiar
              </button>
            </FilterToolbar>
            {panel.data && !panel.data.code_search_available && (
              <p className="parts-unknown">
                Los usos por código aún no están disponibles en esta publicación.
              </p>
            )}
          </>
        ) : (
          <>
            {detail.data && (
              <div className="parts-summary" aria-label="Resumen del componente">
                <div>
                  <span>Buses relacionados</span>
                  <strong>{number(detail.data.vehicle_count)}</strong>
                </div>
                <div>
                  <span>Requieren atención</span>
                  <strong>{number(detail.data.attention_count)}</strong>
                </div>
                {Object.entries(detail.data.state_counts).map(([value, count]) => (
                  <button
                    key={value}
                    className={state.includes(value) ? 'selected' : ''}
                    aria-pressed={state.includes(value)}
                    onClick={() =>
                      update({
                        state: state.includes(value)
                          ? state.filter((item) => item !== value)
                          : [...state, value],
                      })
                    }
                  >
                    <span>{stateLabel(value)}</span>
                    <strong>{number(count)}</strong>
                  </button>
                ))}
              </div>
            )}
            <FilterToolbar className="parts-detail-filters">
              <MultiSelectFilter
                label="Familia"
                emptyLabel="Todas"
                options={(detail.data?.families ?? family).map((value) => ({
                  value,
                  label: value,
                }))}
                selected={family}
                onChange={(value) => update({ family: value })}
              />
              <MultiSelectFilter
                label="Estado"
                emptyLabel="Todos"
                options={Object.keys(detail.data?.state_counts ?? {}).map((value) => ({
                  value,
                  label: stateLabel(value),
                }))}
                selected={state}
                onChange={(value) => update({ state: value })}
              />
              <MultiSelectFilter
                label="Código consultado"
                emptyLabel="Todos los códigos"
                options={(detail.data?.code_options ?? (code ? [code] : [])).map((value) => ({
                  value,
                  label: detail.data?.code_descriptions?.[value]
                    ? `${value} · ${detail.data.code_descriptions[value]}`
                    : value,
                }))}
                selected={code ? [code] : []}
                onChange={(values) =>
                  update({ code: values.find((value) => value !== code) ?? null })
                }
              />
              <button
                className="text-button"
                onClick={() => update({ family: null, state: null, code: null })}
              >
                Limpiar
              </button>
            </FilterToolbar>
            {code && (
              <p className="parts-code-context">
                Consulta por código <strong>{code}</strong>
                {detail.data?.code_descriptions?.[code]
                  ? ` · ${detail.data.code_descriptions[code]}`
                  : ''}
                . El estado y la vida corresponden al componente; cada bus muestra aparte el uso del
                código consultado.
              </p>
            )}
          </>
        )}
        <div className="results-caption" ref={resultsStart} tabIndex={-1}>
          <strong role="status">
            {busy
              ? 'Actualizando resultados…'
              : data
                ? `${number(data.total)} ${selected ? (data.total === 1 ? 'bus' : 'buses') : data.total === 1 ? 'componente' : 'componentes'}`
                : 'Consultando…'}
          </strong>
        </div>
        {result.error ? (
          <ErrorBox error={result.error} retry={() => void result.refetch()} />
        ) : result.isPending ? (
          <Empty title="Cargando Estado de piezas…" />
        ) : !data?.calculation_id ? (
          <Empty title="Aún no hay resultados publicados" />
        ) : !data.items.length ? (
          <Empty
            title={
              offset > 0
                ? 'Esta página no tiene resultados'
                : selected
                  ? 'No hay buses con esos filtros'
                  : 'No encontramos componentes'
            }
          >
            {offset > 0 ? (
              <button className="text-button" onClick={() => update({ offset: '0' }, false)}>
                Volver a la primera página
              </button>
            ) : (
              'Prueba otra búsqueda o limpia los filtros.'
            )}
          </Empty>
        ) : selected ? (
          <div className="table-scroll parts-table">
            <table
              className="parts-vehicles-table"
              aria-label="Estado del componente por bus"
              aria-busy={busy}
            >
              <thead>
                <tr>
                  <th>Bus</th>
                  <th>Producto / último cambio</th>
                  <th>Recorrido / referencia</th>
                  <th>Vida consumida</th>
                  <th>Restante / exceso</th>
                </tr>
              </thead>
              <tbody>
                {detail.data?.items.map((item) => (
                  <tr
                    key={item.padron}
                    className="parts-vehicle-row"
                    onClick={(event) => {
                      if (busy) return;
                      event.currentTarget
                        .querySelector<HTMLButtonElement>('.parts-row-open')
                        ?.focus({ preventScroll: true });
                      update({ pieceVehicle: item.padron }, false, true);
                    }}
                  >
                    <td className="parts-bus-cell">
                      <button
                        className="parts-bus parts-row-open"
                        disabled={busy}
                        aria-label={`Abrir detalle del padrón ${item.padron}`}
                      >
                        Padrón {item.padron}
                      </button>
                      <small>{item.family || 'Sin familia'}</small>
                      <Badge>{stateLabel(item.state)}</Badge>
                      {item.progress.reason && (
                        <small className="parts-reason">{item.progress.reason}</small>
                      )}
                    </td>
                    <td className="parts-record-cell">
                      {item.progress.evidence?.codes.length ? (
                        [...new Set(item.progress.evidence.codes)].map((recordCode) => (
                          <div className="parts-record-product" key={recordCode}>
                            <strong>
                              {detail.data?.code_descriptions?.[recordCode] ||
                                'Descripción no disponible'}
                            </strong>
                          </div>
                        ))
                      ) : (
                        <strong>Producto sin identificar</strong>
                      )}
                      <small className="parts-record-date">
                        {item.progress.evidence
                          ? `${item.progress.evidence.kind === 'manual_intervention' ? 'Intervención' : 'Último cambio'}: ${date(item.progress.evidence.date)}`
                          : 'Sin cambio registrado'}
                        {item.progress.evidence?.work_order &&
                          ` · OT ${item.progress.evidence.work_order}`}
                      </small>
                    </td>
                    <td className="parts-number">
                      <strong className="parts-distance">{km(item.progress.distance_km)}</strong>
                      {item.progress.frequency_km != null && (
                        <small>Frecuencia: {km(item.progress.frequency_km)}</small>
                      )}
                      {item.code_usage && (
                        <small className="parts-code-use">
                          {!item.progress.evidence?.codes.includes(code) &&
                            detail.data?.code_descriptions?.[code] && (
                              <>
                                {detail.data.code_descriptions[code]}
                                <br />
                              </>
                            )}
                          {codeUsageLabel(item.code_usage.status)}
                          <br />
                          {km(item.code_usage.distance_km)}{' '}
                          {item.code_usage.end ? 'de duración final' : 'acumulados'}
                        </small>
                      )}
                    </td>
                    <td>
                      <Life item={item} />
                    </td>
                    <td className="parts-number parts-balance-cell">
                      <div className="parts-balance">
                        <div>
                          <strong
                            className={
                              item.progress.remaining_km != null && item.progress.remaining_km < 0
                                ? 'parts-excess'
                                : ''
                            }
                          >
                            {item.progress.remaining_km == null
                              ? '—'
                              : km(Math.abs(item.progress.remaining_km))}
                          </strong>
                          {item.progress.remaining_km != null && (
                            <small>
                              {item.progress.remaining_km < 0 ? 'de exceso' : 'restantes'}
                            </small>
                          )}
                        </div>
                        <ChevronRight size={17} aria-hidden="true" />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <ul
            className="parts-component-list"
            aria-label="Componentes de Estado de piezas"
            aria-busy={busy}
          >
            {panel.data?.items.map((item) => {
              const key = encodeURIComponent(JSON.stringify([item.component, item.system]));
              return (
                <li key={key}>
                  <button
                    type="button"
                    id={'part-' + key}
                    className="parts-component-card"
                    aria-label={item.component}
                    aria-describedby={'part-system-' + key}
                    disabled={busy}
                    onClick={() =>
                      selectPart(item.component, item.system, item.matched_codes ?? [])
                    }
                  >
                    <span className="parts-card-icon">
                      <Cog size={23} aria-hidden="true" />
                    </span>
                    <span className="parts-card-title">
                      <strong>{item.component}</strong>
                      <small id={'part-system-' + key}>{item.system || 'Sin sistema'}</small>
                      {!!item.matched_codes?.length && (
                        <small>
                          Códigos coincidentes: {item.matched_codes.slice(0, 3).join(' · ')}
                          {item.matched_codes.length > 3
                            ? ` y ${item.matched_codes.length - 3} más`
                            : ''}
                        </small>
                      )}
                    </span>
                    <span className="parts-card-metric">
                      <strong>{number(item.vehicle_count)}</strong>
                      <small>padrones</small>
                    </span>
                    <span
                      className={`parts-card-metric${item.attention_count ? ' attention' : ''}`}
                    >
                      <strong>{number(item.attention_count)}</strong>
                      <small>por atender</small>
                    </span>
                    <span className="parts-card-frequency">
                      <small>Frecuencia publicada</small>
                      <strong>
                        {item.frequency_min_km == null
                          ? 'Sin frecuencia definida'
                          : item.frequency_min_km === item.frequency_max_km
                            ? km(item.frequency_min_km)
                            : `${kilometers(item.frequency_min_km)}–${kilometers(item.frequency_max_km)} km`}
                      </strong>
                    </span>
                    <span
                      className="ficha-system-counts parts-card-states"
                      aria-label="Estados del componente"
                    >
                      {Object.entries(item.state_counts).map(([value, count]) => (
                        <span
                          key={value}
                          className={`state-${value.toLowerCase().replace(/\s/g, '-')}`}
                        >
                          {stateLabel(value)} <strong>{number(count)}</strong>
                        </span>
                      ))}
                    </span>
                    <ChevronRight size={18} className="parts-card-arrow" aria-hidden="true" />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        {selected && data && (
          <p className="parts-unknown">
            El porcentaje expresa recorrido respecto de la frecuencia publicada.
          </p>
        )}
        {data && (
          <Pager
            offset={offset}
            total={data.total}
            busy={busy}
            onChange={(value) => {
              update({ offset: String(value) }, false);
              requestAnimationFrame(() => {
                resultsStart.current?.scrollIntoView({ block: 'start' });
                resultsStart.current?.focus({ preventScroll: true });
              });
            }}
          />
        )}
      </div>
      {selectedVehicle?.code_usage && !busy && (
        <CodeUsageDetail
          productFirst
          padron={selectedVehicle.padron}
          usage={selectedVehicle.code_usage}
          description={detail.data?.code_descriptions?.[code]}
          codeDescriptions={detail.data?.code_descriptions}
          recentContext={{ component, system, calculationId: detail.data?.calculation_id ?? null }}
          actions={actions(selectedVehicle)}
          onClose={() => update({ pieceVehicle: null }, false)}
        />
      )}
      {selectedVehicle && !selectedVehicle.code_usage && !busy && (
        <ComponentSheetDetail
          readOnly
          padron={selectedVehicle.padron}
          item={{ component, system, ...selectedVehicle }}
          calculationId={detail.data?.calculation_id ?? null}
          codeDescriptions={detail.data?.code_descriptions}
          actions={actions(selectedVehicle)}
          onClose={() => update({ pieceVehicle: null }, false)}
        />
      )}
    </section>
  );
}
