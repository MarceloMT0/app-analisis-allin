import { GripVertical } from 'lucide-react';
import type { ControlledComponentDetail } from './api';
import type { WorkspaceCode } from './componentWorkspaceApi';
import type { CompatibilityPolicy, ComponentVariant } from './technicalApi';
import { WorkspaceMenu } from './WorkspaceMenu';

export function WorkspaceCodeTile({
  id,
  row,
  source,
  policy,
  variants,
  tileBusy,
  dragging,
  ownFrequency,
  onDragStart,
  onDragEnd,
  onActivity,
  onMove,
  onChooseDestination,
  onCompatibility,
  onFrequency,
  onDetails,
  onDismiss,
}: {
  id: string;
  row?: ControlledComponentDetail['codes'][number];
  source?: WorkspaceCode;
  policy?: CompatibilityPolicy;
  variants: ComponentVariant[];
  tileBusy: boolean;
  dragging: boolean;
  ownFrequency: boolean;
  onDragStart: () => void;
  onDragEnd: () => void;
  onActivity: (active: boolean) => void;
  onMove: (destination: string) => void;
  onChooseDestination: () => void;
  onCompatibility: (view: 'rule' | 'vehicles') => void;
  onFrequency: () => void;
  onDetails: () => void;
  onDismiss: (dismissed: boolean) => void;
}) {
  const item = row?.item;
  const active = source ? source.is_active : item?.is_active !== false;
  const description =
    source?.description || row?.erp_descriptions[0]?.description || item?.erp_name || id;
  const own =
    policy?.active &&
    !policy.inherit_variant &&
    !policy.inherited_component &&
    policy.alternatives.length > 0;
  return (
    <article
      className={`cw-tile ${active ? '' : 'cw-tile-inactive'} ${dragging ? 'cw-dragging' : ''}`}
      data-code={id}
      draggable={active && !tileBusy}
      onDragStart={(event) => {
        event.dataTransfer.setData('application/x-allin-code', id);
        event.dataTransfer.effectAllowed = 'move';
        onDragStart();
      }}
      onDragEnd={onDragEnd}
    >
      <div className="cw-tile-heading">
        <GripVertical size={16} className="cw-grip" aria-hidden="true" />
        <input
          type="checkbox"
          checked={active}
          aria-label={`En uso: ${id}`}
          disabled={tileBusy}
          title={active ? 'Desmarcar para dejar fuera de uso' : 'Marcar para reactivar'}
          onChange={(event) => onActivity(event.target.checked)}
        />
        <div className="cw-tile-identity">
          <strong>{description}</strong>
          <small>{id}</small>
        </div>
        {!source && (
          <WorkspaceMenu label={`Opciones de ${id}`}>
            <button onClick={onChooseDestination}>Mover a…</button>
            <button onClick={() => onCompatibility('rule')}>Compatibilidad…</button>
            <button onClick={onFrequency}>Frecuencia…</button>
            <button onClick={() => onCompatibility('vehicles')}>Vehículos</button>
            <button onClick={onDetails}>Ver detalle</button>
            <button onClick={() => onMove('unclassified')} disabled={tileBusy}>
              Desasociar
            </button>
          </WorkspaceMenu>
        )}
      </div>
      <div className="cw-tags">
        {!active && <span className="cw-tag cw-out-of-use">Fuera de uso</span>}
        {policy?.association_conflict ? (
          <span className="cw-tag cw-out-of-use">Revisar asociación</span>
        ) : own ? (
          <span className="cw-tag">Compatibilidad específica</span>
        ) : null}
        {ownFrequency && <span className="cw-tag">Frecuencia específica</span>}
      </div>
      {source && active && (
        <div className="cw-tile-actions">
          {source.dismissed ? (
            <button
              className="button secondary"
              disabled={tileBusy}
              onClick={() => onDismiss(false)}
            >
              Volver a sugerir
            </button>
          ) : (
            <>
              <div className="cw-quick-actions">
                {source.destinations.length ? (
                  source.destinations.map((destination) => (
                    <button
                      className="button secondary"
                      disabled={tileBusy}
                      key={destination}
                      onClick={() => onMove(destination)}
                    >
                      {destination === 'component'
                        ? 'Asociar sin variante'
                        : 'Asociar a ' +
                          (variants.find((v) => v.id === destination)?.name ?? 'variante')}
                    </button>
                  ))
                ) : (
                  <button
                    className="button secondary"
                    disabled={tileBusy}
                    onClick={onChooseDestination}
                  >
                    Clasificar…
                  </button>
                )}
              </div>
              <button
                className="text-button cw-quiet"
                disabled={tileBusy}
                onClick={() => onDismiss(true)}
              >
                Descartar
              </button>
            </>
          )}
        </div>
      )}
    </article>
  );
}
