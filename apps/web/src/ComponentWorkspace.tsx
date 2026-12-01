import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Check, LoaderCircle, Plus, Search } from 'lucide-react';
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
import { WorkspaceCodeTile } from './WorkspaceCodeTile';
import { WorkspaceInboxPanel } from './WorkspaceInboxPanel';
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
  type WorkspaceInbox,
  type WorkspacePatch,
} from './componentWorkspaceApi';
import type { CompatibilityPolicy, ComponentVariant } from './technicalApi';
import './styles/component-board.css';
import { navigate, useViewState } from './navigation';
import { DetailFrame } from './DetailFrame';
import { searchHint } from './textSearch';
import { sameReadScope } from './queryFilters';
import { canWrite } from './session';
import { visibleWorkspaceInbox } from './workspaceInboxScope';
import { directWorkspaceScope, groupWorkspaceCodes } from './workspaceCodeGroups';
import {
  workspaceSectionDestination,
  workspaceTab,
  workspaceTabOptions,
} from './workspaceNavigation';

const noVariants: ComponentVariant[] = [];
const noPolicies: CompatibilityPolicy[] = [];
const noCodes: string[] = [];

type WorkspaceProps = {
  component: string;
  panel?: ControlledComponentPanel;
  onClose: () => void;
  onSaved: (message: string) => void;
  onRenamed: (name: string, system?: string) => void;
  onCode: (code: string) => void;
  page?: boolean;
  expectedSystem?: string | null;
};

type WorkspaceRoot = React.RefObject<HTMLDivElement | null>;

function useWorkspaceLocation(page: boolean) {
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
  const inboxState = page
    ? {
        query: inboxQuery,
        setQuery: setInboxQuery,
        inboxView: urlInboxView,
        setInboxView: setUrlInboxView,
        offset: inboxOffset,
        setOffset: setInboxOffset,
      }
    : {
        query: localQuery,
        setQuery: setLocalQuery,
        inboxView: localInboxView,
        setInboxView: setLocalInboxView,
        offset: localOffset,
        setOffset: setLocalOffset,
      };
  const { query } = inboxState;
  const tab = page ? workspaceTab(section, frequencyCode) : localTab;
  function setTab(value: string, code?: string) {
    if (!page) {
      setLocalTab(value);
      return;
    }
    navigate(workspaceSectionDestination(window.location.href, value, code), false);
  }
  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(query), 250);
    return () => window.clearTimeout(timer);
  }, [query]);
  return {
    frequencyCode,
    setFrequencyCode,
    search,
    ...inboxState,
    tab,
    setTab,
  };
}
type WorkspaceLocation = ReturnType<typeof useWorkspaceLocation>;

function useWorkspaceOverlays() {
  const optionsTriggerId = useId();
  const [dragging, setDragging] = useState<string | null>(null),
    [hover, setHover] = useState('');
  const [editor, setEditor] = useState<Editor | null>(null),
    [dialog, setDialog] = useState<WorkspaceDialog | null>(null);
  const [variantEditor, setVariantEditor] = useState<ComponentVariant | null>(null);
  const [componentRule, setComponentRule] = useState(false);
  const [compatibilityCode, setCompatibilityCode] = useViewState('compatibilityCode', '');
  const [compatibilityView, setCompatibilityView] = useState('rule');
  const [proposalsOpen, setProposalsOpen] = useState(false);
  return {
    dragging,
    setDragging,
    hover,
    setHover,
    editor,
    setEditor,
    dialog,
    setDialog,
    optionsTriggerId,
    variantEditor,
    setVariantEditor,
    componentRule,
    setComponentRule,
    compatibilityCode,
    setCompatibilityCode,
    compatibilityView,
    setCompatibilityView,
    proposalsOpen,
    setProposalsOpen,
  };
}
type WorkspaceOverlays = ReturnType<typeof useWorkspaceOverlays>;

function useWorkspaceMenus(root: WorkspaceRoot) {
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
}

function workspaceSystem(group?: ControlledComponentDetail['group']) {
  if (!group) return '';
  return group.system || (group.systems.length === 1 ? group.systems[0] : '') || '';
}

function useWorkspaceDetail(component: string) {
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
  return { detail, compatibility, data };
}

