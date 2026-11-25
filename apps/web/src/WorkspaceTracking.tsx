import type { WorkspaceData, WorkspacePatch } from './componentWorkspaceApi';
import { ChevronRight } from 'lucide-react';
import { canWrite } from './session';
import { Empty, ErrorBox } from './ui';

type Tracking = NonNullable<WorkspaceData['tracking']>;
type SaveTracking = (enabled: boolean | null) => Promise<void>;

const trackingNotices = {
  failed: 'No se pudo actualizar el seguimiento.',
  calculating: 'Actualizando el seguimiento…',
  pending: 'Actualización del seguimiento pendiente.',
  updated: '',
};

function TrackingPublication({ publication }: { publication: WorkspaceData['publication'] }) {
  if (!publication) return null;
  const message = trackingNotices[publication.status] ?? trackingNotices.pending;
  return message ? (
    <p className="cw-caption" role="status">
      {message}
    </p>
  ) : null;
}

function TrackingSwitch({
  enabled,
  busy,
  writable,
  save,
}: {
  enabled: boolean;
  busy: boolean;
  writable: boolean;
  save: SaveTracking;
}) {
  const label = enabled ? 'Sí' : 'No';
  return (
    <label className="cw-tracking-control">
      <span className="cw-tracking-label">
        <strong>Controlar en Ficha</strong>
        <span>Visible en Ficha, Estado de piezas y Comparar críticos.</span>
      </span>
      <span className="cw-tracking-choice">
        <input
          type="checkbox"
          role="switch"
          aria-label="Controlar en Ficha"
          checked={enabled}
          disabled={busy || !writable}
          onChange={(event) => void save(event.target.checked)}
        />
        <strong role="status">{busy ? 'Guardando…' : label}</strong>
      </span>
    </label>
  );
}

function TrackingSource({
  tracking,
  busy,
  writable,
  save,
}: {
  tracking: Tracking;
  busy: boolean;
  writable: boolean;
  save: SaveTracking;
}) {
  const configured = tracking.source === 'configuration';
  return (
    <details className="cw-tracking-advanced">
      <summary>
        Opciones avanzadas <ChevronRight size={16} aria-hidden="true" />
      </summary>
      <div className="cw-tracking-details">
        <div className="cw-tracking-source">
          <span>{configured ? 'Configurado en Allin' : 'Valor importado del Maestro'}</span>
          {configured && writable && (
            <button className="text-button" disabled={busy} onClick={() => void save(null)}>
              Usar valor importado ({tracking.imported_enabled ? 'Sí' : 'No'})
            </button>
          )}
        </div>
        <p className="cw-caption">
          Se guarda al cambiar. Tras el recálculo, usa Actualizar datos para ver el cambio en tus
          consultas.
        </p>
        <p>
          El estado En uso / Fuera de uso de cada código se gestiona en Productos y uso. El
          historial de salidas se conserva.
        </p>
        {!writable && (
          <p className="cw-caption">Solo los administradores pueden cambiar esta configuración.</p>
        )}
      </div>
    </details>
  );
}

export function WorkspaceTracking({
  workspace,
  onPatch,
  busy,
  error,
  onReload,
}: {
  workspace?: WorkspaceData;
  onPatch: (change: WorkspacePatch) => Promise<unknown>;
  busy: boolean;
  error: Error | null;
  onReload: () => void;
}) {
  if (!workspace?.tracking)
    return error ? (
      <ErrorBox error={error} retry={onReload} />
    ) : (
      <Empty title="Cargando configuración…" />
    );
  const writable = canWrite();
  async function save(value: boolean | null) {
    try {
      await onPatch({ action: 'tracking', ficha_tracking: value });
    } catch {
      // Keep the last confirmed value; the parent retains and displays the error.
    }
  }
  return (
    <div className="cw-tracking" data-navigation-form aria-busy={busy}>
      <TrackingSwitch
        enabled={workspace.tracking.enabled}
        busy={busy}
        writable={writable}
        save={save}
      />
      <TrackingPublication publication={workspace.publication} />
      {error && <ErrorBox error={error} retry={onReload} />}
      <TrackingSource tracking={workspace.tracking} busy={busy} writable={writable} save={save} />
    </div>
  );
}
