import * as Dialog from '@radix-ui/react-dialog';
import { AlertCircle, X } from 'lucide-react';
import { useRef, type ReactNode } from 'react';

export function Modal({
  title,
  description,
  open,
  onClose,
  children,
  wide = false,
  busy = false,
  layer = 0,
}: {
  title: string;
  description: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  busy?: boolean;
  layer?: number;
}) {
  const returnFocus = useRef(document.activeElement as HTMLElement | null);
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(value) => {
        if (!value && !busy) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay
          className="overlay"
          style={layer ? { zIndex: 30 + layer * 2 } : undefined}
        />
        <Dialog.Content
          className={`dialog ${wide ? 'dialog-wide' : ''}`}
          style={layer ? { zIndex: 31 + layer * 2 } : undefined}
          onInteractOutside={(e) => e.preventDefault()}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            if (returnFocus.current?.isConnected) returnFocus.current.focus();
          }}
        >
          <div className="dialog-heading">
            <div>
              <Dialog.Title>{title}</Dialog.Title>
              <Dialog.Description>{description}</Dialog.Description>
            </div>
            <Dialog.Close className="icon-button" aria-label="Cerrar" disabled={busy}>
              <X size={20} />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function ErrorBox({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div className="notice error" role="alert">
      <AlertCircle size={20} />
      <div>{error.message}</div>
      {retry && (
        <button className="button secondary" onClick={retry}>
          Reintentar
        </button>
      )}
    </div>
  );
}

export function Badge({ children }: { children: string | null | undefined }) {
  const label = children || 'Sin cálculo';
  // Presentation mapping only. The actual state comes from the backend.
  const tone = /^(Vencido|Anulado)/i.test(label)
    ? 'red'
    : /^(Proximo|Próximo|Corresponde|Pendiente|Acción)/i.test(label)
      ? 'orange'
      : /^(Al dia|Al día|Confirmado|Resuelta)/i.test(label)
        ? 'green'
        : 'neutral';
  return (
    <span className={`badge ${tone}`}>
      <span className="badge-dot" />
      {label}
    </span>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {children && <p>{children}</p>}
    </div>
  );
}
