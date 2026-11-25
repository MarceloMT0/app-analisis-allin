import * as Dialog from '@radix-ui/react-dialog';
import { AlertCircle, X } from 'lucide-react';
import { useRef, type ReactNode } from 'react';

const transientOrigins = new WeakMap<HTMLElement, HTMLElement | null>();

function focusOrigin() {
  const active = document.activeElement as HTMLElement | null;
  const loadingDialog = active?.closest<HTMLElement>('[data-transient-dialog]');
  return loadingDialog ? (transientOrigins.get(loadingDialog) ?? active) : active;
}

function keepEscapeForPopover(event: KeyboardEvent) {
  const active = document.activeElement;
  const filter = active?.closest(
    '.multi-filter, .component-picker, .intervention-picker, .history-picker',
  );
  if (
    filter?.querySelector(
      '.multi-options, .component-picker-popover, .intervention-picker-popover, .history-picker-popover',
    )
  )
    event.preventDefault();
  const chart = active?.closest('[role="dialog"]');
  if (chart?.querySelector('.interactive-liquid-chart [role="tooltip"]')) event.preventDefault();
}

function restoreDialogFocus(event: Event, id: string | undefined, origin: HTMLElement | null) {
  event.preventDefault();
  const target = id ? document.getElementById(id) : null;
  if (target) target.focus();
  else if (origin?.isConnected) origin.focus();
}

export function DetailTabs({
  id,
  label,
  value,
  options,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <div className="detail-tabs" role="tablist" aria-label={label}>
      {options.map((option, index) => (
        <button
          key={option.value}
          type="button"
          role="tab"
          id={`${id}-${option.value}`}
          aria-controls={`${id}-${option.value}-panel`}
          aria-selected={value === option.value}
          tabIndex={value === option.value ? 0 : -1}
          onClick={() => onChange(option.value)}
          onKeyDown={(event) => {
            const next =
              event.key === 'Home'
                ? 0
                : event.key === 'End'
                  ? options.length - 1
                  : event.key === 'ArrowRight'
                    ? (index + 1) % options.length
                    : event.key === 'ArrowLeft'
                      ? (index + options.length - 1) % options.length
                      : null;
            if (next === null) return;
            event.preventDefault();
            onChange(options[next].value);
            document.getElementById(`${id}-${options[next].value}`)?.focus();
          }}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function Modal({
  title,
  description,
  open,
  onClose,
  children,
  wide = false,
  busy = false,
  layer = 0,
  className = '',
  transient = false,
  closeOnOutside = false,
  returnFocusId,
}: {
  title: string;
  description: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  busy?: boolean;
  layer?: number;
  className?: string;
  transient?: boolean;
  closeOnOutside?: boolean;
  returnFocusId?: string;
}) {
  const returnFocus = useRef(focusOrigin());
  const backdrop = useRef<HTMLDivElement>(null);
  const dismissOnBackdrop = closeOnOutside && !busy;
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(value) => {
        if (!value && !busy) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay
          ref={backdrop}
          className="overlay"
          style={layer ? { zIndex: 30 + layer * 2 } : undefined}
          onClick={(event) => {
            if (dismissOnBackdrop && event.button === 0 && !event.ctrlKey) onClose();
          }}
        />
        <Dialog.Content
          ref={(node) => {
            if (node && transient) transientOrigins.set(node, returnFocus.current);
          }}
          data-transient-dialog={transient ? '' : undefined}
          className={`dialog ${wide ? 'dialog-wide' : ''} ${className}`}
          style={layer ? { zIndex: 31 + layer * 2 } : undefined}
          onPointerDownOutside={(event) => {
            // The backdrop handles its own clicks as soon as it mounts.
            if (
              !dismissOnBackdrop ||
              !backdrop.current ||
              event.detail.originalEvent.target === backdrop.current
            )
              event.preventDefault();
          }}
          onFocusOutside={(event) => event.preventDefault()}
          onEscapeKeyDown={keepEscapeForPopover}
          onCloseAutoFocus={(event) =>
            restoreDialogFocus(event, returnFocusId, returnFocus.current)
          }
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
