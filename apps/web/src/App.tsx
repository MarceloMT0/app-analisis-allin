import { Suspense, useEffect, useMemo, useState } from 'react';
import { AppSidebar, AppTopbar, isFichaVehicleRoute } from './AppChrome';
import { AppWorkspace, RegisterDialog, ScheduledVehicleDialog } from './AppWorkspace';
import { CatalogObservationContext } from './CatalogObservationContext';
import { ContextReturns } from './FleetPartsNavigation';
import { ModuleBoundary } from './ModuleBoundary';
import { NavigationGuard } from './NavigationGuard';
import { navigate, resolveRoute, restoreNavigationFocus, useLocation } from './navigation';
import { hasNavigationModifier } from './navigationLinks';
import type { PublicationState } from './publicationDependencies';
import { usePublicationObserver } from './publicationState';
import { reorganizedLocation } from './reorganization';
import { Empty } from './ui';
import './styles/stock.css';

function isInternalAppLink(anchor: HTMLAnchorElement) {
  return anchor.origin === window.location.origin && anchor.pathname.startsWith('/app/');
}

function navigableAnchor(target: EventTarget | null) {
  const anchor = target instanceof Element ? target.closest<HTMLAnchorElement>('a[href]') : null;
  if (!anchor || anchor.target === '_blank' || anchor.hasAttribute('download')) return null;
  return isInternalAppLink(anchor) ? anchor : null;
}

function followAppLink(event: MouseEvent) {
  if (event.defaultPrevented || event.button !== 0 || hasNavigationModifier(event)) return;
  const anchor = navigableAnchor(event.target);
  if (!anchor) return;
  event.preventDefault();
  navigate(anchor.pathname + anchor.search, false);
}

function useDraftGeneration() {
  const [generation, setGeneration] = useState(0);
  useEffect(() => {
    document.documentElement.dataset.navigation = 'new';
    const discard = () => setGeneration((value) => value + 1);
    window.addEventListener('allin:discard-drafts', discard);
    document.addEventListener('click', followAppLink);
    return () => {
      window.removeEventListener('allin:discard-drafts', discard);
      document.removeEventListener('click', followAppLink);
    };
  }, []);
  return generation;
}

function useAppRoute() {
  const location = useLocation();
  const resolved = useMemo(() => {
    const canonical = reorganizedLocation(location);
    const route = resolveRoute(canonical);
    const path = new URL(canonical, window.location.origin).pathname;
    return { canonical, route, path };
  }, [location]);
  useEffect(() => {
    if (resolved.canonical !== location) navigate(resolved.canonical, false, true);
  }, [resolved.canonical, location]);
  return resolved;
}

function useRegisterDialog(path: string) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    setOpen(false);
    document.getElementById('main')?.focus({ preventScroll: true });
    const frame = requestAnimationFrame(restoreNavigationFocus);
    return () => cancelAnimationFrame(frame);
  }, [path]);
  return { open, show: () => setOpen(true), close: () => setOpen(false) };
}

function preventiveCalculation(state: PublicationState | undefined) {
  return state?.publications?.preventive_status?.calculation_id ?? null;
}

/** The reorganized application is the only presentation. Legacy URLs are adapters. */
export function App() {
  const publication = usePublicationObserver();
  const { route, path, canonical } = useAppRoute();
  const generation = useDraftGeneration();
  const register = useRegisterDialog(path);
  const [message, setMessage] = useState('');
  const title = route.entity || route.displayView || 'Inicio';
  const latestCalculation = preventiveCalculation(publication.data);
  const fichaDetail = isFichaVehicleRoute(route) && route.entity;
  return (
    <div
      data-module={route.module?.id}
      className={`app-shell reorganized-shell ${fichaDetail ? 'ficha-bus-shell' : ''}`}
    >
      <a className="skip-link" href="#main">
        Ir al contenido
      </a>
      <AppSidebar path={path} />
      <div className="workspace">
        <AppTopbar
          route={route}
          location={canonical}
          title={title}
          latestCalculation={latestCalculation}
        />
        <main id="main" tabIndex={-1}>
          <CatalogObservationContext />
          <ContextReturns />
          <ModuleBoundary key={`${path}:${generation}`}>
            <Suspense fallback={<Empty title="Cargando módulo…" />}>
              <AppWorkspace
                route={route}
                path={path}
                title={title}
                latestCalculation={latestCalculation}
                message={message}
                onRegister={register.show}
                onSaved={setMessage}
              />
            </Suspense>
          </ModuleBoundary>
        </main>
      </div>
      <ScheduledVehicleDialog
        route={route}
        path={path}
        busy={Boolean(publication.data?.active)}
        onSaved={setMessage}
      />
      {register.open && <RegisterDialog onClose={register.close} onSaved={setMessage} />}
      <NavigationGuard />
    </div>
  );
}
