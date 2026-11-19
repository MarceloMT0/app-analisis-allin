import { AlertsReturn } from './AlertsNavigation';
import { ModuleHome } from './ModuleHome';
import { ModuleBoundary } from './ModuleBoundary';
import { AutoSidebar } from './AutoSidebar';
import { ViewIcon } from './Visuals';
import allinLogo from './assets/logo-allin-group.png';
import {
  catalogQueryLocation,
  navigate,
  resolveRoute,
  restoreNavigationFocus,
  useLocation,
  updateDetailQuery,
} from './navigation';
import { reorganizedLocation } from './reorganization';
import { ReorganizedNavigation } from './ReorganizedNavigation';
import {
  FleetPartsReturn,
  FleetVehicleReturn,
  MaintenanceScheduleReturn,
  MaintenanceWorkReturn,
  MaintenanceCampaignReturn,
  MaintenancePlanReturn,
  DataOutputsReturn,
  RepeatedOutputsReturn,
  MileageReturn,
  AnalysisDashboardReturn,
} from './FleetPartsNavigation';
import { CatalogObservationContext } from './CatalogObservationContext';
import { DataFreshness } from './DataFreshness';
import { StockReturn } from './StockNavigation';
import './styles/stock.css';
import { NavigationGuard } from './NavigationGuard';
import { useQueryClient } from '@tanstack/react-query';
import { lazy, Suspense, useEffect, useState } from 'react';
import { usePublicationObserver } from './publicationState';
import { Check, ChevronRight, RefreshCw, UserRound, X } from 'lucide-react';
import { Empty, Modal } from './ui';
const VehicleDetail = lazy(() =>
  import('./VehicleDetail').then((module) => ({ default: module.VehicleDetail })),
);
const MaintenanceForm = lazy(() =>
  import('./Operations').then((module) => ({ default: module.MaintenanceForm })),
);
const ExcelImport = lazy(() =>
  import('./ExcelImport').then((module) => ({ default: module.ExcelImport })),
);
const Components = lazy(() =>
  import('./Components').then((module) => ({ default: module.Components })),
);
const MaintenancePlans = lazy(() => import('./MaintenancePlans'));
const TechnicalCatalogPage = lazy(() => import('./TechnicalCatalogPage'));
const Ficha = lazy(() => import('./Ficha').then((module) => ({ default: module.Ficha })));
const AnalysisDashboard = lazy(() => import('./AnalysisDashboard'));
const Stock = lazy(() => import('./Stock'));
const StockImport = lazy(() => import('./StockImport'));
const Analysis = lazy(() => import('./Analysis').then((module) => ({ default: module.Analysis })));
const OperationalAlerts = lazy(() =>
  import('./OperationalAlerts').then((module) => ({ default: module.OperationalAlerts })),
);
const MaintenanceSchedule = lazy(() =>
  import('./MaintenanceSchedule').then((module) => ({ default: module.MaintenanceSchedule })),
);
const ScheduleDemand = lazy(() =>
  import('./ScheduleDemand').then((module) => ({ default: module.ScheduleDemand })),
);

