import { useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { X } from 'lucide-react';
import { appApi, date, type ControlledComponentDetail } from './api';
import type { CompatibilityPolicy, ComponentVariant } from './technicalApi';
import { workspaceApi, type WorkspaceData, type WorkspacePatch } from './componentWorkspaceApi';
import { Empty, ErrorBox, Modal } from './ui';
import { useComponentHistory } from './useComponentHistory';

type DetachSelection = {
  component: string;
  system: string;
  expected_batch_key: string;
  expected_codes: string[];
  classification_versions: ControlledComponentDetail['classification_versions'];
};
export type WorkspaceDialog =
  | {
      type: 'new' | 'rename' | 'delete' | 'move' | 'keywords' | 'all-keywords' | 'history';
      variant?: ComponentVariant;
      code?: string;
    }
  | { type: 'detach-all'; selection: DetachSelection; variant?: never; code?: never };
type DialogProps = {
  dialog: WorkspaceDialog;
  component: string;
  system: string;
  data: ControlledComponentDetail;
  workspace: WorkspaceData;
  variants: ComponentVariant[];
  policies: CompatibilityPolicy[];
  optionsTriggerId: string;
  onPatch: (change: WorkspacePatch) => Promise<unknown>;
  onDetach: (selection: DetachSelection) => Promise<unknown>;
  onClose: () => void;
  onKeyword: (variant?: ComponentVariant) => void;
  onMove: (code: string, destination: string | ComponentVariant) => Promise<unknown>;
  onSaved: () => Promise<unknown>;
};

const variantPath = '/preventivos/componentes/compatibilidades/variantes';

function pendingPatterns(patterns: string[], input: string) {
  const next = input.trim();
  const exists = patterns.some(
    (pattern) => pattern.toLocaleLowerCase() === next.toLocaleLowerCase(),
  );
  const result = next && !exists ? [...patterns, next] : patterns;
  if (result.length > 20) throw new Error('Usa hasta 20 palabras clave.');
  return result;
}

function useDialogKeywords(initial: string[]) {
  const [patterns, setPatterns] = useState(initial);
  const [pattern, setPattern] = useState('');
  const [error, setError] = useState('');
  const dirty = Boolean(pattern.trim()) || JSON.stringify(patterns) !== JSON.stringify(initial);
  function update(value: string) {
    setPattern(value);
    setError('');
  }
  function add() {
    try {
      setPatterns(pendingPatterns(patterns, pattern));
      update('');
    } catch (cause) {
      setError((cause as Error).message);
    }
  }
  function remove(value: string) {
    setPatterns(patterns.filter((pattern) => pattern !== value));
  }
  return {
    pattern,
    patterns,
    error,
    dirty,
    add,
    update,
    remove,
    pending: () => pendingPatterns(patterns, pattern),
  };
}

function useDialogDraft({ dialog, workspace, policies }: DialogProps) {
  const [name, setName] = useState(dialog.variant?.name ?? '');
  const [destination, setDestination] = useState(
    () => policies.find((policy) => policy.code === dialog.code)?.variant_id ?? 'component',
  );
  const initial = dialog.variant ? (dialog.variant.keywords ?? []) : workspace.settings.keywords;
  const keywords = useDialogKeywords(initial);
  return { name, setName, destination, setDestination, keywords };
}
type DialogDraft = ReturnType<typeof useDialogDraft>;

function writeKeywords(props: DialogProps, patterns: string[]) {
  const variant = props.dialog.variant;
  if (!variant) return props.onPatch({ action: 'keywords', patterns });
  return appApi(variantPath + '/' + variant.id + '/palabras-clave', {
    method: 'PUT',
    body: JSON.stringify({ patterns, expected_version: variant.keyword_version ?? null }),
  });
}

function deleteVariant(variant: ComponentVariant, policies: CompatibilityPolicy[]) {
  const policyVersions = policies
    .filter((policy) => policy.variant_id === variant.id)
    .map((policy) => [policy.code, policy.version]);
  return workspaceApi('/variantes/' + variant.id + '/eliminar', {
    method: 'POST',
    body: JSON.stringify({
      expected_version: variant.version,
      policy_versions: Object.fromEntries(policyVersions),
    }),
  });
}

function writeVariant(props: DialogProps, name: string, previous?: ComponentVariant) {
  return appApi<ComponentVariant>(variantPath + (previous ? '/' + previous.id : ''), {
    method: previous ? 'PUT' : 'POST',
    body: JSON.stringify({
      component: props.component,
      system: props.system,
      name: name.trim(),
      expected_version: previous?.version ?? null,
      alternatives: previous?.alternatives ?? [],
      active: previous?.active ?? true,
    }),
  });
}

function useVariantWriter(props: DialogProps) {
  const client = useQueryClient();
  const created = useRef<ComponentVariant | null>(null);
  return async function save(name: string, previous?: ComponentVariant) {
    const value = created.current ?? (await writeVariant(props, name, previous));
    if (previous) return value;
    created.current = value;
    void client.invalidateQueries({ queryKey: ['compatibility'] });
    return props.dialog.code ? props.onMove(props.dialog.code, value) : value;
  };
}

function useDialogSave(props: DialogProps, draft: DialogDraft) {
  const write = useVariantWriter(props);
  const { dialog, policies, onMove, onSaved, onClose, onDetach } = props;
  return useMutation({
    mutationFn: async () => {
      switch (dialog.type) {
        case 'keywords':
          return writeKeywords(props, draft.keywords.pending());
        case 'delete':
          return deleteVariant(dialog.variant!, policies);
        case 'detach-all':
          return onDetach(dialog.selection);
        case 'move':
          return draft.destination === 'new'
            ? write(draft.name)
            : onMove(dialog.code!, draft.destination);
        case 'rename':
          return write(draft.name, dialog.variant);
        case 'new':
          return write(draft.name);
      }
    },
    onSuccess: async () => {
      await onSaved();
      onClose();
    },
  });
}

function VariantName({ draft, focus = false }: { draft: DialogDraft; focus?: boolean }) {
  return (
    <label>
      Nombre de la variante
      <input
        autoFocus={focus}
        required
        maxLength={300}
        value={draft.name}
        onChange={(event) => draft.setName(event.target.value)}
        placeholder={focus ? 'Ej. Filtro principal' : undefined}
      />
    </label>
  );
}

function MoveDestination({ props, draft }: { props: DialogProps; draft: DialogDraft }) {
  const { dialog, variants, data } = props;
  const destinations = [
    { id: 'component', name: 'Directamente en el componente' },
    ...variants.map(({ id, name }) => ({ id, name })),
    { id: 'new', name: 'Nueva variante' },
  ];
  if (data.group.codes.includes(dialog.code!)) {
    destinations.push({ id: 'unclassified', name: 'Sin clasificar · Desasociar' });
  }
  return (
    <>
      <fieldset className="cw-destination-options">
        <legend>Destino</legend>
        {destinations.map((scope) => (
          <label key={scope.id}>
            <input
              type="radio"
              name="destination"
              value={scope.id}
              checked={draft.destination === scope.id}
              onChange={() => draft.setDestination(scope.id)}
            />
            {scope.name}
          </label>
        ))}
      </fieldset>
      {draft.destination === 'new' && <VariantName draft={draft} />}
    </>
  );
}

function KeywordInput({ draft, busy }: { draft: DialogDraft['keywords']; busy: boolean }) {
  return (
    <label>
      Buscar en descripciones
      <div className="cw-keyword-input">
        <input
          aria-label="Nueva palabra clave"
          value={draft.pattern}
          maxLength={200}
          placeholder="*10*w*40*"
          disabled={busy}
          onChange={(event) => draft.update(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              draft.add();
            }
          }}
        />
        <button type="button" className="button secondary" disabled={busy} onClick={draft.add}>
          Añadir
        </button>
      </div>
    </label>
  );
}

