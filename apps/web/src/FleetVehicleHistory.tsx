import { useEffect, useRef, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ArrowUpRight, ChevronRight, Search } from 'lucide-react';
import { appApi, date, number } from './api';
import { kilometers } from './distanceFormat';
import { PartsLink } from './FleetPartsNavigation';
import type { RecordRow } from './Interventions';
import { navigate } from './navigation';
import { sameReadScope } from './queryFilters';
import { SiteFilter, SiteLabels } from './SiteFilter';
import { searchHint } from './textSearch';
import { Badge, DetailTabs, Empty, ErrorBox, Modal } from './ui';

export const fleetVehiclePageSize = 25;
const size = fleetVehiclePageSize;
const quantity = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 6 });
export const fleetVehicleOffset = (value: string | null) =>
  Number.isFinite(Number(value)) ? Math.max(0, Math.floor(Number(value))) : 0;
export const formatFleetKilometers = (value: number | null | undefined) =>
  value == null ? '—' : `${kilometers(value)} km`;
type Output = {
  sites?: string[];
  id: number;
  date: string;
  description: string;
  code: string;
  component: string;
  system: string;
  work_order: string;
  quantity: number;
  unit: string;
  odometer_km: number | null;
};
type Outputs = {
  items: Output[];
  total: number;
  calculation_id: string;
  calculated_at: string | null;
};

export function FleetVehiclePages({
  offset,
  total,
  more,
  busy,
  onChange,
}: {
  offset: number;
  total?: number;
  more?: boolean;
  busy: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <nav className="pagination" aria-label="Paginación de la ficha del bus">
      <span>
        {total != null
          ? total && offset < total
            ? `${offset + 1}–${Math.min(offset + size, total)} de ${number(total)}`
            : '0 resultados'
          : `Página ${Math.floor(offset / size) + 1}`}
      </span>
      <div>
        <button
          className="button secondary"
          disabled={!offset || busy}
          onClick={() => onChange(Math.max(0, offset - size))}
        >
          Anterior
        </button>
        <button
          className="button secondary"
          disabled={busy || (total != null ? offset + size >= total : !more)}
          onClick={() => onChange(offset + size)}
        >
          Siguiente
        </button>
      </div>
    </nav>
  );
}

