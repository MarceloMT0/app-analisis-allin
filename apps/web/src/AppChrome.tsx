import { useEffect, useState } from 'react';
import { ChevronRight, UserRound } from 'lucide-react';
import { AutoSidebar } from './AutoSidebar';
import { DataFreshness } from './DataFreshness';
import { fichaVehicleLocation } from './fichaVehicleQueries';
import { ReorganizedNavigation } from './ReorganizedNavigation';
import { catalogQueryLocation, navigate, type resolveRoute } from './navigation';
import { hasNavigationModifier } from './navigationLinks';
import allinLogo from './assets/logo-allin-group.png';

type Route = ReturnType<typeof resolveRoute>;

export function AppSidebar({ path }: { path: string }) {
  const [menu, setMenu] = useState(false);
  useEffect(() => setMenu(false), [path]);
  return (
    <AutoSidebar home={false}>
      <a
        className="brand brand-official"
        href="/app"
        aria-label="AllinGroup · Ir a Inicio"
        onClick={(event) => {
          if (hasNavigationModifier(event)) return;
          event.preventDefault();
          navigate('/app');
        }}
      >
        <img src={allinLogo} alt="AllinGroup Javier Prado" width={2000} height={338} />
        <span className="brand-caption">GESTIÓN DE FLOTA</span>
      </a>
      <button
        className="local-nav-toggle button secondary"
        aria-expanded={menu}
        onClick={() => setMenu(!menu)}
      >
        Menú de Allin
      </button>
      <ReorganizedNavigation mobileOpen={menu} close={() => setMenu(false)} />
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
  );
}

export function isFichaVehicleRoute(route: Route) {
  return route.module?.id === 'ficha' && route.view?.[0] === 'vehiculos';
}

function listLocation(route: Route) {
  if (route.catalogDetail || route.codeDetail) return catalogQueryLocation(route);
  if (isFichaVehicleRoute(route))
    return fichaVehicleLocation('/app/flota/vehiculos', route.actualParams.toString(), null);
  return route.listPath;
}

function BreadcrumbArea({ area }: { area: NonNullable<Route['area']> }) {
  return (
    <>
      <ChevronRight size={14} />
      <a href={area.href}>{area.label}</a>
    </>
  );
}

function BreadcrumbView({ route }: { route: Route }) {
  return (
    <>
      <ChevronRight size={14} />
      {route.entity ? (
        <a href={listLocation(route)}>{route.displayView}</a>
      ) : (
        <strong aria-current="page">{route.displayView}</strong>
      )}
    </>
  );
}

function Breadcrumbs({ route }: { route: Route }) {
  return (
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
      {!route.home && route.area && <BreadcrumbArea area={route.area} />}
      {!route.home && route.view && <BreadcrumbView route={route} />}
      {route.entity && (
        <>
          <ChevronRight size={14} />
          <strong aria-current="page">{route.entity}</strong>
        </>
      )}
    </nav>
  );
}

export function AppTopbar({
  route,
  location,
  title,
  latestCalculation,
}: {
  route: Route;
  location: string;
  title: string;
  latestCalculation: string | null;
}) {
  const label = route.area?.label || '';
  useEffect(() => {
    document.title = `Allin · ${label} · ${title}`;
  }, [label, title]);
  return (
    <header className="topbar">
      <Breadcrumbs route={route} />
      <DataFreshness location={location} latestCalculation={latestCalculation} />
    </header>
  );
}
