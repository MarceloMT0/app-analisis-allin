import { useEffect, useRef, useState, type ReactNode } from 'react';
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react';

const preferenceKey = 'allin.navigation.sidebar.v1';

export function AutoSidebar({ children, home }: { children: ReactNode; home: boolean }) {
  const [desktop, setDesktop] = useState(() => window.matchMedia('(min-width: 761px)').matches);
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(preferenceKey) === 'collapsed';
    } catch {
      return false;
    }
  });
  const trigger = useRef<HTMLButtonElement>(null);
  const dismiss = useRef<HTMLButtonElement>(null);
  const collapsible = desktop && !home;
  const expanded = !collapsible || !collapsed;

  useEffect(() => {
    const media = window.matchMedia('(min-width: 761px)');
    const update = () => setDesktop(media.matches);
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);

  function toggle(next: boolean) {
    setCollapsed(next);
    try {
      localStorage.setItem(preferenceKey, next ? 'collapsed' : 'expanded');
    } catch {
      // The current window remains usable when browser storage is unavailable.
    }
    requestAnimationFrame(() => (next ? trigger : dismiss).current?.focus());
  }

  return (
    <>
      {collapsible && collapsed && (
        <button
          ref={trigger}
          className="sidebar-reveal icon-button"
          type="button"
          aria-label="Abrir navegación"
          title="Mostrar barra lateral"
          aria-expanded={false}
          aria-controls="module-sidebar"
          onClick={() => toggle(false)}
        >
          <PanelLeftOpen size={18} aria-hidden="true" />
        </button>
      )}
      <aside
        id="module-sidebar"
        className={`sidebar ${collapsible ? 'desktop-sidebar' : ''} ${expanded ? 'sidebar-expanded' : ''}`}
        inert={!expanded}
      >
        {collapsible && (
          <button
            ref={dismiss}
            className="sidebar-dismiss icon-button"
            type="button"
            aria-label="Ocultar navegación"
            title="Ocultar barra lateral"
            aria-expanded={expanded}
            aria-controls="module-sidebar"
            onClick={() => toggle(true)}
          >
            <PanelLeftClose size={18} aria-hidden="true" />
          </button>
        )}
        {children}
      </aside>
    </>
  );
}
