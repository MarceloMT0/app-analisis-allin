import { lazy, Suspense, useEffect, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { FilterToolbar } from './FilterToolbar';
import { navigate, resolveRoute, useLocation, useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams } from './queryFilters';
import { appApi, number, type FichaPanel } from './api';
import { searchHint } from './textSearch';
import { Badge, Empty, ErrorBox } from './ui';
const FleetVehicle = lazy(() => import('./FleetVehicle'));
const FleetParts = lazy(() => import('./FleetParts'));
const FleetCritical = lazy(() => import('./FleetCritical'));
const FleetLiquids = lazy(() => import('./FleetLiquids'));
const MaintenanceWork = lazy(() => import('./MaintenanceWork'));
const MaintenanceCampaigns = lazy(() => import('./MaintenanceCampaigns'));
const pageSize = 25;
export function Ficha() {
  const route = resolveRoute(useLocation());
  const path = window.location.pathname;
  const content =
    path === '/app/mantenimiento/trabajos' ? (
      <MaintenanceWork />
    ) : path === '/app/mantenimiento/campanas' ? (
      <MaintenanceCampaigns />
    ) : route.view?.[0] === 'consumo-liquidos' ? (
      <FleetLiquids />
    ) : route.view?.[0] === 'componentes-criticos' ? (
      <FleetCritical />
    ) : route.view?.[0] === 'componentes' ? (
      <FleetParts />
    ) : (
      <FichaVehicles />
    );
  return <Suspense fallback={<Empty title="Cargando vista…" />}>{content}</Suspense>;
}
function FichaVehicles() {
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [operationalStatus, setOperationalStatus] = useViewState<string[]>('operationalStatus', []);
  const [offset, setOffset] = useViewState('offset', 0);
  const route = resolveRoute(useLocation());
  const selected = route.entity || null;
  const showList = route.params.get('lista') === '1';
  let preferredPadron = query.trim();
  if (!preferredPadron) {
    try {
      preferredPadron = sessionStorage.getItem('allin.ficha.last-padron') || '';
    } catch {
      /* optional storage */
    }
  }
  const initialVehicle = useQuery({
    queryKey: ['ficha', 'initial-vehicle', preferredPadron],
    enabled: !selected && !showList,
    queryFn: async ({ signal }) => {
      const requested = preferredPadron;
      if (requested) {
        const found = await appApi<FichaPanel>(
          `/ficha/padrones?${queryParams({ query: requested, limit: '1' })}`,
          { signal },
        );
        if (found.items[0]) return found.items[0].padron;
        if (query.trim()) return null;
      }
      const first = await appApi<FichaPanel>('/ficha/padrones?limit=1', { signal });
      return first.items[0]?.padron ?? null;
    },
  });
  useEffect(() => {
    if (!selected && !showList && initialVehicle.data) {
      navigate(
        `${route.base}/${encodeURIComponent(initialVehicle.data)}${window.location.search}`,
        false,
        true,
      );
    }
  }, [selected, showList, initialVehicle.data, route.base]);
  function setSelected(value: string | null) {
    if (route.area?.id === 'flota') {
      const params = new URLSearchParams(window.location.search);
      for (const key of [...params.keys()])
        if (key.startsWith('bus') || key === 'vehicleCalculation' || key === 'vehicleSection')
          params.delete(key);
      if (value) params.delete('lista');
      else params.set('lista', '1');
      navigate(`${route.base}${value ? '/' + encodeURIComponent(value) : ''}?${params}`, false);
      return;
    }
    navigate(
      value
        ? `${route.base}/${encodeURIComponent(value)}${window.location.search}`
        : `${route.base}?${queryParams({ ...Object.fromEntries(route.params), lista: '1' })}`,
    );
  }
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const panel = useQuery({
    enabled: !selected && showList,
    queryKey: ['ficha', 'vehicles', debouncedQuery, family, operationalStatus, offset],
    queryFn: ({ signal }) => {
      const params = queryParams({
        query: debouncedQuery,
        family,
        operational_status: operationalStatus,
        offset: String(offset),
        limit: String(pageSize),
      });
      return appApi<FichaPanel>(`/ficha/padrones?${params}`, { signal });
    },
    placeholderData: keepPreviousData,
  });
  if (selected) {
    if (route.area?.id === 'flota')
      return <FleetVehicle key={selected} padron={selected} onBack={() => setSelected(null)} />;
  }
  if (!showList) {
    if (initialVehicle.error)
      return <ErrorBox error={initialVehicle.error} retry={() => void initialVehicle.refetch()} />;
    if (initialVehicle.isPending || initialVehicle.data)
      return <Empty title="Abriendo ficha del vehículo…" />;
    return (
      <Empty title="No encontramos vehículos">
        <button className="text-button" onClick={() => setSelected(null)}>
          Ver lista de vehículos
        </button>
      </Empty>
    );
  }
  const data = panel.data;
  return (
    <section className="ficha-view" aria-label="Fichas de vehículos">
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
              onChange={(event) => {
                setQuery(event.target.value);
                setOffset(0);
              }}
            />
          </div>
        </label>
        <MultiSelectFilter
          label="Familia"
          ariaLabel="Familia de la ficha"
          emptyLabel="Todas las familias"
          options={(data?.families ?? []).map((value) => ({ value, label: value }))}
          selected={family}
          onChange={(values) => {
            setFamily(values);
            setOffset(0);
          }}
        />
        <MultiSelectFilter
          label="Estado operativo"
          ariaLabel="Estado operativo de la ficha"
          emptyLabel="Todos los estados"
          options={(data?.operational_statuses ?? []).map((value) => ({ value, label: value }))}
          selected={operationalStatus}
          onChange={(values) => {
            setOperationalStatus(values);
            setOffset(0);
          }}
        />
        <button
          className="text-button ficha-clear"
          onClick={() => {
            setQuery('');
            setDebouncedQuery('');
            setFamily([]);
            setOperationalStatus([]);
            setOffset(0);
          }}
        >
          Limpiar
        </button>
      </FilterToolbar>
      <div className="results-caption">
        <strong role="status">
          {panel.isPlaceholderData
            ? 'Actualizando selección…'
            : data
              ? `${number(data.total)} fichas`
              : 'Consultando fichas…'}
        </strong>
        <span>Selecciona un vehículo para consultar todos sus componentes relacionados</span>
      </div>
      {panel.error ? (
        <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
      ) : panel.isPending ? (
        <Empty title="Cargando fichas…" />
      ) : data && data.items.length === 0 ? (
        <Empty title="No encontramos vehículos">Prueba otro padrón o familia.</Empty>
      ) : (
        data && (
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
                  <tr
                    key={vehicle.padron}
                    className="clickable-row"
                    onClick={() => setSelected(vehicle.padron)}
                  >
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
                ))}
              </tbody>
            </table>
          </div>
        )
      )}
      <div className="pagination">
        <span>
          {data?.total
            ? `${offset + 1}–${Math.min(offset + pageSize, data.total)} de ${number(data.total)}`
            : '0 resultados'}
        </span>
        <div>
          <button
            className="button secondary"
            disabled={offset === 0 || panel.isPending || panel.isPlaceholderData}
            onClick={() => setOffset(Math.max(0, offset - pageSize))}
          >
            <ChevronLeft size={16} /> Anterior
          </button>
          <button
            className="button secondary"
            disabled={
              !data || offset + pageSize >= data.total || panel.isPending || panel.isPlaceholderData
            }
            onClick={() => setOffset(offset + pageSize)}
          >
            Siguiente <ChevronRight size={16} />
          </button>
        </div>
      </div>
    </section>
  );
}
