import type { ComponentPropsWithoutRef, ReactNode } from 'react';
import type { WorkspaceCode, WorkspaceInbox } from './componentWorkspaceApi';
import { fleetPageCaption, fleetPageState } from './listControls';

const views = ['suggested', 'all', 'discarded'] as const;
type InboxView = (typeof views)[number];
type InboxDropHandlers = Pick<
  ComponentPropsWithoutRef<'aside'>,
  'onDragOver' | 'onDragLeave' | 'onDrop'
>;
const pageSize = 25;

function viewLabel(view: InboxView, counts?: WorkspaceInbox['counts']) {
  if (view === 'suggested') return `Sugeridos (${counts?.suggested ?? 0})`;
  if (view === 'discarded') return `Descartados (${counts?.discarded ?? 0})`;
  return 'Todos';
}

const emptyMessages: Partial<Record<string, string>> = {
  suggested: 'Sin sugerencias',
  discarded: 'Sin descartados',
};

function EmptyInbox({ view, showAll }: { view: string; showAll: () => void }) {
  return (
    <div className="cw-drop-placeholder">
      {emptyMessages[view] ?? 'Sin códigos pendientes'}
      {view === 'suggested' && (
        <button className="text-button" onClick={showAll}>
          Ver todos
        </button>
      )}
    </div>
  );
}

function InboxPager({
  inbox,
  pending,
  onPage,
}: {
  inbox: WorkspaceInbox;
  pending: boolean;
  onPage: (offset: number) => void;
}) {
  const page = fleetPageState(inbox.total, inbox.offset, pageSize, pending);
  if (inbox.total <= pageSize) return null;
  return (
    <div className="cw-inbox-pager">
      <button
        className="text-button"
        disabled={page.previousDisabled}
        onClick={() => onPage(page.previous)}
      >
        Anterior
      </button>
      <span className="cw-caption">{fleetPageCaption(page.range, String(inbox.total))}</span>
      <button
        className="text-button"
        disabled={page.nextDisabled}
        onClick={() => onPage(page.next)}
      >
        Siguiente
      </button>
    </div>
  );
}

function InboxResults({
  inbox,
  view,
  pending,
  renderCode,
  showAll,
}: {
  inbox?: WorkspaceInbox;
  view: string;
  pending: boolean;
  renderCode: (row: WorkspaceCode) => ReactNode;
  showAll: () => void;
}) {
  return (
    <div className="cw-inbox-codes">
      {pending && (
        <span className="cw-caption" role="status">
          Buscando…
        </span>
      )}
      {inbox?.items.map(renderCode)}
      {inbox?.total === 0 && !pending && <EmptyInbox view={view} showAll={showAll} />}
    </div>
  );
}

export function WorkspaceInboxPanel({
  inbox,
  view,
  pending,
  highlighted,
  drop,
  variantCount,
  canEditKeywords,
  renderCode,
  onView,
  onPage,
  onKeywords,
}: {
  inbox?: WorkspaceInbox;
  view: string;
  pending: boolean;
  highlighted: boolean;
  drop: InboxDropHandlers;
  variantCount: number;
  canEditKeywords: boolean;
  renderCode: (row: WorkspaceCode) => ReactNode;
  onView: (view: InboxView) => void;
  onPage: (offset: number) => void;
  onKeywords: () => void;
}) {
  return (
    <aside
      className={`cw-inbox ${highlighted ? 'cw-drop-hover' : ''}`}
      aria-label="Sin clasificar"
      {...drop}
    >
      <div className="cw-inbox-title">
        <h3>Sin clasificar</h3>
        <span className="cw-caption">{inbox?.counts.all ?? '…'}</span>
      </div>
      <div className="cw-source-tabs">
        {views.map((option) => (
          <button aria-pressed={option === view} key={option} onClick={() => onView(option)}>
            {viewLabel(option, inbox?.counts)}
          </button>
        ))}
      </div>
      <div className="cw-inbox-keywords">
        <span className="cw-caption">{variantCount ? 'Componente y variantes' : 'Componente'}</span>
        <button className="text-button" disabled={!canEditKeywords} onClick={onKeywords}>
          Palabras clave
        </button>
      </div>
      <InboxResults
        inbox={inbox}
        view={view}
        pending={pending}
        renderCode={renderCode}
        showAll={() => onView('all')}
      />
      {inbox && <InboxPager inbox={inbox} pending={pending} onPage={onPage} />}
    </aside>
  );
}