/** The reorganized application is the only presentation. Legacy URLs are adapters. */
export function App() {
  const publication = usePublicationObserver();
  const client = useQueryClient();
  const location = useLocation();
  const canonical = reorganizedLocation(location);
  const route = resolveRoute(canonical);
  const [draftGeneration, setDraftGeneration] = useState(0);
  const [localMenu, setLocalMenu] = useState(false);
  const [register, setRegister] = useState(false);
  const [message, setMessage] = useState('');
  const path = new URL(canonical, window.location.origin).pathname;
  const scheduleWorkspace = path === '/app/mantenimiento/programacion';
  const selected = route.actualParams.get('vehicle');
  const tab =
    route.module?.id === 'alertas'
      ? 'operational-alerts'
      : route.module?.id === 'ficha'
        ? 'ficha'
        : route.module?.id === 'analisis'
          ? 'analysis'
          : route.module?.id === 'componentes'
            ? 'components'
            : '';
  const title = route.entity || route.displayView || 'Inicio';
  const genericHeader =
    route.valid &&
    !route.home &&
    ((route.module?.id === 'componentes' &&
      !route.catalogDetail &&
      !route.codeDetail &&
      !['tecnicos', 'planes'].includes(route.view?.[0] || '')) ||
      (path === '/app/flota/vehiculos' && !route.entity) ||
      (path === '/app/datos/salidas' && route.actualParams.get('view') === 'componente'));
  const closeDetail = () =>
    updateDetailQuery({
      vehicle: null,
      scheduleDetailTab: null,
      schedulePackageTab: null,
      schedulePart: null,
    });
  useEffect(() => {
    if (canonical !== location) navigate(canonical, false, true);
  }, [canonical, location]);
  useEffect(() => {
    document.documentElement.dataset.navigation = 'new';
    const discard = () => setDraftGeneration((value) => value + 1);
    const follow = (event: MouseEvent) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey ||
        event.altKey
      )
        return;
      const anchor =
        event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href]') : null;
      if (
        !anchor ||
        anchor.target === '_blank' ||
        anchor.hasAttribute('download') ||
        anchor.origin !== window.location.origin ||
        !anchor.pathname.startsWith('/app/')
      )
        return;
      event.preventDefault();
      navigate(anchor.pathname + anchor.search, false);
    };
    window.addEventListener('allin:discard-drafts', discard);
    document.addEventListener('click', follow);
    return () => {
      window.removeEventListener('allin:discard-drafts', discard);
      document.removeEventListener('click', follow);
    };
  }, []);
  useEffect(() => {
    document.title = `Allin · ${route.area?.label || ''} · ${title}`;
  }, [route.area?.label, title]);
  useEffect(() => {
    setRegister(false);
    setLocalMenu(false);
    document.getElementById('main')?.focus({ preventScroll: true });
    const frame = requestAnimationFrame(restoreNavigationFocus);
    return () => cancelAnimationFrame(frame);
  }, [path]);
  const listTarget =
    route.catalogDetail || route.codeDetail
      ? catalogQueryLocation(route)
      : route.module?.id === 'ficha' && route.view?.[0] === 'vehiculos'
        ? `/app/flota/vehiculos?${new URLSearchParams({ ...Object.fromEntries(route.actualParams), lista: '1' })}`
        : route.listPath;
  return (
    <div
      data-module={route.module?.id}
      className={`app-shell reorganized-shell ${route.module?.id === 'ficha' && route.view?.[0] === 'vehiculos' && route.entity ? 'ficha-bus-shell' : ''}`}
    >
      <a className="skip-link" href="#main">
        Ir al contenido
      </a>
      <AutoSidebar home={false}>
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
        <button
          className="local-nav-toggle button secondary"
          aria-expanded={localMenu}
          onClick={() => setLocalMenu(!localMenu)}
        >
          Menú de Allin
        </button>
        <ReorganizedNavigation mobileOpen={localMenu} close={() => setLocalMenu(false)} />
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
            {!route.home && route.area && (
              <>
                <ChevronRight size={14} />
                <a href={route.area.href}>{route.area.label}</a>
              </>
            )}
            {!route.home && route.view && (
              <>
                <ChevronRight size={14} />
                {route.entity ? (
                  <a href={listTarget}>{route.displayView}</a>
                ) : (
                  <strong aria-current="page">{route.displayView}</strong>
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
          <DataFreshness
            location={canonical}
            latestCalculation={
              publication.data?.publications?.preventive_status?.calculation_id ?? null
            }
          />
        </header>
        <main id="main" tabIndex={-1}>
          <CatalogObservationContext />
          <FleetPartsReturn />
          <FleetVehicleReturn />
          <MaintenanceScheduleReturn />
          <MaintenanceWorkReturn />
          <MaintenanceCampaignReturn />
          <MaintenancePlanReturn />
          <DataOutputsReturn />
          <RepeatedOutputsReturn />
          <MileageReturn />
          <AnalysisDashboardReturn />
          <StockReturn />
          <AlertsReturn />

          <ModuleBoundary key={`${path}:${draftGeneration}`}>
            <Suspense fallback={<Empty title="Cargando módulo…" />}>
              {route.home ? (
                <ModuleHome />
              ) : !route.valid ? (
                <Empty title="Página no encontrada">
                  <a href="/app">Volver a Inicio</a>
                </Empty>
              ) : (
                <>
                  {genericHeader && (
                    <div className="page-heading">
                      <div className="page-title-group">
                        <span className="page-title-icon">
                          <ViewIcon view={route.view?.[0] ?? ''} />
                        </span>
                        <h1>{title}</h1>
                      </div>
                      <button
                        className="button secondary"
                        onClick={() => void client.invalidateQueries()}
                        aria-label="Actualizar vista"
                      >
                        <RefreshCw size={17} />
                        Actualizar vista
                      </button>
                    </div>
                  )}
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
                  <div className="content-panel">
                    {scheduleWorkspace && (
                      <MaintenanceSchedule
                        preview={false}
                        onRegister={() => setRegister(true)}
                        onSelect={(padron, calculation) => {
                          updateDetailQuery({ scheduleCalculation: calculation, vehicle: padron });
                        }}
                      >
                        <ScheduleDemand
                          calculationId={
                            route.actualParams.get('scheduleCalculation') ||
                            publication.data?.publications.preventive_status.calculation_id ||
                            ''
                          }
                          onSelectVehicle={(padron, calculation) =>
                            updateDetailQuery({ scheduleCalculation: calculation, vehicle: padron })
                          }
                        />
                      </MaintenanceSchedule>
                    )}

                    {path === '/app/datos/importaciones' &&
                      (route.actualParams.get('tipo') === 'stock' ? (
                        <StockImport />
                      ) : (
                        <>
                          <nav className="stock-tabs" aria-label="Tipo de importación">
                            <a className="active" href="/app/datos/importaciones">
                              Fuentes de la app
                            </a>
                            <a href="/app/datos/importaciones?tipo=stock">Stock</a>
                          </nav>
                          <ExcelImport workspace />
                        </>
                      ))}
                    {!scheduleWorkspace && tab === 'operational-alerts' && <OperationalAlerts />}
                    {!scheduleWorkspace &&
                      tab === 'components' &&
                      (window.location.pathname === '/app/mantenimiento/planes' ? (
                        <MaintenancePlans onSaved={setMessage} />
                      ) : route.view?.[0] === 'tecnicos' ? (
                        <TechnicalCatalogPage />
                      ) : (
                        <Components onSaved={setMessage} />
                      ))}
                    {!scheduleWorkspace && tab === 'ficha' && <Ficha />}
                    {!scheduleWorkspace &&
                      tab === 'analysis' &&
                      (route.view?.[0] === 'stock' ? (
                        <Stock />
                      ) : route.view?.[0] === 'panel' ? (
                        <AnalysisDashboard />
                      ) : (
                        <Analysis />
                      ))}
                  </div>
                </>
              )}
            </Suspense>
          </ModuleBoundary>
        </main>
      </div>
      {scheduleWorkspace && selected && (
        <ModuleBoundary key={selected}>
          <Suspense
            fallback={
              <Modal transient title="Ficha del vehículo" description="" open onClose={closeDetail}>
                <Empty title="Cargando ficha…" />
              </Modal>
            }
          >
            <VehicleDetail
              key={selected}
              padron={selected}
              calculationId={
                new URL(window.location.href).searchParams.get('scheduleCalculation') || null
              }
              showProjectionSelection
              busy={Boolean(publication.data?.active)}
              onClose={() =>
                updateDetailQuery({
                  vehicle: null,
                  scheduleDetailTab: null,
                  schedulePackageTab: null,
                  schedulePart: null,
                })
              }
              onSaved={setMessage}
            />
          </Suspense>
        </ModuleBoundary>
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
      <NavigationGuard />
    </div>
  );
}
