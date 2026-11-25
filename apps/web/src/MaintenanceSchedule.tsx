import { kilometers } from './distanceFormat';
import { useEffect, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useQueryClient } from '@tanstack/react-query';
import {
  BusFront,
  CalendarClock,
  ChevronRight,
  Package,
  Plus,
  RefreshCw,
  Search,
} from 'lucide-react';
import { api, date, number, type Panel } from './api';
import { updateDetailQuery, useViewState } from './navigation';
import { requestNavigation } from './navigationBlocker';
import { MultiSelectFilter } from './MultiSelectFilter';
import { FilterToolbar } from './FilterToolbar';
import { Badge, Empty, ErrorBox } from './ui';
import { searchHint } from './textSearch';
import { usePublicationState } from './publicationState';
import { scheduleDemandKey } from './scheduleDemandQuery';
import './styles/maintenance-schedule.css';

const attention = ['vencido', 'proximo', 'revisar'];
const pageSize = 25;
export function MaintenanceSchedule({
  preview,
  onSelect,
  onRegister,
  children,
}: {
  preview: boolean;
  onSelect: (padron: string, calculation: string) => void;
  onRegister: () => void;
  children?: ReactNode;
}) {
  const queryClient = useQueryClient();
  const publication = usePublicationState();
  const [calculation, setCalculation] = useViewState<string | null>('scheduleCalculation', null);
  const [scheduleTab, setScheduleTab] = useViewState<'buses' | 'demand'>(
    'scheduleTab',
    preview ? 'demand' : 'buses',
  );
  const [query, setQuery] = useViewState('query', '');
  const [search, setSearch] = useState(query);
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [states, setStates] = useViewState<string[]>('states', preview ? [] : attention);
  const [exactState] = useViewState('state', '');
  const [nextMps, setNextMps] = useViewState<string[]>('nextMps', []);
  const [sort, setSort] = useViewState('sort', 'priority');
  const [offset, setOffset] = useViewState('scheduleOffset', 0);
  const [periodValue, setPeriodDays] = useViewState('schedulePeriod', 0);
  const periodDays = [30, 60, 90].includes(periodValue) ? periodValue : null;
  const fresh = publication.data?.publications.preventive_status?.calculation_id;
  const resolvedCalculation = calculation || fresh;
  const unavailable = !resolvedCalculation && !publication.isPending;
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const panel = useQuery({
    queryKey: [
      'maintenance-schedule',
      resolvedCalculation,
      search,
      family,
      states,
      exactState,
      nextMps,
      sort,
      offset,
      periodDays,
    ],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        query: search,
        sort,
        offset: String(offset),
        limit: String(pageSize),
      });
      if (periodDays) params.set('period_days', String(periodDays));
      if (resolvedCalculation) params.set('calculation_id', resolvedCalculation);
      family.forEach((item) => params.append('family', item));
      if (exactState) params.set('state', exactState);
      else states.forEach((item) => params.append('states', item));
      nextMps.forEach((item) => params.append('next_mp', item));
      return api<Panel>(`/panel?${params}`, { signal });
    },
    enabled: scheduleTab === 'buses' && Boolean(resolvedCalculation),
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === resolvedCalculation ? previous : undefined,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  useEffect(() => {
    if (!calculation) {
      const available = panel.data?.calculation_id || fresh;
      if (available) setCalculation(available);
    }
  }, [calculation, panel.data?.calculation_id, fresh, setCalculation]);
  const currentStates = states.length ? states : [];
  const quick =
    !exactState &&
    !periodDays &&
    currentStates.length === attention.length &&
    attention.every((state) => currentStates.includes(state));
  const selectedQuick = exactState
    ? ''
    : quick
      ? 'attention'
      : !states.length && !periodDays
        ? 'all'
        : !states.length && periodDays
          ? String(periodDays)
          : '';
  const loadLatest = () => {
    if (!fresh || fresh === calculation) return;
    requestNavigation(() =>
      updateDetailQuery({
        scheduleCalculation: fresh,
        scheduleOffset: null,
        demandProductOffset: null,
        demandUnresolvedOffset: null,
        demandBreakdownOffset: null,
        vehicle: null,
        scheduleDetailTab: null,
        schedulePackageTab: null,
        schedulePart: null,
        demandProduct: null,
      }),
    );
  };
  const data = panel.data;
  return (
    <section className="maintenance-workspace">
      <header className="page-heading">
        <div className="page-title-group">
          <span className="page-title-icon">
            <CalendarClock />
          </span>
          <div>
            <h1>Programación de mantenimiento</h1>
            <p>Consulta los próximos MP y los repuestos previstos para la flota.</p>
          </div>
        </div>
        <div className="header-actions">
          <button
            className="button secondary"
            onClick={() => {
              if (!resolvedCalculation) {
                void publication.refetch();
                return;
              }
              if (fresh && calculation !== fresh) {
                loadLatest();
              } else if (scheduleTab === 'buses') void panel.refetch();
              else
                void queryClient.invalidateQueries({
                  queryKey: scheduleDemandKey(resolvedCalculation),
                });
            }}
            disabled={panel.isFetching}
          >
            <RefreshCw size={17} /> Actualizar datos
          </button>
          {scheduleTab === 'buses' && (
            <button className="button primary" onClick={onRegister}>
              <Plus size={17} /> Registrar MP
            </button>
          )}
        </div>
      </header>
      <section className="schedule-section" aria-label="Consulta de programación">
        <nav className="schedule-area-tabs" aria-label="Vistas de programación">
          <button
            className={scheduleTab === 'buses' ? 'selected' : ''}
            aria-pressed={scheduleTab === 'buses'}
            onClick={() => setScheduleTab('buses')}
          >
            <BusFront size={19} aria-hidden="true" /> Buses
          </button>
          <button
            className={scheduleTab === 'demand' ? 'selected' : ''}
            aria-pressed={scheduleTab === 'demand'}
            onClick={() => setScheduleTab('demand')}
          >
            <Package size={19} aria-hidden="true" /> Demanda de repuestos
          </button>
        </nav>
        {fresh && calculation && fresh !== calculation && (
          <div className="notice" role="status">
            Hay una publicación más reciente.{' '}
            <button className="text-button" onClick={loadLatest}>
              Actualizar datos
            </button>
          </div>
        )}
        {scheduleTab === 'buses' ? (
          <>
            {unavailable &&
              (publication.error ? (
                <ErrorBox error={publication.error} retry={() => void publication.refetch()} />
              ) : (
                <Empty title="Pendiente de cálculo" />
              ))}
            {panel.error && (
              <div className="schedule-feedback">
                <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
              </div>
            )}
            {!data && !panel.error && !unavailable && (
              <div className="schedule-feedback">
                <Empty title="Cargando programación…" />
              </div>
            )}
            {data && (
              <>
                <section className="schedule-buses" aria-labelledby="schedule-buses-heading">
                  <header className="schedule-section-heading">
                    <h2 id="schedule-buses-heading">{quick ? 'Buses por atender' : 'Buses'}</h2>
                    <dl className="schedule-counts" aria-label="Resumen de la flota">
                      <div className="schedule-attention">
                        <dt>por atender</dt>
                        <dd>{number(data.attention_total)}</dd>
                      </div>
                      <div>
                        <dt>en la flota</dt>
                        <dd>{number(data.fleet_total)}</dd>
                      </div>
                    </dl>
                  </header>
                  <div className="schedule-quick">
                    {[
                      { value: 'attention', label: 'Por atender' },
                      { value: '30', label: '30 días' },
                      { value: '60', label: '60 días' },
                      { value: '90', label: '90 días' },
                      { value: 'all', label: 'Todos' },
                    ].map((item) => (
                      <button
                        key={item.value}
                        className={selectedQuick === item.value ? 'selected' : ''}
                        aria-pressed={selectedQuick === item.value}
                        title={
                          ['30', '60', '90'].includes(item.value)
                            ? 'Incluye pendientes vencidos'
                            : undefined
                        }
                        onClick={() => {
                          updateDetailQuery({ state: null });
                          setOffset(0);
                          if (item.value === 'attention') {
                            setStates(attention);
                            setPeriodDays(0);
                            setSort('priority');
                          } else if (item.value === 'all') {
                            setStates([]);
                            setPeriodDays(0);
                            setSort('priority');
                          } else {
                            setStates([]);
                            setPeriodDays(Number(item.value));
                            setSort('projected_date_asc');
                          }
                        }}
                      >
                        {item.label}
                      </button>
                    ))}
                  </div>
                  <FilterToolbar className="filters">
                    {exactState && (
                      <div role="status">
                        Estado: {exactState}
                        <button
                          className="text-button"
                          onClick={() => updateDetailQuery({ state: null })}
                        >
                          Quitar estado
                        </button>
                      </div>
                    )}
                    <label className="search-label">
                      Buscar por padrón o placa
                      <div className="input-icon">
                        <Search size={17} />
                        <input
                          aria-label="Buscar por padrón o placa"
                          title={searchHint}
                          placeholder="Padrón o placa…"
                          value={query}
                          onChange={(e) => {
                            setQuery(e.target.value);
                            setOffset(0);
                          }}
                        />
                      </div>
                    </label>
                    <MultiSelectFilter
                      label="Familia"
                      emptyLabel="Todas las familias"
                      options={data.families.map((value) => ({ value, label: value }))}
                      selected={family}
                      onChange={(value) => {
                        setFamily(value);
                        setOffset(0);
                      }}
                    />
                    <MultiSelectFilter
                      label="Estado"
                      emptyLabel="Todos los estados"
                      options={data.state_options}
                      selected={exactState ? [] : states}
                      onChange={(value) => {
                        updateDetailQuery({ state: null });
                        setStates(value);
                        setOffset(0);
                      }}
                    />
                    <MultiSelectFilter
                      label="Próximo MP"
                      emptyLabel="Todos los MP"
                      options={data.next_mps.map((value) => ({ value, label: value }))}
                      selected={nextMps}
                      onChange={(value) => {
                        setNextMps(value);
                        setOffset(0);
                      }}
                    />
                    <label>
                      Ordenar por
                      <select
                        aria-label="Ordenar por"
                        value={sort}
                        onChange={(e) => {
                          setSort(e.target.value);
                          setOffset(0);
                        }}
                      >
                        {data.sort_options.map((item) => (
                          <option key={item.value} value={item.value}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button
                      className="text-button"
                      onClick={() => {
                        updateDetailQuery({ state: null });
                        setQuery('');
                        setSearch('');
                        setFamily([]);
                        setStates([]);
                        setNextMps([]);
                        setPeriodDays(0);
                        setSort('priority');
                        setOffset(0);
                      }}
                    >
                      Limpiar
                    </button>
                  </FilterToolbar>
                  <p role="status">
                    {panel.isFetching ? 'Actualizando selección…' : `${number(data.total)} buses`}
                  </p>
                  <div className="table-scroll" inert={panel.isPlaceholderData || query !== search}>
                    <table className="schedule-table">
                      <thead>
                        <tr>
                          <th>Bus</th>
                          <th>Estado</th>
                          <th>Próximo MP</th>
                          <th>Restante / exceso</th>
                          <th>Fecha estimada</th>
                          <th aria-label="Abrir" />
                        </tr>
                      </thead>
                      <tbody>
                        {data.items.map((bus) => (
                          <tr
                            key={bus.padron}
                            tabIndex={0}
                            role="button"
                            aria-label={`Abrir próximo MP del padrón ${bus.padron}`}
                            onClick={() => calculation && onSelect(bus.padron, calculation)}
                            onKeyDown={(e) => {
                              if ((e.key === 'Enter' || e.key === ' ') && calculation) {
                                e.preventDefault();
                                onSelect(bus.padron, calculation);
                              }
                            }}
                          >
                            <td>
                              <strong>Padrón {bus.padron}</strong>
                              <small>{bus.family || 'Sin familia'}</small>
                            </td>
                            <td>
                              <Badge>{bus.preventive_state || 'Sin cálculo'}</Badge>
                            </td>
                            <td>{bus.next_maintenance_type || '—'}</td>
                            <td>
                              {bus.overdue_special ? (
                                bus.overdue_special.distance_since_last_mp_km == null ? (
                                  'Sin kilometraje del último MP'
                                ) : (
                                  <>
                                    <strong>
                                      {kilometers(bus.overdue_special.distance_since_last_mp_km)} km
                                    </strong>
                                    <small>desde el último MP</small>
                                  </>
                                )
                              ) : bus.remaining_km == null ? (
                                'Sin dato'
                              ) : bus.remaining_km === 0 ? (
                                'Corresponde ahora'
                              ) : (
                                <>
                                  <strong>{kilometers(Math.abs(bus.remaining_km))} km</strong>
                                  <small>{bus.remaining_km < 0 ? 'de exceso' : 'restantes'}</small>
                                </>
                              )}
                            </td>
                            <td>
                              {bus.projected_date ? date(bus.projected_date) : 'Sin estimación'}
                            </td>
                            <td>
                              <ChevronRight size={19} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {data.total === 0 && <Empty title="No hay buses para estos filtros." />}
                  <nav className="pagination" aria-label="Paginación de programación">
                    <span>
                      {data.total
                        ? `${offset + 1}–${Math.min(offset + pageSize, data.total)} de ${data.total}`
                        : '0 resultados'}
                    </span>
                    <button
                      className="button"
                      disabled={!offset || panel.isFetching}
                      onClick={() => setOffset(Math.max(0, offset - pageSize))}
                    >
                      Anterior
                    </button>
                    <button
                      className="button"
                      disabled={offset + pageSize >= data.total || panel.isFetching}
                      onClick={() => setOffset(offset + pageSize)}
                    >
                      Siguiente
                    </button>
                  </nav>
                </section>
              </>
            )}
          </>
        ) : (
          <section className="schedule-preview">{children}</section>
        )}
      </section>
    </section>
  );
}
