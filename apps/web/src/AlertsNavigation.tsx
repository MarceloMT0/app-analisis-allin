import { Bell, SlidersHorizontal } from 'lucide-react';
import type { MouseEvent } from 'react';
import { PartsLink } from './FleetPartsNavigation';
import { navigate } from './navigation';

const alertViews = [
  { href: '/app/alertas/bandeja', label: 'Bandeja', Icon: Bell, settings: false },
  {
    href: '/app/alertas/criterios',
    label: 'Criterios de severidad',
    Icon: SlidersHorizontal,
    settings: true,
  },
];

function followAlertView(event: MouseEvent<HTMLAnchorElement>, href: string) {
  if ([event.ctrlKey, event.metaKey, event.shiftKey, event.altKey].some(Boolean)) return;
  event.preventDefault();
  navigate(href);
}

export function AlertsNavigation({ settings = false }: { settings?: boolean }) {
  return (
    <nav className="sa-navigation" aria-label="Vistas de Alertas">
      {alertViews.map(({ href, label, Icon, settings: settingsView }) => (
        <PartsLink
          key={href}
          href={href}
          onClick={(event) => followAlertView(event, href)}
          aria-current={settingsView === settings ? 'page' : undefined}
        >
          <Icon size={18} aria-hidden="true" /> {label}
        </PartsLink>
      ))}
    </nav>
  );
}
