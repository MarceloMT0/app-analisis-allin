import { useEffect, useRef, useState, type ReactNode } from 'react';
import { PanelLeftOpen, X } from 'lucide-react';

export function AutoSidebar({
  children,
  home,
  keepOpen,
  route,
}: {
  children: ReactNode;
  home: boolean;
  keepOpen: boolean;
  route: string;
}) {
  const [desktop, setDesktop] = useState(() => window.matchMedia('(min-width: 761px)').matches);
  const [hovered, setHovered] = useState(false);
  const [opened, setOpened] = useState(false);
  const [focused, setFocused] = useState(false);
  const panel = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const automatic = desktop && !home;
  const expanded = !automatic || hovered || opened || focused || keepOpen;
  function cancelClose() {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  }
  function close(returnFocus = false) {
    cancelClose();
    setHovered(false);
    setOpened(false);
    setFocused(false);
    if (returnFocus) trigger.current?.focus();
  }
  useEffect(() => {
    const media = window.matchMedia('(min-width: 761px)');
    const update = () => setDesktop(media.matches);
    media.addEventListener('change', update);
    return () => {
      media.removeEventListener('change', update);
      cancelClose();
    };
  }, []);
  useEffect(() => {
    close();
  }, [route, desktop]);
  useEffect(() => {
    if (!automatic || !expanded) return;
    function outside(event: PointerEvent) {
      const target = event.target as Node;
      if (!panel.current?.contains(target) && !trigger.current?.contains(target)) close();
    }
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [automatic, expanded]);
  function enter(pointerType: string) {
    if (pointerType !== 'mouse' || !automatic) return;
    cancelClose();
    setHovered(true);
  }
  function leave() {
    cancelClose();
    timer.current = setTimeout(() => setHovered(false), 180);
  }
  return (
    <>
      {automatic && (
        <div
          className="sidebar-edge"
          onPointerEnter={(event) => enter(event.pointerType)}
          onPointerLeave={leave}
        >
          <button
            ref={trigger}
            className="sidebar-reveal"
            type="button"
            aria-label="Abrir navegación"
            aria-expanded={expanded}
            aria-controls="module-sidebar"
            onKeyDown={(event) => {
              if (event.key === 'Escape') close(true);
            }}
            onClick={() => {
              cancelClose();
              setOpened(true);
            }}
          >
            <PanelLeftOpen size={18} aria-hidden="true" />
          </button>
        </div>
      )}
      <aside
        ref={panel}
        id="module-sidebar"
        className={`sidebar ${automatic ? 'auto-sidebar' : ''} ${expanded ? 'sidebar-expanded' : ''}`}
        inert={!expanded}
        onPointerEnter={(event) => enter(event.pointerType)}
        onPointerLeave={leave}
        onFocusCapture={() => setFocused(true)}
        onBlurCapture={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false);
        }}
        onKeyDown={(event) => {
          if (automatic && event.key === 'Escape') {
            event.stopPropagation();
            close(true);
          }
        }}
      >
        {automatic && (
          <button
            className="sidebar-dismiss icon-button"
            type="button"
            aria-label="Cerrar navegación"
            onClick={() => close(true)}
          >
            <X size={18} />
          </button>
        )}
        {children}
      </aside>
    </>
  );
}
