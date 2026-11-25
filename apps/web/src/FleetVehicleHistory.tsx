import { useCallback, useRef, type ReactNode } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ArrowUpRight, Search } from 'lucide-react';
import { appApi, number } from './api';
import { FleetPageBar } from './FleetPager';
import { PartsLink } from './FleetPartsNavigation';
import {
  FleetHistoryTable,
  FleetOutputEvidence,
  FleetOutputRow,
  FleetWorkEvidence,
  FleetWorkRow,
} from './FleetVehicleHistoryRows';
import type { RecordRow } from './Interventions';
import { fleetPageCaption, fleetPageControls, fleetPageRange } from './listControls';
import { navigateViewQuery, useQueryDraft } from './navigation';
import { sameReadScope } from './queryFilters';
import { SiteFilter } from './SiteFilter';
import { searchHint } from './textSearch';
import { DetailTabs, Empty, ErrorBox } from './ui';
import {
  fleetVehicleOffset,
  fleetVehiclePageSize,
  selectedVehicleHistoryRecord,
  vehicleHistoryMode,
  vehicleHistoryOutputRequest,
  type VehicleHistoryOutputs,
} from './vehicleHistoryState';

export { formatFleetKilometers } from './FleetVehicleHistoryRows';
export { fleetVehicleOffset, fleetVehiclePageSize };

const size = fleetVehiclePageSize;
const historyTabs = [
  { value: 'outputs', label: 'Salidas ERP' },
  { value: 'interventions', label: 'Trabajos' },
];
const clearHistoryEvidence = { busOutput: null, busWork: null };
const emptyOutputPage: Pick<VehicleHistoryOutputs, 'items' | 'total'> = { items: [], total: 0 };

type HistoryUpdate = (patch: Record<string, string | string[] | null>, replace?: boolean) => void;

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
  const caption =
    total == null
      ? 'Página ' + (Math.floor(offset / size) + 1)
      : fleetPageCaption(fleetPageRange(total, offset, size), number(total));
  const reachedEnd = total == null ? !more : offset + size >= total;
  return (
    <FleetPageBar
      label="Paginación de la ficha del bus"
      caption={caption}
      controls={fleetPageControls(offset, size, busy, reachedEnd)}
      onChange={onChange}
    />
  );
}

function FleetOutputSearch({ committed, update }: { committed: string; update: HistoryUpdate }) {
  const applySearch = useCallback(
    (value: string) =>
      update({ busHistoryQuery: value || null, busHistoryOffset: null, ...clearHistoryEvidence }),
    [update],
  );
  const [search, setSearch] = useQueryDraft(committed, applySearch);
  return (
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
  );
}

function changeOutputSites(site: string[]) {
  navigateViewQuery({ site, busOutput: null, busHistoryOffset: null }, [], false);
}

function FleetHistoryReadState({
  query,
  offset,
  count,
  page,
  children,
}: {
  query: { error: Error | null; isPending: boolean; refetch: () => Promise<unknown> };
  offset: number;
  count: number;
  page: (value: number) => void;
  children: ReactNode;
}) {
  if (query.error) return <ErrorBox error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending) return <Empty title="Consultando historial…" />;
  if (!count)
    return (
      <Empty title="No hay registros con esta selección">
        {offset > 0 && (
          <button className="text-button" onClick={() => page(0)}>
            Volver a la primera página
          </button>
        )}
      </Empty>
    );
  return children;
}

type FleetHistoryReaderProps = {
  params: URLSearchParams;
  padron: string;
  visible: boolean;
  update: HistoryUpdate;
  page: (offset: number) => void;
};

function useFleetOutputQuery(
  padron: string,
  calculation: string,
  visible: boolean,
  request: string,
) {
  return useQuery<VehicleHistoryOutputs>({
    queryKey: ['fleet-vehicle-history', padron, 'outputs', request],
    enabled: visible && Boolean(calculation),
    staleTime: Infinity,
    placeholderData: (previous, previousQuery) =>
      sameReadScope(previousQuery?.queryKey.at(-1), request) ? previous : undefined,
    queryFn: ({ signal }) =>
      appApi<VehicleHistoryOutputs>(
        '/ficha/padrones/' + encodeURIComponent(padron) + '/salidas?' + request,
        {
          signal,
        },
      ),
  });
}

