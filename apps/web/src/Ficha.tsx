import { VehicleModules, FichaAssetIcon } from './VehicleModules';
import { FilterToolbar } from './FilterToolbar';
import { navigate, resolveRoute, useLocation, useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams } from './queryFilters';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import {
  ArrowLeft,
  Boxes,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  CircleDot,
  Cog,
  Disc3,
  Droplets,
  Gauge,
  ListChecks,
  Search,
  RefreshCw,
  Wind,
  Wrench,
  Zap,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import {
  appApi,
  date,
  number,
  type FichaDetail,
  type FichaComponentDetail,
  type FichaComponentPanel,
  type FichaComponentVehicle,
  type FichaCriticalComparison,
  type FichaCriticalComponentItem,
  type FichaPanel,
  type VehicleSheetComponent,
} from './api';
import { Badge, Empty, ErrorBox, Modal } from './ui';

const pageSize = 25;
const stateLabel = (value: string) => (value === 'Proximo' ? 'Próximo' : value);
const attentionStates = new Set(['Vencido', 'Proximo', 'Revisar']);
const stateOrder = [
  'Vencido',
  'Proximo',
  'Revisar',
  'Vigente',
  'Sin registro',
  'Sin referencia',
  'Inoperativo',
];

function systemLabel(value: string) {
  const normalized = value || 'Sin sistema';
  return normalized.charAt(0).toLocaleUpperCase('es') + normalized.slice(1).toLocaleLowerCase('es');
}

function SteeringWheelIcon() {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="12" r="2" />
      <path d="M12 10V3M10.4 13.2l-5.7 4.1M13.6 13.2l5.7 4.1" />
    </svg>
  );
}

function PulleyBeltIcon() {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="7" cy="12" r="3" />
      <circle cx="17" cy="12" r="3" />
      <path d="M7 9h10M7 15h10" />
    </svg>
  );
}

function systemIcon(value: string) {
  const system = value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleUpperCase('es');
  if (system.includes('DIRECCION')) return <SteeringWheelIcon />;
  if (system.includes('MOTOR')) return <Cog size={22} />;
  if (system.includes('EMBRAGUE')) return <CircleDot size={22} />;
  if (system.includes('FRENO')) return <Disc3 size={22} />;
  if (system.includes('REFRIG') || system.includes('HIDR') || system.includes('ACEITE')) {
    return <Droplets size={22} />;
  }
  if (system.includes('ELECTR')) return <Zap size={22} />;
  if (system.includes('NEUM')) return <Wind size={22} />;
  if (system.includes('POLEA') || system.includes('FAJA')) return <PulleyBeltIcon />;
  return <Wrench size={22} />;
}

function componentProgressLabel(item: VehicleSheetComponent) {
  if (item.progress.distance_km != null && item.progress.frequency_km != null) {
    return `${number(item.progress.distance_km)} de ${number(item.progress.frequency_km)} km`;
  }
  if (!item.progress.evidence) return 'Sin último registro';
  if (item.progress.frequency_km == null) return 'Sin referencia de frecuencia';
  return item.progress.reason || 'Recorrido no calculable';
}