export function FleetVehicleHistory({
  padron,
  location,
  calculation,
  ready,
  visible,
  update,
}: {
  padron: string;
  location: string;
  calculation: string;
  ready: boolean;
  visible: boolean;
  update: (patch: Record<string, string | string[] | null>, replace?: boolean) => void;
}) {
  const params = new URL(location, window.location.origin).searchParams;
  const historyStart = useRef<HTMLDivElement>(null);
  const history = params.get('busHistory') === 'interventions' ? 'interventions' : 'outputs';
  const historyQuery = params.get('busHistoryQuery') || '',
    historyOffset = fleetVehicleOffset(
      params.get(history === 'outputs' ? 'busHistoryOffset' : 'busWorkOffset'),
    );
  const [search, setSearch] = useState(historyQuery);
  useEffect(() => {
    setSearch(historyQuery);
  }, [historyQuery]);
  useEffect(() => {
    if (search === historyQuery) return;
    const timer = setTimeout(
      () =>
        update({ busHistoryQuery: search, busHistoryOffset: null, busOutput: null, busWork: null }),
      250,
    );
    return () => clearTimeout(timer);
  }, [search, historyQuery]);
  const outputRequest = new URLSearchParams([
    ['calculation_id', calculation],
    ['query', historyQuery],
    ['offset', String(historyOffset)],
    ['limit', String(size)],
    ...params.getAll('site').map((value) => ['site', value]),
  ]).toString();
  const outputs = useQuery<Outputs>({
    queryKey: ['fleet-vehicle-history', padron, 'outputs', outputRequest],
    enabled: visible && history === 'outputs' && !!calculation && ready,
    staleTime: Infinity,
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), outputRequest) ? previous : undefined,
    queryFn: ({ signal }) =>
      appApi<Outputs>(`/ficha/padrones/${encodeURIComponent(padron)}/salidas?${outputRequest}`, {
        signal,
      }),
  });
  const works = useQuery({
    queryKey: ['fleet-vehicle-history', padron, 'interventions', historyOffset],
    enabled: visible && history === 'interventions' && ready,
    staleTime: 0,
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      appApi<{ items: RecordRow[]; has_more: boolean }>(
        `/ficha/intervenciones?${new URLSearchParams({ padron, offset: String(historyOffset), limit: String(size) })}`,
        { signal },
      ),
  });
  const query = history === 'outputs' ? outputs : works;
  const record =
    !visible || query.isFetching || query.isPlaceholderData
      ? null
      : history === 'outputs'
        ? outputs.data?.items.find((row) => String(row.id) === params.get('busOutput'))
        : works.data?.items.find((row) => row.id === params.get('busWork'));
  function page(value: number) {
    update({
      [history === 'outputs' ? 'busHistoryOffset' : 'busWorkOffset']: String(value),
      busPiece: null,
      busPieceSystem: null,
      busOutput: null,
      busWork: null,
    });
    requestAnimationFrame(() => {
      const target = historyStart.current;
      target?.scrollIntoView({ block: 'start' });
      target?.focus({ preventScroll: true });
    });
  }
  if (!ready) return null;
  return (
    <>
      <div
        role="tabpanel"
        id="fleet-bus-sections-history-panel"
        aria-labelledby="fleet-bus-sections-history"
        hidden={!visible}
      >
        <div className="fleet-bus-content">
          <div className="fleet-history-heading">
            <div>
              <h2>Historial</h2>
            </div>
            <PartsLink
              className="text-button"
              href={
                '/app/mantenimiento/trabajos?' +
                new URLSearchParams({ padron, vehicleReturn: location })
              }
            >
              Gestionar trabajos <ArrowUpRight size={14} />
            </PartsLink>
          </div>
          <div className="fleet-history-toolbar">
            <DetailTabs
              id="fleet-bus-history"
              label="Tipo de historial"
              value={history}
              options={[
                { value: 'outputs', label: 'Salidas ERP' },
                { value: 'interventions', label: 'Trabajos' },
              ]}
              onChange={(value) => {
                update({ busHistory: value, busOutput: null, busWork: null }, false);
              }}
            />
            {history === 'outputs' && (
              <div className="fleet-history-search">
                <div className="input-icon">
                  <Search size={16} />
                  <input
                    aria-label="Buscar en las salidas del bus"
                    maxLength={100}
                    title={searchHint}
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Producto, componente u OT…"
                  />
                </div>
              </div>
            )}
          </div>
          <div
            role="tabpanel"
            id={`fleet-bus-history-${history}-panel`}
            aria-labelledby={`fleet-bus-history-${history}`}
            ref={historyStart}
            tabIndex={-1}
          >
            {history === 'outputs' && (
              <SiteFilter
                calculation={calculation}
                selected={params.getAll('site')}
                onChange={(values) => {
                  const target = new URL(window.location.href);
                  target.searchParams.delete('site');
                  target.searchParams.delete('busOutput');
                  target.searchParams.delete('busHistoryOffset');
                  values.forEach((v) => target.searchParams.append('site', v));
                  navigate(target.pathname + target.search, false);
                }}
              />
            )}
            {history === 'outputs' && !calculation ? (
              <Empty title="No hay una publicación para consultar salidas" />
            ) : query.error ? (
              <ErrorBox error={query.error} retry={() => void query.refetch()} />
            ) : query.isPending ? (
              <Empty title="Consultando historial…" />
            ) : !(history === 'outputs' ? outputs.data?.items.length : works.data?.items.length) ? (
              <Empty title="No hay registros con esta selección">
                {historyOffset > 0 && (
                  <button className="text-button" onClick={() => page(0)}>
                    Volver a la primera página
                  </button>
                )}
              </Empty>
            ) : (
              <div className="table-scroll">
                <table
                  className={`fleet-history-table ${history === 'outputs' ? 'fleet-output-table' : ''}`}
                  aria-label="Historial del bus"
                  aria-busy={query.isFetching}
                >
                  <thead>
                    <tr>
                      <th scope="col">{history === 'outputs' ? 'Fecha / OT' : 'Fecha'}</th>
                      <th scope="col">{history === 'outputs' ? 'Producto' : 'Trabajo'}</th>
                      <th scope="col">{history === 'outputs' ? 'Cantidad' : 'Vida asignada'}</th>
                      {history === 'interventions' && <th scope="col">Estado</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {history === 'outputs'
                      ? outputs.data?.items.map((row) => (
                          <tr
                            key={row.id}
                            onClick={(event) => {
                              if (query.isFetching || query.isPlaceholderData) return;
                              event.currentTarget
                                .querySelector('button')
                                ?.focus({ preventScroll: true });
                              update({ busOutput: String(row.id), busWork: null }, false);
                            }}
                          >
                            <td>
                              {date(row.date)}
                              <small>{row.work_order ? 'OT ' + row.work_order : 'Sin OT'}</small>
                              <SiteLabels sites={row.sites} />
                            </td>
                            <td>
                              <button
                                className="fleet-part-open"
                                aria-label={row.description || 'Descripción no disponible'}
                                disabled={query.isFetching || query.isPlaceholderData}
                              >
                                {row.description.split('|')[0].trim() ||
                                  'Descripción no disponible'}
                                {row.description.includes('|') && (
                                  <small>
                                    {row.description
                                      .split('|')
                                      .slice(1)
                                      .map((part) => part.trim())
                                      .filter(Boolean)
                                      .join(' · ')}
                                  </small>
                                )}
                              </button>
                            </td>
                            <td>
                              <div className="fleet-output-quantity">
                                <span>
                                  {quantity.format(row.quantity)} {row.unit || 'Sin unidad'}
                                </span>
                                <ChevronRight size={17} aria-hidden="true" />
                              </div>
                            </td>
                          </tr>
                        ))
                      : works.data?.items.map((row) => (
                          <tr
                            key={row.id}
                            onClick={(event) => {
                              if (query.isFetching || query.isPlaceholderData) return;
                              event.currentTarget
                                .querySelector('button')
                                ?.focus({ preventScroll: true });
                              update({ busWork: row.id, busOutput: null }, false);
                            }}
                          >
                            <td>
                              {date(row.performed_on)}
                              <small>{row.campaign_name || 'Trabajo individual'}</small>
                            </td>
                            <td>
                              <button
                                className="fleet-part-open"
                                disabled={query.isFetching || query.isPlaceholderData}
                              >
                                {row.component}
                              </button>
                              <small>
                                {row.condition === 'repair' ? 'Reparación' : 'Reemplazo externo'} ·
                                Cantidad: {number(row.quantity ?? 1)}
                              </small>
                            </td>
                            <td>{formatFleetKilometers(row.life_km)}</td>
                            <td>
                              <Badge>{row.is_active ? 'Vigente' : 'Anulada'}</Badge>
                            </td>
                          </tr>
                        ))}
                  </tbody>
                </table>
              </div>
            )}
            {(history === 'interventions' || calculation) && (
              <FleetVehiclePages
                offset={historyOffset}
                total={history === 'outputs' ? (outputs.data?.total ?? 0) : undefined}
                more={works.data?.has_more}
                busy={query.isFetching || query.isPlaceholderData}
                onChange={(value) => page(value)}
              />
            )}
          </div>
          <PartsLink
            className="text-button fleet-maintenance-link"
            href={
              '/app/mantenimiento/programacion?' +
              new URLSearchParams({ vehicle: padron, vehicleReturn: location })
            }
          >
            Consultar mantenimiento del bus <ArrowUpRight size={14} />
          </PartsLink>
        </div>
      </div>
      {record && (
        <Modal
          open
          title={'description' in record ? record.description || 'Salida ERP' : record.component}
          description={`Padrón ${padron} · ${'description' in record ? 'Salida publicada' : 'Intervención actual'}`}
          onClose={() => update({ busOutput: null, busWork: null })}
        >
          <div className="fleet-record-evidence">
            <dl className="facts">
              <div>
                <dt>Fecha</dt>
                <dd>{date('date' in record ? record.date : record.performed_on)}</dd>
              </div>
              <div>
                <dt>Kilometraje al registro</dt>
                <dd>{formatFleetKilometers(record.odometer_km)}</dd>
              </div>
              <div>
                <dt>Cantidad</dt>
                <dd>
                  {quantity.format(record.quantity)}{' '}
                  {'unit' in record ? record.unit || 'Sin unidad' : 'piezas'}
                </dd>
              </div>
              {'work_order' in record ? (
                <>
                  <div>
                    <dt>OT</dt>
                    <dd>{record.work_order || 'Sin OT'}</dd>
                  </div>
                  <div>
                    <dt>Código ERP</dt>
                    <dd>{record.code}</dd>
                  </div>
                  <div>
                    <dt>Componente</dt>
                    <dd>{record.component || 'Sin componente'}</dd>
                  </div>
                  <div>
                    <dt>Sistema</dt>
                    <dd>{record.system || 'Sin sistema'}</dd>
                  </div>
                </>
              ) : (
                <>
                  <div>
                    <dt>Vida asignada</dt>
                    <dd>{formatFleetKilometers(record.life_km)}</dd>
                  </div>
                  <div>
                    <dt>Estado</dt>
                    <dd>{record.is_active ? 'Vigente' : 'Anulada'}</dd>
                  </div>
                  <div>
                    <dt>Observación</dt>
                    <dd>{record.notes || 'Sin observación'}</dd>
                  </div>
                </>
              )}
            </dl>
            {!('description' in record) && (
              <PartsLink
                className="text-button"
                href={`/app/mantenimiento/trabajos?work=${encodeURIComponent(record.id)}&vehicleReturn=${encodeURIComponent(location)}`}
              >
                Abrir trabajo <ArrowUpRight size={16} />
              </PartsLink>
            )}
            {!('description' in record) && record.campaign_id && (
              <PartsLink
                className="text-button"
                href={`/app/mantenimiento/campanas?campaign=${encodeURIComponent(record.campaign_id)}&vehicleReturn=${encodeURIComponent(location)}`}
              >
                Abrir campaña <ArrowUpRight size={16} />
              </PartsLink>
            )}
          </div>
        </Modal>
      )}
    </>
  );
}
