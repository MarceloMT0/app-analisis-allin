import { FilterToolbar } from './FilterToolbar';
import { SummaryStrip } from './Visuals';
import { clearViewState, resolveRoute, useLocation, useViewState } from './navigation';
import { MultiSelectFilter } from './MultiSelectFilter';
import { queryParams } from './queryFilters';
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowLeftRight,
  Boxes,
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock3,
  History,
  Info,
  LoaderCircle,
  Plus,
  RotateCcw,
  Search,
  SlidersHorizontal,
  Tag,
  X,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import {
  ApiError,
  api,
  date,
  number,
  type ComponentDetail,
  type ComponentHistory,
  type ComponentItem,
  type ComponentPanel,
  type ComponentStatus,
  type ControlledComponentDetail,
  type ControlledComponentPanel,
  type FamilyPlanComponentActivity,
  type FamilyPlanPanel,
  type FamilyPlanSequenceStep,
} from './api';
import { Empty, ErrorBox, Modal } from './ui';

type View = 'components' | 'plans' | 'pending' | 'history';
type ComponentMode = 'controlled' | 'catalog';

const statusLabels: Record<ComponentStatus, string> = {
  correct: 'Correcto',
  pending: 'Pendiente',
  conflict: 'Conflicto',
  unclassified: 'Sin clasificar',
  corrected: 'Corregido',
};

function sentenceCase(value: string) {
  const normalized = value.trim();
  return normalized
    ? normalized.charAt(0).toLocaleUpperCase('es') + normalized.slice(1).toLocaleLowerCase('es')
    : '';
}

function StatusPill({ status }: { status: ComponentStatus }) {
  return <span className={`component-status ${status}`}>{statusLabels[status]}</span>;
}

type FamilyPlanActivityRole = FamilyPlanComponentActivity['activity_role'];

interface FamilyPlanActivityGroup {
  id: string;
  activity: string;
  role: FamilyPlanActivityRole;
  items: FamilyPlanComponentActivity[];
  maintenanceTypes: string[];
}

interface IndependentRuleDraft {
  code: string;
  family: string;
  frequency_km: string;
}

interface OutputQuotaDraft {
  family: string;
  policy_type: 'liquid' | 'installed_units';
  unit: string;
  quota_quantity: string;
  window_km: string;
  tolerance_percent: string;
  minimum_samples: string;
  expected_version: number | null;
}

function groupFamilyPlanActivities(items: FamilyPlanComponentActivity[]) {
  const grouped = new Map<string, FamilyPlanActivityGroup>();
  for (const item of items) {
    const normalizedActivity = item.activity.trim().toLocaleUpperCase('es');
    const id = normalizedActivity;
    const group = grouped.get(id);
    if (group) {
      group.items.push(item);
      if (
        item.activity_role === 'change' ||
        (item.activity_role === 'review' && group.role === 'other')
      ) {
        group.role = item.activity_role;
      }
      group.maintenanceTypes = Array.from(
        new Set([...group.maintenanceTypes, ...item.maintenance_types]),
      );
    } else {
      grouped.set(id, {
        id,
        activity: item.activity,
        role: item.activity_role,
        items: [item],
        maintenanceTypes: [...item.maintenance_types],
      });
    }
  }
  const roleOrder: Record<FamilyPlanActivityRole, number> = { change: 0, review: 1, other: 2 };
  return Array.from(grouped.values()).sort(
    (left, right) =>
      roleOrder[left.role] - roleOrder[right.role] ||
      right.items.length - left.items.length ||
      left.activity.localeCompare(right.activity, 'es'),
  );
}

