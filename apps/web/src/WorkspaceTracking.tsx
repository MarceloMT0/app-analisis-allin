import type { WorkspaceData, WorkspacePatch } from './componentWorkspaceApi';
import { ChevronRight } from 'lucide-react';
import { canWrite } from './session';
import { Empty, ErrorBox } from './ui';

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
  const tracking = workspace?.tracking;
  if (!tracking)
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
            checked={tracking.enabled}
            disabled={busy || !writable}
            onChange={(event) => void save(event.target.checked)}
          />
          <strong role="status">{busy ? 'Guardando…' : tracking.enabled ? 'Sí' : 'No'}</strong>
        </span>
      </label>
      {workspace?.publication && workspace.publication.status !== 'updated' && (
        <p className="cw-caption" role="status">
          {workspace.publication.status === 'failed'
            ? 'No se pudo actualizar el seguimiento.'
            : workspace.publication.status === 'calculating'
              ? 'Actualizando el seguimiento…'
              : 'Actualización del seguimiento pendiente.'}
        </p>
      )}
      {error && <ErrorBox error={error} retry={onReload} />}
      <details className="cw-tracking-advanced">
        <summary>
          Opciones avanzadas <ChevronRight size={16} aria-hidden="true" />
        </summary>
        <div className="cw-tracking-details">
          <div className="cw-tracking-source">
            <span>
              {tracking.source === 'imported'
                ? 'Valor importado del Maestro'
                : 'Configurado en Allin'}
            </span>
            {tracking.source === 'configuration' && writable && (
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
            <p className="cw-caption">
              Solo los administradores pueden cambiar esta configuración.
            </p>
          )}
        </div>
      </details>
    </div>
  );
}
