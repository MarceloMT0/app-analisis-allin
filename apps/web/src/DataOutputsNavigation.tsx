import { PartsLink } from './FleetPartsNavigation';
import { useLocation } from './navigation';
import './styles/data-outputs.css';

const outputsPath = '/app/datos/salidas';
const links = [
  ['movimientos', 'Movimientos', `${outputsPath}?view=movimientos`],
  ['panel', 'Panel de análisis', '/app/datos/panel'],
  ['componente', 'Por componente', `${outputsPath}?view=componente`],
] as const;

function consultationLink(view: string, fallback: string) {
  try {
    const saved = sessionStorage.getItem(`allin.navigation.v2:${outputsPath}:${view}`);
    if (saved === null) return fallback;
    const query = new URLSearchParams(saved);
    query.set('view', view);
    return `${outputsPath}?${query}`;
  } catch {
    return fallback;
  }
}

/** Keep each existing query independent; never carry a pinned movement into a live summary. */
export function DataOutputsNavigation() {
  const { pathname, searchParams } = new URL(useLocation(), window.location.origin);
  if (pathname !== outputsPath) return null;
  const view = searchParams.get('view');
  const active = view === 'resumen' || view === 'componente' ? view : 'movimientos';
  return (
    <nav className="data-output-navigation" aria-label="Consultas de salidas">
      {links.map(([view, label, fallback]) => (
        <PartsLink
          key={view}
          href={consultationLink(view, fallback)}
          aria-current={active === view ? 'page' : undefined}
        >
          {label}
        </PartsLink>
      ))}
    </nav>
  );
}
