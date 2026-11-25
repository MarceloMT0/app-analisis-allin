import { GripVertical } from 'lucide-react';
import type { ControlledComponentDetail } from './api';
import type { WorkspaceCode } from './componentWorkspaceApi';
import type { CompatibilityPolicy, ComponentVariant } from './technicalApi';
import { WorkspaceMenu } from './WorkspaceMenu';

type CodeTile = {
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
};

function codeTileDescription({ source, row, id }: CodeTile) {
  if (source?.description) return source.description;
  const erp = row?.erp_descriptions[0]?.description;
  return erp || row?.item.erp_name || id;
}

function codeTileActive({ source, row }: CodeTile) {
  return source ? source.is_active : row?.item.is_active !== false;
}

function AssociatedCodeMenu({ tile }: { tile: CodeTile }) {
  return (
    <WorkspaceMenu label={`Opciones de ${tile.id}`}>
      <button onClick={tile.onChooseDestination}>Mover a…</button>
      <button onClick={() => tile.onCompatibility('rule')}>Compatibilidad…</button>
      <button onClick={tile.onFrequency}>Frecuencia…</button>
      <button onClick={() => tile.onCompatibility('vehicles')}>Vehículos</button>
      <button onClick={tile.onDetails}>Ver detalle</button>
      <button onClick={() => tile.onMove('unclassified')} disabled={tile.tileBusy}>
        Desasociar
      </button>
    </WorkspaceMenu>
  );
}

function CodeTileHeading({ tile, active }: { tile: CodeTile; active: boolean }) {
  const { id, tileBusy, onActivity, source } = tile;
  return (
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
        <strong>{codeTileDescription(tile)}</strong>
        <small>{id}</small>
      </div>
      {!source && <AssociatedCodeMenu tile={tile} />}
    </div>
  );
}

function compatibilityBadge(policy?: CompatibilityPolicy) {
  if (!policy) return null;
  if (policy.association_conflict)
    return <span className="cw-tag cw-out-of-use">Revisar asociación</span>;
  if (
    policy.active &&
    !policy.inherit_variant &&
    !policy.inherited_component &&
    policy.alternatives.length
  ) {
    return <span className="cw-tag">Compatibilidad específica</span>;
  }
  return null;
}

function CodeTileTags({
  active,
  policy,
  ownFrequency,
}: {
  active: boolean;
  policy?: CompatibilityPolicy;
  ownFrequency: boolean;
}) {
  return (
    <div className="cw-tags">
      {!active && <span className="cw-tag cw-out-of-use">Fuera de uso</span>}
      {compatibilityBadge(policy)}
      {ownFrequency && <span className="cw-tag">Frecuencia específica</span>}
    </div>
  );
}

function destinationLabel(destination: string, variants: ComponentVariant[]) {
  if (destination === 'component') return 'Asociar sin variante';
  return (
    'Asociar a ' + (variants.find((variant) => variant.id === destination)?.name ?? 'variante')
  );
}

function SuggestedDestinations({ tile, destinations }: { tile: CodeTile; destinations: string[] }) {
  const { tileBusy, onMove, onChooseDestination, variants } = tile;
  return (
    <div className="cw-quick-actions">
      {destinations.length ? (
        destinations.map((destination) => (
          <button
            className="button secondary"
            disabled={tileBusy}
            key={destination}
            onClick={() => onMove(destination)}
          >
            {destinationLabel(destination, variants)}
          </button>
        ))
      ) : (
        <button className="button secondary" disabled={tileBusy} onClick={onChooseDestination}>
          Clasificar…
        </button>
      )}
    </div>
  );
}

function SuggestedCodeActions({ tile, active }: { tile: CodeTile; active: boolean }) {
  const { source, tileBusy, onDismiss } = tile;
  if (!source || !active) return null;
  return (
    <div className="cw-tile-actions">
      {source.dismissed ? (
        <button className="button secondary" disabled={tileBusy} onClick={() => onDismiss(false)}>
          Volver a sugerir
        </button>
      ) : (
        <>
          <SuggestedDestinations tile={tile} destinations={source.destinations} />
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
  );
}

export function WorkspaceCodeTile(tile: CodeTile) {
  const { id, dragging, tileBusy, policy, ownFrequency, onDragStart, onDragEnd } = tile;
  const active = codeTileActive(tile);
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
      <CodeTileHeading tile={tile} active={active} />
      <CodeTileTags active={active} policy={policy} ownFrequency={ownFrequency} />
      <SuggestedCodeActions tile={tile} active={active} />
    </article>
  );
}
