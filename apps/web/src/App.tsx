import { ModuleHome } from './ModuleHome';
import { ModuleBoundary } from './ModuleBoundary';
import { AutoSidebar } from './AutoSidebar';
import { SummaryStrip, ViewIcon } from './Visuals';
import allinLogo from './assets/logo-allin-group.png';
import { FilterToolbar } from './FilterToolbar';
import { modules, navigate, resolveRoute, useLocation, useViewState } from './navigation';
import { queryParams } from './queryFilters';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { lazy, Suspense, useEffect, useState } from 'react';
import { usePublicationObserver } from './publicationState';
import {
  ArrowRight,
  Bell,
  BusFront,
  Check,
  ChevronLeft,
  ChevronRight,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  UserRound,
  X,
} from 'lucide-react';
import { api, appApi, date, number, type Alert, type Batch, type Panel } from './api';
import { Badge, Empty, ErrorBox, Modal } from './ui';
const AlertList = lazy(() => import('./views').then((module) => ({ default: module.AlertList })));
const BatchList = lazy(() => import('./views').then((module) => ({ default: module.BatchList })));
const VehicleDetail = lazy(() =>
  import('./VehicleDetail').then((module) => ({ default: module.VehicleDetail })),
);
const MaintenanceForm = lazy(() =>
  import('./Operations').then((module) => ({ default: module.MaintenanceForm })),
);
const ExcelImport = lazy(() =>
  import('./ExcelImport').then((module) => ({ default: module.ExcelImport })),
);
import { MultiSelectFilter } from './MultiSelectFilter';
const Components = lazy(() =>
  import('./Components').then((module) => ({ default: module.Components })),
);
const Ficha = lazy(() => import('./Ficha').then((module) => ({ default: module.Ficha })));
const Analysis = lazy(() => import('./Analysis').then((module) => ({ default: module.Analysis })));
const Projection = lazy(() =>
  import('./Projection').then((module) => ({ default: module.Projection })),
);

const OperationalAlerts = lazy(() =>
  import('./OperationalAlerts').then((module) => ({ default: module.OperationalAlerts })),
);

const viewDescriptions: Record<string, string> = {
  'alertas/bandeja': 'Casos severos que requieren atención.',
  'alertas/configuracion': 'Umbrales generales y excepciones por componente.',
  'ficha/vehiculos': 'Consulta el estado de un vehículo y abre su ficha completa.',
  'ficha/componentes': 'Consulta un componente en todos los vehículos de la flota.',
  'ficha/consumo-liquidos': 'Compara el consumo de cada bus con su familia y la flota.',
  'ficha/componentes-criticos':
    'Compara componentes críticos y prioriza los vehículos por atender.',
  'analisis/resumen': 'Explora las salidas, sus tendencias y dónde se concentra el consumo.',
  'analisis/por-componente': 'Investiga el consumo y los movimientos de un componente.',
  'analisis/vida-historica': 'Compara los intervalos históricos por condición, familia y código.',
  'analisis/salidas-repetidas': 'Revisa casos de salidas cercanas y consumo sobre lo habitual.',
  'preventivos/vehiculos':
    'Revisa el estado de la flota y el próximo mantenimiento de cada vehículo.',
  'preventivos/alertas': 'Revisa las alertas del cálculo y registra su atención.',
  'preventivos/importaciones':
    'Carga archivos y revisa sus resultados antes de confirmar la importación.',
  'componentes/controlados': 'Consulta y administra componentes, códigos asociados y frecuencias.',
  'componentes/codigos': 'Revisa clasificaciones y equivalencias de los códigos ERP.',
  'componentes/planes': 'Consulta las actividades y frecuencias del plan de cada familia.',
  'componentes/pendientes': 'Revisa los códigos que requieren clasificación.',
  'componentes/historial': 'Consulta las correcciones y su registro de auditoría.',
  'proyeccion/preventiva': 'Consulta los próximos MP y la demanda estimada a 90 días.',
};

