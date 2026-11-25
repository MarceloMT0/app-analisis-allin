import { useEffect, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { appApi, number, type FichaPanel, type FichaVehicle } from './api';
import { FilterToolbar } from './FilterToolbar';
import { FleetPageBar } from './FleetPager';
import { fichaListRequest, fichaPageSize, visibleFichaPanel } from './fichaVehicleQueries';
import { fleetPageCaption, fleetPageState } from './listControls';
import { MultiSelectFilter } from './MultiSelectFilter';
import { navigateViewQuery, useViewState } from './navigation';
import type { ViewQueryPatch } from './queryFilters';
import { searchHint } from './textSearch';
import { Badge, Empty, ErrorBox } from './ui';

const listFilters = [
  {
    field: 'family',
    choices: 'families',
    label: 'Familia',
    ariaLabel: 'Familia de la ficha',
    emptyLabel: 'Todas las familias',
  },
  {
    field: 'operationalStatus',
    choices: 'operational_statuses',
    label: 'Estado operativo',
    ariaLabel: 'Estado operativo de la ficha',
    emptyLabel: 'Todos los estados',
  },
] as const;

function FichaVehicleFilters({
  query,
  selected,
  options,
  onFilter,
  onClear,
}: {
  query: string;
  selected: { family: string[]; operationalStatus: string[] };
  options?: FichaPanel;
  onFilter: (patch: ViewQueryPatch) => void;
  onClear: () => void;
}) {
  return (
    <FilterToolbar className="ficha-filters">
      <label className="ficha-search">
        Buscar padrón
        <div className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar ficha por padrón exacto"
            title={searchHint}
            placeholder="Padrón exacto…"
            value={query}
            onChange={(event) => onFilter({ query: event.target.value || null })}
          />
        </div>
      </label>
      {listFilters.map(({ field, choices, ...labels }) => (
        <MultiSelectFilter
          key={field}
          {...labels}
          options={(options?.[choices] ?? []).map((value) => ({ value, label: value }))}
          selected={selected[field]}
          onChange={(values) => onFilter({ [field]: values })}
        />
      ))}
      <button className="text-button ficha-clear" onClick={onClear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function FichaVehicleRow({ vehicle, onOpen }: { vehicle: FichaVehicle; onOpen: () => void }) {
  return (
    <tr className="clickable-row" onClick={onOpen}>
      <td>
        <button className="vehicle-link" type="button">
          {vehicle.padron}
        </button>
        <small>{vehicle.plate || 'Sin placa'}</small>
      </td>
      <td>
        {vehicle.brand || 'Sin marca'}
        <small>
          {[vehicle.manufacture_year, vehicle.fuel].filter(Boolean).join(' · ') ||
            'Sin datos adicionales'}
        </small>
      </td>
      <td>
        {vehicle.family || 'Sin familia'}
        <small>{vehicle.operational_status || 'Sin estado operativo'}</small>
      </td>
      <td>
        <Badge>{vehicle.preventive_state}</Badge>
      </td>
      <td className="numeric">
        <strong>{number(vehicle.component_attention_count)}</strong>
        <small>componentes</small>
      </td>
      <td>
        <button className="icon-button" aria-label={`Abrir ficha ${vehicle.padron}`}>
          <ChevronRight size={18} />
        </button>
      </td>
    </tr>
  );
}

function FichaVehicleResults({
  data,
  error,
  retry,
  onOpen,
}: {
  data?: FichaPanel;
  error: Error | null;
  retry: () => void;
  onOpen: (padron: string) => void;
}) {
  if (error) return <ErrorBox error={error} retry={retry} />;
  if (!data) return <Empty title="Cargando fichas…" />;
  if (data.items.length === 0)
    return <Empty title="No encontramos vehículos">Prueba otro padrón o familia.</Empty>;
  return (
    <div className="table-scroll">
      <table className="ficha-table ficha-vehicles-table">
        <thead>
          <tr>
            <th>Padrón / placa</th>
            <th>Unidad</th>
            <th>Familia / estado</th>
            <th>Estado preventivo</th>
            <th className="numeric">Por atender</th>
            <th>
              <span className="sr-only">Abrir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((vehicle) => (
            <FichaVehicleRow
              key={vehicle.padron}
              vehicle={vehicle}
              onOpen={() => onOpen(vehicle.padron)}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function useFichaVehicleRead(query: string, family: string[], statuses: string[], offset: number) {
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const ready = query === debouncedQuery;
  const request = fichaListRequest(debouncedQuery, family, statuses, offset);
  const read = useQuery({
    enabled: ready,
    queryKey: ['ficha', 'vehicles', request],
    queryFn: async ({ signal }) => ({
      request,
      panel: await appApi<FichaPanel>(`/ficha/padrones?${request}`, { signal }),
    }),
    placeholderData: keepPreviousData,
  });
  return {
    data: visibleFichaPanel(read.data, request, ready),
    options: read.data?.panel,
    busy: !ready || read.isPending || read.isPlaceholderData,
    error: ready ? read.error : null,
    retry: () => void read.refetch(),
    clearSearch: () => setDebouncedQuery(''),
  };
}

function fichaListCaption(data: FichaPanel | undefined, busy: boolean) {
  if (!data) return 'Consultando fichas…';
  return busy ? 'Actualizando selección…' : `${number(data.total)} fichas`;
}

export function FichaVehicleList({ onOpen }: { onOpen: (padron: string) => void }) {
  const [query] = useViewState('query', '');
  const [family] = useViewState<string[]>('family', []);
  const [operationalStatus] = useViewState<string[]>('operationalStatus', []);
  const [offset, setOffset] = useViewState('offset', 0);
  const read = useFichaVehicleRead(query, family, operationalStatus, offset);
  const page = fleetPageState(
    read.data?.total ?? 0,
    read.data?.offset ?? offset,
    fichaPageSize,
    read.busy,
  );
  return (
    <section className="ficha-view" aria-label="Fichas de vehículos">
      <FichaVehicleFilters
        query={query}
        selected={{ family, operationalStatus }}
        options={read.options}
        onFilter={(patch) => navigateViewQuery(patch, ['offset'], true)}
        onClear={() => {
          read.clearSearch();
          navigateViewQuery(
            { query: null, family: null, operationalStatus: null },
            ['offset'],
            true,
          );
        }}
      />
      <div className="results-caption">
        <strong role="status">{fichaListCaption(read.data, read.busy)}</strong>
        <span>Selecciona un vehículo para consultar todos sus componentes relacionados</span>
      </div>
      <FichaVehicleResults data={read.data} error={read.error} retry={read.retry} onOpen={onOpen} />
      <FleetPageBar
        label="Páginas de fichas"
        caption={fleetPageCaption(page.range, number(read.data?.total ?? 0))}
        controls={page}
        onChange={setOffset}
        previousIcon={<ChevronLeft size={16} />}
        nextIcon={<ChevronRight size={16} />}
      />
    </section>
  );
}
