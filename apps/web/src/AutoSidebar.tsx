import { useEffect, useRef, useState, type ReactNode } from 'react';
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react';

const preferenceKey = 'allin.navigation.sidebar.v1';
const desktopQuery = '(min-width: 761px)';

function useDesktopViewport() {
  const [desktop, setDesktop] = useState(() => window.matchMedia(desktopQuery).matches);
  useEffect(() => {
    const media = window.matchMedia(desktopQuery);
    const update = () => setDesktop(media.matches);
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  return desktop;
}

function readCollapsedPreference() {
  try {
    return localStorage.getItem(preferenceKey) === 'collapsed';
  } catch {
    return false;
  }
}

function saveSidebarPreference(collapsed: boolean) {
  try {
    localStorage.setItem(preferenceKey, collapsed ? 'collapsed' : 'expanded');
  } catch {
    /* The current window remains usable without storage. */
  }
}

function useSidebarControls() {
  const [collapsed, setCollapsed] = useState(readCollapsedPreference);
  const trigger = useRef<HTMLButtonElement>(null);
  const dismiss = useRef<HTMLButtonElement>(null);

  function toggle(next: boolean) {
    setCollapsed(next);
    saveSidebarPreference(next);
    requestAnimationFrame(() => (next ? trigger : dismiss).current?.focus());
  }
  return { collapsed, trigger, dismiss, toggle };
}

export function AutoSidebar({ children, home }: { children: ReactNode; home: boolean }) {
  const desktop = useDesktopViewport();
  const { collapsed, trigger, dismiss, toggle } = useSidebarControls();
  const collapsible = desktop && !home;
  const expanded = !collapsible || !collapsed;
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