export function App() {
  usePublicationObserver();
  const client = useQueryClient();
  const location = useLocation();
  const route = resolveRoute(location);
  const tab =
    route.module?.id === 'alertas'
      ? 'operational-alerts'
      : route.module?.id === 'ficha'
        ? 'ficha'
        : route.module?.id === 'analisis'
          ? 'analysis'
          : route.module?.id === 'componentes'
            ? 'components'
            : route.module?.id === 'proyeccion'
              ? 'projection'
              : route.module?.id === 'preventivos'
                ? route.view?.[0] === 'alertas'
                  ? 'alerts'
                  : route.view?.[0] === 'importaciones'
                    ? 'batches'
                    : 'fleet'
                : 'home';
  useEffect(() => {
    if (route.module?.id === 'preventivos' && route.view?.[0] === 'alertas')
      navigate('/app/alertas/bandeja?kind=overdue&target=mp', true);
  }, [route.module?.id, route.view?.[0]]);
  const [choosing, setChoosing] = useState(false);
  const [localMenu, setLocalMenu] = useState(false);
  const title = !route.valid ? 'Página no encontrada' : route.entity || route.view?.[1] || 'Inicio';
  useEffect(() => {
    document.title = `Allin · ${route.module?.label ? route.module.label + ' · ' : ''}${title}`;
  }, [route.module?.label, title]);
  useEffect(() => {
    setRegister(false);
    setLocalMenu(false);
    document.getElementById('main')?.focus({ preventScroll: true });
  }, [window.location.pathname]);
  const isPreventivos = route.valid && (tab === 'fleet' || tab === 'alerts' || tab === 'batches');
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [states, setStates] = useViewState<string[]>('states', []);
  const [nextMps, setNextMps] = useViewState<string[]>('nextMps', []);
  const [sort, setSort] = useViewState('sort', 'padron_asc');
  const [offset, setOffset] = useViewState('offset', 0);
  const [selected, setSelected] = useViewState<string | null>('vehicle', null);
  const [register, setRegister] = useState(false);
  const [message, setMessage] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 250);
    return () => clearTimeout(timer);
  }, [query]);
  const panel = useQuery({
    queryKey: ['panel', debouncedQuery, family, states, nextMps, sort, offset],
    queryFn: ({ signal }) => {
      const params = queryParams({
        query: debouncedQuery,
        family,
        sort,
        offset: String(offset),
        limit: '25',
      });
      states.forEach((value) => params.append('states', value));
      nextMps.forEach((value) => params.append('next_mp', value));
      return api<Panel>(`/panel?${params}`, { signal });
    },
    placeholderData: keepPreviousData,

    enabled: isPreventivos,
  });
  const data = panel.data;
  const severeSummary = useQuery({
    queryKey: ['operational-alert-summary'],
    queryFn: ({ signal }) =>
      appApi<{ available: boolean; mp_total: number }>('/alertas/resumen', { signal }),
    enabled: tab === 'fleet',
  });
  const alerts = useQuery({
    queryKey: ['alerts', 'all', data?.calculation_id],
    queryFn: ({ signal }) => api<Alert[]>('/alertas', { signal }),
    enabled: tab === 'alerts' && Boolean(data?.calculation_id),
  });
  const batches = useQuery({
    queryKey: ['batches'],
    queryFn: ({ signal }) => api<Batch[]>('/importaciones', { signal }),
    enabled: tab === 'batches',
  });
  const busy = Boolean(data && data.pending_jobs + data.running_jobs > 0);
  function resetFilters() {
    setQuery('');
    setDebouncedQuery('');
    setFamily([]);
    setStates([]);
    setNextMps([]);
    setSort('padron_asc');
    setOffset(0);
  }
  return (
    <div
      data-module={route.module?.id}
      className={`app-shell ${route.home ? 'home-shell' : ''} ${route.module?.id === 'ficha' && route.view?.[0] === 'vehiculos' && route.entity ? 'ficha-bus-shell' : ''}`}
    >
      <a className="skip-link" href="#main">
        Ir al contenido
      </a>
      <AutoSidebar home={route.home}>
        <a
          className="brand brand-official"
          href="/app"
          aria-label="AllinGroup · Ir a Inicio"
          onClick={(event) => {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            navigate('/app');
          }}
        >
          <img src={allinLogo} alt="AllinGroup Javier Prado" width={2000} height={338} />
          <span className="brand-caption">GESTIÓN DE FLOTA</span>
        </a>
        <button className="module-switch" onClick={() => setChoosing(true)} aria-haspopup="dialog">
          <ChevronLeft size={17} /> Cambiar módulo
        </button>
        {route.module && (
          <>
            <div className="module-context">{route.module.label}</div>
            <button
              className="local-nav-toggle button secondary"
              aria-expanded={localMenu}
              onClick={() => setLocalMenu(!localMenu)}
            >
              Vistas de {route.module.label}
            </button>
            <nav
              className={`local-navigation ${localMenu ? 'is-open' : ''}`}
              aria-label={`Vistas de ${route.module.label}`}
            >
              {route.module.views.map(([id, label]) => (
                <a
                  key={id}
                  href={`/app/${route.module!.id}/${id}`}
                  aria-current={route.view?.[0] === id ? 'page' : undefined}
                  className={route.view?.[0] === id ? 'active' : ''}
                  onClick={(event) => {
                    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                    event.preventDefault();
                    navigate(`/app/${route.module!.id}/${id}`);
                    setLocalMenu(false);
                  }}
                >
                  <ViewIcon view={id} />
                  {label}
                </a>
              ))}
            </nav>
          </>
        )}
        <div className="local-user">
          <div className="avatar">
            <UserRound size={20} />
          </div>
          <div>
            <strong>Usuario local</strong>
            <span>Piloto · acceso completo</span>
          </div>
          <span className="online-dot" />
        </div>
      </AutoSidebar>
      <div className="workspace">
        <header className="topbar">
          <nav className="breadcrumbs" aria-label="Ubicación">
            <a
              href="/app"
              onClick={(event) => {
                event.preventDefault();
                navigate('/app');
              }}
            >
              Inicio
            </a>
            {route.module && (
              <>
                <ChevronRight size={14} />
                <a
                  href={`/app/${route.module.id}/${route.module.views[0][0]}`}
                  onClick={(event) => {
                    event.preventDefault();
                    navigate(`/app/${route.module!.id}/${route.module!.views[0][0]}`);
                  }}
                >
                  {route.module.label}
                </a>
              </>
            )}
            {route.view && (
              <>
                <ChevronRight size={14} />
                {route.entity ? (
                  <a
                    href={
                      route.module?.id === 'ficha' && route.view?.[0] === 'vehiculos'
                        ? `${route.base}?${new URLSearchParams({ ...Object.fromEntries(route.params), lista: '1' })}`
                        : route.base
                    }
                    onClick={(event) => {
                      event.preventDefault();
                      navigate(
                        route.module?.id === 'ficha' && route.view?.[0] === 'vehiculos'
                          ? `${route.base}?${new URLSearchParams({ ...Object.fromEntries(route.params), lista: '1' })}`
                          : route.base,
                      );
                    }}
                  >
                    {route.view[1]}
                  </a>
                ) : (
                  <strong aria-current="page">{route.view[1]}</strong>
                )}
              </>
            )}
            {route.entity && (
              <>
                <ChevronRight size={14} />
                <strong aria-current="page">{route.entity}</strong>
              </>
            )}
          </nav>
          <span className="environment">
            <span className="online-dot" />
            Entorno local
          </span>
        </header>
        <main id="main" tabIndex={-1}>
          <ModuleBoundary key={window.location.pathname}>
            <Suspense fallback={<Empty title="Cargando módulo…" />}>
              {route.home ? (
                <ModuleHome />
              ) : !route.valid ? (
                <Empty title="Página no encontrada">
                  La dirección no corresponde a una vista de appAllin.{' '}
                  <a
                    href="/app"
                    onClick={(event) => {
                      event.preventDefault();
                      navigate('/app');
                    }}
                  >
                    Volver a Inicio
                  </a>
                </Empty>
              ) : (
                <>
                  <div
                    className="page-heading"
                    hidden={
                      route.module?.id === 'ficha' &&
                      route.view?.[0] === 'vehiculos' &&
                      Boolean(route.entity)
                    }
                  >
                    <div className="page-title-group">
                      <span className="page-title-icon">
                        <ViewIcon view={route.view?.[0] ?? ''} />
                      </span>
                      <div>
                        <h1>{title}</h1>
                        <p>{viewDescriptions[`${route.module?.id}/${route.view?.[0]}`]}</p>
                      </div>
                    </div>
                    <div className="header-actions">
                      <button
                        className="button secondary"
                        hidden={
                          route.module?.id === 'ficha' && route.view?.[0] === 'consumo-liquidos'
                        }
                        onClick={() => void client.invalidateQueries()}
                        disabled={isPreventivos && panel.isFetching}
                        aria-label="Actualizar vista"
                      >
                        <RefreshCw size={17} className={panel.isFetching ? 'spin' : ''} />
                        Actualizar vista
                      </button>
                      {(tab === 'fleet' || tab === 'alerts') && (
                        <button
                          className="button primary"
                          onClick={() => setRegister(true)}
                          disabled={!data}
                        >
                          <Plus size={18} />
                          Registrar MP
                        </button>
                      )}
                    </div>
                  </div>
                  {message && (
                    <div className="notice success" role="status">
                      <Check size={20} />
                      <span>{message}</span>
                      <button
                        className="icon-button"
                        aria-label="Cerrar aviso"
                        onClick={() => setMessage('')}
                      >
                        <X size={16} />
                      </button>
                    </div>
                  )}
                  {isPreventivos && panel.error && (
                    <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
                  )}
                  {isPreventivos && panel.error && data && (
                    <div className="notice">
                      La conexión falló. Los datos que ves son la última respuesta recibida y pueden
                      estar desactualizados.
                    </div>
                  )}
                  {isPreventivos && busy && (
                    <div className="notice" role="status">
                      <RefreshCw size={19} className="spin" />
                      <div>
                        <strong>
                          {data?.running_jobs
                            ? 'Actualizando información'
                            : 'Actualización en espera'}
                        </strong>
                        <p>
                          Puedes seguir usando la pantalla. Los datos se actualizarán al terminar.
                        </p>
                      </div>
                    </div>
                  )}
                  {isPreventivos && data?.latest_job_status === 'failed' && !busy && (
                    <div className="notice error" role="alert">
                      No se pudo completar la última actualización. Se mantienen los resultados
                      anteriores.
                    </div>
                  )}
                  {(tab === 'fleet' || tab === 'alerts') && (
                    <SummaryStrip
                      label="Resumen del lote completo"
                      items={[
                        {
                          label: 'Vehículos del lote',
                          icon: BusFront,
                          value: data ? number(data.fleet_total) : '—',
                          hint: 'Flota importada en esta versión',
                        },
                        {
                          label: 'Alertas severas de MP',
                          icon: Bell,
                          value: severeSummary.data?.available
                            ? number(severeSummary.data.mp_total)
                            : '—',
                          hint: (
                            <>
                              Ver pendientes y atendidas <ArrowRight size={14} />
                            </>
                          ),
                          onClick: () => navigate('/app/preventivos/alertas'),
                        },
                        {
                          label: 'Último cálculo publicado',
                          icon: ShieldCheck,
                          value: data ? date(data.calculated_at) : '—',
                          hint: data?.calculated_at
                            ? date(data.calculated_at, true)
                            : 'Aún no disponible',
                        },
                      ]}
                    />
                  )}
                  <div className="content-panel">
                    {tab === 'fleet' && (
                      <>
                        <FilterToolbar className="filters">
                          <label className="search-label">
                            Buscar vehículo
                            <div className="input-icon">
                              <Search size={17} />
                              <input
                                aria-label="Buscar por padrón o placa"
                                placeholder="Padrón o placa…"
                                value={query}
                                maxLength={100}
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
                            options={(data?.families ?? []).map((value) => ({
                              value,
                              label: value,
                            }))}
                            selected={family}
                            onChange={(values) => {
                              setFamily(values);
                              setOffset(0);
                            }}
                          />
                          <MultiSelectFilter
                            label="Estado"
                            emptyLabel="Todos los estados"
                            options={data?.state_options ?? []}
                            selected={states}
                            onChange={(values) => {
                              setStates(values);
                              setOffset(0);
                            }}
                          />
                          <MultiSelectFilter
                            label="Próximo MP"
                            emptyLabel="Todos los MP"
                            options={(data?.next_mps ?? []).map((value) => ({
                              value,
                              label: value,
                            }))}
                            selected={nextMps}
                            onChange={(values) => {
                              setNextMps(values);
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
                              {(data?.sort_options ?? []).map((option) => (
                                <option key={option.value} value={option.value}>
                                  {option.label}
                                </option>
                              ))}
                            </select>
                          </label>
                          <button className="text-button clear-filters" onClick={resetFilters}>
                            Limpiar
                          </button>
                        </FilterToolbar>
                        <div className="results-caption">
                          <strong role="status">
                            {panel.isPlaceholderData
                              ? 'Actualizando selección…'
                              : data
                                ? `${number(data.total)} vehículos`
                                : 'Consultando vehículos…'}
                          </strong>
                          <span>Resultados del cálculo publicado · valores en km</span>
                        </div>
                        {panel.isPending ? (
                          <Empty title="Cargando flota…" />
                        ) : data && data.items.length === 0 ? (
                          <Empty title="No encontramos vehículos">
                            Prueba otra placa, padrón o combinación de filtros.
                          </Empty>
                        ) : (
                          data && (
                            <div className="table-scroll">
                              <table className="fleet-table">
                                <thead>
                                  <tr>
                                    <th>Padrón / placa</th>
                                    <th>Familia</th>
                                    <th>Estado preventivo</th>
                                    <th>Próximo MP</th>
                                    <th className="numeric">Km restantes</th>
                                    <th>
                                      <span className="sr-only">Detalle</span>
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
                                        {vehicle.family || 'Sin familia'}
                                        <small>
                                          {vehicle.operational_status || 'Sin estado operativo'}
                                        </small>
                                      </td>
                                      <td>
                                        <Badge>{vehicle.preventive_state}</Badge>
                                      </td>
                                      <td>{vehicle.next_maintenance_type || '—'}</td>
                                      <td className="numeric">{number(vehicle.remaining_km)}</td>
                                      <td>
                                        <button
                                          className="icon-button"
                                          type="button"
                                          aria-label={`Ver padrón ${vehicle.padron}`}
                                        >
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
                              ? `${offset + 1}–${Math.min(offset + 25, data.total)} de ${number(data.total)}`
                              : '0 resultados'}
                          </span>
                          <div>
                            <button
                              className="button secondary"
                              disabled={offset === 0 || panel.isPending || panel.isPlaceholderData}
                              onClick={() => setOffset(Math.max(0, offset - 25))}
                            >
                              <ChevronLeft size={16} />
                              Anterior
                            </button>
                            <button
                              className="button secondary"
                              disabled={
                                !data ||
                                offset + 25 >= data.total ||
                                panel.isPending ||
                                panel.isPlaceholderData
                              }
                              onClick={() => setOffset(offset + 25)}
                            >
                              Siguiente
                              <ChevronRight size={16} />
                            </button>
                          </div>
                        </div>
                      </>
                    )}
                    {tab === 'alerts' && (
                      <div className="view-padding">
                        {alerts.error ? (
                          <ErrorBox error={alerts.error} retry={() => void alerts.refetch()} />
                        ) : alerts.isPending ? (
                          <Empty title="Cargando alertas…" />
                        ) : (
                          <AlertList
                            alerts={alerts.data}
                            onSaved={setMessage}
                            onVehicle={setSelected}
                          />
                        )}
                      </div>
                    )}
                    {tab === 'batches' && (
                      <div className="view-padding">
                        <ExcelImport />
                        {batches.error ? (
                          <ErrorBox error={batches.error} retry={() => void batches.refetch()} />
                        ) : batches.isPending ? (
                          <Empty title="Cargando importaciones…" />
                        ) : (
                          <BatchList batches={batches.data} />
                        )}
                      </div>
                    )}
                    {tab === 'operational-alerts' && <OperationalAlerts />}
                    {tab === 'components' && <Components onSaved={setMessage} />}
                    {tab === 'ficha' && <Ficha />}
                    {tab === 'analysis' && <Analysis />}
                    {tab === 'projection' && <Projection />}
                  </div>
                </>
              )}
            </Suspense>
          </ModuleBoundary>
        </main>
      </div>
      {isPreventivos && selected && (
        <ModuleBoundary key={selected}>
          <Suspense
            fallback={
              <Modal
                transient
                title="Ficha del vehículo"
                description=""
                open
                onClose={() => setSelected(null)}
              >
                <Empty title="Cargando ficha…" />
              </Modal>
            }
          >
            <VehicleDetail
              key={selected}
              padron={selected}
              calculationId={data?.calculation_id || null}
              busy={busy}
              onClose={() => setSelected(null)}
              onSaved={setMessage}
            />
          </Suspense>
        </ModuleBoundary>
      )}
      {choosing && (
        <Modal
          title="Cambiar módulo"
          description="Elige el espacio donde quieres trabajar."
          open
          onClose={() => setChoosing(false)}
        >
          <div className="module-list module-picker">
            {modules.map((module) => (
              <a
                key={module.id}
                aria-label={module.label}
                aria-current={route.module?.id === module.id ? 'page' : undefined}
                href={`/app/${module.id}/${module.views[0][0]}`}
                onClick={(event) => {
                  event.preventDefault();
                  setChoosing(false);
                  navigate(`/app/${module.id}/${module.views[0][0]}`);
                }}
              >
                <strong>{module.label}</strong>
                <span>{module.description}</span>
                <ArrowRight size={18} />
              </a>
            ))}
          </div>
          <button
            className="text-button"
            onClick={() => {
              setChoosing(false);
              navigate('/app');
            }}
          >
            Ir a Inicio
          </button>
        </Modal>
      )}
      {register && (
        <ModuleBoundary>
          <Suspense
            fallback={
              <Modal
                transient
                title="Registrar MP"
                description=""
                open
                onClose={() => setRegister(false)}
              >
                <Empty title="Cargando formulario…" />
              </Modal>
            }
          >
            <MaintenanceForm onClose={() => setRegister(false)} onSaved={setMessage} />
          </Suspense>
        </ModuleBoundary>
      )}
    </div>
  );
}