function useWorkspaceQueries(
  component: string,
  system: string,
  location: WorkspaceLocation,
  canReadWorkspace: boolean,
) {
  const client = useQueryClient();
  const { search, inboxView, offset } = location;
  const inboxRequest = new URLSearchParams({
    component,
    system,
    query: search,
    view: inboxView,
    offset: String(offset),
  }).toString();
  const workspace = useQuery({
    queryKey: ['component-workspace', component, inboxRequest],
    queryFn: ({ signal }) => workspaceApi<WorkspaceInbox>('/bandeja?' + inboxRequest, { signal }),
    enabled: canReadWorkspace,
    placeholderData: (previous, query) =>
      sameReadScope(query?.queryKey[2], inboxRequest) ? previous : undefined,
  });
  const settings = useQuery({
    queryKey: ['component-workspace-configuration', component, system],
    queryFn: ({ signal }) =>
      workspaceApi<WorkspaceData>('/configuracion?' + new URLSearchParams({ component, system }), {
        signal,
      }),
    enabled: canReadWorkspace,
  });
  const publishedCalculation = settings.data?.publication?.calculation_id;
  useEffect(() => {
    if (!publishedCalculation) return;
    void client.invalidateQueries({ queryKey: ['component-recent-outputs', component] });
  }, [client, component, publishedCalculation]);
  return { workspace, settings };
}

function useWorkspaceCodeIndex(
  data: ControlledComponentDetail | undefined,
  compatibility: ReturnType<typeof useComponentCompatibility>,
  query: string,
) {
  const variants = compatibility.panel.data?.variants ?? noVariants,
    policies = compatibility.panel.data?.policies ?? noPolicies;
  const sourceByCode = useMemo(
    () => new Map(data?.codes.map((row) => [row.item.code, row]) ?? []),
    [data],
  );
  const policyByCode = useMemo(() => new Map(policies.map((row) => [row.code, row])), [policies]);
  const assignedCodes = data?.group.codes ?? noCodes;
  const codesByScope = useMemo(
    () => groupWorkspaceCodes(assignedCodes, sourceByCode, policyByCode, variants, query),
    [assignedCodes, sourceByCode, policyByCode, variants, query],
  );
  return { variants, policies, sourceByCode, policyByCode, codesByScope };
}

function workspaceInboxRows(
  workspace: ReturnType<typeof useWorkspaceQueries>['workspace'],
  configuration: WorkspaceData | undefined,
  searchReady: boolean,
) {
  if (!searchReady) return undefined;
  return visibleWorkspaceInbox(
    workspace.data,
    configuration,
    !workspace.isFetching && !workspace.error,
  );
}

function useWorkspaceReads({ component, panel }: WorkspaceProps, location: WorkspaceLocation) {
  const { detail, compatibility, data } = useWorkspaceDetail(component);
  const listedGroup = panel?.items.find((row) => row.component === component);
  const knownGroup = data?.group ?? listedGroup;
  const system = workspaceSystem(knownGroup);
  const canReadWorkspace = !!component && (!!system || knownGroup?.systems.length === 0);
  const { workspace, settings } = useWorkspaceQueries(
    component,
    system,
    location,
    canReadWorkspace,
  );
  const index = useWorkspaceCodeIndex(data, compatibility, location.query);
  const searchReady = location.query === location.search;
  return {
    detail,
    compatibility,
    data,
    system,
    workspace,
    settings,
    ...index,
    configuration: settings.data,
    inbox: workspaceInboxRows(workspace, settings.data, searchReady),
    inboxPending: !searchReady || workspace.isFetching,
  };
}
type WorkspaceReads = ReturnType<typeof useWorkspaceReads>;

