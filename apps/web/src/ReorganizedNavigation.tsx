import { Bell, Boxes, BusFront, Database, Home, Wrench } from 'lucide-react';
import { areas, navigate, resolveRoute, useLocation } from './navigation';

const icons = {
  inicio: Home,
  alertas: Bell,
  flota: BusFront,
  mantenimiento: Wrench,
  catalogo: Boxes,
  datos: Database,
};
export function ReorganizedNavigation({
  mobileOpen,
  close,
}: {
  mobileOpen: boolean;
  close: () => void;
}) {
  const route = resolveRoute(useLocation());
  const area = route.area?.id || 'inicio';
  return (
    <>
      <nav
        className={`reorganized-navigation ${mobileOpen ? 'is-open' : ''}`}
        aria-label="Áreas de Allin"
      >
        {areas.map((item) => {
          const Icon = icons[item.id];
          const active = item.id === area;
          return (
            <div className="navigation-area" key={item.id}>
              <a
                href={item.href}
                className={`area-link ${active ? 'active' : ''}`}
                aria-current={active ? 'page' : undefined}
                onClick={(event) => {
                  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                  event.preventDefault();
                  navigate(item.href);
                  close();
                }}
              >
                <Icon size={19} />
                <span>{item.label}</span>
              </a>
              {active && item.views.length > 0 && (
                <nav className="area-views" aria-label={`Vistas de ${item.label}`}>
                  {item.views.map(([label, href]) => {
                    const candidate = resolveRoute(href);
                    const selected =
                      (href === '/app/datos/salidas?view=movimientos' &&
                        new URL(window.location.href).pathname === '/app/datos/salidas') ||
                      (candidate.base === route.base &&
                        (route.view?.[0] !== 'intervenciones' ||
                          candidate.listPath === route.listPath) &&
                        candidate.unclassified === route.unclassified);
                    return (
                      <a
                        key={href}
                        href={href}
                        aria-current={selected ? 'page' : undefined}
                        onClick={(event) => {
                          if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)
                            return;
                          event.preventDefault();
                          navigate(href);
                          close();
                        }}
                      >
                        {label}
                      </a>
                    );
                  })}
                </nav>
              )}
            </div>
          );
        })}
      </nav>
    </>
  );
}
