import { Bell, SlidersHorizontal } from 'lucide-react';
import type { MouseEvent } from 'react';
import { PartsLink } from './FleetPartsNavigation';
import { navigate } from './navigation';

export function AlertsNavigation({ settings = false }: { settings?: boolean }) {
  function follow(event: MouseEvent<HTMLAnchorElement>) {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(event.currentTarget.getAttribute('href')!);
  }
  return (
    <nav className="sa-navigation" aria-label="Vistas de Alertas">
      <PartsLink
        href="/app/alertas/bandeja"
        onClick={follow}
        aria-current={!settings ? 'page' : undefined}
      >
        <Bell size={18} aria-hidden="true" /> Bandeja
      </PartsLink>
      <PartsLink
        href="/app/alertas/criterios"
        onClick={follow}
        aria-current={settings ? 'page' : undefined}
      >
        <SlidersHorizontal size={18} aria-hidden="true" /> Criterios de severidad
      </PartsLink>
    </nav>
  );
}