export function Components({ onSaved }: { onSaved: (message: string) => void }) {
  const client = useQueryClient();
  const route = resolveRoute(useLocation());
  const view: View =
    route.view?.[0] === 'planes'
      ? 'plans'
      : route.view?.[0] === 'pendientes'
        ? 'pending'
        : route.view?.[0] === 'historial'
          ? 'history'
          : 'components';
  const mode: ComponentMode = route.view?.[0] === 'codigos' ? 'catalog' : 'controlled';
  const [query, setQuery] = useViewState('query', '');
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  const [component, setComponent] = useViewState<string[]>('component', []);
  const [system, setSystem] = useViewState<string[]>('system', []);
  const [family, setFamily] = useViewState<string[]>('family', []);
  const [status, setStatus] = useViewState<string[]>('status', []);
  const [sort, setSort] = useViewState(
    'sort',
    view === 'pending' ? 'status' : mode === 'catalog' ? 'code_asc' : 'component_asc',
  );
  const [offset, setOffset] = useViewState('offset', 0);
  const [planFamily, setPlanFamily] = useViewState('planFamily', '');
  const [planMp, setPlanMp] = useViewState('planMp', '');
  const [selectedCode, setSelectedCode] = useViewState<string | null>('edit_code', null);
  const [selectedComponent, setSelectedComponent] = useViewState<string | null>(
    'edit_component',
    null,
  );
  const [selectedSequence, setSelectedSequence] = useState<{
    family: string;
    vehicleCount: number;
    step: FamilyPlanSequenceStep;
  } | null>(null);

  useEffect(() => {
    setSelectedSequence(null);
  }, [route.base]);

  useEffect(() => {
    const timeout = window.setTimeout(() => setDebouncedQuery(query), 300);
    return () => window.clearTimeout(timeout);
  }, [query]);

  const params = queryParams({
    sort,
    offset: String(offset),
    limit: view === 'pending' ? '30' : '50',
  });
  if (debouncedQuery) params.set('query', debouncedQuery);
  component.forEach((value) => params.append('component', value));
  system.forEach((value) => params.append('system', value));
  family.forEach((value) => params.append('family', value));
  status.forEach((value) => params.append('status', value));
  const panel = useQuery({
    queryKey: ['components', debouncedQuery, component, system, family, status, sort, offset, view],
    queryFn: ({ signal }) => api<ComponentPanel>(`/componentes?${params}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled: view === 'pending' || (view === 'components' && mode === 'catalog'),
  });
  const controlledParams = queryParams({
    sort: sort.startsWith('component') || sort === 'codes_desc' ? sort : 'component_asc',
    offset: String(offset),
    limit: '50',
  });
  if (debouncedQuery) controlledParams.set('query', debouncedQuery);
  system.forEach((value) => controlledParams.append('system', value));
  family.forEach((value) => controlledParams.append('family', value));
  const controlledPanel = useQuery({
    queryKey: ['controlled-components', debouncedQuery, system, family, sort, offset],
    queryFn: ({ signal }) =>
      api<ControlledComponentPanel>(`/componentes/agrupados?${controlledParams}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    enabled: view === 'components' && mode === 'controlled',
  });
  const planParams = queryParams();
  if (planFamily) planParams.set('family', planFamily);
  const planPanel = useQuery({
    queryKey: ['component-family-plans', planFamily],
    queryFn: ({ signal }) =>
      api<FamilyPlanPanel>(`/componentes/planes?${planParams.toString()}`, { signal }),
    enabled: view === 'plans',
  });
  const history = useQuery({
    queryKey: ['components-history'],
    queryFn: ({ signal }) => api<ComponentHistory[]>('/componentes/historial', { signal }),
    enabled: view === 'history',
  });

  function clearFilters() {
    setQuery('');
    setComponent([]);
    setSystem([]);
    setFamily([]);
    setStatus([]);
    setSort(view === 'pending' ? 'status' : mode === 'controlled' ? 'component_asc' : 'code_asc');
    setOffset(0);
  }

  const visibleItems =
    view === 'pending'
      ? panel.data?.items.filter((item) =>
          ['pending', 'conflict', 'unclassified'].includes(item.status),
        )
      : panel.data?.items;
  const controlledSearching = query !== debouncedQuery || controlledPanel.isFetching;
  const catalogSearching = query !== debouncedQuery || panel.isFetching;
  const activeSearching = mode === 'controlled' ? controlledSearching : catalogSearching;

  return (
    <section className="components-view" aria-label="Gestión de componentes">
      {view === 'components' && (
        <div className="component-section">
          {mode === 'controlled' ? (
            <>
              <ControlledComponentFilters
                data={controlledPanel.data}
                query={query}
                setQuery={setQuery}
                system={system}
                setSystem={setSystem}
                family={family}
                setFamily={setFamily}
                sort={sort}
                setSort={setSort}
                clear={clearFilters}
                resetOffset={() => setOffset(0)}
                searching={controlledSearching}
              />
              <ComponentSearchRegion searching={controlledSearching}>
                <ControlledComponentResults panel={controlledPanel} open={setSelectedComponent} />
              </ComponentSearchRegion>
            </>
          ) : (
            <>
              <ComponentFilters
                data={panel.data}
                query={query}
                setQuery={setQuery}
                component={component}
                setComponent={setComponent}
                system={system}
                setSystem={setSystem}
                family={family}
                setFamily={setFamily}
                status={status}
                setStatus={setStatus}
                sort={sort}
                setSort={setSort}
                clear={clearFilters}
                resetOffset={() => setOffset(0)}
                searching={catalogSearching}
              />
              <ComponentSearchRegion searching={catalogSearching}>
                <ComponentResults
                  panel={panel}
                  items={visibleItems}
                  open={setSelectedCode}
                  emptyTitle="No encontramos componentes"
                />
              </ComponentSearchRegion>
            </>
          )}
          {(mode === 'controlled' ? controlledPanel.data : panel.data) && (
            <div className="pagination component-pagination">
              <span>
                {activeSearching
                  ? 'Buscando…'
                  : (mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)
                    ? `${offset + 1}–${Math.min(offset + 50, mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)} de ${number(mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)}`
                    : '0 resultados'}
              </span>
              <div>
                <button
                  className="button secondary"
                  disabled={activeSearching || offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - 50))}
                >
                  <ChevronLeft size={16} /> Anterior
                </button>
                <button
                  className="button secondary"
                  disabled={
                    activeSearching ||
                    offset + 50 >=
                      (mode === 'controlled' ? controlledPanel.data!.total : panel.data!.total)
                  }
                  onClick={() => setOffset(offset + 50)}
                >
                  Siguiente <ChevronRight size={16} />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {view === 'plans' && (
        <FamilyPlanView
          panel={planPanel}
          selectedFamily={planFamily}
          selectedMp={planMp}
          setFamily={(value) => {
            setPlanFamily(value);
            setPlanMp('');
            clearViewState(['activitySearch', 'activityRole', 'activityMp', 'activity']);
          }}
          setMp={setPlanMp}
          editInterval={(step) =>
            setSelectedSequence({
              family: planPanel.data?.family ?? '',
              vehicleCount: planPanel.data?.vehicle_count ?? 0,
              step,
            })
          }
        />
      )}

      {view === 'pending' && (
        <div className="component-section">
          <div className="component-section-heading">
            <div>
              <h2>Pendientes por revisar</h2>
              <p>Casos que necesitan clasificación o una frecuencia válida.</p>
            </div>
          </div>
          {panel.data && (
            <SummaryStrip
              label="Resumen de componentes"
              items={[
                {
                  label: 'por revisar',
                  icon: AlertTriangle,
                  value: number(panel.data.review_total),
                  tone: 'attention',
                },
                {
                  label: 'sin clasificar',
                  icon: Tag,
                  value: number(panel.data.unclassified_total),
                },
                {
                  label: 'con conflicto',
                  icon: ArrowLeftRight,
                  value: number(panel.data.conflict_total),
                  tone: 'attention',
                },
                { label: 'corregidos', icon: Check, value: number(panel.data.corrected_total) },
              ]}
            />
          )}
          <ComponentFilters
            data={panel.data}
            query={query}
            setQuery={setQuery}
            component={component}
            setComponent={setComponent}
            system={system}
            setSystem={setSystem}
            family={family}
            setFamily={setFamily}
            status={status}
            setStatus={setStatus}
            sort={sort}
            setSort={setSort}
            clear={clearFilters}
            resetOffset={() => setOffset(0)}
            pendingOnly
            searching={catalogSearching}
          />
          <ComponentSearchRegion searching={catalogSearching} label="Cargando pendientes…">
            <ComponentResults
              panel={panel}
              items={visibleItems}
              open={setSelectedCode}
              emptyTitle="No hay pendientes con estos filtros"
            />
          </ComponentSearchRegion>
        </div>
      )}

      {view === 'history' && (
        <ComponentHistoryView
          history={history.data}
          error={history.error}
          pending={history.isPending}
          retry={() => void history.refetch()}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
          }}
        />
      )}

      {selectedCode && (
        <ComponentEditor
          code={selectedCode}
          panel={panel.data}
          onClose={() => setSelectedCode(null)}
          onSaved={(value) => {
            onSaved(value);
            void client.invalidateQueries({ queryKey: ['components'] });
            void client.invalidateQueries({ queryKey: ['components-history'] });
          }}
        />
      )}
      {selectedComponent && (
        <ControlledComponentEditor
          component={selectedComponent}
          panel={controlledPanel.data}
          onClose={() => setSelectedComponent(null)}
          onSaved={(value) => {
            onSaved(value);
            setSelectedComponent(null);
            void client.invalidateQueries({ queryKey: ['components'] });
            void client.invalidateQueries({ queryKey: ['controlled-components'] });
            void client.invalidateQueries({ queryKey: ['component-family-plans'] });
            void client.invalidateQueries({ queryKey: ['components-history'] });
          }}
        />
      )}
      {selectedSequence && (
        <SequenceIntervalEditor
          {...selectedSequence}
          onClose={() => setSelectedSequence(null)}
          onSaved={(message) => {
            onSaved(message);
            setSelectedSequence(null);
            void client.invalidateQueries({ queryKey: ['component-family-plans'] });
          }}
        />
      )}
    </section>
  );
}

function PlanSubstituteEditor({ part }: { part: FamilyPlanComponentActivity['parts'][number] }) {
  const client = useQueryClient();
  const [codes, setCodes] = useState<string[]>(part.associated_codes ?? []);
  const [newCode, setNewCode] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [saved, setSaved] = useState(false);
  const currentCodes = part.associated_codes ?? [];
  const changed = [...codes].sort().join('|') !== [...currentCodes].sort().join('|');

  useEffect(() => {
    setCodes(part.associated_codes ?? []);
    setSaved(false);
  }, [part.associated_codes, part.substitution_version]);

  const save = useMutation({
    mutationFn: () =>
      api(`/componentes/planes/sustitutos`, {
        method: 'POST',
        body: JSON.stringify({
          primary_code: part.code,
          substitute_codes: codes,
          expected_version: part.substitution_version ?? null,
        }),
      }),
    onSuccess: () => {
      setError(null);
      setSaved(true);
      void client.invalidateQueries({ queryKey: ['component-family-plans'] });
    },
    onError: (value) => setError(value as Error),
  });

  function addCode() {
    const value = newCode.trim().toUpperCase();
    if (!value || value === part.code || codes.includes(value)) {
      setError(
        new ApiError('Indica un código distinto del principal y de los sustitutos existentes.'),
      );
      return;
    }
    setCodes((current) => [...current, value].sort());
    setNewCode('');
    setError(null);
    setSaved(false);
  }

  return (
    <div className="family-plan-substitute-editor">
      <strong>{sentenceCase(part.component)}</strong>
      <div className="family-plan-primary-code">
        <small>Código principal</small>
        <span>{part.code}</span>
      </div>
      <span className="family-plan-substitute-label">Sustitutos compatibles</span>
      {codes.length ? (
        <div className="family-plan-substitute-list">
          {codes.map((code) => (
            <span key={code} className="family-plan-substitute-code">
              {code}
              <button
                type="button"
                aria-label={`Quitar sustituto ${code}`}
                onClick={() => {
                  setCodes((current) => current.filter((value) => value !== code));
                  setSaved(false);
                }}
                disabled={save.isPending}
              >
                <X size={13} />
              </button>
            </span>
          ))}
        </div>
      ) : (
        <small>Sin sustitutos registrados.</small>
      )}
      <div className="family-plan-substitute-add">
        <input
          aria-label={`Código ERP sustituto de ${part.code}`}
          value={newCode}
          onChange={(event) => setNewCode(event.target.value.toUpperCase())}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              addCode();
            }
          }}
          placeholder="Código ERP"
        />
        <button
          className="button secondary"
          type="button"
          onClick={addCode}
          disabled={save.isPending}
        >
          <Plus size={14} /> Agregar
        </button>
      </div>
      {error && <ErrorBox error={error} />}
      {saved && <small className="family-plan-substitute-saved">Sustitutos guardados.</small>}
      {changed && (
        <button
          className="button primary family-plan-substitute-save"
          type="button"
          onClick={() => save.mutate()}
          disabled={save.isPending}
        >
          {save.isPending ? 'Guardando…' : 'Guardar sustitutos'}
        </button>
      )}
    </div>
  );
}

