import { lazy, Suspense } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Check, RefreshCw, X } from 'lucide-react';
import { ModuleBoundary } from './ModuleBoundary';
import { ModuleHome } from './ModuleHome';
import { ViewIcon } from './Visuals';
import { Empty, Modal } from './ui';
import { type resolveRoute, updateDetailQuery } from './navigation';
import { partsDetailPath, partsIndexLocation } from './fleetPartsLocation';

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

type Route = ReturnType<typeof resolveRoute>;
type SaveNotice = (message: string) => void;
const schedulePath = '/app/mantenimiento/programacion';

function showWorkspaceHeading(route: Route, path: string) {
  if (route.module?.id === 'componentes')
    return (
      !route.catalogDetail &&
      !route.codeDetail &&
      !['tecnicos', 'planes'].includes(route.view?.[0] || '')
    );
  if (path === '/app/flota/vehiculos') return !route.entity;
  return path === '/app/datos/salidas' && route.actualParams.get('view') === 'componente';
}

function WorkspaceHeading({ route, title }: { route: Route; title: string }) {
  const client = useQueryClient();
  return (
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
  );
}

function WorkspaceNotice({ message, clear }: { message: string; clear: () => void }) {
  if (!message) return null;
  return (
    <div className="notice success" role="status">
      <Check size={20} />
      <span>{message}</span>
      <button className="icon-button" aria-label="Cerrar aviso" onClick={clear}>
        <X size={16} />
      </button>
    </div>
  );
}

function selectScheduledVehicle(padron: string, calculation: string) {
  updateDetailQuery({ scheduleCalculation: calculation, vehicle: padron });
}

function ScheduleWorkspace({
  calculation,
  onRegister,
}: {
  calculation: string;
  onRegister: () => void;
}) {
  return (
    <MaintenanceSchedule preview={false} onRegister={onRegister} onSelect={selectScheduledVehicle}>
      <ScheduleDemand calculationId={calculation} onSelectVehicle={selectScheduledVehicle} />
    </MaintenanceSchedule>
  );
}

function ImportWorkspace({ kind }: { kind: string | null }) {
  if (kind === 'stock') return <StockImport />;
  return (
    <>
      <nav className="stock-tabs" aria-label="Tipo de importación">
        <a className="active" href="/app/datos/importaciones">
          Fuentes de la app
        </a>
        <a href="/app/datos/importaciones?tipo=stock">Stock</a>
      </nav>
      <ExcelImport workspace />
    </>
  );
}

function CatalogWorkspace({
  route,
  path,
  onSaved,
}: {
  route: Route;
  path: string;
  onSaved: SaveNotice;
}) {
  if (path === '/app/mantenimiento/planes') return <MaintenancePlans onSaved={onSaved} />;
  if (route.view?.[0] === 'tecnicos') return <TechnicalCatalogPage />;
  return <Components onSaved={onSaved} />;
}

function AnalysisWorkspace({ view }: { view: string | undefined }) {
  if (view === 'stock') return <Stock />;
  if (view === 'panel') return <AnalysisDashboard />;
  return <Analysis />;
}

function DomainWorkspace({
  route,
  path,
  onSaved,
}: {
  route: Route;
  path: string;
  onSaved: SaveNotice;
}) {
  switch (route.module?.id) {
    case 'alertas':
      return <OperationalAlerts />;
    case 'componentes':
      return <CatalogWorkspace route={route} path={path} onSaved={onSaved} />;
    case 'ficha':
      return <Ficha />;
    case 'analisis':
      return <AnalysisWorkspace view={route.view?.[0]} />;
    default:
      return null;
  }
}

function RouteContent({
  route,
  path,
  latestCalculation,
  onRegister,
  onSaved,
}: {
  route: Route;
  path: string;
  latestCalculation: string | null;
  onRegister: () => void;
  onSaved: SaveNotice;
}) {
  if (path === schedulePath) {
    const calculation = route.actualParams.get('scheduleCalculation') || latestCalculation || '';
    return <ScheduleWorkspace calculation={calculation} onRegister={onRegister} />;
  }
  if (path === '/app/datos/importaciones')
    return <ImportWorkspace kind={route.actualParams.get('tipo')} />;
  return <DomainWorkspace route={route} path={path} onSaved={onSaved} />;
}

export function AppWorkspace({
  route,
  path,
  title,
  latestCalculation,
  message,
  onRegister,
  onSaved,
}: {
  route: Route;
  path: string;
  title: string;
  latestCalculation: string | null;
  message: string;
  onRegister: () => void;
  onSaved: SaveNotice;
}) {
  if (route.home) return <ModuleHome />;
  if (!route.valid) return <WorkspaceNotFound path={path} params={route.actualParams} />;
  return (
    <>
      {showWorkspaceHeading(route, path) && <WorkspaceHeading route={route} title={title} />}
      <WorkspaceNotice message={message} clear={() => onSaved('')} />
      <div className="content-panel">
        <RouteContent
          route={route}
          path={path}
          latestCalculation={latestCalculation}
          onRegister={onRegister}
          onSaved={onSaved}
        />
      </div>
    </>
  );
}

function WorkspaceNotFound({ path, params }: { path: string; params: URLSearchParams }) {
  if (path === partsDetailPath) {
    return (
      <Empty title="Selecciona un componente para ver sus buses.">
        <a href={partsIndexLocation(params.toString())}>Volver a Estado de piezas</a>
      </Empty>
    );
  }
  return (
    <Empty title="Página no encontrada">
      <a href="/app">Volver a Inicio</a>
    </Empty>
  );
}

function closeScheduledVehicle() {
  updateDetailQuery({
    vehicle: null,
    scheduleDetailTab: null,
    schedulePackageTab: null,
    schedulePart: null,
  });
}

export function ScheduledVehicleDialog({
  route,
  path,
  busy,
  onSaved,
}: {
  route: Route;
  path: string;
  busy: boolean;
  onSaved: SaveNotice;
}) {
  const vehicle = route.actualParams.get('vehicle');
  if (path !== schedulePath || !vehicle) return null;
  return (
    <ModuleBoundary key={vehicle}>
      <Suspense
        fallback={
          <Modal
            transient
            title="Ficha del vehículo"
            description=""
            open
            onClose={closeScheduledVehicle}
          >
            <Empty title="Cargando ficha…" />
          </Modal>
        }
      >
        <VehicleDetail
          key={vehicle}
          padron={vehicle}
          calculationId={route.actualParams.get('scheduleCalculation') || null}
          showProjectionSelection
          busy={busy}
          onClose={closeScheduledVehicle}
          onSaved={onSaved}
        />
      </Suspense>
    </ModuleBoundary>
  );
}

export function RegisterDialog({ onClose, onSaved }: { onClose: () => void; onSaved: SaveNotice }) {
  return (
    <ModuleBoundary>
      <Suspense
        fallback={
          <Modal transient title="Registrar MP" description="" open onClose={onClose}>
            <Empty title="Cargando formulario…" />
          </Modal>
        }
      >
        <MaintenanceForm onClose={onClose} onSaved={onSaved} />
      </Suspense>
    </ModuleBoundary>
  );
}
