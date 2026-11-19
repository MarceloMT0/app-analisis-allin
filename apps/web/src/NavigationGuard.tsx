import { useEffect, useRef, useState, type ReactNode } from 'react';
import { hasDrafts, presentNavigationGuard, registerDraft } from './navigationBlocker';
import { Modal } from './ui';

export function useDraft(dirty: boolean, enabled = true) {
  const state = useRef(false);
  state.current = enabled && dirty;
  useEffect(() => registerDraft(() => state.current), []);
  return () => {
    state.current = false;
  };
}

/** Tracks editor controls in memory only; list filters outside forms/dialogs are excluded. */
export function DraftSurface({ children }: { children: ReactNode }) {
  const originals = useRef(new WeakMap<HTMLInputElement, string>());
  const changed = useRef(new Set<HTMLInputElement>());
  const value = (node: HTMLInputElement) =>
    node.type === 'checkbox' || node.type === 'radio' ? String(node.checked) : node.value;
  useEffect(
    () =>
      registerDraft(() =>
        [...changed.current].some(
          (node) => node.isConnected && value(node) !== originals.current.get(node),
        ),
      ),
    [],
  );
  return (
    <div
      className="draft-surface"
      onFocusCapture={(event) => {
        const node = event.target as HTMLInputElement;
        if (
          node.matches('input,select,textarea') &&
          !node.closest('[data-navigation-form]') &&
          node.closest('form,[role="dialog"]') &&
          !originals.current.has(node)
        )
          originals.current.set(node, value(node));
      }}
      onChangeCapture={(event) => {
        const node = event.target as HTMLInputElement;
        if (originals.current.has(node)) changed.current.add(node);
      }}
    >
      {children}
    </div>
  );
}

export function NavigationGuard() {
  const [proceed, setProceed] = useState<(() => void) | null>(null);
  useEffect(() => presentNavigationGuard((action) => setProceed(() => action)), []);
  useEffect(() => {
    const unload = (event: BeforeUnloadEvent) => {
      if (hasDrafts()) {
        event.preventDefault();
        event.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', unload);
    return () => window.removeEventListener('beforeunload', unload);
  }, []);
  if (!proceed) return null;
  return (
    <Modal
      title="Cambios sin guardar"
      description="Puedes seguir editando o salir y descartar el borrador."
      open
      onClose={() => setProceed(null)}
      layer={8}
    >
      <div className="navigation-guard-actions">
        <button className="button secondary" onClick={() => setProceed(null)}>
          Seguir editando
        </button>
        <button
          className="button primary"
          onClick={() => {
            setProceed(null);
            window.dispatchEvent(new Event('allin:discard-drafts'));
            proceed();
          }}
        >
          Descartar y salir
        </button>
      </div>
    </Modal>
  );
}
