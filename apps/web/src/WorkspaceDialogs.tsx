import { useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { X } from 'lucide-react';
import { appApi, date, type ControlledComponentDetail } from './api';
import type { CompatibilityPolicy, ComponentVariant } from './technicalApi';
import { workspaceApi, type WorkspaceData, type WorkspacePatch } from './componentWorkspaceApi';
import { Empty, ErrorBox, Modal } from './ui';
import { useComponentHistory } from './useComponentHistory';

export type WorkspaceDialog = {
  type: 'new' | 'rename' | 'delete' | 'move' | 'keywords' | 'all-keywords' | 'history';
  variant?: ComponentVariant;
  code?: string;
};
export function WorkspaceDialogs({
  dialog,
  component,
  system,
  data,
  workspace,
  variants,
  policies,
  onPatch,
  onClose,
  onKeyword,
  onMove,
  onSaved,
}: {
  dialog: WorkspaceDialog;
  component: string;
  system: string;
  data: ControlledComponentDetail;
  workspace: WorkspaceData;
  variants: ComponentVariant[];
  policies: CompatibilityPolicy[];
  onPatch: (change: WorkspacePatch) => Promise<unknown>;
  onClose: () => void;
  onKeyword: (variant?: ComponentVariant) => void;
  onMove: (code: string, destination: string) => Promise<unknown>;
  onSaved: () => Promise<unknown>;
}) {
  const client = useQueryClient();
  const [name, setName] = useState(dialog.variant?.name ?? '');
  const [destination, setDestination] = useState(
    policies.find((p) => p.code === dialog.code)?.variant_id ?? 'component',
  );
  const initialPatterns = dialog.variant
    ? (dialog.variant.keywords ?? [])
    : workspace.settings.keywords;
  const [patterns, setPatterns] = useState(initialPatterns);
  const [pattern, setPattern] = useState(''),
    [error, setError] = useState('');
  const keywordDirty =
    Boolean(pattern.trim()) || JSON.stringify(patterns) !== JSON.stringify(initialPatterns);
  function pendingPatterns() {
    const next = pattern.trim();
    const result =
      next && !patterns.some((p) => p.toLocaleLowerCase() === next.toLocaleLowerCase())
        ? [...patterns, next]
        : patterns;
    if (result.length > 20) throw new Error('Usa hasta 20 palabras clave.');
    return result;
  }
  const created = useRef<ComponentVariant | null>(null);
  const history = useComponentHistory(dialog.type === 'history');
  const save = useMutation({
    mutationFn: async () => {
      if (dialog.type === 'keywords') {
        const nextPatterns = pendingPatterns();
        if (dialog.variant)
          return appApi(
            '/preventivos/componentes/compatibilidades/variantes/' +
              dialog.variant.id +
              '/palabras-clave',
            {
              method: 'PUT',
              body: JSON.stringify({
                patterns: nextPatterns,
                expected_version: dialog.variant.keyword_version ?? null,
              }),
            },
          );
        return onPatch({ action: 'keywords', patterns: nextPatterns });
      }
      if (dialog.type === 'delete')
        return workspaceApi('/variantes/' + dialog.variant!.id + '/eliminar', {
          method: 'POST',
          body: JSON.stringify({
            expected_version: dialog.variant!.version,
            policy_versions: Object.fromEntries(
              policies
                .filter((p) => p.variant_id === dialog.variant!.id)
                .map((p) => [p.code, p.version]),
            ),
          }),
        });
      if (dialog.type === 'move' && destination !== 'new') return onMove(dialog.code!, destination);
      if (dialog.type === 'new' || dialog.type === 'rename' || destination === 'new') {
        const previous = dialog.type === 'rename' ? dialog.variant : null;
        const value =
          created.current ??
          (await appApi<ComponentVariant>(
            '/preventivos/componentes/compatibilidades/variantes' +
              (previous ? '/' + previous.id : ''),
            {
              method: previous ? 'PUT' : 'POST',
              body: JSON.stringify({
                component,
                system,
                name: name.trim(),
                expected_version: previous?.version ?? null,
                alternatives: previous?.alternatives ?? [],
                active: previous?.active ?? true,
              }),
            },
          ));
        if (!previous) {
          created.current = value;
          void client.invalidateQueries({ queryKey: ['compatibility'] });
        }
        if (dialog.code && !previous) return onMove(dialog.code, value.id);
        return value;
      }
    },
    onSuccess: async () => {
      await onSaved();
      onClose();
    },
  });
  function addPattern() {
    try {
      setPatterns(pendingPatterns());
      setPattern('');
      setError('');
    } catch (reason) {
      setError((reason as Error).message);
    }
  }
  const title =
    dialog.type === 'new'
      ? 'Nueva variante'
      : dialog.type === 'rename'
        ? 'Cambiar nombre'
        : dialog.type === 'delete'
          ? 'Eliminar variante'
          : dialog.type === 'move'
            ? 'Mover ' + dialog.code
            : dialog.type === 'history'
              ? 'Historial'
              : 'Palabras clave';
  const historyItems =
    history.entries?.filter((entry) =>
      [entry.new_values, entry.previous_values].some(
        (value) =>
          value?.component === component ||
          value?.current_component === component ||
          data.group.codes.includes(String(value?.code)),
      ),
    ) ?? [];
  return (
    <Modal
      title={title}
      description={dialog.variant?.name || component}
      open
      layer={1}
      busy={save.isPending}
      onClose={onClose}
      wide={dialog.type === 'history'}
    >
      <form
        className="cw-form cw-punctual-form"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        {(dialog.type === 'new' || dialog.type === 'rename') && (
          <label>
            Nombre de la variante
            <input
              autoFocus
              required
              maxLength={300}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Ej. Filtro principal"
            />
          </label>
        )}
        {dialog.type === 'delete' && (
          <p>
            Sus {policies.filter((p) => p.variant_id === dialog.variant!.id).length} códigos
            quedarán directamente en <strong>{component}</strong>, sin variante.
          </p>
        )}
        {dialog.type === 'move' && (
          <>
            <fieldset className="cw-destination-options">
              <legend>Destino</legend>
              {[
                { id: 'component', name: 'Directamente en el componente' },
                ...variants.map((v) => ({ id: v.id, name: v.name })),
                { id: 'new', name: 'Nueva variante' },
                ...(data.group.codes.includes(dialog.code!)
                  ? [{ id: 'unclassified', name: 'Sin clasificar · Desasociar' }]
                  : []),
              ].map((scope) => (
                <label key={scope.id}>
                  <input
                    type="radio"
                    name="destination"
                    value={scope.id}
                    checked={destination === scope.id}
                    onChange={() => setDestination(scope.id)}
                  />
                  {scope.name}
                </label>
              ))}
            </fieldset>
            {destination === 'new' && (
              <label>
                Nombre de la variante
                <input
                  required
                  maxLength={300}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
            )}
          </>
        )}
        {dialog.type === 'keywords' && (
          <>
            <label>
              Buscar en descripciones
              <div className="cw-keyword-input">
                <input
                  aria-label="Nueva palabra clave"
                  value={pattern}
                  maxLength={200}
                  placeholder="*10*w*40*"
                  disabled={save.isPending}
                  onChange={(e) => {
                    setPattern(e.target.value);
                    setError('');
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      addPattern();
                    }
                  }}
                />
                <button
                  type="button"
                  className="button secondary"
                  disabled={save.isPending}
                  onClick={addPattern}
                >
                  Añadir
                </button>
              </div>
            </label>
            <small className="cw-caption">
              Guardar incluye también el texto del campo. Usa Añadir para escribir varias búsquedas.
            </small>
            <div className="cw-pattern-list">
              {patterns.map((p) => (
                <span className="cw-tag" key={p}>
                  {p}
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={'Quitar ' + p}
                    disabled={save.isPending}
                    onClick={() => setPatterns(patterns.filter((value) => value !== p))}
                  >
                    <X size={13} />
                  </button>
                </span>
              ))}
            </div>
            {!patterns.length && !pattern.trim() && (
              <span className="cw-caption">Sin palabras clave</span>
            )}
          </>
        )}
        {dialog.type === 'all-keywords' && (
          <div className="cw-keyword-scopes">
            {[
              { name: component, keywords: workspace.settings.keywords, variant: undefined },
              ...variants.map((v) => ({ name: v.name, keywords: v.keywords ?? [], variant: v })),
            ].map((scope) => (
              <div key={scope.variant?.id ?? 'component'}>
                <div>
                  <strong>{scope.name}</strong>
                  <p className="cw-caption">{scope.keywords.join(' · ') || 'Sin palabras clave'}</p>
                </div>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => onKeyword(scope.variant)}
                >
                  Editar
                </button>
              </div>
            ))}
          </div>
        )}
        {dialog.type === 'history' && (
          <div className="cw-workspace-history">
            {history.error && (
              <ErrorBox error={history.error} retry={() => void history.fetchNextPage()} />
            )}{' '}
            {historyItems.map((entry) => (
              <article key={entry.id}>
                <strong>
                  {entry.action === 'workspace_tracking'
                    ? 'Seguimiento en Ficha'
                    : entry.action.startsWith('workspace_')
                      ? 'Configuración de componente'
                      : entry.action === 'variant_deleted'
                        ? 'Variante eliminada'
                        : entry.action === 'variant_saved'
                          ? 'Variante actualizada'
                          : entry.entity_kind === 'code_state'
                            ? 'Estado del código'
                            : entry.entity_kind === 'compatibility'
                              ? 'Compatibilidad'
                              : 'Cambio operativo'}
                </strong>
                <p>
                  {String(
                    entry.new_values?.code ??
                      entry.new_values?.name ??
                      entry.previous_values?.name ??
                      '',
                  )}
                </p>
                {entry.action === 'workspace_tracking' && (
                  <p>
                    Controlar en Ficha:{' '}
                    {entry.new_values?.ficha_tracking == null
                      ? 'Valor importado'
                      : entry.new_values.ficha_tracking
                        ? 'Sí'
                        : 'No'}
                  </p>
                )}
                <small>
                  {date(entry.occurred_at, true)} · {entry.actor}
                </small>
              </article>
            ))}
            {history.isPending && <Empty title="Cargando historial…" />}
            {history.isSuccess && !historyItems.length && (
              <Empty
                title={
                  history.hasNextPage
                    ? 'Sin cambios de este componente en los registros cargados'
                    : 'Sin cambios registrados'
                }
              />
            )}
            {history.hasNextPage && (
              <button
                type="button"
                className="button secondary"
                disabled={history.isFetchingNextPage}
                onClick={() => void history.fetchNextPage()}
              >
                {history.isFetchingNextPage ? 'Cargando cambios…' : 'Mostrar más cambios'}
              </button>
            )}
          </div>
        )}
        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}
        {save.error && <ErrorBox error={save.error} />}
        <div className="cw-inline-actions">
          <button
            type="button"
            className="button secondary"
            disabled={save.isPending}
            onClick={onClose}
          >
            {dialog.type === 'all-keywords' || dialog.type === 'history' ? 'Cerrar' : 'Cancelar'}
          </button>
          {!['all-keywords', 'history'].includes(dialog.type) && (
            <button
              className="button primary"
              disabled={save.isPending || (dialog.type === 'keywords' && !keywordDirty)}
            >
              {save.isPending
                ? 'Guardando…'
                : dialog.type === 'delete'
                  ? 'Eliminar variante'
                  : dialog.type === 'keywords'
                    ? 'Guardar palabras clave'
                    : dialog.type === 'move'
                      ? 'Mover código'
                      : dialog.type === 'new'
                        ? 'Crear variante'
                        : 'Guardar'}
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}
