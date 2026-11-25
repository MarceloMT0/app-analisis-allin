import { useEffect, useMemo, useRef, useState } from 'react';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Check, GripVertical, LoaderCircle, Plus, Search } from 'lucide-react';
import { api, date, type ControlledComponentDetail, type ControlledComponentPanel } from './api';
import { DetailTabs, Empty, ErrorBox } from './ui';
import { WorkspaceEditor, type Change, type Editor } from './WorkspaceComponentEditor';
import {
  CodeCompatibilityDialog,
  CodeCompatibilitySummary,
  ComponentRuleDialog,
  VariantCompatibilityDialog,
  useComponentCompatibility,
} from './TechnicalCompatibility';
import { WorkspaceMenu } from './WorkspaceMenu';
import { OilProposals } from './OilProposals';
import { WorkspaceFrequencies } from './WorkspaceFrequencies';
import { WorkspacePlan } from './WorkspacePlan';
import { WorkspaceConsumption } from './WorkspaceConsumption';
import { WorkspaceTracking } from './WorkspaceTracking';
import { WorkspaceDialogs, type WorkspaceDialog } from './WorkspaceDialogs';
import {
  workspaceApi,
  type WorkspaceCode,
  type WorkspaceData,
  type WorkspacePatch,
} from './componentWorkspaceApi';
import type { CompatibilityPolicy, ComponentVariant } from './technicalApi';
import './styles/component-board.css';
import { navigate, useViewState } from './navigation';
import { DetailFrame } from './DetailFrame';
import { textSearch, searchHint } from './textSearch';

