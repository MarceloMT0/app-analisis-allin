import { navigate, useLocation } from './navigation';
import './styles/data-outputs.css';

/** Keep each existing query independent; never carry a pinned movement into a live summary. */
export function DataOutputsNavigation() {
  const location = useLocation(),
    params = new URL(location, window.location.origin).searchParams;
  const active = ['resumen', 'componente'].includes(params.get('view') || '')
    ? params.get('view')
    : 'movimientos';
  if (new URL(location, window.location.origin).pathname !== '/app/datos/salidas') return null;
  const links = [
    ['movimientos', 'Movimientos'],
    ['panel', 'Panel de análisis'],
    ['componente', 'Por componente'],
  ];
  return (
    <nav className="data-output-navigation" aria-label="Consultas de salidas">
      {links.map(([view, label]) => {
        let target = view === 'panel' ? '/app/datos/panel' : '/app/datos/salidas?view=' + view;
        try {
          const saved = sessionStorage.getItem('allin.navigation.v2:/app/datos/salidas:' + view);
          if (saved !== null) {
            const query = new URLSearchParams(saved);
            query.set('view', view);
            target = '/app/datos/salidas?' + query;
          }
        } catch {
          /* Direct links remain usable without storage. */
        }
        return (
          <a
            key={view}
            href={target}
            aria-current={active === view ? 'page' : undefined}
            onClick={(event) => {
              if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
              event.preventDefault();
              navigate(target, false);
            }}
          >
            {label}
          </a>
        );
      })}
    </nav>
  );
}