function FamilyPlanView({
  panel,
  selectedFamily,
  selectedMp,
  setFamily,
  setMp,
  editInterval,
}: {
  panel: UseQueryResult<FamilyPlanPanel, Error>;
  selectedFamily: string;
  selectedMp: string;
  setFamily: (value: string) => void;
  setMp: (value: string) => void;
  editInterval: (step: FamilyPlanSequenceStep) => void;
}) {
  const [search, setSearch] = useViewState('activitySearch', '');
  const [roleFilter, setRoleFilter] = useViewState<string[]>('activityRole', []);
  const [mpFilter, setMpFilter] = useViewState<string[]>('activityMp', []);
  const [selectedActivityId, setSelectedActivityId] = useViewState('activity', '');

  if (panel.error)
    return (
      <div className="component-section">
        <ErrorBox error={panel.error} retry={() => void panel.refetch()} />
      </div>
    );
  if (panel.isPending)
    return (
      <div className="component-section">
        <Empty title="Cargando plan por familia…" />
      </div>
    );
  if (!panel.data?.families.length)
    return (
      <div className="component-section">
        <Empty title="No hay componentes de cambio en el plan activo" />
      </div>
    );

  const activeMp =
    selectedMp ||
    panel.data.sequence_steps[0]?.current_maintenance ||
    panel.data.special_maintenances[0]?.special_maintenance ||
    panel.data.maintenance_types.find((mp) => mp !== 'MP0') ||
    '';
  const groupedActivities = groupFamilyPlanActivities(panel.data.activities);
  const normalizedSearch = search.trim().toLocaleLowerCase('es');
  const visibleActivities = groupedActivities.filter(
    (group) =>
      (!roleFilter.length || roleFilter.includes(group.role)) &&
      (!mpFilter.length || mpFilter.some((mp) => group.maintenanceTypes.includes(mp))) &&
      (!normalizedSearch ||
        [
          group.activity,
          ...group.items.flatMap((item) => [
            item.component,
            ...item.codes,
            ...(item.parts ?? []).flatMap((part) => [
              part.description,
              ...(part.associated_codes ?? []),
            ]),
          ]),
        ].some((value) => value.toLocaleLowerCase('es').includes(normalizedSearch))),
  );
  const selectedActivity = visibleActivities.find((group) => group.id === selectedActivityId);
  const roleLabels: Record<FamilyPlanActivityRole, string> = {
    change: 'Cambio',
    review: 'Inspección',
    other: 'Otro trabajo',
  };
  const lastSequenceStep = panel.data.sequence_steps.at(-1);
  return (
    <div className="component-section family-plan-view">
      <div className="component-section-heading family-plan-heading">
        <div>
          <span className="section-eyebrow">PLAN PREVENTIVO</span>
          <h2>Plan de mantenimiento por kilometraje</h2>
          <p>
            Familia: <strong>{panel.data.family}</strong>
            <span> · {number(panel.data.vehicle_count)} vehículos</span>
          </p>
        </div>
        <label>
          Familia
          <select
            value={selectedFamily || panel.data.family}
            onChange={(event) => setFamily(event.target.value)}
          >
            {panel.data.families.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
      </div>

      <section className="family-plan-flow" aria-labelledby="family-plan-flow-title">
        <div className="family-plan-block-heading">
          <h3 id="family-plan-flow-title">Cómo avanza el plan</h3>
        </div>
        {panel.data.sequence_steps.length ? (
          <div className="family-plan-sequence" aria-label="Secuencia ordinaria de mantenimientos">
            {panel.data.sequence_steps.map((step) => (
              <div
                className="family-plan-sequence-step"
                key={`${step.current_maintenance}-${step.next_maintenance}`}
              >
                <button
                  className={`family-plan-node ${activeMp === step.current_maintenance ? 'selected' : ''}`}
                  onClick={() => setMp(step.current_maintenance)}
                >
                  {step.current_maintenance}
                </button>
                <span className="family-plan-transition">
                  <button
                    className={`family-plan-interval-button ${step.override_version ? 'overridden' : ''}`}
                    type="button"
                    aria-label={`Editar recorrido de ${step.current_maintenance} a ${step.next_maintenance}`}
                    onClick={() => editInterval(step)}
                  >
                    <strong>{number(step.interval_km)} km</strong>
                    <small>{step.override_version ? 'Modificado' : 'Editar'}</small>
                  </button>
                  <i aria-hidden="true">→</i>
                </span>
              </div>
            ))}
            {lastSequenceStep && (
              <button
                className="family-plan-node family-plan-cycle-return"
                aria-label={`El ciclo vuelve a ${lastSequenceStep.next_maintenance}`}
                onClick={() => setMp(lastSequenceStep.next_maintenance)}
              >
                {lastSequenceStep.next_maintenance}
              </button>
            )}
          </div>
        ) : (
          <p className="family-plan-missing">
            Esta familia no tiene una secuencia ordinaria válida.
          </p>
        )}
        {!!panel.data.sequence_steps.length && (
          <p className="family-plan-cycle-help">
            El ciclo vuelve a {lastSequenceStep?.next_maintenance} y continúa siguiendo el
            kilometraje indicado entre mantenimientos.
          </p>
        )}
      </section>

      {!!panel.data.special_maintenances.length && (
        <section className="family-plan-specials" aria-labelledby="family-plan-specials-title">
          <h3 id="family-plan-specials-title">Mantenimientos extraordinarios</h3>
          <div className="family-plan-special-list">
            {panel.data.special_maintenances.map((item) => (
              <button
                key={`${item.base_maintenance}-${item.special_maintenance}`}
                className={activeMp === item.special_maintenance ? 'selected' : ''}
                onClick={() => setMp(item.special_maintenance)}
              >
                <CalendarDays size={18} aria-hidden="true" />
                <span>
                  <strong>{item.special_maintenance}</strong> · objetivo {number(item.milestone_km)}{' '}
                  km
                </span>
              </button>
            ))}
          </div>
          <div className="family-plan-special-note">
            <Info size={17} aria-hidden="true" />
            <span>Se programan al acercarse o superar su kilometraje objetivo.</span>
          </div>
        </section>
      )}

      <section className="family-plan-workspace" aria-label="Actividades del plan">
        <FilterToolbar className="family-plan-toolbar">
          <label className="family-plan-search">
            <Search size={17} aria-hidden="true" />
            <span className="sr-only">Buscar actividad, componente o código ERP</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Buscar actividad, componente o código ERP"
            />
          </label>
          <MultiSelectFilter
            label="Tipo de trabajo"
            emptyLabel="Todos"
            options={[
              { value: 'change', label: 'Cambio' },
              { value: 'review', label: 'Inspección' },
              { value: 'other', label: 'Otro trabajo' },
            ]}
            selected={roleFilter}
            onChange={(values) => {
              setRoleFilter(values);
            }}
          />
          <MultiSelectFilter
            label="MP"
            ariaLabel="Filtrar por MP"
            emptyLabel="Todos"
            options={(panel.data.maintenance_types.filter((mp) => mp !== 'MP0') ?? []).map(
              (mp) => ({ value: mp, label: mp }),
            )}
            selected={mpFilter}
            onChange={(values) => {
              setMpFilter(values);
            }}
          />
          <span className="family-plan-result-count">{visibleActivities.length} actividades</span>
        </FilterToolbar>
        <div className={`family-plan-workspace-grid ${selectedActivity ? 'has-detail' : ''}`}>
          <div className="family-plan-table-wrap">
            <table className="family-plan-table">
              <thead>
                <tr>
                  <th scope="col">Actividad</th>
                  <th scope="col">Componentes</th>
                  <th scope="col">Tipo de trabajo</th>
                  {panel.data.maintenance_types
                    .filter((mp) => mp !== 'MP0')
                    .map((mp) => (
                      <th key={mp} scope="col" className={mp === activeMp ? 'active-mp' : ''}>
                        {mp}
                      </th>
                    ))}
                </tr>
              </thead>
              <tbody>
                {visibleActivities.map((group) => {
                  const components = Array.from(
                    new Set(group.items.map((item) => sentenceCase(item.component))),
                  );
                  return (
                    <tr
                      key={group.id}
                      className={`${selectedActivity?.id === group.id ? 'selected' : ''} ${group.maintenanceTypes.includes(activeMp) ? 'in-active-mp' : ''}`}
                      tabIndex={0}
                      onClick={() => setSelectedActivityId(group.id)}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          setSelectedActivityId(group.id);
                        }
                      }}
                    >
                      <td>
                        <strong className="family-plan-select-activity">
                          {sentenceCase(group.activity)}
                        </strong>
                      </td>
                      <td>
                        <span
                          className="family-plan-component-summary"
                          title={components.join(', ')}
                        >
                          {components.join(', ') || 'Sin componente'}
                        </span>
                      </td>
                      <td>
                        <span className={`family-plan-type ${group.role}`}>
                          {roleLabels[group.role]}
                        </span>
                      </td>
                      {panel.data.maintenance_types
                        .filter((mp) => mp !== 'MP0')
                        .map((mp) => (
                          <td
                            key={mp}
                            className={`family-plan-mp-cell ${mp === activeMp ? 'active-mp' : ''}`}
                          >
                            {group.maintenanceTypes.includes(mp) ? (
                              <span className="family-plan-dot" aria-label={`Aplica en ${mp}`}>
                                ●
                              </span>
                            ) : (
                              <span aria-hidden="true">–</span>
                            )}
                          </td>
                        ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {!visibleActivities.length && (
              <p className="family-plan-activity-empty">No hay actividades con estos filtros.</p>
            )}
          </div>
          {selectedActivity && (
            <aside className="family-plan-detail" aria-label="Detalle de actividad">
              <div className="family-plan-detail-heading">
                <span className="section-eyebrow">DETALLE DE ACTIVIDAD</span>
                <button
                  type="button"
                  onClick={() => setSelectedActivityId('')}
                  aria-label="Cerrar detalle"
                >
                  <X size={16} aria-hidden="true" /> Cerrar
                </button>
              </div>
              <h3>{sentenceCase(selectedActivity.activity)}</h3>
              <p>
                {roleLabels[selectedActivity.role]} · {selectedActivity.maintenanceTypes.join(', ')}
              </p>
              <h4>Códigos del plan y sustitutos</h4>
              <div className="family-plan-detail-items">
                {Array.from(
                  new Map(
                    selectedActivity.items
                      .flatMap((item) =>
                        item.parts?.length
                          ? item.parts
                          : item.codes.map((code) => ({
                              code,
                              associated_codes: [],
                              substitution_version: null,
                              description: '',
                              component: item.component,
                              quantity_by_mp: {} as Record<string, number | null>,
                              unit: '',
                              source_row: 0,
                            })),
                      )
                      .map((part) => [part.code, part]),
                  ).values(),
                ).map((part) => (
                  <PlanSubstituteEditor key={part.code} part={part} />
                ))}
              </div>
            </aside>
          )}
        </div>
      </section>
    </div>
  );
}

function SequenceIntervalEditor({
  family,
  vehicleCount,
  step,
  onClose,
  onSaved,
}: {
  family: string;
  vehicleCount: number;
  step: FamilyPlanSequenceStep;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [intervalKm, setIntervalKm] = useState(String(step.interval_km));
  const [reason, setReason] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const parsedInterval = Number(intervalKm);

  const save = useMutation({
    mutationFn: () =>
      api<FamilyPlanSequenceStep>('/componentes/planes/secuencia/intervalo', {
        method: 'POST',
        body: JSON.stringify({
          family,
          current_maintenance: step.current_maintenance,
          next_maintenance: step.next_maintenance,
          interval_km: parsedInterval,
          reason,
          expected_version: step.override_version,
          recalculate: true,
        }),
      }),
    onSuccess: () => onSaved('Kilometraje del plan actualizado. Se inició el recálculo.'),
    onError: (value) => setError(value as Error),
  });
  const restore = useMutation({
    mutationFn: () =>
      api<FamilyPlanSequenceStep>('/componentes/planes/secuencia/intervalo/restaurar', {
        method: 'POST',
        body: JSON.stringify({
          family,
          current_maintenance: step.current_maintenance,
          next_maintenance: step.next_maintenance,
          reason,
          expected_version: step.override_version,
          recalculate: true,
        }),
      }),
    onSuccess: () => onSaved('Se restauró el kilometraje original y se inició el recálculo.'),
    onError: (value) => setError(value as Error),
  });
  const busy = save.isPending || restore.isPending;
  const canSave =
    Number.isFinite(parsedInterval) &&
    parsedInterval > 0 &&
    parsedInterval !== step.interval_km &&
    parsedInterval !== step.imported_interval_km &&
    reason.trim().length >= 3;

  return (
    <Modal
      title={`Recorrido ${step.current_maintenance} → ${step.next_maintenance}`}
      description="Kilómetros que debe recorrer el vehículo para pasar al siguiente MP"
      open
      onClose={onClose}
      busy={busy}
    >
      <div className="sequence-interval-editor">
        <section className="sequence-interval-context">
          <div>
            <span>Familia</span>
            <strong>{family}</strong>
          </div>
          <div>
            <span>Vehículos afectados</span>
            <strong>{number(vehicleCount)}</strong>
          </div>
        </section>
        <div className="sequence-interval-values">
          <div>
            <span>Valor vigente</span>
            <strong>{number(step.interval_km)} km</strong>
          </div>
          <div>
            <span>Valor original del Excel</span>
            <strong>{number(step.imported_interval_km)} km</strong>
          </div>
        </div>
        <label>
          Nuevo recorrido en km
          <input
            type="number"
            min="1"
            max="10000000"
            step="1"
            value={intervalKm}
            onChange={(event) => {
              setIntervalKm(event.target.value);
              setError(null);
            }}
            autoFocus
          />
          {parsedInterval === step.imported_interval_km && step.override_version && (
            <small>Para volver al original, usa “Restaurar valor original”.</small>
          )}
        </label>
        <label>
          Motivo del cambio
          <textarea
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
              setError(null);
            }}
            placeholder="Ej.: ajuste aprobado del plan preventivo"
          />
        </label>
        <p className="sequence-interval-warning">
          Al guardar, el nuevo recorrido se aplicará al cálculo de esta familia. El Excel original
          no se modificará.
        </p>
        {error && <ErrorBox error={error} />}
        <div className="form-actions component-actions sequence-interval-actions">
          {step.override_version && (
            <button
              className="button secondary restore-interval"
              type="button"
              disabled={busy || reason.trim().length < 3}
              onClick={() => restore.mutate()}
            >
              <RotateCcw size={16} /> Restaurar valor original
            </button>
          )}
          <span />
          <button className="button secondary" type="button" onClick={onClose} disabled={busy}>
            Cancelar
          </button>
          <button
            className="button primary"
            type="button"
            disabled={!canSave || busy}
            onClick={() => save.mutate()}
          >
            {save.isPending ? 'Guardando…' : 'Guardar y recalcular'}
          </button>
        </div>
      </div>
    </Modal>
  );
}

function ComponentFilters({
  data,
  query,
  setQuery,
  component,
  setComponent,
  system,
  setSystem,
  family,
  setFamily,
  status,
  setStatus,
  sort,
  setSort,
  clear,
  resetOffset,
  searching,
  pendingOnly = false,
}: {
  data?: ComponentPanel;
  query: string;
  setQuery: (value: string) => void;
  component: string[];
  setComponent: (value: string[]) => void;
  system: string[];
  setSystem: (value: string[]) => void;
  family: string[];
  setFamily: (value: string[]) => void;
  status: string[];
  setStatus: (value: string[]) => void;
  sort: string;
  setSort: (value: string) => void;
  clear: () => void;
  resetOffset: () => void;
  searching?: boolean;
  pendingOnly?: boolean;
}) {
  function update(setter: (value: string) => void, value: string) {
    setter(value);
    resetOffset();
  }
  return (
    <FilterToolbar className="component-filters">
      <label className="component-search">
        Buscar
        <span className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar componente por código o descripción ERP"
            placeholder="Código o descripción ERP…"
            value={query}
            onChange={(event) => update(setQuery, event.target.value)}
          />
          {searching && <LoaderCircle className="component-search-spinner" aria-hidden="true" />}
        </span>
      </label>
      <MultiSelectFilter
        label="Componente"
        emptyLabel="Todos"
        options={(data?.components ?? []).map((value) => ({ value: value, label: value }))}
        selected={component}
        onChange={(values) => {
          setComponent(values);
          resetOffset();
        }}
      />
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={(data?.systems ?? []).map((value) => ({ value: value, label: value }))}
        selected={system}
        onChange={(values) => {
          setSystem(values);
          resetOffset();
        }}
      />
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        options={(data?.families ?? []).map((value) => ({ value: value, label: value }))}
        selected={family}
        onChange={(values) => {
          setFamily(values);
          resetOffset();
        }}
      />
      {!pendingOnly && (
        <MultiSelectFilter
          label="Estado"
          emptyLabel="Todos"
          options={data?.statuses ?? []}
          selected={status}
          onChange={(values) => {
            setStatus(values);
            resetOffset();
          }}
        />
      )}
      <label>
        Ordenar
        <select value={sort} onChange={(event) => update(setSort, event.target.value)}>
          <option value="status">Prioridad de revisión</option>
          <option value="code_asc">Código: A a Z</option>
          <option value="code_desc">Código: Z a A</option>
        </select>
      </label>
      <button className="text-button component-clear" onClick={clear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function ControlledComponentFilters({
  data,
  query,
  setQuery,
  system,
  setSystem,
  family,
  setFamily,
  sort,
  setSort,
  clear,
  resetOffset,
  searching,
}: {
  data?: ControlledComponentPanel;
  query: string;
  setQuery: (value: string) => void;
  system: string[];
  setSystem: (value: string[]) => void;
  family: string[];
  setFamily: (value: string[]) => void;
  sort: string;
  setSort: (value: string) => void;
  clear: () => void;
  resetOffset: () => void;
  searching: boolean;
}) {
  function update(setter: (value: string) => void, value: string) {
    setter(value);
    resetOffset();
  }
  return (
    <FilterToolbar className="component-filters controlled-component-filters">
      <label className="component-search">
        Buscar
        <span className="input-icon">
          <Search size={17} />
          <input
            aria-label="Buscar componente controlado o código"
            placeholder="Componente o código…"
            value={query}
            onChange={(event) => update(setQuery, event.target.value)}
          />
          {searching && <LoaderCircle className="component-search-spinner" aria-hidden="true" />}
        </span>
      </label>
      <MultiSelectFilter
        label="Sistema"
        emptyLabel="Todos"
        options={(data?.systems ?? []).map((value) => ({ value: value, label: value }))}
        selected={system}
        onChange={(values) => {
          setSystem(values);
          resetOffset();
        }}
      />
      <MultiSelectFilter
        label="Familia"
        emptyLabel="Todas"
        options={(data?.families ?? []).map((value) => ({ value: value, label: value }))}
        selected={family}
        onChange={(values) => {
          setFamily(values);
          resetOffset();
        }}
      />
      <label>
        Ordenar
        <select value={sort} onChange={(event) => update(setSort, event.target.value)}>
          <option value="component_asc">Componente: A a Z</option>
          <option value="component_desc">Componente: Z a A</option>
          <option value="codes_desc">Mayor cantidad de códigos</option>
        </select>
      </label>
      <button className="text-button component-clear" onClick={clear}>
        Limpiar
      </button>
    </FilterToolbar>
  );
}

function ComponentSearchRegion({
  searching,
  label = 'Buscando componentes…',
  children,
}: {
  searching: boolean;
  label?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="component-search-region">
      {searching && (
        <div className="component-search-progress" role="status" aria-live="polite">
          <LoaderCircle size={16} aria-hidden="true" />
          {label}
        </div>
      )}
      <div
        className={searching ? 'component-search-results is-searching' : 'component-search-results'}
        aria-busy={searching}
      >
        {children}
      </div>
    </div>
  );
}

function ControlledComponentResults({
  panel,
  open,
}: {
  panel: UseQueryResult<ControlledComponentPanel, Error>;
  open: (component: string) => void;
}) {
  if (panel.error) return <ErrorBox error={panel.error} retry={() => void panel.refetch()} />;
  if (panel.isPending) return <Empty title="Cargando componentes controlados…" />;
  if (!panel.data?.items.length) {
    return (
      <Empty title="No encontramos componentes controlados">Prueba cambiando los filtros.</Empty>
    );
  }
  return (
    <div className="table-scroll component-table-wrap">
      <table className="component-table controlled-component-table">
        <thead>
          <tr>
            <th>Componente controlado</th>
            <th>Sistema</th>
            <th>Códigos asociados</th>
            <th>Familias</th>
            <th>
              <span className="sr-only">Abrir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {panel.data.items.map((group) => (
            <tr
              key={group.component}
              className="clickable-row"
              onClick={() => open(group.component)}
            >
              <td>
                <button className="component-code" type="button">
                  {group.component}
                </button>
                {group.issues[0] && <em>{group.issues[0]}</em>}
              </td>
              <td>{group.system || `${group.systems.length} sistemas`}</td>
              <td>
                <strong>{number(group.codes.length)}</strong>
                <small>{group.codes.slice(0, 3).join(' · ')}</small>
              </td>
              <td>
                {group.families.length ? (
                  <>
                    <strong>{group.families.slice(0, 2).join(' · ')}</strong>
                    {group.families.length > 2 && (
                      <small>+{group.families.length - 2} familias</small>
                    )}
                  </>
                ) : (
                  'Sin uso en plan'
                )}
              </td>
              <td>
                <button
                  className="icon-button"
                  type="button"
                  aria-label={`Abrir componente ${group.component}`}
                >
                  <ChevronRight size={18} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ComponentResults({
  panel,
  items,
  open,
  emptyTitle,
}: {
  panel: UseQueryResult<ComponentPanel, Error>;
  items?: ComponentItem[];
  open: (code: string) => void;
  emptyTitle: string;
}) {
  if (panel.error) return <ErrorBox error={panel.error} retry={() => void panel.refetch()} />;
  if (panel.isPending) return <Empty title="Cargando componentes…" />;
  if (!items?.length) return <Empty title={emptyTitle}>Prueba cambiando los filtros.</Empty>;
  return (
    <div className="table-scroll component-table-wrap">
      <table className="component-table">
        <thead>
          <tr>
            <th>Código / descripción en Salidas ERP</th>
            <th>Componente controlado</th>
            <th>Sistema</th>
            <th>Familias</th>
            <th>Frecuencia</th>
            <th>Estado</th>
            <th>
              <span className="sr-only">Abrir</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.code} className="clickable-row" onClick={() => open(item.code)}>
              <td>
                <button className="component-code" type="button">
                  {item.code}
                </button>
                <span className="component-erp-description">
                  {item.erp_description || 'Sin movimientos en Salidas ERP'}
                </span>
                {item.erp_description && (
                  <small className="component-erp-evidence">
                    {number(item.erp_movement_count)} movimientos
                    {item.erp_last_movement_date
                      ? ` · última salida ${date(item.erp_last_movement_date)}`
                      : ''}
                    {item.erp_description_variants > 1
                      ? ` · ${number(item.erp_description_variants)} descripciones`
                      : ''}
                  </small>
                )}
                <small className="component-master-reference">
                  Referencia Maestro/Plan: {item.erp_name || 'sin referencia'}
                </small>
                {item.issues[0] && <em>{item.issues[0]}</em>}
              </td>
              <td>{item.effective_component || 'Sin clasificar'}</td>
              <td>{item.effective_system || '—'}</td>
              <td>
                {item.families.length ? `${item.families.length} familias` : 'Sin uso en plan'}
              </td>
              <td>
                {item.frequency_km ? `${number(item.frequency_km)} km` : 'Variable o pendiente'}
              </td>
              <td>
                <StatusPill status={item.status} />
              </td>
              <td>
                <button
                  className="icon-button"
                  type="button"
                  aria-label={`Revisar código ${item.code}`}
                >
                  <ChevronRight size={18} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ComponentEditor({
  code,
  panel,
  onClose,
  onSaved,
}: {
  code: string;
  panel?: ComponentPanel;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const detail = useQuery({
    queryKey: ['component-detail', code],
    queryFn: ({ signal }) =>
      api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}`, { signal }),
  });
  const [component, setComponent] = useState('');
  const [system, setSystem] = useState('');
  const [equivalents, setEquivalents] = useState('');
  const [changeFrequency, setChangeFrequency] = useState(false);
  const [frequencyFamily, setFrequencyFamily] = useState('');
  const [frequencyKm, setFrequencyKm] = useState('');
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    if (!detail.data) return;
    const item = detail.data.item;
    setComponent(item.effective_component || '');
    setSystem(item.effective_system || '');
    setEquivalents(item.equivalent_codes.join(', '));
    const first = detail.data.frequency_overrides[0];
    setFrequencyFamily(first?.family || item.families[0] || '');
    setFrequencyKm(
      first ? String(first.frequency_km) : item.frequency_km ? String(item.frequency_km) : '',
    );
  }, [detail.data]);

  const save = useMutation({
    mutationFn: () => {
      setError(null);
      const currentFrequency = detail.data?.frequency_overrides.find(
        (value) => value.family === frequencyFamily,
      );
      return api<ComponentDetail>(`/componentes/${encodeURIComponent(code)}/correccion`, {
        method: 'POST',
        body: JSON.stringify({
          component,
          system,
          equivalent_codes: equivalents
            .split(/[,;\n]/)
            .map((value) => value.trim())
            .filter(Boolean),
          expected_version: detail.data?.item.classification_version,
          frequency: changeFrequency
            ? {
                family: frequencyFamily,
                frequency_km: Number(frequencyKm),
                expected_version: currentFrequency?.version,
              }
            : null,
          recalculate: true,
        }),
      });
    },
    onSuccess: (value) => {
      client.setQueryData(['component-detail', code], value);
      onSaved('Corrección guardada.');
      onClose();
    },
    onError: (value) => setError(value as Error),
  });

  const item = detail.data?.item;
  const erpDescriptions = detail.data?.erp_descriptions ?? [];
  const canSave = Boolean(
    component.trim() &&
    system.trim() &&
    (!changeFrequency || (frequencyFamily && Number(frequencyKm) > 0)),
  );
  return (
    <Modal
      title={item?.effective_component || `Componente ${code}`}
      description={code}
      open
      onClose={onClose}
      wide
      busy={save.isPending}
    >
      <div className="component-editor">
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        {detail.isPending ? (
          <Empty title="Cargando componente…" />
        ) : (
          item && (
            <>
              <div className="component-editor-grid">
                <div className="component-form-card">
                  <h3>Clasificación</h3>
                  <section
                    className="erp-description-evidence"
                    aria-label="Descripción en salidas ERP"
                  >
                    <span>Descripción en salidas ERP</span>
                    {erpDescriptions.length ? (
                      <ul>
                        {erpDescriptions.map((evidence) => (
                          <li key={evidence.description}>
                            <strong>{evidence.description}</strong>
                            <small>
                              {number(evidence.movement_count)}{' '}
                              {evidence.movement_count === 1 ? 'movimiento' : 'movimientos'}
                              {evidence.last_movement_date
                                ? ` · última salida ${date(evidence.last_movement_date)}`
                                : ''}
                            </small>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <strong>Sin descripción encontrada en las salidas para este código.</strong>
                    )}
                  </section>
                  <div className="source-comparison">
                    <span>
                      Referencia en maestro o plan{' '}
                      <strong>{item.erp_name || 'Sin referencia'}</strong>
                    </span>
                    <span>
                      Componente en el maestro{' '}
                      <strong>{item.imported_component || 'Sin clasificar'}</strong>
                    </span>
                    <span>
                      Sistema en el maestro <strong>{item.imported_system || 'Sin sistema'}</strong>
                    </span>
                  </div>
                  <label>
                    Componente controlado
                    <input
                      list="component-options"
                      value={component}
                      onChange={(event) => setComponent(event.target.value.toUpperCase())}
                    />
                    <datalist id="component-options">
                      {panel?.components.map((value) => (
                        <option key={value} value={value} />
                      ))}
                    </datalist>
                  </label>
                  <label>
                    Sistema
                    <input
                      list="system-options"
                      value={system}
                      onChange={(event) => setSystem(event.target.value.toUpperCase())}
                    />
                    <datalist id="system-options">
                      {panel?.systems.map((value) => (
                        <option key={value} value={value} />
                      ))}
                    </datalist>
                  </label>
                  <label>
                    Códigos equivalentes
                    <input
                      value={equivalents}
                      onChange={(event) => setEquivalents(event.target.value.toUpperCase())}
                      placeholder="Separados por coma"
                    />
                    <small>Sus salidas contarán para el mismo componente.</small>
                  </label>
                  <label className="frequency-toggle">
                    <input
                      type="checkbox"
                      checked={changeFrequency}
                      onChange={(event) => setChangeFrequency(event.target.checked)}
                    />
                    Modificar también una frecuencia
                  </label>
                  {changeFrequency && (
                    <div className="frequency-fields">
                      <label>
                        Familia
                        <select
                          value={frequencyFamily}
                          onChange={(event) => setFrequencyFamily(event.target.value)}
                        >
                          <option value="">Selecciona una familia</option>
                          {item.families.map((value) => (
                            <option key={value}>{value}</option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Frecuencia en km
                        <input
                          type="number"
                          min="1"
                          max="10000000"
                          value={frequencyKm}
                          onChange={(event) => setFrequencyKm(event.target.value)}
                        />
                      </label>
                    </div>
                  )}
                </div>
                <aside className="component-impact">
                  <h3>Impacto antes de guardar</h3>
                  <div className="impact-number">
                    <SlidersHorizontal />
                    <strong>{number(item.affected_vehicle_count)}</strong>
                    <span>vehículos del plan</span>
                  </div>
                  <p>
                    {item.families.length
                      ? `Se revisarán ${item.families.length} familias relacionadas.`
                      : 'Este código no tiene una familia activa en el plan.'}
                  </p>
                  {item.issues.length > 0 && (
                    <div className="component-issues">
                      <strong>Motivos de revisión</strong>
                      <ul>
                        {item.issues.map((value) => (
                          <li key={value}>{value}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </aside>
              </div>
              <div className="component-plan-uses">
                <h3>Uso en el plan</h3>
                {item.plan_usages.length ? (
                  item.plan_usages.map((usage) => (
                    <div key={usage.source_row}>
                      <strong>{usage.activity || 'Actividad no indicada'}</strong>
                      <span>
                        {usage.family} ·{' '}
                        {usage.frequency_km ? `${number(usage.frequency_km)} km` : 'Sin frecuencia'}
                      </span>
                    </div>
                  ))
                ) : (
                  <p>No aparece en el plan preventivo activo.</p>
                )}
              </div>
              {error && <ErrorBox error={error} />}
              <div className="form-actions component-actions">
                <button className="button secondary" onClick={onClose} disabled={save.isPending}>
                  Cancelar
                </button>
                <button
                  className="button primary"
                  onClick={() => save.mutate()}
                  disabled={!canSave || save.isPending}
                >
                  {save.isPending ? 'Guardando…' : 'Guardar y recalcular'}
                </button>
              </div>
            </>
          )
        )}
      </div>
    </Modal>
  );
}

function ControlledComponentEditor({
  component: initialComponent,
  panel,
  onClose,
  onSaved,
}: {
  component: string;
  panel?: ControlledComponentPanel;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const detail = useQuery({
    queryKey: ['controlled-component-detail', initialComponent],
    queryFn: ({ signal }) =>
      api<ControlledComponentDetail>(
        `/componentes/agrupados/detalle?component=${encodeURIComponent(initialComponent)}`,
        { signal },
      ),
  });
  const [name, setName] = useState(initialComponent);
  const [system, setSystem] = useState('');
  const [codes, setCodes] = useState<string[]>([]);
  const [newCode, setNewCode] = useState('');
  const [frequencyValues, setFrequencyValues] = useState<Record<string, string>>({});
  const [independentBase, setIndependentBase] = useState('');
  const [varyByCode, setVaryByCode] = useState(false);
  const [varyByFamily, setVaryByFamily] = useState(false);
  const [restrictCodesByFamily, setRestrictCodesByFamily] = useState(false);
  const [independentRules, setIndependentRules] = useState<IndependentRuleDraft[]>([]);
  const [codeFamilies, setCodeFamilies] = useState<Record<string, string[]>>({});
  const [ruleCode, setRuleCode] = useState('');
  const [ruleFamily, setRuleFamily] = useState('');
  const [ruleFrequency, setRuleFrequency] = useState('');
  const [policyError, setPolicyError] = useState('');
  const [outputQuotas, setOutputQuotas] = useState<OutputQuotaDraft[]>([]);
  const [error, setError] = useState<Error | null>(null);
  const [codeError, setCodeError] = useState('');

  useEffect(() => {
    if (!detail.data) return;
    setName(detail.data.group.component);
    setSystem(detail.data.group.system || detail.data.group.systems[0] || '');
    setCodes(detail.data.group.codes);
    setFrequencyValues(
      Object.fromEntries(
        detail.data.frequencies.map((value) => [
          value.family,
          value.frequency_km == null ? '' : String(value.frequency_km),
        ]),
      ),
    );
    const policy = detail.data.independent_policy;
    setIndependentBase(policy ? String(policy.default_frequency_km) : '');
    setVaryByCode(policy?.vary_by_code ?? false);
    setVaryByFamily(policy?.vary_by_family ?? false);
    setRestrictCodesByFamily(policy?.restrict_codes_by_family ?? false);
    setIndependentRules(
      policy?.frequency_rules.map((value) => ({
        code: value.code,
        family: value.family,
        frequency_km: String(value.frequency_km),
      })) ?? [],
    );
    const savedCompatibility = Object.fromEntries(
      policy?.code_families.map((value) => [value.code, value.families]) ?? [],
    );
    setCodeFamilies(
      Object.fromEntries(
        detail.data.group.codes.map((code) => [
          code,
          savedCompatibility[code] ?? detail.data.available_families,
        ]),
      ),
    );
    setRuleCode(detail.data.group.codes[0] ?? '');
    setRuleFamily(detail.data.available_families[0] ?? '');
    setOutputQuotas(
      detail.data.output_quota_policies.map((value) => ({
        family: value.family,
        policy_type: value.policy_type,
        unit: value.unit,
        quota_quantity: value.quota_quantity == null ? '' : String(value.quota_quantity),
        window_km: String(value.window_km),
        tolerance_percent: String(value.tolerance_percent),
        minimum_samples: String(value.minimum_samples),
        expected_version: value.version,
      })),
    );
  }, [detail.data]);

  function addCode() {
    const normalized = newCode.trim().toUpperCase();
    if (!normalized) return;
    if (codes.includes(normalized)) {
      setCodeError('Ese código ya está asociado.');
      return;
    }
    setCodes((current) => [...current, normalized].sort());
    setCodeFamilies((current) => ({
      ...current,
      [normalized]: detail.data?.available_families ?? [],
    }));
    setNewCode('');
    setCodeError('');
  }

  function changeFrequencyDimensions(kind: 'code' | 'family', checked: boolean) {
    if (kind === 'code') setVaryByCode(checked);
    else setVaryByFamily(checked);
    setIndependentRules([]);
    setPolicyError('');
  }

  function addIndependentRule() {
    const parsed = Number(ruleFrequency);
    if (!parsed || parsed <= 0) {
      setPolicyError('Indica una frecuencia mayor que cero.');
      return;
    }
    const code = varyByCode ? ruleCode : '';
    const family = varyByFamily ? ruleFamily : '';
    if ((varyByCode && !code) || (varyByFamily && !family)) {
      setPolicyError('Selecciona el código y la familia de la excepción.');
      return;
    }
    if (restrictCodesByFamily && code && family && !(codeFamilies[code] ?? []).includes(family)) {
      setPolicyError('Ese código no está habilitado para la familia seleccionada.');
      return;
    }
    setIndependentRules((current) => [
      ...current.filter((value) => value.code !== code || value.family !== family),
      { code, family, frequency_km: String(parsed) },
    ]);
    setRuleFrequency('');
    setPolicyError('');
  }

  const save = useMutation({
    mutationFn: () => {
      setError(null);
      const current = detail.data;
      if (!current) throw new ApiError('El componente todavía no terminó de cargar.');
      const frequencies = current.frequencies.flatMap((value) => {
        const parsed = Number(frequencyValues[value.family]);
        if (!parsed || (!value.conflicting && parsed === value.frequency_km)) return [];
        return [
          {
            family: value.family,
            frequency_km: parsed,
            expected_version: value.override_version,
          },
        ];
      });
      const parsedBase = Number(independentBase);
      if (!current.is_in_plan && independentBase && (!parsedBase || parsedBase <= 0)) {
        throw new ApiError('La frecuencia base debe ser mayor que cero.');
      }
      const independentPolicy =
        !current.is_in_plan && parsedBase > 0
          ? {
              default_frequency_km: parsedBase,
              vary_by_code: varyByCode,
              vary_by_family: varyByFamily,
              restrict_codes_by_family: restrictCodesByFamily,
              frequency_rules: independentRules.map((value) => ({
                code: value.code,
                family: value.family,
                frequency_km: Number(value.frequency_km),
              })),
              code_families: restrictCodesByFamily
                ? codes.map((code) => ({ code, families: codeFamilies[code] ?? [] }))
                : [],
              expected_version: current.independent_policy?.version ?? null,
            }
          : null;
      return api<ControlledComponentDetail>('/componentes/agrupados/correccion', {
        method: 'POST',
        body: JSON.stringify({
          current_component: initialComponent,
          component: name,
          system,
          codes,
          expected_codes: current.group.codes,
          classification_versions: current.classification_versions,
          frequencies,
          independent_policy: independentPolicy,
          output_quota_policies: outputQuotas.map((value) => ({
            family: value.family,
            policy_type: value.policy_type,
            unit: value.unit,
            quota_quantity: value.policy_type === 'liquid' ? null : Number(value.quota_quantity),
            window_km: Number(value.window_km),
            tolerance_percent:
              value.policy_type === 'liquid' ? Number(value.tolerance_percent || 0) : 0,
            minimum_samples: Number(value.minimum_samples || 10),
            expected_version: value.expected_version,
          })),
          recalculate: true,
        }),
      });
    },
    onSuccess: (value) => {
      client.setQueryData(['controlled-component-detail', value.group.component], value);
      onSaved('Componente actualizado.');
    },
    onError: (value) => setError(value as Error),
  });

  const originalCodes = detail.data?.group.codes ?? [];
  const removedCodes = originalCodes.filter((code) => !codes.includes(code));
  const needsIndependentBase = varyByCode || varyByFamily || restrictCodesByFamily;
  const independentConfigurationValid =
    !needsIndependentBase ||
    (Number(independentBase) > 0 && Number.isFinite(Number(independentBase)));
  const quotasValid = outputQuotas.every(
    (value) =>
      value.family &&
      value.unit.trim() &&
      (value.policy_type === 'liquid' || Number(value.quota_quantity) > 0) &&
      Number(value.window_km) > 0 &&
      Number(value.tolerance_percent || 0) >= 0 &&
      Number(value.minimum_samples || 0) >= 3,
  );
  const canSave = Boolean(
    name.trim() &&
    system.trim() &&
    codes.length &&
    independentConfigurationValid &&
    quotasValid &&
    (!restrictCodesByFamily || codes.every((code) => (codeFamilies[code] ?? []).length > 0)),
  );

  return (
    <Modal
      title={initialComponent}
      description="Editar componente controlado y sus códigos asociados"
      open
      onClose={onClose}
      wide
      busy={save.isPending}
    >
      <div className="component-editor controlled-component-editor">
        {detail.error && <ErrorBox error={detail.error} retry={() => void detail.refetch()} />}
        {detail.isPending ? (
          <Empty title="Cargando componente controlado…" />
        ) : (
          detail.data && (
            <>
              <div className="controlled-editor-grid">
                <div className="controlled-editor-main">
                  <section className="component-form-card">
                    <h3>Datos del componente</h3>
                    <p>
                      {number(codes.length)} códigos asociados ·{' '}
                      {number(detail.data.group.affected_vehicle_count)} vehículos en familias
                      relacionadas
                    </p>
                    <div className="controlled-name-fields">
                      <label>
                        Nombre
                        <input
                          value={name}
                          onChange={(event) => setName(event.target.value.toUpperCase())}
                        />
                      </label>
                      <label>
                        Sistema
                        <input
                          list="controlled-system-options"
                          value={system}
                          onChange={(event) => setSystem(event.target.value.toUpperCase())}
                        />
                        <datalist id="controlled-system-options">
                          {panel?.systems.map((value) => (
                            <option key={value} value={value} />
                          ))}
                        </datalist>
                      </label>
                    </div>
                  </section>

                  <section className="component-form-card">
                    <div className="controlled-section-title">
                      <div>
                        <h3>Códigos asociados</h3>
                        <p>{number(codes.length)} códigos quedarán dentro del componente.</p>
                      </div>
                    </div>
                    <div className="controlled-code-add">
                      <input
                        aria-label="Código ERP para agregar"
                        value={newCode}
                        onChange={(event) => {
                          setNewCode(event.target.value.toUpperCase());
                          setCodeError('');
                        }}
                        onKeyDown={(event) => {
                          if (event.key === 'Enter') {
                            event.preventDefault();
                            addCode();
                          }
                        }}
                        placeholder="Código ERP exacto"
                      />
                      <button className="button secondary" type="button" onClick={addCode}>
                        <Plus size={16} /> Agregar
                      </button>
                    </div>
                    {codeError && <p className="field-error">{codeError}</p>}
                    <div className="controlled-code-list">
                      {codes.map((code) => {
                        const source = detail.data.codes.find((value) => value.item.code === code);
                        const evidence = source?.erp_descriptions[0];
                        return (
                          <div className="controlled-code-row" key={code}>
                            <Boxes size={18} />
                            <div>
                              <strong>{code}</strong>
                              <span>
                                {evidence?.description ||
                                  source?.item.erp_name ||
                                  'Se validará al guardar'}
                              </span>
                              {evidence && (
                                <small>
                                  {number(evidence.movement_count)} movimientos en Salidas ERP
                                  {source && source.erp_descriptions.length > 1
                                    ? ` · ${source.erp_descriptions.length} descripciones`
                                    : ''}
                                </small>
                              )}
                            </div>
                            <button
                              className="icon-button remove-code"
                              type="button"
                              aria-label={`Quitar código ${code}`}
                              disabled={codes.length === 1}
                              onClick={() => {
                                setCodes((current) => current.filter((x) => x !== code));
                                setIndependentRules((current) =>
                                  current.filter((value) => value.code !== code),
                                );
                                setCodeFamilies((current) => {
                                  const updated = { ...current };
                                  delete updated[code];
                                  return updated;
                                });
                              }}
                            >
                              <X size={17} />
                            </button>
                          </div>
                        );
                      })}
                    </div>
                    {removedCodes.length > 0 && (
                      <div className="removed-code-summary">
                        <strong>Quedarán sin clasificar:</strong> {removedCodes.join(', ')}
                      </div>
                    )}
                  </section>

                  {detail.data.is_in_plan && detail.data.frequencies.length > 0 && (
                    <section className="component-form-card">
                      <h3>Frecuencia vigente por familia</h3>
                      <p className="controlled-frequency-help">
                        El componente se controla dentro del plan de estas familias.
                      </p>
                      <div className="controlled-frequency-list">
                        {detail.data.frequencies.map((value) => (
                          <label key={value.family}>
                            <span>
                              {value.family}
                              {value.conflicting && <small>Requiere definir una frecuencia</small>}
                            </span>
                            <span className="frequency-input">
                              <input
                                type="number"
                                min="1"
                                max="10000000"
                                value={frequencyValues[value.family] ?? ''}
                                onChange={(event) =>
                                  setFrequencyValues((current) => ({
                                    ...current,
                                    [value.family]: event.target.value,
                                  }))
                                }
                              />
                              km
                            </span>
                          </label>
                        ))}
                      </div>
                    </section>
                  )}

                  {!detail.data.is_in_plan && (
                    <section className="component-form-card independent-control-card">
                      <div className="controlled-section-title">
                        <div>
                          <h3>Control por kilometraje</h3>
                          <p>
                            Este componente no pertenece a un plan. Define su frecuencia base y
                            agrega excepciones solo cuando sean necesarias.
                          </p>
                        </div>
                        <span className="independent-badge">Fuera del plan</span>
                      </div>

                      <label className="independent-base-frequency">
                        Frecuencia base
                        <span className="frequency-input">
                          <input
                            type="number"
                            min="1"
                            max="10000000"
                            placeholder="Ej. 180000"
                            value={independentBase}
                            onChange={(event) => setIndependentBase(event.target.value)}
                          />
                          km
                        </span>
                        <small>Se utilizará cuando no exista una excepción más específica.</small>
                      </label>

                      <div className="independent-options">
                        <label>
                          <input
                            type="checkbox"
                            checked={varyByCode}
                            onChange={(event) =>
                              changeFrequencyDimensions('code', event.target.checked)
                            }
                          />
                          <span>
                            <strong>Frecuencia diferente por código</strong>
                            <small>Permite que una marca o referencia tenga otro intervalo.</small>
                          </span>
                        </label>
                        <label>
                          <input
                            type="checkbox"
                            checked={varyByFamily}
                            onChange={(event) =>
                              changeFrequencyDimensions('family', event.target.checked)
                            }
                          />
                          <span>
                            <strong>Frecuencia diferente por familia</strong>
                            <small>Permite variar el intervalo según el tipo de vehículo.</small>
                          </span>
                        </label>
                        <label>
                          <input
                            type="checkbox"
                            checked={restrictCodesByFamily}
                            onChange={(event) => {
                              const checked = event.target.checked;
                              setRestrictCodesByFamily(checked);
                              setPolicyError('');
                              if (checked) {
                                setCodeFamilies(
                                  Object.fromEntries(
                                    codes.map((code) => [
                                      code,
                                      codeFamilies[code] ?? detail.data.available_families,
                                    ]),
                                  ),
                                );
                              }
                            }}
                          />
                          <span>
                            <strong>No todos los códigos sirven para todas las familias</strong>
                            <small>Habilita una lista de familias permitidas por código.</small>
                          </span>
                        </label>
                      </div>

                      {(varyByCode || varyByFamily) && (
                        <div className="independent-exceptions">
                          <div>
                            <h4>Excepciones de frecuencia</h4>
                            <p>Si no agregas una excepción, se mantiene la frecuencia base.</p>
                          </div>
                          <div className="independent-rule-form">
                            {varyByCode && (
                              <label>
                                Código
                                <select
                                  value={ruleCode}
                                  onChange={(event) => setRuleCode(event.target.value)}
                                >
                                  {codes.map((code) => (
                                    <option key={code}>{code}</option>
                                  ))}
                                </select>
                              </label>
                            )}
                            {varyByFamily && (
                              <label>
                                Familia
                                <select
                                  value={ruleFamily}
                                  onChange={(event) => setRuleFamily(event.target.value)}
                                >
                                  {detail.data.available_families.map((family) => (
                                    <option key={family}>{family}</option>
                                  ))}
                                </select>
                              </label>
                            )}
                            <label>
                              Frecuencia
                              <span className="frequency-input">
                                <input
                                  type="number"
                                  min="1"
                                  max="10000000"
                                  value={ruleFrequency}
                                  onChange={(event) => setRuleFrequency(event.target.value)}
                                />
                                km
                              </span>
                            </label>
                            <button
                              className="button secondary"
                              type="button"
                              onClick={addIndependentRule}
                            >
                              <Plus size={15} /> Agregar
                            </button>
                          </div>
                          {independentRules.length > 0 && (
                            <div className="independent-rule-list">
                              {independentRules.map((value) => (
                                <div key={`${value.code}:${value.family}`}>
                                  <span>
                                    {[value.code, value.family].filter(Boolean).join(' · ')}
                                  </span>
                                  <strong>{number(Number(value.frequency_km))} km</strong>
                                  <button
                                    className="icon-button"
                                    type="button"
                                    aria-label={`Quitar excepción ${value.code} ${value.family}`}
                                    onClick={() =>
                                      setIndependentRules((current) =>
                                        current.filter((item) => item !== value),
                                      )
                                    }
                                  >
                                    <X size={15} />
                                  </button>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {restrictCodesByFamily && (
                        <div className="family-compatibility">
                          <div>
                            <h4>Códigos permitidos por familia</h4>
                            <p>Selecciona dónde puede utilizarse cada código.</p>
                          </div>
                          {codes.map((code) => (
                            <details key={code}>
                              <summary>
                                <strong>{code}</strong>
                                <span>{number((codeFamilies[code] ?? []).length)} familias</span>
                              </summary>
                              <div className="family-checkbox-grid">
                                {detail.data.available_families.map((family) => (
                                  <label key={family}>
                                    <input
                                      type="checkbox"
                                      checked={(codeFamilies[code] ?? []).includes(family)}
                                      onChange={(event) =>
                                        setCodeFamilies((current) => ({
                                          ...current,
                                          [code]: event.target.checked
                                            ? [...(current[code] ?? []), family].sort()
                                            : (current[code] ?? []).filter(
                                                (value) => value !== family,
                                              ),
                                        }))
                                      }
                                    />
                                    {family}
                                  </label>
                                ))}
                              </div>
                            </details>
                          ))}
                        </div>
                      )}
                      {policyError && <p className="field-error">{policyError}</p>}
                    </section>
                  )}

                  <section className="component-form-card output-quota-card">
                    <div className="controlled-section-title">
                      <div>
                        <h3>Análisis de salidas</h3>
                        <p>
                          Define por familia si este componente es un líquido o tiene varias
                          unidades instaladas.
                        </p>
                      </div>
                      <button
                        className="button secondary"
                        type="button"
                        onClick={() => {
                          const used = new Set(outputQuotas.map((value) => value.family));
                          const family = detail.data.available_families.find(
                            (value) => !used.has(value),
                          );
                          if (!family) {
                            setPolicyError('Ya existe una regla para cada familia disponible.');
                            return;
                          }
                          setOutputQuotas((current) => [
                            ...current,
                            {
                              family,
                              policy_type: 'liquid',
                              unit: 'GLN',
                              quota_quantity: '',
                              window_km: '15000',
                              tolerance_percent: '20',
                              minimum_samples: '10',
                              expected_version: null,
                            },
                          ]);
                        }}
                      >
                        <Plus size={15} /> Agregar regla
                      </button>
                    </div>
                    {!outputQuotas.length ? (
                      <p className="output-quota-empty">
                        Sin regla especial: se comparan salidas consecutivas a 20 días o menos, o
                        antes del 75 % de la frecuencia de la pieza anterior.
                      </p>
                    ) : (
                      <div className="output-quota-list">
                        {outputQuotas.map((quota, index) => (
                          <div className="output-quota-row" key={`${quota.family}-${index}`}>
                            <label>
                              Familia
                              <select
                                value={quota.family}
                                onChange={(event) =>
                                  setOutputQuotas((current) =>
                                    current.map((value, position) =>
                                      position === index
                                        ? { ...value, family: event.target.value }
                                        : value,
                                    ),
                                  )
                                }
                              >
                                {detail.data.available_families.map((family) => (
                                  <option key={family}>{family}</option>
                                ))}
                              </select>
                            </label>
                            <label>
                              Tipo
                              <select
                                value={quota.policy_type}
                                onChange={(event) =>
                                  setOutputQuotas((current) =>
                                    current.map((value, position) =>
                                      position === index
                                        ? {
                                            ...value,
                                            policy_type: event.target
                                              .value as OutputQuotaDraft['policy_type'],
                                            quota_quantity:
                                              event.target.value === 'liquid'
                                                ? ''
                                                : value.quota_quantity,
                                            window_km:
                                              value.window_km ||
                                              (event.target.value === 'liquid' ? '15000' : ''),
                                            tolerance_percent:
                                              event.target.value === 'liquid' ? '20' : '0',
                                          }
                                        : value,
                                    ),
                                  )
                                }
                              >
                                <option value="liquid">Líquido</option>
                                <option value="installed_units">Unidades instaladas</option>
                              </select>
                            </label>
                            <label>
                              {quota.policy_type === 'liquid'
                                ? 'Mín. otros buses / unidad'
                                : 'Capacidad instalada / unidad'}
                              <span className="quota-input-pair">
                                <input
                                  type="number"
                                  min={quota.policy_type === 'liquid' ? '3' : '0.000001'}
                                  value={
                                    quota.policy_type === 'liquid'
                                      ? quota.minimum_samples
                                      : quota.quota_quantity
                                  }
                                  onChange={(event) =>
                                    setOutputQuotas((current) =>
                                      current.map((value, position) =>
                                        position === index
                                          ? quota.policy_type === 'liquid'
                                            ? { ...value, minimum_samples: event.target.value }
                                            : { ...value, quota_quantity: event.target.value }
                                          : value,
                                      ),
                                    )
                                  }
                                />
                                <input
                                  aria-label="Unidad exacta"
                                  value={quota.unit}
                                  onChange={(event) =>
                                    setOutputQuotas((current) =>
                                      current.map((value, position) =>
                                        position === index
                                          ? { ...value, unit: event.target.value.toUpperCase() }
                                          : value,
                                      ),
                                    )
                                  }
                                />
                              </span>
                            </label>
                            <label>
                              {quota.policy_type === 'liquid'
                                ? 'Ventana'
                                : 'Frecuencia de respaldo'}
                              <span className="frequency-input">
                                <input
                                  type="number"
                                  min="1"
                                  value={quota.window_km}
                                  onChange={(event) =>
                                    setOutputQuotas((current) =>
                                      current.map((value, position) =>
                                        position === index
                                          ? { ...value, window_km: event.target.value }
                                          : value,
                                      ),
                                    )
                                  }
                                />{' '}
                                km
                              </span>
                            </label>
                            {quota.policy_type === 'liquid' && (
                              <label>
                                Margen
                                <span className="frequency-input">
                                  <input
                                    type="number"
                                    min="0"
                                    value={quota.tolerance_percent}
                                    onChange={(event) =>
                                      setOutputQuotas((current) =>
                                        current.map((value, position) =>
                                          position === index
                                            ? { ...value, tolerance_percent: event.target.value }
                                            : value,
                                        ),
                                      )
                                    }
                                  />{' '}
                                  %
                                </span>
                              </label>
                            )}
                            <div className="output-quota-limit">
                              <small>
                                {quota.policy_type === 'liquid'
                                  ? 'Referencia aplicada'
                                  : 'Límite efectivo'}
                              </small>
                              {quota.policy_type === 'liquid' ? (
                                <strong>
                                  Mediana de otros buses +{' '}
                                  {number(Number(quota.tolerance_percent || 0))} %
                                </strong>
                              ) : (
                                <strong>
                                  {number(Number(quota.quota_quantity || 0))} {quota.unit}
                                </strong>
                              )}
                            </div>
                            <button
                              className="icon-button"
                              type="button"
                              aria-label={`Quitar regla de ${quota.family}`}
                              onClick={() =>
                                setOutputQuotas((current) =>
                                  current.filter((_, position) => position !== index),
                                )
                              }
                            >
                              <X size={16} />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                    <small className="output-quota-help">
                      Los líquidos se comparan con otros buses de la familia o de la flota y alertan
                      al llegar al 120 %. Las piezas con varias unidades superan el cupo solo cuando
                      el total es mayor. Se suman todos los códigos asociados con la misma unidad.
                    </small>
                  </section>
                </div>
              </div>
              {error && <ErrorBox error={error} />}
              <div className="form-actions component-actions">
                <button className="button secondary" onClick={onClose} disabled={save.isPending}>
                  Cancelar
                </button>
                <button
                  className="button primary"
                  onClick={() => save.mutate()}
                  disabled={!canSave || save.isPending}
                >
                  {save.isPending ? 'Guardando…' : 'Guardar cambios'}
                </button>
              </div>
            </>
          )
        )}
      </div>
    </Modal>
  );
}

function ComponentHistoryView({
  history,
  error,
  pending,
  retry,
  onSaved,
}: {
  history?: ComponentHistory[];
  error: Error | null;
  pending: boolean;
  retry: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const undo = useMutation({
    mutationFn: ({ entry, reason }: { entry: ComponentHistory; reason: string }) => {
      const version = Number(entry.new_values?.version || 0);
      if (!version)
        throw new ApiError('Esta entrada no contiene una versión que pueda deshacerse.');
      return api<{ ok: boolean }>(
        `/componentes/correcciones/${entry.entity_kind}/${entry.entity_id}/deshacer`,
        {
          method: 'POST',
          body: JSON.stringify({ expected_version: version, reason, recalculate: true }),
        },
      );
    },
    onSuccess: () => {
      onSaved('Corrección deshecha.');
      void client.invalidateQueries({ queryKey: ['components-history'] });
    },
  });
  if (error)
    return (
      <div className="component-section">
        <ErrorBox error={error} retry={retry} />
      </div>
    );
  if (pending)
    return (
      <div className="component-section">
        <Empty title="Cargando historial…" />
      </div>
    );
  return (
    <div className="component-section component-history">
      <div className="component-section-heading">
        <div>
          <h2>Historial de cambios</h2>
          <p>Consulta qué se cambió, por qué y cuándo se solicitó recalcular.</p>
        </div>
      </div>
      {!history?.length ? (
        <Empty title="Todavía no hay correcciones" />
      ) : (
        history.map((entry, index) => {
          const values = entry.new_values || entry.previous_values || {};
          const active = entry.new_values?.active === true;
          const latestForEntity =
            history.findIndex(
              (candidate) =>
                candidate.entity_kind === entry.entity_kind &&
                candidate.entity_id === entry.entity_id,
            ) === index;
          const title =
            entry.entity_kind === 'classification'
              ? 'Clasificación de componente'
              : entry.entity_kind === 'frequency'
                ? 'Frecuencia vigente'
                : entry.entity_kind === 'output_quota'
                  ? 'Cupo por kilometraje'
                  : 'Control independiente';
          return (
            <article className="component-history-row" key={entry.id}>
              <div className="history-time">
                <Clock3 />
                <span>{date(entry.occurred_at, true)}</span>
                <small>{entry.actor}</small>
              </div>
              <div className="history-change">
                <History />
                <div>
                  <strong>{title}</strong>
                  <span>
                    {String(values.code || values.component || '')}
                    {values.family ? ` · ${String(values.family)}` : ''}
                  </span>
                  <small>{String(values.reason || '')}</small>
                </div>
              </div>
              <div className="history-value">
                {entry.entity_kind === 'classification' ? (
                  <>
                    <strong>{String(values.component || '—')}</strong>
                    <span>{String(values.system || '—')}</span>
                  </>
                ) : entry.entity_kind === 'frequency' ? (
                  <>
                    <strong>{number(Number(values.frequency_km))} km</strong>
                    <span>{String(values.family || '')}</span>
                  </>
                ) : entry.entity_kind === 'output_quota' ? (
                  <>
                    <strong>
                      {values.policy_type === 'liquid'
                        ? `Mediana familiar + ${number(Number(values.tolerance_percent || 0))} %`
                        : `${number(Number(values.quota_quantity))} ${String(values.unit || '')}`}
                    </strong>
                    <span>
                      {number(Number(values.window_km))} km · {String(values.family || '')}
                    </span>
                  </>
                ) : (
                  <>
                    <strong>{number(Number(values.default_frequency_km))} km</strong>
                    <span>Frecuencia base</span>
                  </>
                )}
              </div>
              {(entry.entity_kind === 'classification' || entry.entity_kind === 'frequency') &&
                active &&
                latestForEntity &&
                entry.action !== 'frequency_seeded' &&
                !entry.action.endsWith('reverted') && (
                  <button
                    className="button secondary"
                    disabled={undo.isPending}
                    onClick={() => {
                      const reason = window.prompt('Motivo para deshacer esta corrección:');
                      if (reason?.trim()) undo.mutate({ entry, reason: reason.trim() });
                    }}
                  >
                    <RotateCcw size={15} /> Deshacer
                  </button>
                )}
            </article>
          );
        })
      )}
      {undo.error && <ErrorBox error={undo.error as Error} />}
    </div>
  );
}
