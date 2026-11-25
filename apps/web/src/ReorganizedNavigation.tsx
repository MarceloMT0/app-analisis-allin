import { Bell, Boxes, BusFront, Database, Home, Wrench } from 'lucide-react';
import { useMemo, type MouseEvent } from 'react';
import { areas, navigate, resolveRoute, useLocation } from './navigation';
import { hasNavigationModifier } from './navigationLinks';

const icons = {
  inicio: Home,
  alertas: Bell,
  flota: BusFront,
  mantenimiento: Wrench,
  catalogo: Boxes,
  datos: Database,
};

type Area = (typeof areas)[number];
type Route = ReturnType<typeof resolveRoute>;

function follow(href: string, close: () => void) {
  return (event: MouseEvent<HTMLAnchorElement>) => {
    if (hasNavigationModifier(event)) return;
    event.preventDefault();
    navigate(href);
    close();
  };
}

function currentView(href: string, path: string, candidate: Route, route: Route) {
  if (href === '/app/datos/salidas?view=movimientos' && path === '/app/datos/salidas') return true;
  if (candidate.base !== route.base) return false;
  if (route.view?.[0] === 'intervenciones' && candidate.listPath !== route.listPath) return false;
  return candidate.unclassified === route.unclassified;
}

function NavigationViews({
  area,
  route,
  path,
  close,
}: {
  area: Area;
  route: Route;
  path: string;
  close: () => void;
}) {
  const views = useMemo(
    () => area.views.map(([label, href]) => ({ label, href, candidate: resolveRoute(href) })),
    [area],
  );
  return (
    <nav className="area-views" aria-label={`Vistas de ${area.label}`}>
      {views.map(({ label, href, candidate }) => (
        <a
          key={href}
          href={href}
          aria-current={currentView(href, path, candidate, route) ? 'page' : undefined}
          onClick={follow(href, close)}
        >
          {label}
        </a>
      ))}
    </nav>
  );
}

function NavigationArea({
  item,
  active,
  route,
  path,
  close,
}: {
  item: Area;
  active: boolean;
  route: Route;
  path: string;
  close: () => void;
}) {
  const Icon = icons[item.id];
  return (
    <div className="navigation-area">
      <a
        href={item.href}
        className={`area-link ${active ? 'active' : ''}`}
        aria-current={active ? 'page' : undefined}
        onClick={follow(item.href, close)}
      >
        <Icon size={19} />
        <span>{item.label}</span>
      </a>
      {active && item.views.length > 0 && (
        <NavigationViews area={item} route={route} path={path} close={close} />
      )}
    </div>
  );
}

export function ReorganizedNavigation({
  mobileOpen,
  close,
}: {
  mobileOpen: boolean;
  close: () => void;
}) {
  const location = useLocation();
  const route = useMemo(() => resolveRoute(location), [location]);
  const path = location.split('?')[0];
  const area = route.area?.id || 'inicio';
  return (
    <nav
      className={`reorganized-navigation ${mobileOpen ? 'is-open' : ''}`}
      aria-label="Áreas de Allin"
    >
      {areas.map((item) => (
        <NavigationArea
          key={item.id}
          item={item}
          active={item.id === area}
          route={route}
          path={path}
          close={close}
        />
      ))}
    </nav>
  );
}