export function ComponentWorkspace({
  component,
  panel,
  onClose,
  onSaved,
  onRenamed,
  onCode,
  page = false,
  expectedSystem,
}: {
  component: string;
  panel?: ControlledComponentPanel;
  onClose: () => void;
  onSaved: (message: string) => void;
  onRenamed: (name: string, system?: string) => void;
  onCode: (code: string) => void;
  page?: boolean;
  expectedSystem?: string | null;
}) {
  const client = useQueryClient(),
    root = useRef<HTMLDivElement>(null);
  const [frequencyCode, setFrequencyCode] = useViewState('frequencyCode', '');
  const [localTab, setLocalTab] = useState(frequencyCode ? 'frequencies' : 'products'),
    [localQuery, setLocalQuery] = useState(''),
    [search, setSearch] = useState('');
  const [localInboxView, setLocalInboxView] = useState('suggested'),
    [localOffset, setLocalOffset] = useState(0);
  const [section] = useViewState('section', 'productos');
  const [inboxQuery, setInboxQuery] = useViewState('inboxQuery', '');
  const [urlInboxView, setUrlInboxView] = useViewState('inboxView', 'suggested');
  const [inboxOffset, setInboxOffset] = useViewState('inboxOffset', 0);
  const query = page ? inboxQuery : localQuery;
  const setQuery = page ? setInboxQuery : setLocalQuery;
  const inboxView = page ? urlInboxView : localInboxView;
  const setInboxView = page ? setUrlInboxView : setLocalInboxView;
  const offset = page ? inboxOffset : localOffset;
  const setOffset = page ? setInboxOffset : setLocalOffset;
  const tab = page
    ? frequencyCode || section === 'frecuencias'
      ? 'frequencies'
      : section === 'control-salidas'
        ? 'consumption'
        : section === 'configuracion'
          ? 'configuration'
          : section === 'plan-preventivo'
            ? 'plan'
            : 'products'
    : localTab;
  function setTab(value: string, code?: string) {
    if (!page) {
      setLocalTab(value);
      return;
    }
    const url = new URL(window.location.href);
    url.searchParams.set(
      'section',
      value === 'frequencies'
        ? 'frecuencias'
        : value === 'consumption'
          ? 'control-salidas'
          : value === 'configuration'
            ? 'configuracion'
            : value === 'plan'
              ? 'plan-preventivo'
              : 'productos',
    );
    url.searchParams.delete('frequencyCode');
    url.searchParams.delete('frequencyFamily');
    if (code) url.searchParams.set('frequencyCode', code);
    navigate(url.pathname + url.search, false);
  }
  const [dragging, setDragging] = useState<string | null>(null),
    [hover, setHover] = useState('');
  const [editor, setEditor] = useState<Editor | null>(null),
    [dialog, setDialog] = useState<WorkspaceDialog | null>(null);
  const [variantEditor, setVariantEditor] = useState<ComponentVariant | null>(null);
  const [componentRule, setComponentRule] = useState(false);
  const [compatibilityCode, setCompatibilityCode] = useViewState('compatibilityCode', '');
  const [compatibilityView, setCompatibilityView] = useState('rule');
  const detail = useQuery({
    queryKey: ['controlled-component-detail', component],
    queryFn: ({ signal }) =>
      api<ControlledComponentDetail>(
        '/componentes/agrupados/detalle?component=' + encodeURIComponent(component),
        { signal },
      ),
  });
  const compatibility = useComponentCompatibility(component),
    data = detail.data;
  const listedGroup = panel?.items.find((row) => row.component === component);
  const knownGroup = data?.group ?? listedGroup;
  const system =
    knownGroup?.system || (knownGroup?.systems.length === 1 ? knownGroup.systems[0] : '') || '';
  const canReadSettings = !!component && (!!system || knownGroup?.systems.length === 0);
  const [proposalsOpen, setProposalsOpen] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(query), 250);
    return () => window.clearTimeout(timer);
  }, [query]);
  useEffect(() => {
    const outside = (event: PointerEvent) => {
      const current = (event.target as HTMLElement).closest('details.cw-menu');
      root.current
        ?.querySelectorAll<HTMLDetailsElement>('details.cw-menu[open]')
        .forEach((menu) => {
          if (menu !== current) menu.open = false;
        });
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      const menus = root.current?.querySelectorAll<HTMLDetailsElement>('details.cw-menu[open]');
      if (!menus?.length) return;
      event.preventDefault();
      event.stopPropagation();
      menus.forEach((menu) => (menu.open = false));
      menus[0].querySelector<HTMLElement>('summary')?.focus();
    };
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape, true);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape, true);
    };
  }, []);
  const workspace = useQuery({
    queryKey: ['component-workspace', component, system, search, inboxView, offset],
    queryFn: ({ signal }) =>
      workspaceApi<WorkspaceData>(
        '/bandeja?' +
          new URLSearchParams({
            component,
            system,
            query: search,
            view: inboxView,
            offset: String(offset),
          }),
        { signal },
      ),
    enabled: !!component && !!system,
    placeholderData: keepPreviousData,
  });
  const settings = useQuery({
    queryKey: ['component-workspace-configuration', component, system],
    queryFn: ({ signal }) =>
      workspaceApi<WorkspaceData>('/configuracion?' + new URLSearchParams({ component, system }), {
        signal,
      }),
    enabled: canReadSettings,
  });
  const publishedCalculation = settings.data?.publication?.calculation_id;
  useEffect(() => {
    if (!publishedCalculation) return;
    void client.invalidateQueries({ queryKey: ['component-recent-outputs', component] });
  }, [client, component, publishedCalculation]);
  const variants = compatibility.panel.data?.variants ?? [],
    policies = compatibility.panel.data?.policies ?? [];
  const sourceByCode = useMemo(
    () => new Map(data?.codes.map((row) => [row.item.code, row]) ?? []),
    [data],
  );
  const policyByCode = useMemo(() => new Map(policies.map((row) => [row.code, row])), [policies]);
  const configuration = settings.data
    ? {
        ...settings.data,
        ...(workspace.data?.batch_key === settings.data.batch_key ? workspace.data : {}),
      }
    : undefined;
  async function refresh(message?: string) {
    await Promise.all(
      [
        'controlled-component-detail',
        'component-detail',
        'component-workspace',
        'component-workspace-configuration',
        'compatibility',
        'components-history',
        'component-recent-outputs',
        'component-minimum-quantities',
        'component-family-plans',
      ].map((key) => client.invalidateQueries({ queryKey: [key] })),
    );
    if (message) onSaved(message);
  }
  const command = useMutation({
    mutationFn: (operation: { run: () => Promise<unknown>; message: string }) => operation.run(),
    onSuccess: async (_value, operation) => {
      await refresh(operation.message);
    },
    retry: false,
  });
  const configure = useMutation({
    mutationFn: (change: WorkspacePatch) =>
      workspaceApi('/configuracion', {
        method: 'PATCH',
        body: JSON.stringify({
          component,
          system,
          expected_version: configuration?.settings.version ?? null,
          ...change,
        }),
      }),
    onSuccess: async () => {
      await refresh('Configuración guardada.');
    },
  });
  const patch = (change: WorkspacePatch) => configure.mutateAsync(change);
  const busy = command.isPending || configure.isPending;
  async function grouped(change: Change) {
    if (!data) throw new Error('Espera a que cargue el componente.');
    const result = await api<ControlledComponentDetail>('/componentes/agrupados/correccion', {
      method: 'POST',
      body: JSON.stringify({
        current_component: component,
        component,
        system,
        codes: data.group.codes,
        expected_codes: data.group.codes,
        classification_versions: data.classification_versions,
        frequencies: [],
        output_quota_policies: data.output_quota_policies.map(
          ({ version, reason: _reason, effective_limit: _limit, ...rest }) => ({
            ...rest,
            expected_version: version,
          }),
        ),
        expected_output_quota_versions: Object.fromEntries(
          data.output_quota_policies.map((row) => [row.family, row.version]),
        ),
        recalculate: true,
        ...change,
      }),
    });
    client.setQueryData(['controlled-component-detail', result.group.component], result);
    if (result.group.component !== component || result.group.system !== system)
      onRenamed(result.group.component, result.group.system);
    return result;
  }
  async function move(id: string, destination: string) {
    if (!data || !configuration) throw new Error('Actualiza el componente antes de mover.');
    const source = configuration.items.find((row) => row.code === id),
      variant = variants.find((v) => v.id === destination);
    if (destination === 'unclassified')
      return grouped({ codes: data.group.codes.filter((code) => code !== id) });
    if (!sourceByCode.has(id)) {
      if (!source) throw new Error('El código cambió. Actualiza Sin clasificar.');
      return grouped({
        codes: [...data.group.codes, id],
        expected_batch_key: configuration.batch_key,
        require_unclassified_codes: [id],
        classification_versions: {
          ...data.classification_versions,
          [id]: source.classification_version,
        },
        variant_assignments: variant
          ? [
              {
                code: id,
                variant_id: variant.id,
                variant_expected_version: variant.version,
                expected_version: source.policy_version,
              },
            ]
          : [],
      });
    }
    return workspaceApi('/mover', {
      method: 'POST',
      body: JSON.stringify({
        component,
        system,
        code: id,
        variant_id: variant?.id ?? null,
        variant_expected_version: variant?.version ?? null,
        expected_version: policyByCode.get(id)?.version || null,
      }),
    });
  }
  function moveNow(id: string, destination: string) {
    if (destination === 'new') {
      setDialog({ type: 'new', code: id });
      return;
    }
    command.mutate({
      run: () => move(id, destination),
      message:
        destination === 'unclassified' ? 'Código devuelto a Sin clasificar.' : 'Código asociado.',
    });
  }
  function editFrequency(code: string) {
    if (page) {
      setTab('frequencies', code);
      return;
    }
    setFrequencyCode(code);
    setTab('frequencies');
  }
  function codeTile(id: string, source?: WorkspaceCode) {
    const row = sourceByCode.get(id),
      item = row?.item,
      policy = policyByCode.get(id);
    const tileBusy = busy || (!!source && (workspace.isFetching || workspace.isPlaceholderData));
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
        className={`cw-tile ${active ? '' : 'cw-tile-inactive'} ${dragging === id ? 'cw-dragging' : ''}`}
        key={id}
        data-code={id}
        draggable={active && !tileBusy}
        onDragStart={(event) => {
          event.dataTransfer.setData('application/x-allin-code', id);
          event.dataTransfer.effectAllowed = 'move';
          setDragging(id);
        }}
        onDragEnd={() => {
          setDragging(null);
          setHover('');
        }}
      >
        <div className="cw-tile-heading">
          <GripVertical size={16} className="cw-grip" aria-hidden="true" />
          <input
            type="checkbox"
            checked={active}
            aria-label={`En uso: ${id}`}
            disabled={tileBusy}
            title={active ? 'Desmarcar para dejar fuera de uso' : 'Marcar para reactivar'}
            onChange={(event) => {
              const next = event.target.checked;
              command.mutate({
                run: () =>
                  api('/componentes/' + encodeURIComponent(id) + '/estado', {
                    method: 'PATCH',
                    body: JSON.stringify({
                      active: next,
                      expected_version: source?.activity_version ?? item?.activity_version ?? null,
                      reason: '',
                    }),
                  }),
                message: next ? 'Código en uso.' : 'Código fuera de uso.',
              });
            }}
          />
          <div className="cw-tile-identity">
            <strong>{description}</strong>
            <small>{id}</small>
          </div>
          {!source && (
            <WorkspaceMenu label={`Opciones de ${id}`}>
              <button onClick={() => setDialog({ type: 'move', code: id })}>Mover a…</button>
              <button
                onClick={() => {
                  setCompatibilityView('rule');
                  setCompatibilityCode(id);
                }}
              >
                Compatibilidad…
              </button>
              <button onClick={() => editFrequency(id)}>Frecuencia…</button>
              <button
                onClick={() => {
                  setCompatibilityView('vehicles');
                  setCompatibilityCode(id);
                }}
              >
                Vehículos
              </button>
              <button onClick={() => onCode(id)}>Ver detalle</button>
              <button onClick={() => moveNow(id, 'unclassified')} disabled={tileBusy}>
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
          {configuration && Object.hasOwn(configuration.settings.code_frequencies, id) && (
            <span className="cw-tag">Frecuencia específica</span>
          )}
        </div>
        {source && active && (
          <div className="cw-tile-actions">
            {source.dismissed ? (
              <button
                className="button secondary"
                disabled={tileBusy}
                onClick={() => configure.mutate({ action: 'dismiss', code: id, dismissed: false })}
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
                        onClick={() => moveNow(id, destination)}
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
                      onClick={() => setDialog({ type: 'move', code: id })}
                    >
                      Clasificar…
                    </button>
                  )}
                </div>
                <button
                  className="text-button cw-quiet"
                  disabled={tileBusy}
                  onClick={() => configure.mutate({ action: 'dismiss', code: id, dismissed: true })}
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
  const matches = textSearch(query);
  const filtered = (scope: string) =>
    data?.group.codes.filter((id) => {
      const policy = policyByCode.get(id),
        owner = policy && !policy.association_conflict ? policy.variant_id : null;
      if ((owner ?? 'component') !== scope) return false;
      const row = sourceByCode.get(id);
      return (
        matches.fields(
          [id, row?.item.erp_name, ...(row?.erp_descriptions.map((d) => d.description) ?? [])],
          true,
        ) || Boolean(variants.find((v) => v.id === scope && matches(v.name)))
      );
    }) ?? [];
  function dropProps(id: string) {
    return {
      onDragOver: (event: React.DragEvent) => {
        if (!dragging) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = 'move';
        setHover(id);
      },
      onDragLeave: (event: React.DragEvent) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node)) setHover('');
      },
      onDrop: (event: React.DragEvent) => {
        event.preventDefault();
        const code = event.dataTransfer.getData('application/x-allin-code');
        setDragging(null);
        setHover('');
        if (code && !busy) moveNow(code, id);
      },
    };
  }
  function scopeCard(variant?: ComponentVariant) {
    const id = variant?.id ?? 'component',
      codes = filtered(id),
      compact = !variant && variants.length > 0;
    return (
      <section
        className={`cw-scope ${compact ? 'cw-base-scope' : ''} ${hover === id ? 'cw-drop-hover' : ''}`}
        key={id}
        data-scope={id}
        {...dropProps(id)}
      >
        <header>
          <div className="cw-scope-top">
            <h3>
              {variant?.name ?? (variants.length ? 'Directamente en el componente' : component)}
            </h3>
            <span className="cw-caption">{codes.length}</span>
            <WorkspaceMenu label={`Opciones de ${variant?.name ?? component}`}>
              <button
                onClick={() => (variant ? setVariantEditor(variant) : setComponentRule(true))}
              >
                Editar compatibilidad
              </button>
              <button onClick={() => setDialog({ type: 'keywords', variant })}>
                Palabras clave
              </button>
              {variant && (
                <>
                  <button onClick={() => setDialog({ type: 'rename', variant })}>
                    Cambiar nombre
                  </button>
                  <button onClick={() => setDialog({ type: 'delete', variant })}>
                    Eliminar variante
                  </button>
                </>
              )}
            </WorkspaceMenu>
          </div>
          <CodeCompatibilitySummary
            loading={compatibility.panel.isPending}
            failed={!!compatibility.panel.error}
            catalog={compatibility.catalog.data}
            policy={
              variant
                ? ({
                    ...variant,
                    code: '',
                    active: variant.active,
                  } as unknown as CompatibilityPolicy)
                : configuration?.settings.default_alternatives.length
                  ? ({
                      active: true,
                      alternatives: configuration.settings.default_alternatives,
                      exclusions: [],
                    } as unknown as CompatibilityPolicy)
                  : undefined
            }
          />
        </header>
        <div className="cw-scope-codes">
          {codes.map((id) => codeTile(id))}
          {!codes.length && (
            <div className="cw-drop-placeholder">
              {compact ? 'Soltar sin agrupar' : 'Arrastra códigos aquí'}
            </div>
          )}
        </div>
      </section>
    );
  }
  if (
    page &&
    data &&
    (data.group.systems.length > 1 ||
      (expectedSystem && !data.group.systems.includes(expectedSystem)))
  ) {
    return (
      <DetailFrame
        page
        open
        title={component}
        description="Identidad del componente por revisar"
        onClose={onClose}
      >
        <div className="catalog-identity-review" role="alert">
          <h2>Revisa el sistema antes de editar reglas compartidas</h2>
          <p>
            {expectedSystem && !data.group.systems.includes(expectedSystem)
              ? 'El sistema del enlace no coincide con el componente actual.'
              : 'Este nombre agrupa códigos de varios sistemas. Consulta cada código para revisar su clasificación.'}
          </p>
          <ul>
            {data.codes.map((row) => (
              <li key={row.item.code}>
                <button className="text-button" onClick={() => onCode(row.item.code)}>
                  {row.item.erp_description || row.item.erp_name}
                  <small>
                    {row.item.code} · {row.item.effective_system || 'Sin sistema'}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </DetailFrame>
    );
  }
  const publications = [compatibility.panel.data?.publication, configuration?.publication];
  const publication =
    publications.find((value) => value?.status === 'calculating') ??
    publications.find((value) => value?.status === 'pending') ??
    publications.find((value) => value?.status === 'failed') ??
    compatibility.panel.data?.publication;
  const outputsTab = tab === 'consumption';
  const outputStatus = configuration?.publication?.status;
  const outputStatusLabel =
    outputStatus === 'calculating'
      ? 'Actualizando'
      : outputStatus === 'pending'
        ? 'Actualización pendiente'
        : outputStatus === 'failed'
          ? 'No se pudo actualizar'
          : null;
  const outputStatusNotice = outputStatusLabel && (
    <span className="cw-output-status" role="status">
      {outputStatus === 'failed' ? (
        <AlertCircle size={15} aria-hidden="true" />
      ) : (
        <LoaderCircle size={15} aria-hidden="true" />
      )}
      {outputStatusLabel}
    </span>
  );
  return (
    <DetailFrame
      page={page}
      compact={tab === 'configuration' || outputsTab}
      headerStatus={outputsTab ? outputStatusNotice : null}
      title={component}
      description={
        data
          ? `${data.group.system || data.group.systems.join(' / ')} · ${data.group.codes.length} códigos`
          : ''
      }
      open
      onClose={onClose}
      wide
      busy={busy}
      className="component-workspace-dialog"
    >
      <div ref={root} className="component-workspace cw-board">
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        {!data ? (
          !detail.error && <Empty title="Cargando componente…" />
        ) : (
          <>
            {outputsTab && !page && outputStatusNotice}
            {tab !== 'configuration' && !outputsTab && (
              <div className="cw-toolbar cw-board-toolbar">
                <span className="cw-caption">
                  {data.is_in_plan ? 'En plan preventivo' : 'Control por kilometraje'}
                </span>
                <div className="cw-header-actions">
                  {publication && (
                    <span
                      className={`cw-publication cw-publication-${publication.status}`}
                      tabIndex={0}
                      aria-label={
                        publication.status === 'updated'
                          ? 'Actualizado'
                          : publication.status === 'calculating'
                            ? 'Calculando'
                            : publication.status === 'failed'
                              ? 'Error de actualización'
                              : 'Actualización pendiente'
                      }
                    >
                      {publication.status === 'updated' ? (
                        <Check size={17} />
                      ) : publication.status === 'failed' ? (
                        <AlertCircle size={17} />
                      ) : (
                        <LoaderCircle size={17} />
                      )}
                      <span role="tooltip">
                        <strong>
                          {publication.status === 'updated'
                            ? 'Actualizado'
                            : publication.status === 'calculating'
                              ? 'Calculando'
                              : publication.status === 'failed'
                                ? 'No se pudo actualizar'
                                : 'Actualización pendiente'}
                        </strong>
                        <small>
                          {publication.calculated_at
                            ? date(publication.calculated_at, true)
                            : 'Pendiente de cálculo'}
                        </small>
                        {!!compatibility.panel.data?.proposals.length && (
                          <small>
                            {compatibility.panel.data.proposals.length} propuestas de aceite
                            pendientes
                          </small>
                        )}
                      </span>
                    </span>
                  )}
                </div>
              </div>
            )}
            <DetailTabs
              id="component-workspace"
              label="Configuración del componente"
              value={tab}
              onChange={(value) => {
                setTab(value);
                if (!page) setFrequencyCode('');
              }}
              options={[
                { value: 'products', label: 'Productos y uso' },
                { value: 'frequencies', label: 'Frecuencias' },
                { value: 'plan', label: 'Plan preventivo' },
                { value: 'consumption', label: page ? 'Control de salidas' : 'Consumo' },
                { value: 'configuration', label: 'Configuración' },
              ]}
            />
            {command.error && <ErrorBox error={command.error} />}
            {configure.error &&
              tab === 'products' &&
              configure.variables?.action !== 'tracking' && <ErrorBox error={configure.error} />}
            {compatibility.panel.error && (
              <ErrorBox
                error={compatibility.panel.error}
                retry={() => void compatibility.panel.refetch()}
              />
            )}
            {workspace.error && (
              <ErrorBox error={workspace.error} retry={() => void workspace.refetch()} />
            )}
            {!system && tab !== 'products' && tab !== 'configuration' && (
              <button className="text-button" onClick={() => setTab('products')}>
                Definir sistema en Productos y uso
              </button>
            )}
            {!system && tab === 'products' && (
              <button className="button secondary" onClick={() => setEditor('name')}>
                Definir sistema del componente
              </button>
            )}
            <section
              role="tabpanel"
              id="component-workspace-products-panel"
              aria-labelledby="component-workspace-products"
              hidden={tab !== 'products'}
            >
              <div className="cw-toolbar cw-product-tools">
                <label className="cw-search">
                  <Search size={17} />
                  <input
                    aria-label="Buscar código o producto"
                    title={searchHint}
                    placeholder="Buscar código o producto"
                    value={query}
                    onChange={(e) => {
                      setQuery(e.target.value);
                      setOffset(0);
                    }}
                  />
                </label>
                <button
                  className="button primary"
                  disabled={busy || !system}
                  onClick={() => setEditor('add')}
                >
                  <Plus size={16} />
                  Código
                </button>
                <WorkspaceMenu label="Opciones del componente">
                  <button onClick={() => setEditor('name')}>Editar componente</button>
                  <button onClick={() => setDialog({ type: 'keywords' })}>Palabras clave</button>
                  <button onClick={() => setDialog({ type: 'history' })}>Historial</button>
                  {component === 'ACEITE MOTOR' && (
                    <button onClick={() => setProposalsOpen(true)}>Propuestas de aceite</button>
                  )}
                  {data.independent_policy?.restrict_codes_by_family && (
                    <button onClick={() => setEditor('families')}>
                      Revisar restricciones anteriores
                    </button>
                  )}
                </WorkspaceMenu>
              </div>
              <div className="cw-workbench">
                <aside
                  className={`cw-inbox ${hover === 'unclassified' ? 'cw-drop-hover' : ''}`}
                  aria-label="Sin clasificar"
                  {...dropProps('unclassified')}
                >
                  <div className="cw-inbox-title">
                    <h3>Sin clasificar</h3>
                    <span className="cw-caption">{configuration?.counts.all ?? '…'}</span>
                  </div>
                  <div className="cw-source-tabs">
                    {(['suggested', 'all', 'discarded'] as const).map((view) => (
                      <button
                        aria-pressed={view === inboxView}
                        key={view}
                        onClick={() => {
                          setInboxView(view);
                          setOffset(0);
                        }}
                      >
                        {view === 'suggested'
                          ? `Sugeridos (${configuration?.counts.suggested ?? 0})`
                          : view === 'discarded'
                            ? `Descartados (${configuration?.counts.discarded ?? 0})`
                            : 'Todos'}
                      </button>
                    ))}
                  </div>
                  <div className="cw-inbox-keywords">
                    <span className="cw-caption">
                      {variants.length ? 'Componente y variantes' : 'Componente'}
                    </span>
                    <button
                      className="text-button"
                      disabled={!configuration}
                      onClick={() => setDialog({ type: 'all-keywords' })}
                    >
                      Palabras clave
                    </button>
                  </div>
                  <div className="cw-inbox-codes">
                    {workspace.isFetching && (
                      <span className="cw-caption" role="status">
                        Buscando…
                      </span>
                    )}
                    {configuration?.items.map((row) => codeTile(row.code, row))}
                    {configuration && !configuration.total && (
                      <div className="cw-drop-placeholder">
                        {inboxView === 'suggested'
                          ? 'Sin sugerencias'
                          : inboxView === 'discarded'
                            ? 'Sin descartados'
                            : 'Sin códigos pendientes'}
                        {inboxView === 'suggested' && (
                          <button
                            className="text-button"
                            onClick={() => {
                              setInboxView('all');
                              setOffset(0);
                            }}
                          >
                            Ver todos
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                  {configuration && configuration.total > 25 && (
                    <div className="cw-inbox-pager">
                      <button
                        className="text-button"
                        disabled={!offset || workspace.isFetching}
                        onClick={() => setOffset(Math.max(0, offset - 25))}
                      >
                        Anterior
                      </button>
                      <span className="cw-caption">
                        {offset + 1}–{Math.min(offset + 25, configuration.total)} de{' '}
                        {configuration.total}
                      </span>
                      <button
                        className="text-button"
                        disabled={offset + 25 >= configuration.total || workspace.isFetching}
                        onClick={() => setOffset(offset + 25)}
                      >
                        Siguiente
                      </button>
                    </div>
                  )}
                </aside>
                <section className="cw-destinations" aria-label="En este componente">
                  <div className="cw-destinations-heading">
                    <h3>En este componente</h3>
                    <p className="cw-caption">
                      {data.codes.filter((row) => row.item.is_active !== false).length} en uso ·{' '}
                      {data.codes.filter((row) => row.item.is_active === false).length} fuera de uso
                      {variants.length ? ` · ${variants.length} variantes` : ''}
                    </p>
                  </div>
                  {!!variants.length && (
                    <div className="cw-scope-grid">
                      {variants.map((variant) => scopeCard(variant))}
                    </div>
                  )}
                  {scopeCard()}
                  <button
                    className={`cw-new-variant ${hover === 'new' ? 'cw-drop-hover' : ''}`}
                    disabled={busy || !system}
                    {...dropProps('new')}
                    onClick={() => setDialog({ type: 'new' })}
                  >
                    <Plus size={17} />
                    Nueva variante
                  </button>
                </section>
              </div>
            </section>
            <section
              role="tabpanel"
              id="component-workspace-frequencies-panel"
              aria-labelledby="component-workspace-frequencies"
              hidden={tab !== 'frequencies'}
            >
              {configuration ? (
                <WorkspaceFrequencies
                  key={frequencyCode || component}
                  data={data}
                  system={system}
                  active={tab === 'frequencies'}
                  workspace={configuration}
                  catalog={compatibility.catalog.data}
                  variants={variants}
                  policies={policies}
                  onPatch={patch}
                  busy={busy || !system}
                  error={configure.error}
                  initialCode={frequencyCode}
                  onEdited={() => {}}
                />
              ) : (
                <Empty title="Cargando frecuencias…" />
              )}
            </section>
            <section
              role="tabpanel"
              id="component-workspace-plan-panel"
              aria-labelledby="component-workspace-plan"
              hidden={tab !== 'plan'}
            >
              {tab === 'plan' && system && (
                <WorkspacePlan
                  key={JSON.stringify([component, system])}
                  component={component}
                  system={system}
                  codes={data.codes
                    .filter(({ item }) => item.effective_system === system)
                    .map(({ item }) => ({ code: item.code, description: item.erp_name }))}
                  onSaved={refresh}
                />
              )}
            </section>
            <section
              role="tabpanel"
              id="component-workspace-consumption-panel"
              aria-labelledby="component-workspace-consumption"
              hidden={tab !== 'consumption'}
            >
              {tab === 'consumption' && (
                <WorkspaceConsumption
                  data={data}
                  onSaved={(value) => {
                    client.setQueryData(['controlled-component-detail', component], value);
                    void refresh('Control de salidas repetidas actualizado.');
                  }}
                />
              )}
            </section>
            <section
              role="tabpanel"
              id="component-workspace-configuration-panel"
              aria-labelledby="component-workspace-configuration"
              hidden={tab !== 'configuration'}
            >
              {tab === 'configuration' && (
                <WorkspaceTracking
                  workspace={configuration}
                  onPatch={patch}
                  busy={configure.isPending}
                  error={
                    settings.error ||
                    (configure.variables?.action === 'tracking' ? configure.error : null)
                  }
                  onReload={() => {
                    configure.reset();
                    void settings.refetch();
                  }}
                />
              )}
            </section>
          </>
        )}
        {data && editor && (
          <WorkspaceEditor
            key={editor}
            editor={editor}
            data={data}
            systems={panel?.systems ?? data.group.systems}
            variants={variants}
            busy={busy}
            error={command.error}
            onClose={() => setEditor(null)}
            onSave={(change) =>
              command.mutate({
                run: async () => {
                  await grouped(change);
                  setEditor(null);
                },
                message: 'Componente actualizado.',
              })
            }
          />
        )}
        {data && configuration && dialog && (
          <WorkspaceDialogs
            key={`${dialog.type}:${dialog.variant?.id ?? 'component'}:${dialog.code ?? ''}`}
            dialog={dialog}
            component={component}
            system={system}
            data={data}
            workspace={configuration}
            variants={variants}
            policies={policies}
            onPatch={patch}
            onClose={() => setDialog(null)}
            onKeyword={(variant) => setDialog({ type: 'keywords', variant })}
            onMove={move}
            onSaved={() => refresh('Cambios guardados.')}
          />
        )}
        {proposalsOpen && <OilProposals onClose={() => setProposalsOpen(false)} onCode={onCode} />}
        {variantEditor && (
          <VariantCompatibilityDialog
            component={component}
            system={variantEditor.system}
            codes={data?.group.codes ?? []}
            variant={variantEditor}
            previewCode={data?.group.codes[0]}
            onClose={() => setVariantEditor(null)}
            onSaved={() => {
              setVariantEditor(null);
              void refresh('Compatibilidad guardada.');
            }}
          />
        )}
        {componentRule && configuration && compatibility.catalog.data && (
          <ComponentRuleDialog
            component={component}
            system={system}
            code={data?.group.codes[0] ?? ''}
            catalog={compatibility.catalog.data}
            alternatives={configuration.settings.default_alternatives}
            exclusions={
              variants.find((v) => v.system === system)?.exclusions ??
              policies.find((p) => p.system === system)?.exclusions ??
              []
            }
            onClose={() => setComponentRule(false)}
            onSave={async (alternatives) => {
              await patch({ action: 'compatibility', alternatives });
              setComponentRule(false);
            }}
          />
        )}
        {compatibilityCode && data && (
          <CodeCompatibilityDialog
            component={component}
            system={sourceByCode.get(compatibilityCode)?.item.effective_system || system}
            codes={data.group.codes}
            code={compatibilityCode}
            description={
              sourceByCode.get(compatibilityCode)?.erp_descriptions[0]?.description ||
              sourceByCode.get(compatibilityCode)?.item.erp_name ||
              ''
            }
            initialView={compatibilityView}
            onClose={() => setCompatibilityCode('')}
            onSaved={() => {
              setCompatibilityCode('');
              void refresh('Compatibilidad guardada.');
            }}
          />
        )}
      </div>
    </DetailFrame>
  );
}