export function Ficha() {
  const route = resolveRoute(useLocation());
  return (
    <div className="ficha-workspace">
      {route.view?.[0] === 'componentes-criticos' ? (
        <FichaCriticalComponents onBack={() => navigate('/app/ficha/componentes')} />
      ) : route.view?.[0] === 'componentes' ? (
        <FichaComponents />
      ) : (
        <FichaVehicles />
      )}
    </div>
  );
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
    refetchInterval: 10_000,
  });
  if (selected) {
    return <FichaVehicle padron={selected} onBack={() => setSelected(null)} />;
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

function FichaComponents() {
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [offset, setOffset] = useViewState('offset', 0);
  const route = resolveRoute(useLocation());
  const selected = window.location.pathname.endsWith('/detalle')
    ? {
        component: route.params.get('entity_component') || '',
        system: route.params.get('entity_system') || '',
      }
    : null;
  function setSelected(value: { component: string; system: string } | null) {
    if (!value) {
      navigate(route.base);
      return;
    }
    const params = new URLSearchParams(window.location.search);
    params.set('entity_component', value.component);
    params.set('entity_system', value.system);
    navigate(`${route.base}/detalle?${params}`, false);
  }
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const panel = useQuery({
    queryKey: ['ficha', 'components', debouncedQuery, system, offset],
    queryFn: ({ signal }) => {
      const params = queryParams({
        query: debouncedQuery,
        system,
        offset: String(offset),
        limit: String(pageSize),
      });
      return appApi<FichaComponentPanel>(`/ficha/componentes?${params}`, { signal });
    },
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
  });
  if (selected) {
    return (
      <FichaComponent
        component={selected.component}
        system={selected.system}
        onBack={() => setSelected(null)}
      />
    );
  }
  const data = panel.data;
  return (
    <section className="ficha-view ficha-by-component" aria-label="Fichas por componente">
      <div className="ficha-component-intro">
        <span className="ficha-vehicle-icon">
          <Boxes size={24} />
        </span>
        <div>
          <h2>Estado de un componente en toda la flota</h2>
          <p>Elige un componente para ver sus padrones, frecuencias y últimos registros.</p>
        </div>
      </div>
      <FilterToolbar className="ficha-filters ficha-component-list-filters">
        <label className="ficha-search">
          Buscar componente
          <div className="input-icon">
            <Search size={17} />
            <input
              aria-label="Buscar ficha por componente"
              placeholder="Nombre del componente…"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setOffset(0);
              }}
            />
          </div>
        </label>
        <MultiSelectFilter
          label="Sistema"
          ariaLabel="Sistema de la ficha por componente"
          emptyLabel="Todos los sistemas"
          options={(data?.systems ?? []).map((value) => ({ value, label: value }))}
          selected={system}
          onChange={(values) => {
            setSystem(values);
            setOffset(0);
          }}
        />
        <button
          className="text-button ficha-clear"
          onClick={() => {
            setQuery('');
            setDebouncedQuery('');
            setSystem([]);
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
              ? `${number(data.total)} componentes`
              : 'Consultando componentes…'}
        </strong>
        <span>Cada ficha reúne el mismo componente controlado en todos los padrones</span>
      </div>
      {panel.error ? (
        <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
      ) : panel.isPending ? (
        <Empty title="Cargando componentes…" />
      ) : data && data.items.length === 0 ? (
        <Empty title="No encontramos componentes">Prueba otro nombre o sistema.</Empty>
      ) : (
        data && (
          <div className="ficha-component-catalog" aria-label="Componentes de la flota">
            {data.items.map((item) => {
              const frequenciesMatch = item.frequency_min_km === item.frequency_max_km;
              return (
                <button
                  type="button"
                  className="ficha-component-card"
                  key={`${item.component}-${item.system}`}
                  onClick={() => setSelected({ component: item.component, system: item.system })}
                >
                  <span className="ficha-system-icon">{systemIcon(item.system)}</span>
                  <span className="ficha-component-card-title">
                    <strong>{item.component}</strong>
                    <small>{systemLabel(item.system)}</small>
                  </span>
                  <span className="ficha-component-card-metric">
                    <strong>{number(item.vehicle_count)}</strong>
                    <small>padrones</small>
                  </span>
                  <span className="ficha-component-card-metric attention">
                    <strong>{number(item.attention_count)}</strong>
                    <small>por atender</small>
                  </span>
                  <span className="ficha-component-card-frequency">
                    <small>Frecuencia del plan</small>
                    <strong>
                      {item.frequency_min_km == null
                        ? 'Sin referencia'
                        : frequenciesMatch
                          ? `${number(item.frequency_min_km)} km`
                          : `${number(item.frequency_min_km)}–${number(item.frequency_max_km)} km`}
                    </strong>
                  </span>
                  <span className="ficha-system-counts" aria-label="Estados del componente">
                    {Object.entries(item.state_counts).map(([value, count]) => (
                      <span
                        key={value}
                        className={`state-${value.toLowerCase().replace(/\s/g, '-')}`}
                      >
                        {stateLabel(value)} <strong>{number(count)}</strong>
                      </span>
                    ))}
                  </span>
                  <ChevronRight size={19} />
                </button>
              );
            })}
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

type CriticalSelection = { component: string; system: string };

const criticalSelectionKey = (value: CriticalSelection) =>
  JSON.stringify([value.component, value.system]);

function FichaCriticalComponents({ onBack }: { onBack: () => void }) {
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [selected, setSelected] = useViewState<CriticalSelection[]>('critical', []);
  const [states, setStates] = useViewState('states', ['vencido']);
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [operationalStatus, setOperationalStatus] = useViewState<string[]>('operationalStatus', []);
  const [sort, setSort] = useViewState('sort', 'priority');
  const [offset, setOffset] = useViewState('offset', 0);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [selectedDetail, setSelectedDetail] = useState<{
    padron: string;
    item: FichaCriticalComponentItem;
  } | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 250);
    return () => clearTimeout(timer);
  }, [query]);

  const catalog = useQuery({
    queryKey: ['ficha', 'critical-component-catalog', debouncedQuery, system],
    queryFn: ({ signal }) => {
      const params = queryParams({
        query: debouncedQuery,
        system,
        offset: '0',
        limit: '100',
      });
      return appApi<FichaComponentPanel>(`/ficha/componentes?${params}`, { signal });
    },
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
  });

  const comparison = useQuery({
    queryKey: [
      'ficha',
      'critical-component-comparison',
      selected,
      states,
      family,
      operationalStatus,
      sort,
      offset,
    ],
    queryFn: ({ signal }) => {
      const params = queryParams({
        family,
        operational_status: operationalStatus,
        sort,
        offset: String(offset),
        limit: String(pageSize),
      });
      selected.forEach((item) => {
        params.append('component', item.component);
        params.append('system', item.system);
      });
      states.forEach((value) => params.append('states', value));
      return appApi<FichaCriticalComparison>(`/ficha/componentes/comparacion?${params}`, {
        signal,
      });
    },
    enabled: selected.length > 0 && states.length > 0,
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
  });

  const selectedKeys = useMemo(() => new Set(selected.map(criticalSelectionKey)), [selected]);
  const toggleSelection = (item: CriticalSelection) => {
    const key = criticalSelectionKey(item);
    setSelected((current) => {
      if (current.some((value) => criticalSelectionKey(value) === key)) {
        return current.filter((value) => criticalSelectionKey(value) !== key);
      }
      return current.length < 20 ? [...current, item] : current;
    });
    setOffset(0);
    setExpanded(new Set());
  };
  const toggleState = (value: string) => {
    setStates((current) => {
      if (current.includes(value)) {
        return current.length === 1 ? current : current.filter((item) => item !== value);
      }
      return [...current, value];
    });
    setOffset(0);
  };
  const toggleVehicle = (padron: string) => {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(padron)) next.delete(padron);
      else next.add(padron);
      return next;
    });
  };
  const data = comparison.data;

  return (
    <section
      className="ficha-detail-page ficha-critical-page"
      aria-label="Comparar componentes críticos"
    >
      <button className="text-button ficha-back" onClick={onBack}>
        <ArrowLeft size={16} /> Volver a fichas por componente
      </button>
      <div className="ficha-critical-heading">
        <span className="ficha-vehicle-icon">
          <ListChecks size={24} />
        </span>
        <div>
          <span>COMPARACIÓN DE FLOTA</span>
          <h2>Componentes críticos</h2>
          <p>Selecciona componentes y encuentra los padrones con mayor desfase.</p>
        </div>
      </div>

      <section className="ficha-critical-picker" aria-labelledby="critical-picker-title">
        <div className="section-heading ficha-critical-section-heading">
          <div>
            <h3 id="critical-picker-title">1. Elige los componentes</h3>
            <p>Puedes combinar componentes de sistemas distintos.</p>
          </div>
          <strong>{number(selected.length)} seleccionados</strong>
        </div>
        {selected.length > 0 && (
          <div className="ficha-critical-selected" aria-label="Componentes seleccionados">
            {selected.map((item) => (
              <button
                type="button"
                key={criticalSelectionKey(item)}
                onClick={() => toggleSelection(item)}
                aria-label={`Quitar ${item.component}`}
              >
                <span>{item.component}</span>
                <small>{systemLabel(item.system)}</small>
                <span aria-hidden="true">×</span>
              </button>
            ))}
          </div>
        )}
        <FilterToolbar className="ficha-critical-search">
          <label className="ficha-search">
            Buscar componente
            <div className="input-icon">
              <Search size={17} />
              <input
                aria-label="Buscar componente crítico"
                placeholder="Nombre del componente…"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
          </label>
          <MultiSelectFilter
            label="Sistema"
            ariaLabel="Sistema de componentes críticos"
            emptyLabel="Todos los sistemas"
            options={(catalog.data?.systems ?? []).map((value) => ({ value: value, label: value }))}
            selected={system}
            onChange={(values) => {
              setSystem(values);
            }}
          />
          <button
            className="text-button ficha-clear"
            onClick={() => {
              setQuery('');
              setDebouncedQuery('');
              setSystem([]);
            }}
          >
            Limpiar búsqueda
          </button>
        </FilterToolbar>
        {catalog.error ? (
          <ErrorBox error={catalog.error} retry={() => void catalog.refetch()} />
        ) : catalog.isPending ? (
          <Empty title="Cargando componentes…" />
        ) : (
          <div className="ficha-critical-options" aria-label="Elegir componentes críticos">
            {catalog.data?.items.map((item) => {
              const value = { component: item.component, system: item.system };
              const checked = selectedKeys.has(criticalSelectionKey(value));
              return (
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={checked}
                  className={checked ? 'selected' : ''}
                  key={criticalSelectionKey(value)}
                  onClick={() => toggleSelection(value)}
                >
                  <span className="ficha-critical-check">{checked && <Check size={15} />}</span>
                  <span>
                    <strong>{item.component}</strong>
                    <small>{systemLabel(item.system)}</small>
                  </span>
                  <span>
                    <strong>{number(item.state_counts.Vencido || 0)}</strong>
                    <small>vencidos</small>
                  </span>
                </button>
              );
            })}
          </div>
        )}
        {selected.length === 20 && (
          <p className="ficha-critical-limit">Ya seleccionaste el máximo de 20 componentes.</p>
        )}
      </section>

      <section className="ficha-critical-results" aria-labelledby="critical-results-title">
        <div className="section-heading ficha-critical-section-heading">
          <div>
            <h3 id="critical-results-title">2. Padrones con mayor desfase</h3>
            <p>Se incluye el padrón cuando al menos un componente cumple la situación marcada.</p>
          </div>
          {selected.length > 0 && data && <strong>{number(data.total)} padrones</strong>}
        </div>
        {selected.length === 0 ? (
          <Empty title="Selecciona al menos un componente">
            El ranking aparecerá aquí y no modificará ningún registro.
          </Empty>
        ) : (
          <>
            <FilterToolbar className="ficha-critical-filters">
              <fieldset>
                <legend>Situación a incluir</legend>
                <div>
                  {(
                    data?.state_options || [
                      { value: 'vencido', label: 'Vencido' },
                      { value: 'proximo', label: 'Próximo' },
                      { value: 'revisar', label: 'Revisar' },
                    ]
                  ).map((option) => (
                    <label key={option.value}>
                      <input
                        type="checkbox"
                        checked={states.includes(option.value)}
                        onChange={() => toggleState(option.value)}
                      />
                      {option.label}
                    </label>
                  ))}
                </div>
              </fieldset>
              <MultiSelectFilter
                label="Familia"
                ariaLabel="Familia de la comparación"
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
                ariaLabel="Estado operativo de la comparación"
                emptyLabel="Todos los estados"
                options={(data?.operational_statuses ?? []).map((value) => ({
                  value,
                  label: value,
                }))}
                selected={operationalStatus}
                onChange={(values) => {
                  setOperationalStatus(values);
                  setOffset(0);
                }}
              />
              <label>
                Ordenar por
                <select
                  aria-label="Orden de la comparación"
                  value={sort}
                  onChange={(event) => {
                    setSort(event.target.value);
                    setOffset(0);
                  }}
                >
                  {(
                    data?.sort_options || [{ value: 'priority', label: 'Más componentes vencidos' }]
                  ).map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="text-button ficha-clear"
                onClick={() => {
                  setStates(['vencido']);
                  setFamily([]);
                  setOperationalStatus([]);
                  setSort('priority');
                  setOffset(0);
                }}
              >
                Limpiar filtros
              </button>
            </FilterToolbar>
            {comparison.error ? (
              <ErrorBox error={comparison.error} retry={() => void comparison.refetch()} />
            ) : comparison.isPending ? (
              <Empty title="Comparando componentes…" />
            ) : data?.items.length === 0 ? (
              <Empty title="No hay padrones con esta combinación">
                Prueba incluir Próximo o Revisar, o cambia los componentes seleccionados.
              </Empty>
            ) : (
              <div className="ficha-critical-ranking" aria-label="Ranking de padrones">
                {data?.items.map((vehicle, index) => {
                  const isExpanded = expanded.has(vehicle.padron);
                  return (
                    <article key={vehicle.padron} className={isExpanded ? 'expanded' : ''}>
                      <button
                        type="button"
                        className="ficha-critical-vehicle-summary"
                        aria-expanded={isExpanded}
                        onClick={() => toggleVehicle(vehicle.padron)}
                      >
                        <span className="ficha-critical-position">{offset + index + 1}</span>
                        <span className="ficha-critical-vehicle-name">
                          <strong>Padrón {vehicle.padron}</strong>
                          <small>
                            {vehicle.plate || 'Sin placa'} · {vehicle.family || 'Sin familia'}
                          </small>
                        </span>
                        <span className="ficha-critical-main-metric">
                          <strong>{number(vehicle.overdue_count)}</strong>
                          <small>componentes vencidos</small>
                        </span>
                        <span className="ficha-critical-metric">
                          <strong>
                            {vehicle.worst_excess_percent == null
                              ? '—'
                              : `+${number(vehicle.worst_excess_percent)} %`}
                          </strong>
                          <small>mayor desfase</small>
                        </span>
                        <span className="ficha-critical-metric">
                          <strong>
                            {vehicle.worst_overdue_km == null
                              ? '—'
                              : `${number(vehicle.worst_overdue_km)} km`}
                          </strong>
                          <small>mayor exceso</small>
                        </span>
                        <span className="ficha-critical-related">
                          {vehicle.matched_count} de {data.selection_count} relacionados
                        </span>
                        {isExpanded ? <ChevronUp size={19} /> : <ChevronDown size={19} />}
                      </button>
                      {isExpanded && (
                        <div className="ficha-critical-component-list">
                          {vehicle.components.map((item) => (
                            <button
                              type="button"
                              key={criticalSelectionKey(item)}
                              onClick={() => setSelectedDetail({ padron: vehicle.padron, item })}
                            >
                              <span>
                                <strong>{item.component}</strong>
                                <small>{systemLabel(item.system)}</small>
                              </span>
                              <Badge>{stateLabel(item.state)}</Badge>
                              <span>
                                <strong>
                                  {item.progress.percent == null
                                    ? 'Sin cálculo'
                                    : `${number(item.progress.percent)} %`}
                                </strong>
                                <small>recorrido / plan</small>
                              </span>
                              <span>
                                <strong>
                                  {item.overdue_km == null || item.overdue_km === 0
                                    ? '—'
                                    : `${number(item.overdue_km)} km`}
                                </strong>
                                <small>exceso</small>
                              </span>
                              <ChevronRight size={17} />
                            </button>
                          ))}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
            {data && data.total > 0 && (
              <div className="pagination">
                <span>
                  {offset + 1}–{Math.min(offset + pageSize, data.total)} de {number(data.total)}
                </span>
                <div>
                  <button
                    className="button secondary"
                    disabled={offset === 0 || comparison.isPlaceholderData}
                    onClick={() => setOffset(Math.max(0, offset - pageSize))}
                  >
                    <ChevronLeft size={16} /> Anterior
                  </button>
                  <button
                    className="button secondary"
                    disabled={offset + pageSize >= data.total || comparison.isPlaceholderData}
                    onClick={() => setOffset(offset + pageSize)}
                  >
                    Siguiente <ChevronRight size={16} />
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </section>
      {selectedDetail && (
        <ComponentSheetDetail
          padron={selectedDetail.padron}
          item={selectedDetail.item}
          onClose={() => setSelectedDetail(null)}
        />
      )}
    </section>
  );
}

function FichaComponent({
  component,
  system,
  onBack,
}: {
  component: string;
  system: string;
  onBack: () => void;
}) {
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [state, setState] = useViewState<string[]>('state', []);
  const [offset, setOffset] = useViewState('offset', 0);
  const [selectedVehicle, setSelectedVehicle] = useState<FichaComponentVehicle | null>(null);
  const detail = useQuery({
    queryKey: ['ficha', 'component', component, system, family, state, offset],
    queryFn: ({ signal }) => {
      const params = queryParams({
        component,
        system,
        family,
        state,
        offset: String(offset),
        limit: String(pageSize),
      });
      return appApi<FichaComponentDetail>(`/ficha/componentes/detalle?${params}`, { signal });
    },
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
  });
  const data = detail.data;
  const selectedSheetItem: VehicleSheetComponent | null = selectedVehicle
    ? {
        component: data?.component || component,
        system: data?.system || system,
        state: selectedVehicle.state,
        planned: selectedVehicle.planned,
        catalog_codes: selectedVehicle.catalog_codes,
        plan_codes: selectedVehicle.plan_codes,
        last_codes: selectedVehicle.last_codes,
        progress: selectedVehicle.progress,
      }
    : null;
  return (
    <section
      className="ficha-detail-page ficha-component-page"
      aria-label={`Ficha de ${component}`}
    >
      <button className="text-button ficha-back" onClick={onBack}>
        <ArrowLeft size={16} /> Volver a componentes
      </button>
      <div className="context-actions">
        <button
          className="text-button"
          onClick={() =>
            navigate(
              `/app/analisis/por-componente?${new URLSearchParams({ component, system })}`,
              false,
            )
          }
        >
          Consultar salidas
        </button>
        <button
          className="text-button"
          onClick={() =>
            navigate(
              `/app/componentes/controlados?${new URLSearchParams({ edit_component: component })}`,
              false,
            )
          }
        >
          Gestionar componente
        </button>
      </div>
      {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
      {detail.isPending && <Empty title="Cargando ficha del componente…" />}
      {data && (
        <>
          <div className="ficha-vehicle-heading ficha-component-heading">
            <div className="ficha-vehicle-icon">{systemIcon(data.system)}</div>
            <div>
              <span>FICHA DEL COMPONENTE</span>
              <h2>{data.component}</h2>
              <p>{systemLabel(data.system)}</p>
            </div>
            <div className="ficha-heading-status">
              <strong>{number(data.vehicle_count)} padrones</strong>
              <span>Datos al {date(data.items[0]?.cutoff_date)}</span>
            </div>
          </div>
          <div className="ficha-component-summary">
            <div>
              <span>Padrones relacionados</span>
              <strong>{number(data.vehicle_count)}</strong>
            </div>
            <div className={data.attention_count ? 'attention' : ''}>
              <span>Requieren atención</span>
              <strong>{number(data.attention_count)}</strong>
            </div>
            {Object.entries(data.state_counts).map(([value, count]) => (
              <button
                type="button"
                key={value}
                className={state.includes(value) ? 'selected' : ''}
                onClick={() => {
                  setState((current) =>
                    current.includes(value)
                      ? current.filter((item) => item !== value)
                      : [...current, value],
                  );
                  setOffset(0);
                }}
              >
                <span>{stateLabel(value)}</span>
                <strong>{number(count)}</strong>
              </button>
            ))}
          </div>
          <FilterToolbar className="ficha-component-detail-filters">
            <MultiSelectFilter
              label="Familia"
              ariaLabel="Familia de la ficha del componente"
              emptyLabel="Todas las familias"
              options={(data.families ?? []).map((value) => ({ value, label: value }))}
              selected={family}
              onChange={(values) => {
                setFamily(values);
                setOffset(0);
              }}
            />
            <MultiSelectFilter
              label="Estado"
              ariaLabel="Estado de la ficha del componente"
              emptyLabel="Todos los estados"
              options={(Object.keys(data.state_counts) ?? []).map((value) => ({
                value,
                label: stateLabel(value),
              }))}
              selected={state}
              onChange={(values) => {
                setState(values);
                setOffset(0);
              }}
            />
            <button
              className="text-button ficha-clear"
              onClick={() => {
                setFamily([]);
                setState([]);
                setOffset(0);
              }}
            >
              Limpiar
            </button>
            <span className="ficha-component-visible" role="status">
              {number(data.total)} padrones visibles
            </span>
          </FilterToolbar>
          {data.items.length === 0 ? (
            <Empty title="No hay padrones con esos filtros" />
          ) : (
            <div className="ficha-component-vehicles" aria-label="Padrones del componente">
              {data.items.map((item) => (
                <button
                  type="button"
                  className="ficha-component-vehicle-card"
                  key={item.padron}
                  onClick={() => setSelectedVehicle(item)}
                >
                  <span className="ficha-component-vehicle-title">
                    <strong>Padrón {item.padron}</strong>
                    <small>
                      {item.plate || 'Sin placa'} · {item.family || 'Sin familia'}
                    </small>
                  </span>
                  <Badge>{stateLabel(item.state)}</Badge>
                  <span className="ficha-component-vehicle-progress">
                    <span>{componentProgressLabel({ component, system, ...item })}</span>
                    {item.progress.percent != null && (
                      <span
                        className={`ficha-mini-progress state-${item.state.toLowerCase().replace(/\s/g, '-')}`}
                      >
                        <i style={{ width: `${item.progress.bar_percent ?? 0}%` }} />
                      </span>
                    )}
                  </span>
                  <span className="ficha-component-vehicle-record">
                    <small>Último registro</small>
                    <strong>{date(item.progress.evidence?.date)}</strong>
                    <span>{item.progress.evidence?.work_order || 'Sin OT'}</span>
                  </span>
                  <span className="ficha-component-vehicle-km">
                    <small>Km actual</small>
                    <strong>{number(item.current_odometer_km)} km</strong>
                  </span>
                  <ChevronRight size={19} />
                </button>
              ))}
            </div>
          )}
          <div className="pagination">
            <span>
              {data.total
                ? `${offset + 1}–${Math.min(offset + pageSize, data.total)} de ${number(data.total)}`
                : '0 resultados'}
            </span>
            <div>
              <button
                className="button secondary"
                disabled={offset === 0 || detail.isPlaceholderData}
                onClick={() => setOffset(Math.max(0, offset - pageSize))}
              >
                <ChevronLeft size={16} /> Anterior
              </button>
              <button
                className="button secondary"
                disabled={offset + pageSize >= data.total || detail.isPlaceholderData}
                onClick={() => setOffset(offset + pageSize)}
              >
                Siguiente <ChevronRight size={16} />
              </button>
            </div>
          </div>
        </>
      )}
      {selectedVehicle && selectedSheetItem && (
        <ComponentSheetDetail
          padron={selectedVehicle.padron}
          item={selectedSheetItem}
          onClose={() => setSelectedVehicle(null)}
        />
      )}
    </section>
  );
}

function FichaVehicle({ padron, onBack }: { padron: string; onBack: () => void }) {
  const [nextPadron, setNextPadron] = useState(padron);
  useEffect(() => setNextPadron(padron), [padron]);
  const detail = useQuery({
    queryKey: ['ficha', 'vehicle', padron],
    queryFn: ({ signal }) =>
      appApi<FichaDetail>(`/ficha/padrones/${encodeURIComponent(padron)}`, { signal }),
    refetchInterval: 10_000,
  });
  const [componentQuery, setComponentQuery] = useViewState('componentQuery', '');
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [state, setState] = useViewState<string[]>('state', []);
  const [selectedComponent, setSelectedComponent] = useState<VehicleSheetComponent | null>(null);
  const data = detail.data;
  useEffect(() => {
    if (data) {
      try {
        sessionStorage.setItem('allin.ficha.last-padron', data.vehicle.padron);
      } catch {
        /* optional storage */
      }
    }
  }, [data]);
  const sheet = data?.component_sheet;
  const systems = useMemo(
    () =>
      [...new Set((sheet?.components ?? []).map((item) => item.system || 'Sin sistema'))].sort(),
    [sheet],
  );
  const states = useMemo(() => Object.keys(sheet?.state_counts ?? {}), [sheet]);
  const components = useMemo(() => {
    const needle = componentQuery.trim().toLocaleUpperCase('es');
    return (sheet?.components ?? []).filter(
      (item) =>
        (!needle ||
          `${item.component} ${item.system} ${item.catalog_codes.join(' ')}`
            .toLocaleUpperCase('es')
            .includes(needle)) &&
        (!system.length || system.includes(item.system || 'Sin sistema')) &&
        (!state.length || state.includes(item.state)),
    );
  }, [componentQuery, sheet, state, system]);
  const componentGroups = useMemo(() => {
    const groups = new Map<string, VehicleSheetComponent[]>();
    for (const item of components) {
      const key = item.system || 'Sin sistema';
      groups.set(key, [...(groups.get(key) ?? []), item]);
    }
    return [...groups.entries()]
      .map(([name, items]) => ({
        name,
        items,
        attentionCount: items.filter((item) => attentionStates.has(item.state)).length,
        counts: stateOrder
          .map((value) => ({
            value,
            count: items.filter((item) => item.state.includes(value)).length,
          }))
          .filter((entry) => entry.count > 0),
      }))
      .sort(
        (left, right) =>
          right.attentionCount - left.attentionCount || left.name.localeCompare(right.name, 'es'),
      );
  }, [components]);
  const filtersActive = Boolean(componentQuery.trim() || system.length || state.length);

  return (
    <section className="ficha-detail-page" aria-label={`Ficha del padrón ${padron}`}>
      <div className="ficha-bus-toolbar">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (nextPadron.trim())
              navigate(`/app/ficha/vehiculos/${encodeURIComponent(nextPadron.trim())}`, false);
          }}
        >
          <label htmlFor="ficha-padron-selector">Padrón</label>
          <input
            id="ficha-padron-selector"
            value={nextPadron}
            onChange={(event) => setNextPadron(event.target.value)}
            placeholder="Padrón exacto…"
          />
          <button className="button secondary" type="submit">
            Abrir ficha
          </button>
        </form>
        <button className="text-button" onClick={onBack}>
          <ArrowLeft size={16} /> Ver lista de vehículos
        </button>
        <button
          className="button secondary"
          onClick={() => void detail.refetch()}
          aria-label="Actualizar vista"
        >
          <RefreshCw size={17} /> Actualizar
        </button>
      </div>
      {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
      {detail.isPending && <Empty title="Cargando ficha…" />}
      {data && (
        <>
          <div className="ficha-modular-summary">
            <img
              className="ficha-bus-art"
              src="/assets/ficha-modular/bus-urbano.png"
              alt=""
              width={1536}
              height={1024}
            />
            <div className="ficha-modular-identity">
              <h1>Padrón {data.vehicle.padron}</h1>
              <p>
                {data.vehicle.plate || 'Sin placa'} · {data.vehicle.family || 'Sin familia'}
              </p>
              <p>
                {[data.vehicle.brand, data.vehicle.manufacture_year, data.vehicle.fuel]
                  .filter(Boolean)
                  .join(' · ') || 'Sin datos adicionales'}
              </p>
              <div>
                <Badge>{data.vehicle.operational_status}</Badge>
                <Badge>{data.vehicle.preventive_state}</Badge>
              </div>
            </div>
            <div className="ficha-modular-metrics">
              <div>
                <span>
                  <FichaAssetIcon name="kilometraje" /> Kilometraje acumulado
                </span>
                <strong>
                  {number(sheet?.current_odometer_km)} <small>km</small>
                </strong>
                <small>Lectura: {date(sheet?.last_reading_date)}</small>
              </div>
              <div>
                <span>
                  <FichaAssetIcon name="mantenimiento" /> Próximo mantenimiento
                </span>
                <strong>{data.vehicle.next_maintenance_type || '—'}</strong>
                <small>{number(data.vehicle.remaining_km)} km restantes</small>
              </div>
              <div>
                <span>
                  <FichaAssetIcon name="evidencia" /> Componentes relacionados
                </span>
                <strong>{number(sheet?.components.length)}</strong>
                <small>Plan familiar o movimiento registrado</small>
              </div>
              <div className="ficha-modular-attention">
                <span>
                  <FichaAssetIcon name="atencion" /> Por atender
                </span>
                <strong>{number(data.vehicle.component_attention_count)}</strong>
                <small>Vencidos, próximos o por revisar</small>
              </div>
              <div>
                <span>
                  <FichaAssetIcon name="fecha" /> Datos al
                </span>
                <strong className="ficha-cutoff">{date(sheet?.cutoff_date)}</strong>
              </div>
            </div>
          </div>
          {!sheet ? (
            <Empty title="La ficha todavía no está calculada">
              Actualiza la información para publicar esta primera ficha del vehículo.
            </Empty>
          ) : (
            <VehicleModules
              groups={componentGroups}
              components={components}
              filtersActive={filtersActive}
              onSelect={setSelectedComponent}
              progressLabel={componentProgressLabel}
              controls={
                <>
                  <div
                    className="ficha-state-counters"
                    aria-label="Resumen de estados de componentes"
                  >
                    {Object.entries(sheet.state_counts).map(([value, count]) => (
                      <button
                        key={value}
                        className={state.includes(value) ? 'selected' : ''}
                        onClick={() =>
                          setState((current) =>
                            current.includes(value)
                              ? current.filter((item) => item !== value)
                              : [...current, value],
                          )
                        }
                      >
                        <span>{stateLabel(value)}</span>
                        <strong>{number(count)}</strong>
                      </button>
                    ))}
                  </div>
                  <FilterToolbar className="ficha-component-filters">
                    <label>
                      Buscar componente
                      <div className="input-icon">
                        <Search size={17} />
                        <input
                          aria-label="Buscar componente en la ficha"
                          value={componentQuery}
                          onChange={(event) => setComponentQuery(event.target.value)}
                          placeholder="Nombre o código…"
                        />
                      </div>
                    </label>
                    <MultiSelectFilter
                      label="Sistema"
                      ariaLabel="Sistema de componentes"
                      emptyLabel="Todos los sistemas"
                      options={(systems ?? []).map((value) => ({ value: value, label: value }))}
                      selected={system}
                      onChange={(values) => {
                        setSystem(values);
                      }}
                    />
                    <MultiSelectFilter
                      label="Estado"
                      ariaLabel="Estado de componentes"
                      emptyLabel="Todos los estados"
                      options={(states ?? []).map((value) => ({
                        value: value,
                        label: stateLabel(value),
                      }))}
                      selected={state}
                      onChange={(values) => {
                        setState(values);
                      }}
                    />
                    <button
                      className="text-button ficha-clear"
                      onClick={() => {
                        setComponentQuery('');
                        setSystem([]);
                        setState([]);
                      }}
                    >
                      Limpiar
                    </button>
                  </FilterToolbar>
                </>
              }
            />
          )}
        </>
      )}
      {selectedComponent && (
        <ComponentSheetDetail
          padron={padron}
          item={selectedComponent}
          onClose={() => setSelectedComponent(null)}
        />
      )}
    </section>
  );
}

function ComponentSheetDetail({
  padron,
  item,
  onClose,
}: {
  padron: string;
  item: VehicleSheetComponent;
  onClose: () => void;
}) {
  const evidence = item.progress.evidence;
  return (
    <Modal
      open
      title={item.component}
      description={`Padrón ${padron} · ${item.system || 'Sin sistema'}`}
      onClose={onClose}
      layer={1}
    >
      <div className="ficha-component-detail">
        <div className="detail-status">
          <Badge>{stateLabel(item.state)}</Badge>
          <span className="muted">
            {item.planned ? 'Incluido en el plan de la familia' : 'Movimiento registrado'}
          </span>
        </div>
        <div className="detail-metrics ficha-component-metrics">
          <div>
            <span>Km recorridos</span>
            <strong>
              {number(item.progress.distance_km)} <small>km</small>
            </strong>
          </div>
          <div>
            <span>Frecuencia</span>
            <strong>
              {number(item.progress.frequency_km)} <small>km</small>
            </strong>
          </div>
          <div>
            <span>{item.progress.over_plan ? 'Exceso' : 'Km restantes'}</span>
            <strong>
              {number(
                item.progress.remaining_km == null ? null : Math.abs(item.progress.remaining_km),
              )}{' '}
              <small>km</small>
            </strong>
          </div>
        </div>
        {item.progress.percent != null && (
          <div className="ficha-progress">
            <span>
              <Gauge size={16} /> Recorrido respecto de la referencia
            </span>
            <strong>{number(item.progress.percent)} %</strong>
            <div>
              <i style={{ width: `${item.progress.bar_percent ?? 0}%` }} />
            </div>
          </div>
        )}
        <dl className="facts">
          <div>
            <dt>Fecha del último registro</dt>
            <dd>{date(evidence?.date)}</dd>
          </div>
          <div>
            <dt>Orden de trabajo</dt>
            <dd>{evidence?.work_order || '—'}</dd>
          </div>
          <div>
            <dt>Kilometraje al registro</dt>
            <dd>{number(evidence?.odometer_km)} km</dd>
          </div>
          <div>
            <dt>Código registrado</dt>
            <dd>{evidence?.codes.join(', ') || '—'}</dd>
          </div>
          <div>
            <dt>Condición</dt>
            <dd>{evidence?.condition || '—'}</dd>
          </div>
          <div>
            <dt>Frecuencia usada</dt>
            <dd>{item.progress.frequency_source || '—'}</dd>
          </div>
        </dl>
        {item.progress.reason && (
          <div className="notice">
            <strong>Requiere revisión</strong>
            <p>{item.progress.reason}</p>
          </div>
        )}
        {evidence?.kind === 'erp_evidence' && (
          <p className="ficha-evidence-note">
            Este registro procede de una salida ERP. Es evidencia del movimiento, no una
            verificación física de la pieza instalada.
          </p>
        )}
      </div>
    </Modal>
  );
}