function writeGroupedComponent(
  component: string,
  system: string,
  data: ControlledComponentDetail,
  change: Change,
) {
  return api<ControlledComponentDetail>('/componentes/agrupados/correccion', {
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
}

function inboxCodeCorrection(
  id: string,
  source: WorkspaceCode,
  variant: ComponentVariant | undefined,
  data: ControlledComponentDetail,
  configuration: WorkspaceData,
): Change {
  return {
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
  };
}

function moveAssignedCode(
  component: string,
  system: string,
  code: string,
  variant?: ComponentVariant,
  policy?: CompatibilityPolicy,
) {
  return workspaceApi('/mover', {
    method: 'POST',
    body: JSON.stringify({
      component,
      system,
      code,
      variant_id: variant?.id ?? null,
      variant_expected_version: variant?.version ?? null,
      expected_version: policy?.version || null,
    }),
  });
}

function workspaceDestinationVariant(
  destination: string | ComponentVariant,
  variants: ComponentVariant[],
) {
  if (typeof destination !== 'string') return destination;
  return variants.find((item) => item.id === destination);
}

async function moveWorkspaceCode(
  component: string,
  reads: WorkspaceReads,
  grouped: (change: Change) => Promise<ControlledComponentDetail>,
  id: string,
  destination: string | ComponentVariant,
) {
  const { data, system, configuration, inbox, variants, sourceByCode, policyByCode } = reads;
  if (!data || !configuration) throw new Error('Actualiza el componente antes de mover.');
  if (destination === 'unclassified')
    return grouped({ codes: data.group.codes.filter((code) => code !== id) });
  const variant = workspaceDestinationVariant(destination, variants);
  if (sourceByCode.has(id))
    return moveAssignedCode(component, system, id, variant, policyByCode.get(id));
  const source = inbox?.items.find((item) => item.code === id);
  if (!source) throw new Error('El código cambió. Actualiza Sin clasificar.');
  return grouped(inboxCodeCorrection(id, source, variant, data, configuration));
}

function useWorkspaceWrites(props: WorkspaceProps, reads: WorkspaceReads) {
  const client = useQueryClient();
  const { component, onSaved, onRenamed } = props;
  const { data, system, configuration } = reads;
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
    const result = await writeGroupedComponent(component, system, data, change);
    client.setQueryData(['controlled-component-detail', result.group.component], result);
    if (result.group.component !== component || result.group.system !== system)
      onRenamed(result.group.component, result.group.system);
    return result;
  }
  const move = (id: string, destination: string | ComponentVariant) =>
    moveWorkspaceCode(component, reads, grouped, id, destination);
  return { refresh, command, configure, patch, busy, grouped, move };
}
type WorkspaceWrites = ReturnType<typeof useWorkspaceWrites>;

function workspaceInteractions(
  props: WorkspaceProps,
  location: WorkspaceLocation,
  overlays: WorkspaceOverlays,
  writes: WorkspaceWrites,
) {
  const { page } = props;
  const { setTab, setFrequencyCode } = location;
  const { setDialog } = overlays;
  const { command, move } = writes;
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
  function changeCodeActivity(id: string, active: boolean, version: number | null) {
    command.mutate({
      run: () =>
        api('/componentes/' + encodeURIComponent(id) + '/estado', {
          method: 'PATCH',
          body: JSON.stringify({ active, expected_version: version, reason: '' }),
        }),
      message: active ? 'Código en uso.' : 'Código fuera de uso.',
    });
  }
  return { moveNow, editFrequency, changeCodeActivity };
}

type WorkspaceInteractions = ReturnType<typeof workspaceInteractions>;
type WorkspaceModel = {
  props: WorkspaceProps;
  location: WorkspaceLocation;
  overlays: WorkspaceOverlays;
  reads: WorkspaceReads;
  writes: WorkspaceWrites;
  actions: WorkspaceInteractions;
};

function workspaceTileVersion(
  source?: WorkspaceCode,
  row?: ControlledComponentDetail['codes'][number],
) {
  return source?.activity_version ?? row?.item.activity_version ?? null;
}

function BoardCodeTile({
  id,
  source,
  model,
}: {
  id: string;
  source?: WorkspaceCode;
  model: WorkspaceModel;
}) {
  const { props, reads, writes, overlays, actions } = model;
  const { sourceByCode, policyByCode, variants, workspace, configuration } = reads;
  const { busy, configure } = writes;
  const { dragging, setDragging, setHover, setDialog, setCompatibilityView, setCompatibilityCode } =
    overlays;
  const row = sourceByCode.get(id);
  const tileBusy = busy || Boolean(source && (workspace.isFetching || workspace.isPlaceholderData));
  return (
    <WorkspaceCodeTile
      id={id}
      row={row}
      source={source}
      policy={policyByCode.get(id)}
      variants={variants}
      tileBusy={tileBusy}
      dragging={dragging === id}
      ownFrequency={Object.hasOwn(configuration?.settings.code_frequencies ?? {}, id)}
      onDragStart={() => setDragging(id)}
      onDragEnd={() => {
        setDragging(null);
        setHover('');
      }}
      onActivity={(active) =>
        actions.changeCodeActivity(id, active, workspaceTileVersion(source, row))
      }
      onMove={(destination) => actions.moveNow(id, destination)}
      onChooseDestination={() => setDialog({ type: 'move', code: id })}
      onCompatibility={(view) => {
        setCompatibilityView(view);
        setCompatibilityCode(id);
      }}
      onFrequency={() => actions.editFrequency(id)}
      onDetails={() => props.onCode(id)}
      onDismiss={(dismissed) => configure.mutate({ action: 'dismiss', code: id, dismissed })}
    />
  );
}

function workspaceDrop(id: string, model: WorkspaceModel) {
  const { overlays, writes, actions } = model;
  return {
    onDragOver: (event: React.DragEvent) => {
      if (!overlays.dragging) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'move';
      overlays.setHover(id);
    },
    onDragLeave: (event: React.DragEvent) => {
      if (!event.currentTarget.contains(event.relatedTarget as Node)) overlays.setHover('');
    },
    onDrop: (event: React.DragEvent) => {
      event.preventDefault();
      const code = event.dataTransfer.getData('application/x-allin-code');
      overlays.setDragging(null);
      overlays.setHover('');
      if (code && !writes.busy) actions.moveNow(code, id);
    },
  };
}

function compatibilityScopePolicy(
  variant: ComponentVariant | undefined,
  configuration?: WorkspaceData,
) {
  if (variant)
    return { ...variant, code: '', active: variant.active } as unknown as CompatibilityPolicy;
  const alternatives = configuration?.settings.default_alternatives;
  if (!alternatives?.length) return undefined;
  return { active: true, alternatives, exclusions: [] } as unknown as CompatibilityPolicy;
}

function CodeScopeMenu({
  variant,
  label,
  overlays,
}: {
  variant?: ComponentVariant;
  label: string;
  overlays: WorkspaceOverlays;
}) {
  const { setDialog, setVariantEditor, setComponentRule } = overlays;
  return (
    <WorkspaceMenu label={`Opciones de ${label}`}>
      <button onClick={() => (variant ? setVariantEditor(variant) : setComponentRule(true))}>
        Editar compatibilidad
      </button>
      <button onClick={() => setDialog({ type: 'keywords', variant })}>Palabras clave</button>
      {variant && (
        <>
          <button onClick={() => setDialog({ type: 'rename', variant })}>Cambiar nombre</button>
          <button onClick={() => setDialog({ type: 'delete', variant })}>Eliminar variante</button>
        </>
      )}
    </WorkspaceMenu>
  );
}

function codeScopeState(variant: ComponentVariant | undefined, model: WorkspaceModel) {
  const { codesByScope, variants } = model.reads;
  const id = variant?.id ?? directWorkspaceScope;
  const codes = codesByScope.get(id) ?? noCodes;
  const compact = !variant && variants.length > 0;
  const label = variant?.name ?? model.props.component;
  const heading = compact ? 'Directamente en el componente' : label;
  return { id, codes, compact, label, heading };
}

function CodeScope({ variant, model }: { variant?: ComponentVariant; model: WorkspaceModel }) {
  const { reads, overlays } = model;
  const { compatibility, configuration } = reads;
  const { id, codes, compact, label, heading } = codeScopeState(variant, model);
  return (
    <section
      className={`cw-scope ${compact ? 'cw-base-scope' : ''} ${overlays.hover === id ? 'cw-drop-hover' : ''}`}
      data-scope={id}
      {...workspaceDrop(id, model)}
    >
      <header>
        <div className="cw-scope-top">
          <h3>{heading}</h3>
          <span className="cw-caption">{codes.length}</span>
          <CodeScopeMenu variant={variant} label={label} overlays={overlays} />
        </div>
        <CodeCompatibilitySummary
          loading={compatibility.panel.isPending}
          failed={Boolean(compatibility.panel.error)}
          catalog={compatibility.catalog.data}
          policy={compatibilityScopePolicy(variant, configuration)}
        />
      </header>
      <div className="cw-scope-codes">
        {codes.map((id) => (
          <BoardCodeTile key={id} id={id} model={model} />
        ))}
        {!codes.length && (
          <div className="cw-drop-placeholder">
            {compact ? 'Soltar sin agrupar' : 'Arrastra códigos aquí'}
          </div>
        )}
      </div>
    </section>
  );
}

function workspaceIdentity(
  page: boolean,
  data?: ControlledComponentDetail,
  expectedSystem?: string | null,
) {
  if (!page || !data) return null;
  const systems = data.group.systems;
  if (expectedSystem && !systems.includes(expectedSystem)) return 'mismatch';
  return systems.length > 1 ? 'ambiguous' : null;
}

function WorkspaceIdentityReview({
  data,
  mismatch,
  props,
}: {
  data?: ControlledComponentDetail;
  mismatch: boolean;
  props: WorkspaceProps;
}) {
  return (
    <DetailFrame
      page
      open
      title={props.component}
      description="Identidad del componente por revisar"
      onClose={props.onClose}
    >
      <div className="catalog-identity-review" role="alert">
        <h2>Revisa el sistema antes de editar reglas compartidas</h2>
        <p>
          {mismatch
            ? 'El sistema del enlace no coincide con el componente actual.'
            : 'Este nombre agrupa códigos de varios sistemas. Consulta cada código para revisar su clasificación.'}
        </p>
        <ul>
          {data?.codes.map(({ item }) => (
            <li key={item.code}>
              <button className="text-button" onClick={() => props.onCode(item.code)}>
                {item.erp_description || item.erp_name}
                <small>
                  {item.code} · {item.effective_system || 'Sin sistema'}
                </small>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </DetailFrame>
  );
}

const publicationDisplay = {
  updated: { accessible: 'Actualizado', label: 'Actualizado', Icon: Check },
  calculating: { accessible: 'Calculando', label: 'Calculando', Icon: LoaderCircle },
  failed: {
    accessible: 'Error de actualización',
    label: 'No se pudo actualizar',
    Icon: AlertCircle,
  },
  pending: {
    accessible: 'Actualización pendiente',
    label: 'Actualización pendiente',
    Icon: LoaderCircle,
  },
};
type WorkspacePublication = NonNullable<WorkspaceData['publication']>;
const publicationPriority = ['calculating', 'pending', 'failed'] as const;

function workspacePublication(technical?: WorkspacePublication, configured?: WorkspacePublication) {
  const entries = [technical, configured];
  for (const status of publicationPriority) {
    const published = entries.find((entry) => entry?.status === status);
    if (published) return published;
  }
  return technical;
}

function WorkspacePublicationBadge({
  publication,
  proposals,
}: {
  publication: WorkspacePublication;
  proposals: number;
}) {
  const { Icon, label, accessible } = publicationDisplay[publication.status];
  return (
    <span
      className={`cw-publication cw-publication-${publication.status}`}
      tabIndex={0}
      aria-label={accessible}
    >
      <Icon size={17} />
      <span role="tooltip">
        <strong>{label}</strong>
        <small>
          {publication.calculated_at
            ? date(publication.calculated_at, true)
            : 'Pendiente de cálculo'}
        </small>
        {proposals > 0 && <small>{proposals} propuestas de aceite pendientes</small>}
      </span>
    </span>
  );
}

const outputStatusDisplay = {
  calculating: { label: 'Actualizando', Icon: LoaderCircle },
  failed: { label: 'No se pudo actualizar', Icon: AlertCircle },
  pending: { label: 'Actualización pendiente', Icon: LoaderCircle },
};

function OutputStatus({ publication }: { publication?: WorkspacePublication }) {
  const state = publication?.status;
  if (!state || state === 'updated') return null;
  const { Icon, label } = outputStatusDisplay[state];
  return (
    <span className="cw-output-status" role="status">
      <Icon size={15} aria-hidden="true" />
      {label}
    </span>
  );
}

function WorkspacePublicationHeader({ inPlan, reads }: { inPlan: boolean; reads: WorkspaceReads }) {
  const panel = reads.compatibility.panel.data;
  const publication = workspacePublication(panel?.publication, reads.configuration?.publication);
  return (
    <div className="cw-toolbar cw-board-toolbar">
      <span className="cw-caption">
        {inPlan ? 'En plan preventivo' : 'Control por kilometraje'}
      </span>
      <div className="cw-header-actions">
        {publication && (
          <WorkspacePublicationBadge
            publication={publication}
            proposals={panel?.proposals.length ?? 0}
          />
        )}
      </div>
    </div>
  );
}

function WorkspaceTabs({ model }: { model: WorkspaceModel }) {
  const page = Boolean(model.props.page);
  const { tab, setTab, setFrequencyCode } = model.location;
  function change(value: string) {
    setTab(value);
    if (!page) setFrequencyCode('');
  }
  return (
    <DetailTabs
      id="component-workspace"
      label="Configuración del componente"
      value={tab}
      onChange={change}
      options={workspaceTabOptions(page)}
    />
  );
}

function WorkspaceOperationErrors({ model }: { model: WorkspaceModel }) {
  const { command, configure } = model.writes;
  const { compatibility, workspace } = model.reads;
  const productError =
    model.location.tab === 'products' && configure.variables?.action !== 'tracking'
      ? configure.error
      : null;
  return (
    <>
      {command.error && <ErrorBox error={command.error} />}
      {productError && <ErrorBox error={productError} />}
      {compatibility.panel.error && (
        <ErrorBox
          error={compatibility.panel.error}
          retry={() => void compatibility.panel.refetch()}
        />
      )}
      {workspace.error && (
        <ErrorBox error={workspace.error} retry={() => void workspace.refetch()} />
      )}
    </>
  );
}

function MissingWorkspaceSystem({
  tab,
  setTab,
  setEditor,
}: {
  tab: string;
  setTab: WorkspaceLocation['setTab'];
  setEditor: WorkspaceOverlays['setEditor'];
}) {
  if (tab === 'configuration') return null;
  if (tab === 'products')
    return (
      <button className="button secondary" onClick={() => setEditor('name')}>
        Definir sistema del componente
      </button>
    );
  return (
    <button className="text-button" onClick={() => setTab('products')}>
      Definir sistema en Productos y uso
    </button>
  );
}

function WorkspaceProductTools({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const { location, reads, writes, overlays, props } = model;
  const batchKey = reads.configuration?.batch_key;
  return (
    <div className="cw-toolbar cw-product-tools">
      <label className="cw-search">
        <Search size={17} />
        <input
          aria-label="Buscar código o producto"
          title={searchHint}
          placeholder="Buscar código o producto"
          value={location.query}
          onChange={(event) => {
            location.setQuery(event.target.value);
            location.setOffset(0);
          }}
        />
      </label>
      <button
        className="button primary"
        disabled={writes.busy || !reads.system}
        onClick={() => overlays.setEditor('add')}
      >
        <Plus size={16} /> Código
      </button>
      <WorkspaceMenu label="Opciones del componente" triggerId={overlays.optionsTriggerId}>
        <button onClick={() => overlays.setEditor('name')}>Editar componente</button>
        <button onClick={() => overlays.setDialog({ type: 'keywords' })}>Palabras clave</button>
        <button
          disabled={
            !canWrite() ||
            writes.busy ||
            !batchKey ||
            !data.group.codes.length ||
            data.group.systems.length > 1
          }
          onClick={() => {
            if (!batchKey) return;
            overlays.setDialog({
              type: 'detach-all',
              selection: {
                component: data.group.component,
                system: reads.system,
                expected_batch_key: batchKey,
                expected_codes: data.group.codes,
                classification_versions: data.classification_versions,
              },
            });
          }}
        >
          Desasociar todos los códigos
        </button>
        <button onClick={() => overlays.setDialog({ type: 'history' })}>Historial</button>
        {props.component === 'ACEITE MOTOR' && (
          <button onClick={() => overlays.setProposalsOpen(true)}>Propuestas de aceite</button>
        )}
        {data.independent_policy?.restrict_codes_by_family && (
          <button onClick={() => overlays.setEditor('families')}>
            Revisar restricciones anteriores
          </button>
        )}
      </WorkspaceMenu>
    </div>
  );
}

function WorkspaceDestinations({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const { reads, writes, overlays } = model;
  const inactive = data.codes.filter((row) => row.item.is_active === false).length;
  return (
    <section className="cw-destinations" aria-label="En este componente">
      <div className="cw-destinations-heading">
        <h3>En este componente</h3>
        <p className="cw-caption">
          {data.codes.length - inactive} en uso · {inactive} fuera de uso
          {reads.variants.length ? ` · ${reads.variants.length} variantes` : ''}
        </p>
      </div>
      {!!reads.variants.length && (
        <div className="cw-scope-grid">
          {reads.variants.map((variant) => (
            <CodeScope key={variant.id} variant={variant} model={model} />
          ))}
        </div>
      )}
      <CodeScope model={model} />
      <button
        className={`cw-new-variant ${overlays.hover === 'new' ? 'cw-drop-hover' : ''}`}
        disabled={writes.busy || !reads.system}
        {...workspaceDrop('new', model)}
        onClick={() => overlays.setDialog({ type: 'new' })}
      >
        <Plus size={17} /> Nueva variante
      </button>
    </section>
  );
}

function WorkspaceProducts({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const { reads, location, overlays } = model;
  return (
    <>
      <WorkspaceProductTools model={model} data={data} />
      <div className="cw-workbench">
        <WorkspaceInboxPanel
          inbox={reads.inbox}
          view={location.inboxView}
          pending={reads.inboxPending}
          highlighted={overlays.hover === 'unclassified'}
          drop={workspaceDrop('unclassified', model)}
          variantCount={reads.variants.length}
          canEditKeywords={Boolean(reads.configuration)}
          renderCode={(source) => (
            <BoardCodeTile id={source.code} key={source.code} source={source} model={model} />
          )}
          onView={(view) => {
            location.setInboxView(view);
            location.setOffset(0);
          }}
          onPage={location.setOffset}
          onKeywords={() => overlays.setDialog({ type: 'all-keywords' })}
        />
        <WorkspaceDestinations model={model} data={data} />
      </div>
    </>
  );
}

function WorkspacePane({
  id,
  tab,
  children,
}: {
  id: string;
  tab: string;
  children: React.ReactNode;
}) {
  return (
    <section
      role="tabpanel"
      id={`component-workspace-${id}-panel`}
      aria-labelledby={`component-workspace-${id}`}
      hidden={tab !== id}
    >
      {children}
    </section>
  );
}

function WorkspaceFrequencyPane({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const { reads, location, writes, props } = model;
  const { configuration, system, compatibility, variants, policies } = reads;
  if (!configuration) return <Empty title="Cargando frecuencias…" />;
  return (
    <WorkspaceFrequencies
      key={location.frequencyCode || props.component}
      data={data}
      system={system}
      active={location.tab === 'frequencies'}
      workspace={configuration}
      catalog={compatibility.catalog.data}
      variants={variants}
      policies={policies}
      onPatch={writes.patch}
      busy={writes.busy || !system}
      error={writes.configure.error}
      initialCode={location.frequencyCode}
      onEdited={() => {}}
    />
  );
}

function WorkspacePlanPane({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const { system } = model.reads;
  const { component } = model.props;
  if (model.location.tab !== 'plan' || !system) return null;
  const codes = data.codes
    .filter(({ item }) => item.effective_system === system)
    .map(({ item }) => ({ code: item.code, description: item.erp_name }));
  return (
    <WorkspacePlan
      key={JSON.stringify([component, system])}
      component={component}
      system={system}
      codes={codes}
      onSaved={model.writes.refresh}
    />
  );
}

function WorkspaceConsumptionPane({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const client = useQueryClient();
  if (model.location.tab !== 'consumption') return null;
  return (
    <WorkspaceConsumption
      data={data}
      onSaved={(value) => {
        client.setQueryData(['controlled-component-detail', model.props.component], value);
        void model.writes.refresh('Control de salidas repetidas actualizado.');
      }}
    />
  );
}

function WorkspaceTrackingPane({ model }: { model: WorkspaceModel }) {
  const { reads, writes, location } = model;
  if (location.tab !== 'configuration') return null;
  const { configure } = writes;
  const error =
    reads.settings.error || (configure.variables?.action === 'tracking' ? configure.error : null);
  return (
    <WorkspaceTracking
      workspace={reads.configuration}
      onPatch={writes.patch}
      busy={configure.isPending}
      error={error}
      onReload={() => {
        configure.reset();
        void reads.settings.refetch();
      }}
    />
  );
}

function WorkspacePanels({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const { tab, setTab } = model.location;
  return (
    <>
      {!model.reads.system && (
        <MissingWorkspaceSystem tab={tab} setTab={setTab} setEditor={model.overlays.setEditor} />
      )}
      <WorkspacePane id="products" tab={tab}>
        <WorkspaceProducts model={model} data={data} />
      </WorkspacePane>
      <WorkspacePane id="frequencies" tab={tab}>
        <WorkspaceFrequencyPane model={model} data={data} />
      </WorkspacePane>
      <WorkspacePane id="plan" tab={tab}>
        <WorkspacePlanPane model={model} data={data} />
      </WorkspacePane>
      <WorkspacePane id="consumption" tab={tab}>
        <WorkspaceConsumptionPane model={model} data={data} />
      </WorkspacePane>
      <WorkspacePane id="configuration" tab={tab}>
        <WorkspaceTrackingPane model={model} />
      </WorkspacePane>
    </>
  );
}

function GroupedEditor({ model }: { model: WorkspaceModel }) {
  const { props, reads, overlays, writes } = model;
  const { data, variants } = reads;
  const { editor, setEditor } = overlays;
  if (!data || !editor) return null;
  return (
    <WorkspaceEditor
      key={editor}
      editor={editor}
      data={data}
      systems={props.panel?.systems ?? data.group.systems}
      variants={variants}
      busy={writes.busy}
      error={writes.command.error}
      onClose={() => setEditor(null)}
      onSave={(change) =>
        writes.command.mutate({
          run: async () => {
            await writes.grouped(change);
            setEditor(null);
          },
          message: 'Componente actualizado.',
        })
      }
    />
  );
}

function PunctualWorkspaceDialogs({ model }: { model: WorkspaceModel }) {
  const { props, reads, overlays, writes } = model;
  const { data, configuration, system, variants, policies } = reads;
  const { dialog, setDialog } = overlays;
  if (!data || !configuration || !dialog) return null;
  return (
    <WorkspaceDialogs
      key={`${dialog.type}:${dialog.variant?.id ?? 'component'}:${dialog.code ?? ''}`}
      dialog={dialog}
      component={props.component}
      system={system}
      data={data}
      workspace={configuration}
      variants={variants}
      policies={policies}
      optionsTriggerId={overlays.optionsTriggerId}
      onPatch={writes.patch}
      onDetach={(selection) =>
        api('/componentes/agrupados/desasociar-codigos', {
          method: 'POST',
          body: JSON.stringify(selection),
        })
      }
      onClose={() => setDialog(null)}
      onKeyword={(variant) => setDialog({ type: 'keywords', variant })}
      onMove={writes.move}
      onSaved={() =>
        writes.refresh(
          dialog.type === 'detach-all' ? 'Códigos movidos a Sin clasificar.' : 'Cambios guardados.',
        )
      }
    />
  );
}

function GroupVariantDialog({ model }: { model: WorkspaceModel }) {
  const { reads, overlays, writes } = model;
  const { variantEditor, setVariantEditor } = overlays;
  if (!variantEditor) return null;
  const codes = reads.data?.group.codes || noCodes;
  return (
    <VariantCompatibilityDialog
      component={model.props.component}
      system={variantEditor.system}
      codes={codes}
      variant={variantEditor}
      previewCode={codes[0]}
      onClose={() => setVariantEditor(null)}
      onSaved={() => {
        setVariantEditor(null);
        void writes.refresh('Compatibilidad guardada.');
      }}
    />
  );
}

function groupExclusions(reads: WorkspaceReads) {
  const { variants, policies, system } = reads;
  return (
    variants.find((variant) => variant.system === system)?.exclusions ??
    policies.find((policy) => policy.system === system)?.exclusions ??
    []
  );
}

function GroupRuleDialog({ model }: { model: WorkspaceModel }) {
  const { reads, overlays, writes } = model;
  const { configuration, system, compatibility } = reads;
  const catalog = compatibility.catalog.data;
  if (!overlays.componentRule || !configuration || !catalog) return null;
  return (
    <ComponentRuleDialog
      component={model.props.component}
      system={system}
      code={reads.data?.group.codes[0] ?? ''}
      catalog={catalog}
      alternatives={configuration.settings.default_alternatives}
      exclusions={groupExclusions(reads)}
      onClose={() => overlays.setComponentRule(false)}
      onSave={async (alternatives) => {
        await writes.patch({ action: 'compatibility', alternatives });
        overlays.setComponentRule(false);
      }}
    />
  );
}

function codeRuleDescription(row?: ControlledComponentDetail['codes'][number]) {
  return row?.erp_descriptions[0]?.description || row?.item.erp_name || '';
}

function GroupCodeDialog({ model }: { model: WorkspaceModel }) {
  const { reads, overlays, writes } = model;
  const { compatibilityCode: code, compatibilityView, setCompatibilityCode } = overlays;
  if (!code || !reads.data) return null;
  const row = reads.sourceByCode.get(code);
  return (
    <CodeCompatibilityDialog
      component={model.props.component}
      system={row?.item.effective_system || reads.system}
      codes={reads.data.group.codes}
      code={code}
      description={codeRuleDescription(row)}
      initialView={compatibilityView}
      onClose={() => setCompatibilityCode('')}
      onSaved={() => {
        setCompatibilityCode('');
        void writes.refresh('Compatibilidad guardada.');
      }}
    />
  );
}

function WorkspaceOverlaysView({ model }: { model: WorkspaceModel }) {
  const { overlays, props } = model;
  return (
    <>
      <GroupedEditor model={model} />
      <PunctualWorkspaceDialogs model={model} />
      {overlays.proposalsOpen && (
        <OilProposals onClose={() => overlays.setProposalsOpen(false)} onCode={props.onCode} />
      )}
      <GroupVariantDialog model={model} />
      <GroupRuleDialog model={model} />
      <GroupCodeDialog model={model} />
    </>
  );
}

function WorkspaceBody({ model }: { model: WorkspaceModel }) {
  const { detail, data } = model.reads;
  return (
    <>
      {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
      {data ? (
        <WorkspaceLoadedBody model={model} data={data} />
      ) : (
        !detail.error && <Empty title="Cargando componente…" />
      )}
      <WorkspaceOverlaysView model={model} />
    </>
  );
}

function WorkspaceLoadedBody({
  model,
  data,
}: {
  model: WorkspaceModel;
  data: ControlledComponentDetail;
}) {
  const { tab } = model.location;
  return (
    <>
      {tab === 'consumption' && !model.props.page && (
        <OutputStatus publication={model.reads.configuration?.publication} />
      )}
      {tab !== 'configuration' && tab !== 'consumption' && (
        <WorkspacePublicationHeader inPlan={data.is_in_plan} reads={model.reads} />
      )}
      <WorkspaceTabs model={model} />
      <WorkspaceOperationErrors model={model} />
      <WorkspacePanels model={model} data={data} />
    </>
  );
}

function workspaceDescription(data?: ControlledComponentDetail) {
  if (!data) return '';
  return `${data.group.system || data.group.systems.join(' / ')} · ${data.group.codes.length} códigos`;
}

function WorkspaceFrame({ model, root }: { model: WorkspaceModel; root: WorkspaceRoot }) {
  const { props, reads, location, writes } = model;
  const onConsumption = location.tab === 'consumption';
  return (
    <DetailFrame
      page={props.page ?? false}
      compact={location.tab === 'configuration' || onConsumption}
      headerStatus={
        onConsumption ? <OutputStatus publication={reads.configuration?.publication} /> : null
      }
      title={props.component}
      description={workspaceDescription(reads.data)}
      open
      onClose={props.onClose}
      wide
      busy={writes.busy}
      className="component-workspace-dialog"
    >
      <div ref={root} className="component-workspace cw-board">
        <WorkspaceBody model={model} />
      </div>
    </DetailFrame>
  );
}

export function ComponentWorkspace(props: WorkspaceProps) {
  const page = Boolean(props.page);
  const root = useRef<HTMLDivElement>(null);
  const location = useWorkspaceLocation(page);
  const overlays = useWorkspaceOverlays();
  useWorkspaceMenus(root);
  const reads = useWorkspaceReads(props, location);
  const writes = useWorkspaceWrites(props, reads);
  const identity = workspaceIdentity(page, reads.data, props.expectedSystem);
  if (identity)
    return (
      <WorkspaceIdentityReview data={reads.data} props={props} mismatch={identity === 'mismatch'} />
    );
  const actions = workspaceInteractions(props, location, overlays, writes);
  return (
    <WorkspaceFrame model={{ props, location, overlays, reads, writes, actions }} root={root} />
  );
}