function EditKeywords({ draft, busy }: { draft: DialogDraft['keywords']; busy: boolean }) {
  const { patterns, pattern, error, remove } = draft;
  return (
    <>
      <KeywordInput draft={draft} busy={busy} />
      <small className="cw-caption">
        Guardar incluye también el texto del campo. Usa Añadir para escribir varias búsquedas.
      </small>
      <div className="cw-pattern-list">
        {patterns.map((value) => (
          <span className="cw-tag" key={value}>
            {value}
            <button
              type="button"
              className="icon-button"
              aria-label={'Quitar ' + value}
              disabled={busy}
              onClick={() => remove(value)}
            >
              <X size={13} />
            </button>
          </span>
        ))}
      </div>
      {!patterns.length && !pattern.trim() && (
        <span className="cw-caption">Sin palabras clave</span>
      )}
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

function KeywordScopes({ props }: { props: DialogProps }) {
  const scopes = [
    { name: props.component, keywords: props.workspace.settings.keywords, variant: undefined },
    ...props.variants.map((variant) => ({
      name: variant.name,
      keywords: variant.keywords ?? [],
      variant,
    })),
  ];
  return (
    <div className="cw-keyword-scopes">
      {scopes.map((scope) => (
        <div key={scope.variant?.id ?? 'component'}>
          <div>
            <strong>{scope.name}</strong>
            <p className="cw-caption">{scope.keywords.join(' · ') || 'Sin palabras clave'}</p>
          </div>
          <button
            type="button"
            className="text-button"
            onClick={() => props.onKeyword(scope.variant)}
          >
            Editar
          </button>
        </div>
      ))}
    </div>
  );
}

type HistoryEntry = NonNullable<ReturnType<typeof useComponentHistory>['entries']>[number];

function relatedEntries(entries: HistoryEntry[], component: string, codes: string[]) {
  const catalog = new Set(codes);
  return entries.filter((entry) =>
    [entry.new_values, entry.previous_values].some(
      (value) =>
        value?.component === component ||
        value?.current_component === component ||
        catalog.has(String(value?.code)),
    ),
  );
}

const historyLabels = new Map([
  ['variant_deleted', 'Variante eliminada'],
  ['variant_saved', 'Variante actualizada'],
]);
const historyEntityLabels = new Map([
  ['code_state', 'Estado del código'],
  ['compatibility', 'Compatibilidad'],
]);

function historyTitle(entry: HistoryEntry) {
  if (entry.action === 'workspace_tracking') return 'Seguimiento en Ficha';
  if (entry.action.startsWith('workspace_')) return 'Configuración de componente';
  return (
    historyLabels.get(entry.action) ||
    historyEntityLabels.get(entry.entity_kind) ||
    'Cambio operativo'
  );
}

function historySubject(entry: HistoryEntry) {
  const { new_values: current, previous_values: previous } = entry;
  return String(current?.code ?? current?.name ?? previous?.name ?? '');
}

function HistoryTracking({ entry }: { entry: HistoryEntry }) {
  if (entry.action !== 'workspace_tracking') return null;
  const tracking = entry.new_values?.ficha_tracking;
  return <p>Controlar en Ficha: {tracking == null ? 'Valor importado' : tracking ? 'Sí' : 'No'}</p>;
}

function WorkspaceHistoryEntry({ entry }: { entry: HistoryEntry }) {
  return (
    <article>
      <strong>{historyTitle(entry)}</strong>
      <p>{historySubject(entry)}</p>
      <HistoryTracking entry={entry} />
      <small>
        {date(entry.occurred_at, true)} · {entry.actor}
      </small>
    </article>
  );
}

function HistoryPager({ history }: { history: ReturnType<typeof useComponentHistory> }) {
  if (!history.hasNextPage) return null;
  return (
    <button
      type="button"
      className="button secondary"
      disabled={history.isFetchingNextPage}
      onClick={() => void history.fetchNextPage()}
    >
      {history.isFetchingNextPage ? 'Cargando cambios…' : 'Mostrar más cambios'}
    </button>
  );
}

function WorkspaceHistory({ component, codes }: { component: string; codes: string[] }) {
  const history = useComponentHistory(true);
  const items = relatedEntries(history.entries ?? [], component, codes);
  return (
    <div className="cw-workspace-history">
      {history.error && (
        <ErrorBox error={history.error} retry={() => void history.fetchNextPage()} />
      )}
      {items.map((entry) => (
        <WorkspaceHistoryEntry entry={entry} key={entry.id} />
      ))}
      {history.isPending && <Empty title="Cargando historial…" />}
      {history.isSuccess && !items.length && (
        <Empty
          title={
            history.hasNextPage
              ? 'Sin cambios de este componente en los registros cargados'
              : 'Sin cambios registrados'
          }
        />
      )}
      <HistoryPager history={history} />
    </div>
  );
}

const titles: Record<WorkspaceDialog['type'], string> = {
  new: 'Nueva variante',
  rename: 'Cambiar nombre',
  delete: 'Eliminar variante',
  'detach-all': 'Desasociar todos los códigos',
  move: 'Mover',
  history: 'Historial',
  keywords: 'Palabras clave',
  'all-keywords': 'Palabras clave',
};
const saveLabels: Partial<Record<WorkspaceDialog['type'], string>> = {
  new: 'Crear variante',
  delete: 'Eliminar variante',
  'detach-all': 'Desasociar todos',
  move: 'Mover código',
  keywords: 'Guardar palabras clave',
};

function DeleteNotice({ props }: { props: DialogProps }) {
  const count = props.policies.filter(
    (policy) => policy.variant_id === props.dialog.variant!.id,
  ).length;
  return (
    <p>
      Sus {count} códigos quedarán directamente en <strong>{props.component}</strong>, sin variante.
    </p>
  );
}

function DialogContent({
  props,
  draft,
  busy,
}: {
  props: DialogProps;
  draft: DialogDraft;
  busy: boolean;
}) {
  switch (props.dialog.type) {
    case 'new':
    case 'rename':
      return <VariantName draft={draft} focus />;
    case 'delete':
      return <DeleteNotice props={props} />;
    case 'detach-all': {
      const count = props.dialog.selection.expected_codes.length;
      return (
        <p>
          {count === 1 ? 'El código pasará' : `Los ${count} códigos pasarán`} a{' '}
          <strong>Sin clasificar</strong>. El componente seguirá en el catálogo.
        </p>
      );
    }
    case 'move':
      return <MoveDestination props={props} draft={draft} />;
    case 'keywords':
      return <EditKeywords draft={draft.keywords} busy={busy} />;
    case 'all-keywords':
      return <KeywordScopes props={props} />;
    case 'history':
      return <WorkspaceHistory component={props.component} codes={props.data.group.codes} />;
  }
}

function DialogButtons({
  props,
  draft,
  pending,
}: {
  props: DialogProps;
  draft: DialogDraft;
  pending: boolean;
}) {
  const type = props.dialog.type;
  const detachAll = type === 'detach-all';
  const readOnly = type === 'all-keywords' || type === 'history';
  const blocked = pending || (type === 'keywords' && !draft.keywords.dirty);
  return (
    <div className="cw-inline-actions">
      <button
        type="button"
        className="button secondary"
        autoFocus={detachAll}
        disabled={pending}
        onClick={props.onClose}
      >
        {readOnly ? 'Cerrar' : 'Cancelar'}
      </button>
      {!readOnly && (
        <button className={detachAll ? 'button danger' : 'button primary'} disabled={blocked}>
          {pending ? 'Guardando…' : saveLabels[type] || 'Guardar'}
        </button>
      )}
    </div>
  );
}

export function WorkspaceDialogs(props: DialogProps) {
  const draft = useDialogDraft(props);
  const save = useDialogSave(props, draft);
  const { dialog, component, onClose } = props;
  const title = dialog.type === 'move' ? 'Mover ' + dialog.code : titles[dialog.type];
  return (
    <Modal
      title={title}
      description={dialog.variant?.name || component}
      open
      layer={1}
      busy={save.isPending}
      onClose={onClose}
      returnFocusId={dialog.type === 'detach-all' ? props.optionsTriggerId : undefined}
      wide={dialog.type === 'history'}
    >
      <form
        className="cw-form cw-punctual-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (!save.isPending) save.mutate();
        }}
      >
        <DialogContent props={props} draft={draft} busy={save.isPending} />
        {save.error && <ErrorBox error={save.error} />}
        <DialogButtons props={props} draft={draft} pending={save.isPending} />
      </form>
    </Modal>
  );
}