function FleetOutputHistory({
  params,
  padron,
  calculation,
  visible,
  update,
  page,
}: FleetHistoryReaderProps & { calculation: string }) {
  const offset = fleetVehicleOffset(params.get('busHistoryOffset'));
  const sites = params.getAll('site');
  const request = vehicleHistoryOutputRequest(
    calculation,
    params.get('busHistoryQuery') || '',
    offset,
    sites,
  );
  const query = useFleetOutputQuery(padron, calculation, visible, request);
  const busy = query.isFetching || query.isPlaceholderData;
  const { items, total } = query.data ?? emptyOutputPage;
  const record = selectedVehicleHistoryRecord(items, params.get('busOutput'), visible && !busy);
  return (
    <>
      <SiteFilter calculation={calculation} selected={sites} onChange={changeOutputSites} />
      {!calculation ? (
        <Empty title="No hay una publicación para consultar salidas" />
      ) : (
        <>
          <FleetHistoryReadState query={query} offset={offset} count={items.length} page={page}>
            <FleetHistoryTable mode="outputs" busy={query.isFetching}>
              {items.map((row) => (
                <FleetOutputRow
                  key={row.id}
                  row={row}
                  busy={busy}
                  open={() => update({ busOutput: String(row.id), busWork: null }, false)}
                />
              ))}
            </FleetHistoryTable>
          </FleetHistoryReadState>
          <FleetVehiclePages offset={offset} total={total} busy={busy} onChange={page} />
        </>
      )}
      {record && (
        <FleetOutputEvidence
          record={record}
          padron={padron}
          close={() => update(clearHistoryEvidence)}
        />
      )}
    </>
  );
}

function FleetWorkHistory({
  params,
  padron,
  location,
  visible,
  update,
  page,
}: FleetHistoryReaderProps & { location: string }) {
  const offset = fleetVehicleOffset(params.get('busWorkOffset'));
  const query = useQuery({
    queryKey: ['fleet-vehicle-history', padron, 'interventions', offset],
    enabled: visible,
    staleTime: 0,
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      appApi<{ items: RecordRow[]; has_more: boolean }>(
        '/ficha/intervenciones?' +
          new URLSearchParams({ padron, offset: String(offset), limit: String(size) }),
        { signal },
      ),
  });
  const busy = query.isFetching || query.isPlaceholderData;
  const items = query.data?.items ?? [];
  const record = selectedVehicleHistoryRecord(items, params.get('busWork'), visible && !busy);
  return (
    <>
      <FleetHistoryReadState query={query} offset={offset} count={items.length} page={page}>
        <FleetHistoryTable mode="interventions" busy={query.isFetching}>
          {items.map((row) => (
            <FleetWorkRow
              key={row.id}
              row={row}
              busy={busy}
              open={() => update({ busWork: row.id, busOutput: null }, false)}
            />
          ))}
        </FleetHistoryTable>
      </FleetHistoryReadState>
      <FleetVehiclePages offset={offset} more={query.data?.has_more} busy={busy} onChange={page} />
      {record && (
        <FleetWorkEvidence
          record={record}
          padron={padron}
          location={location}
          close={() => update(clearHistoryEvidence)}
        />
      )}
    </>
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
  update: HistoryUpdate;
}) {
  const params = new URL(location, window.location.origin).searchParams;
  const history = vehicleHistoryMode(params);
  const outputs = history === 'outputs';
  const historyStart = useRef<HTMLDivElement>(null);
  function page(value: number) {
    update({
      [outputs ? 'busHistoryOffset' : 'busWorkOffset']: String(value),
      busPiece: null,
      busPieceSystem: null,
      ...clearHistoryEvidence,
    });
    requestAnimationFrame(() => {
      const target = historyStart.current;
      target?.scrollIntoView({ block: 'start' });
      target?.focus({ preventScroll: true });
    });
  }
  if (!ready) return null;
  const context = { params, padron, visible, update, page };
  return (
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
            options={historyTabs}
            onChange={(value) => update({ busHistory: value, ...clearHistoryEvidence }, false)}
          />
          {outputs && visible && (
            <FleetOutputSearch committed={params.get('busHistoryQuery') || ''} update={update} />
          )}
        </div>
        <div
          role="tabpanel"
          id={'fleet-bus-history-' + history + '-panel'}
          aria-labelledby={'fleet-bus-history-' + history}
          ref={historyStart}
          tabIndex={-1}
        >
          {outputs ? (
            <FleetOutputHistory {...context} calculation={calculation} />
          ) : (
            <FleetWorkHistory {...context} location={location} />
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
  );
}
