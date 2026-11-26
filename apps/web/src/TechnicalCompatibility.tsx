import './styles/technical.css';
import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi, date } from './api';
import { DetailTabs, ErrorBox, Modal } from './ui';
import { MultiSelectFilter } from './MultiSelectFilter';
import { useDraft } from './NavigationGuard';
import { PartsLink } from './FleetPartsNavigation';
import { useLocation } from './navigation';
import {
  technicalCatalog,
  type CompatibilityItem,
  type CompatibilityPanel,
  type CompatibilityPolicy,
  type ComponentVariant,
  type CompatibilityPreview,
  type Publication,
  type TechnicalCatalog,
  type TechnicalCondition,
  type TechnicalField,
  type TechnicalProfile,
} from './technicalApi';

const base = '/preventivos/componentes/compatibilidades';
const publicationLabels = {
  pending: 'Actualización pendiente',
  calculating: 'Calculando',
  updated: 'Actualizado',
  failed: 'No se pudo actualizar; se conserva la publicación anterior',
};

function PublicationStatus({ value, compact = false }: { value: Publication; compact?: boolean }) {
  if (compact && value.status === 'updated') return null;
  return (
    <div className={`technical-publication publication-${value.status}`}>
      <span role="status">
        <strong>{publicationLabels[value.status]}</strong>
      </span>
      {!compact && (
        <details>
          <summary>Detalle de actualización</summary>
          <small>
            {value.calculated_at
              ? `Publicado ${date(value.calculated_at, true)}`
              : 'Pendiente de cálculo'}
          </small>
          <small>Lote {value.batch_key}</small>
        </details>
      )}
    </div>
  );
}

function useTechnicalInvalidation() {
  const client = useQueryClient();
  return () => {
    void client.invalidateQueries({ queryKey: ['technical-profile'] });
    void client.invalidateQueries({ queryKey: ['compatibility'] });
    void client.invalidateQueries({ queryKey: ['technical-catalog'] });
    void client.invalidateQueries({ queryKey: ['components-history'] });
    void client.invalidateQueries({ queryKey: ['components'] });
    void client.invalidateQueries({ queryKey: ['component-detail'] });
    void client.invalidateQueries({ queryKey: ['controlled-components'] });
    void client.invalidateQueries({ queryKey: ['controlled-component-detail'] });
  };
}

const TECHNICAL_GROUPS = [
  { title: 'Motor', keys: ['engine_make', 'engine_model', 'fuel'] },
  { title: 'Caja y chasis', keys: ['gearbox_make', 'gearbox_model', 'chassis'] },
  { title: 'Dirección', keys: ['steering_make', 'steering_model'] },
  {
    title: 'Diferencial y corona',
    keys: ['differential_make', 'differential_model', 'crown_make', 'crown_model'],
  },
  { title: 'Identificación', keys: ['brand', 'family'] },
];

function TechnicalFieldGroup({
  group,
  fields,
  padron,
  catalog,
}: {
  group: (typeof TECHNICAL_GROUPS)[number];
  fields: TechnicalProfile['fields'];
  padron: string;
  catalog: TechnicalCatalog;
}) {
  return (
    <section className="technical-group" aria-label={group.title}>
      <h3>{group.title}</h3>
      {group.keys.map((key) => {
        const field = fields[key];
        return field ? (
          <TechnicalFieldEditor
            key={`${padron}:${key}:${field.correction?.version ?? 0}:${field.value_id}:${field.state}`}
            field={field}
            padron={padron}
            catalog={catalog}
          />
        ) : null;
      })}
    </section>
  );
}

export function VehicleTechnicalPanel({
  padron,
  showAdministration = true,
}: {
  padron: string;
  showAdministration?: boolean;
}) {
  const location = useLocation();
  const profile = useQuery({
    queryKey: ['technical-profile', padron],
    queryFn: ({ signal }) =>
      appApi<TechnicalProfile>(`/ficha/padrones/${encodeURIComponent(padron)}/datos-tecnicos`, {
        signal,
      }),
  });
  const catalog = useQuery({
    queryKey: ['technical-catalog'],
    queryFn: ({ signal }) => technicalCatalog(signal),
  });
  return (
    <section className="technical-workspace" aria-label="Datos técnicos del vehículo">
      <div className="technical-section-heading">
        <div>
          <h2>Datos técnicos</h2>
        </div>
      </div>
      {profile.error && <ErrorBox error={profile.error} />}
      {catalog.error && <ErrorBox error={catalog.error} />}
      {profile.isFetching && !profile.data && <p>Cargando datos técnicos…</p>}
      {profile.data && catalog.data && (
        <>
          <PublicationStatus value={profile.data.publication} compact />
          <div className="technical-group-grid">
            {TECHNICAL_GROUPS.map((group) => (
              <TechnicalFieldGroup
                key={group.title}
                group={group}
                fields={profile.data.fields}
                padron={padron}
                catalog={catalog.data}
              />
            ))}
          </div>
          {showAdministration && (
            <PartsLink
              className="text-button"
              href={`/app/catalogo/tecnicos?${new URLSearchParams({ technicalReturn: location })}`}
            >
              Administrar valores y equivalencias de escritura ↗
            </PartsLink>
          )}
        </>
      )}
    </section>
  );
}

function fieldDraftChanged(
  field: TechnicalField,
  state: string,
  value: string,
  reason: string,
  newValue: string,
) {
  return (
    state !== field.state ||
    value !== (field.value_id ?? '') ||
    Boolean(reason.trim() || newValue.trim())
  );
}

function saveTechnicalField(
  padron: string,
  field: TechnicalField,
  draft: { state: string; value: string; reason: string },
  restore: boolean,
) {
  const url = '/ficha/padrones/' + encodeURIComponent(padron) + '/datos-tecnicos';
  const expectedVersion = field.correction?.version;
  if (restore) {
    return appApi<TechnicalProfile>(url + '/restaurar', {
      method: 'POST',
      body: JSON.stringify({
        attribute: field.attribute,
        expected_version: expectedVersion,
        reason: draft.reason || 'Usar dato de Excel',
      }),
    });
  }
  return appApi<TechnicalProfile>(url, {
    method: 'PATCH',
    body: JSON.stringify({
      changes: [
        {
          attribute: field.attribute,
          state: draft.state,
          value_id: draft.state === 'known' ? draft.value : null,
          expected_version: expectedVersion ?? null,
          reason: draft.reason,
        },
      ],
    }),
  });
}

function useTechnicalFieldDraft(field: TechnicalField, padron: string) {
  const invalidate = useTechnicalInvalidation();
  const [editing, setEditing] = useState(false);
  const [state, setState] = useState(field.state);
  const [value, setValue] = useState(field.value_id ?? '');
  const [reason, setReason] = useState('');
  const [adding, setAdding] = useState(false);
  const [newValue, setNewValue] = useState('');
  useDraft(editing && fieldDraftChanged(field, state, value, reason, newValue));
  const add = useMutation({
    mutationFn: () =>
      appApi<{ id: string; label: string }>('/ficha/catalogo-tecnico', {
        method: 'POST',
        body: JSON.stringify({ attribute: field.attribute, label: newValue }),
      }),
    onSuccess: (created) => {
      setValue(created.id);
      setAdding(false);
      setNewValue('');
      invalidate();
    },
  });
  const save = useMutation({
    mutationFn: (restore: boolean) =>
      saveTechnicalField(padron, field, { state, value, reason }, restore),
    onSuccess: () => {
      invalidate();
      setEditing(false);
    },
  });
  function open() {
    setState(field.state);
    setValue(field.value_id ?? '');
    save.reset();
    setEditing(true);
  }

  function cancel() {
    setEditing(false);
    setAdding(false);
    setReason('');
  }

  return {
    editing,
    open,
    cancel,
    state,
    setState,
    value,
    setValue,
    reason,
    setReason,
    adding,
    setAdding,
    newValue,
    setNewValue,
    add,
    save,
  };
}

type TechnicalFieldDraft = ReturnType<typeof useTechnicalFieldDraft>;

function FieldLabel({ field }: { field: TechnicalField }) {
  return (
    <div>
      <h4>{field.label}</h4>
      <strong>
        {field.state === 'not_applicable' ? 'No aplica' : field.value || 'Desconocido'}
      </strong>
      {field.corrected && (
        <small className={field.differs_from_excel ? 'technical-warning' : ''}>
          {field.differs_from_excel ? 'Difiere de Excel' : 'Corregido en la app'}
        </small>
      )}
    </div>
  );
}

function FieldProvenance({ field }: { field: TechnicalField }) {
  return (
    <details>
      <summary>Origen y cambios de este dato</summary>
      <small>Excel: {field.imported || 'Sin dato'}</small>
      {field.correction && (
        <small>
          {field.correction.actor} · {date(field.correction.known_since)} ·{' '}
          {field.correction.reason} · Versión {field.correction.version}
        </small>
      )}
    </details>
  );
}

function CatalogValueOptions({
  catalog,
  attribute,
}: {
  catalog: TechnicalCatalog;
  attribute: string;
}) {
  return catalog.values
    .filter((item) => item.attribute === attribute)
    .map((item) => (
      <option key={item.id} value={item.id}>
        {item.label}
      </option>
    ));
}

function NewFieldValue({ label, draft }: { label: string; draft: TechnicalFieldDraft }) {
  const { newValue, setNewValue, add, setAdding } = draft;
  return (
    <div className="technical-new-value">
      <label>
        Nuevo valor de {label}
        <input
          value={newValue}
          maxLength={300}
          onChange={(event) => setNewValue(event.target.value)}
        />
      </label>
      <div className="technical-actions">
        <button
          className="button secondary"
          disabled={!newValue.trim() || add.isPending}
          onClick={() => add.mutate()}
        >
          Crear y seleccionar
        </button>
        <button className="text-button" disabled={add.isPending} onClick={() => setAdding(false)}>
          Cancelar nuevo valor
        </button>
      </div>
      <small>Se agrega al catálogo compartido; el padrón cambia al guardar el dato.</small>
    </div>
  );
}

function KnownFieldValue({
  field,
  catalog,
  draft,
}: {
  field: TechnicalField;
  catalog: TechnicalCatalog;
  draft: TechnicalFieldDraft;
}) {
  const { value, setValue, add, adding, setAdding } = draft;
  const pendingValue = add.data;
  const showCreatedOption =
    pendingValue && !catalog.values.some((item) => item.id === pendingValue.id);
  return (
    <>
      <label>
        Valor de {field.label}
        <select value={value} onChange={(event) => setValue(event.target.value)}>
          <option value="">Selecciona un valor</option>
          {showCreatedOption && <option value={pendingValue.id}>{pendingValue.label}</option>}
          <CatalogValueOptions catalog={catalog} attribute={field.attribute} />
        </select>
      </label>
      {adding ? (
        <NewFieldValue label={field.label} draft={draft} />
      ) : (
        <button className="text-button" onClick={() => setAdding(true)}>
          ¿Falta un valor? Agregar
        </button>
      )}
    </>
  );
}

function FieldSaveActions({ field, draft }: { field: TechnicalField; draft: TechnicalFieldDraft }) {
  const { save, add, state, adding, value, cancel } = draft;
  return (
    <div className="technical-actions">
      <button
        className="button primary"
        disabled={save.isPending || add.isPending || (state === 'known' && (adding || !value))}
        onClick={() => save.mutate(false)}
      >
        Guardar dato
      </button>
      {field.correction?.active && (
        <button
          className="button secondary"
          disabled={save.isPending}
          onClick={() => save.mutate(true)}
        >
          Usar dato de Excel
        </button>
      )}
      <button className="text-button" disabled={save.isPending} onClick={cancel}>
        Cancelar
      </button>
    </div>
  );
}

function TechnicalFieldForm({
  field,
  catalog,
  draft,
}: {
  field: TechnicalField;
  catalog: TechnicalCatalog;
  draft: TechnicalFieldDraft;
}) {
  return (
    <div className="technical-edit">
      <FieldProvenance field={field} />
      <label>
        Estado de {field.label}
        <select value={draft.state} onChange={(event) => draft.setState(event.target.value)}>
          <option value="known">Informado</option>
          <option value="unknown">Desconocido</option>
          <option value="not_applicable">No aplica</option>
        </select>
      </label>
      {draft.state === 'known' && <KnownFieldValue field={field} catalog={catalog} draft={draft} />}
      {draft.add.error && <ErrorBox error={draft.add.error} />}
      <label>
        Motivo de {field.label} (opcional)
        <input
          value={draft.reason}
          maxLength={2000}
          onChange={(event) => draft.setReason(event.target.value)}
        />
      </label>
      <FieldSaveActions field={field} draft={draft} />
    </div>
  );
}

function TechnicalFieldEditor({
  field,
  padron,
  catalog,
}: {
  field: TechnicalField;
  padron: string;
  catalog: TechnicalCatalog;
}) {
  const draft = useTechnicalFieldDraft(field, padron);
  return (
    <section className="technical-field">
      <div className="technical-field-line">
        <FieldLabel field={field} />
        {!draft.editing && (
          <button className="text-button" onClick={draft.open} aria-label={`Editar ${field.label}`}>
            Editar
          </button>
        )}
      </div>
      {draft.editing && <TechnicalFieldForm field={field} catalog={catalog} draft={draft} />}
      {draft.save.error && <ErrorBox error={draft.save.error} />}
    </section>
  );
}

function storeCatalogEntry(
  catalog: TechnicalCatalog,
  attribute: string,
  label: string,
  target: string,
) {
  const entry = { attribute, label };
  if (!target) {
    return appApi('/ficha/catalogo-tecnico', { method: 'POST', body: JSON.stringify(entry) });
  }
  // Match the server's split/join normalization when looking up the current version.
  const normalizedLabel = label
    .split(/[\p{White_Space}\u001c-\u001f]+/u)
    .filter(Boolean)
    .join(' ')
    .toUpperCase();
  const previous = catalog.aliases.find(
    (alias) => alias.attribute === attribute && alias.label === normalizedLabel,
  );
  return appApi('/ficha/catalogo-tecnico/alias', {
    method: 'POST',
    body: JSON.stringify({
      ...entry,
      value_id: target,
      expected_version: previous?.version ?? null,
    }),
  });
}

export function CatalogTools({ catalog }: { catalog: TechnicalCatalog }) {
  const invalidate = useTechnicalInvalidation();
  const [attribute, setAttribute] = useState('engine_make');
  const [label, setLabel] = useState('');
  const [target, setTarget] = useState('');
  const releaseDraft = useDraft(Boolean(label.trim()));
  const save = useMutation({
    mutationFn: () => storeCatalogEntry(catalog, attribute, label, target),
    onSuccess: () => {
      releaseDraft();
      invalidate();
      setLabel('');
    },
  });
  return (
    <div className="technical-catalog-tools">
      <p>
        Agrega un valor técnico o declara una equivalencia de escritura. Un alias afecta la
        interpretación de ese atributo.
      </p>
      <div className="technical-filters">
        <label>
          Atributo del catálogo
          <select
            value={attribute}
            onChange={(e) => {
              setAttribute(e.target.value);
              setTarget('');
            }}
          >
            {catalog.attributes.map((a) => (
              <option key={a.key} value={a.key}>
                {a.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Nuevo valor o alias
          <input value={label} onChange={(e) => setLabel(e.target.value)} maxLength={300} />
        </label>
        <label>
          Equivalente a
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">Crear como valor independiente</option>
            <CatalogValueOptions catalog={catalog} attribute={attribute} />
          </select>
        </label>
      </div>
      <button
        className="button secondary"
        disabled={!label.trim() || save.isPending}
        onClick={() => save.mutate()}
      >
        Guardar en catálogo
      </button>
      {save.error && <ErrorBox error={save.error} />}
      {save.isSuccess && <p role="status">Catálogo guardado.</p>}
    </div>
  );
}

export function useComponentCompatibility(component: string, enabled = true) {
  const panel = useQuery({
    queryKey: ['compatibility', 'policies', component],
    queryFn: ({ signal }) =>
      appApi<CompatibilityPanel>(
        `${base}/configuracion?component=${encodeURIComponent(component)}`,
        {
          signal,
        },
      ),
    enabled: enabled && Boolean(component),
  });
  const catalog = useQuery({
    queryKey: ['technical-catalog'],
    queryFn: ({ signal }) => technicalCatalog(signal),
    enabled,
  });
  return { panel, catalog };
}

function PolicyWarning({ policy }: { policy?: CompatibilityPolicy }) {
  if (!policy?.association_conflict) return null;
  return <span className="technical-warning">Clasificación modificada: requiere revisión</span>;
}

function ActivePolicySummary({
  policy,
  catalog,
}: {
  policy: CompatibilityPolicy;
  catalog: TechnicalCatalog;
}) {
  const names = useMemo(() => catalogLabels(catalog), [catalog]);
  return (
    <>
      <span>{describeBranches(policy.alternatives, names)}</span>
      {policy.exclusions.length > 0 && (
        <small>No aplica cuando: {describeBranches(policy.exclusions, names)}</small>
      )}
      <PolicyWarning policy={policy} />
    </>
  );
}

function PolicySummary({
  policy,
  catalog,
}: {
  policy?: CompatibilityPolicy;
  catalog?: TechnicalCatalog;
}) {
  if (policy?.active && catalog) return <ActivePolicySummary policy={policy} catalog={catalog} />;
  return (
    <>
      <span>{policy ? 'Regla desactivada' : 'Sin regla definida'}</span>
      <PolicyWarning policy={policy} />
    </>
  );
}

export function CodeCompatibilitySummary({
  policy,
  catalog,
  loading,
  failed,
}: {
  policy?: CompatibilityPolicy;
  catalog?: TechnicalCatalog;
  loading: boolean;
  failed?: boolean;
}) {
  return (
    <div className="code-compatibility-summary">
      <small>Compatible con</small>
      {failed ? (
        <span>No se pudo consultar la regla</span>
      ) : loading ? (
        <span>Cargando regla…</span>
      ) : (
        <PolicySummary policy={policy} catalog={catalog} />
      )}
    </div>
  );
}

type CodeCompatibilityDialogProps = {
  component: string;
  system: string;
  codes: string[];
  code: string;
  description: string;
  onClose: () => void;
  onSaved: () => void;
  initialView?: string;
  initialCodes?: string[];
  layer?: number;
};

function CodeRuleTab({
  editor,
  panel,
  catalog,
  visible,
  onBusyChange,
}: {
  editor: CodeCompatibilityDialogProps;
  panel: ReturnType<typeof useComponentCompatibility>['panel'];
  catalog: ReturnType<typeof useComponentCompatibility>['catalog'];
  visible: boolean;
  onBusyChange: (busy: boolean) => void;
}) {
  const { component, system, code, codes, description, onClose, onSaved, initialCodes } = editor;
  const policy = panel.data?.policies.find((p) => p.code === code);
  return (
    <>
      {Object.entries({ panel, catalog }).map(
        ([key, request]) =>
          request.error && (
            <ErrorBox key={key} error={request.error} retry={() => void request.refetch()} />
          ),
      )}
      <div
        role="tabpanel"
        id="code-compatibility-rule-panel"
        aria-labelledby="code-compatibility-rule"
        hidden={!visible}
      >
        {panel.data && catalog.data ? (
          <RuleEditor
            key={code}
            component={component}
            system={system}
            codes={codes}
            code={code}
            policy={policy}
            policies={panel.data.policies}
            catalog={catalog.data}
            description={description}
            onCancel={onClose}
            onSaved={onSaved}
            onBusyChange={onBusyChange}
            initialCodes={initialCodes}
            variants={panel.data.variants ?? []}
          />
        ) : (
          !panel.error && !catalog.error && <p role="status">Cargando regla…</p>
        )}
      </div>
    </>
  );
}

export function CodeCompatibilityDialog(props: CodeCompatibilityDialogProps) {
  const { component, code, onClose, initialCodes, initialView = 'rule', layer = 1 } = props;
  const { panel, catalog } = useComponentCompatibility(component);
  const [view, setView] = useState(initialView);
  const [busy, setBusy] = useState(false);
  return (
    <Modal
      title="Compatibilidad del código"
      description={`${initialCodes?.length ? initialCodes.join(', ') : code} · ${component}`}
      open
      onClose={onClose}
      wide
      layer={layer}
      busy={busy}
    >
      <div className="component-editor technical-applicability code-compatibility-dialog">
        <DetailTabs
          id="code-compatibility"
          label="Compatibilidad del código"
          value={view}
          onChange={setView}
          options={[
            { value: 'rule', label: 'Regla de uso' },
            { value: 'vehicles', label: 'Ver vehículos' },
          ]}
        />
        <CodeRuleTab
          editor={props}
          panel={panel}
          catalog={catalog}
          visible={view === 'rule'}
          onBusyChange={setBusy}
        />
        <div
          role="tabpanel"
          id="code-compatibility-vehicles-panel"
          aria-labelledby="code-compatibility-vehicles"
          hidden={view !== 'vehicles'}
        >
          {view === 'vehicles' && (
            <CompatibilityResults component={component} initialCode={code} fixedCode />
          )}
        </div>
      </div>
    </Modal>
  );
}

export function VariantCompatibilityDialog({
  component,
  system,
  codes,
  variant,
  previewCode,
  onClose,
  onSaved,
}: {
  component: string;
  system: string;
  codes: string[];
  variant: ComponentVariant | null;
  previewCode?: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { panel, catalog } = useComponentCompatibility(component);
  const [busy, setBusy] = useState(false);
  return (
    <Modal
      title={variant ? variant.name : 'Nueva variante'}
      description={component}
      open
      wide
      layer={1}
      busy={busy}
      onClose={onClose}
    >
      <div className="component-editor technical-applicability">
        {panel.error && <ErrorBox error={panel.error} />}
        {catalog.error && <ErrorBox error={catalog.error} />}
        {panel.data && catalog.data && (
          <RuleEditor
            component={component}
            system={system}
            codes={codes}
            code={codes[0] ?? previewCode ?? ''}
            description=""
            catalog={catalog.data}
            policies={panel.data.policies}
            variants={panel.data.variants ?? []}
            variant={variant}
            onCancel={onClose}
            onSaved={onSaved}
            onBusyChange={setBusy}
          />
        )}
      </div>
    </Modal>
  );
}

function catalogLabels(catalog?: TechnicalCatalog) {
  return {
    values: new Map(catalog?.values.map((value) => [value.id, value.label])),
    attributes: new Map(catalog?.attributes.map((attribute) => [attribute.key, attribute.label])),
  };
}

type CatalogLabels = ReturnType<typeof catalogLabels>;

function conditionLabel(attribute: string, names: CatalogLabels) {
  return names.attributes.get(attribute) ?? (attribute === 'padron' ? 'Padrón' : attribute);
}

function describeBranches(branches: TechnicalCondition[][], names: CatalogLabels) {
  return branches
    .map((branch) =>
      branch
        .map((condition) => {
          const attribute = conditionLabel(condition.attribute, names);
          const values = condition.values.map((value) => names.values.get(value) ?? value);
          return attribute + ': ' + values.join(' o ');
        })
        .join(' y '),
    )
    .join('; o bien ');
}

type RuleBranches = TechnicalCondition[][];
type CatalogValue = TechnicalCatalog['values'][number];

function groupTechnicalValues(values: CatalogValue[]) {
  const groups = new Map<string, CatalogValue[]>();
  for (const value of values) {
    const group = groups.get(value.attribute);
    if (group) group.push(value);
    else groups.set(value.attribute, [value]);
  }
  return groups;
}

function electricFuel(values: CatalogValue[]) {
  return values.find(
    (value) =>
      value.label
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toUpperCase() === 'ELECTRICO',
  );
}

function containsOnlyEngines(branch: TechnicalCondition[], electric?: CatalogValue) {
  if (branch.length !== 1) return false;
  const [condition] = branch;
  return (
    condition.attribute === 'engine_make' ||
    (condition.attribute === 'fuel' && condition.values.every((value) => value === electric?.id))
  );
}

function selectedValues(current: string[], value: string, checked: boolean) {
  return checked ? [...current, value] : current.filter((id) => id !== value);
}

function engineSelectionBranches(motors: string[], useElectric: boolean, electric?: CatalogValue) {
  const branches: RuleBranches = [];
  if (motors.length) branches.push([{ attribute: 'engine_make', values: motors }]);
  if (useElectric && electric) branches.push([{ attribute: 'fuel', values: [electric.id] }]);
  return branches;
}

function EngineBranchEditor({
  branches,
  engines,
  electric,
  onChange,
  onAdvanced,
}: {
  branches: RuleBranches;
  engines: CatalogValue[];
  electric?: CatalogValue;
  onChange: (branches: RuleBranches) => void;
  onAdvanced: () => void;
}) {
  const motors = branches
    .filter(([condition]) => condition.attribute === 'engine_make')
    .flatMap(([condition]) => condition.values);
  const selectedElectric = branches.some(
    ([condition]) =>
      condition.attribute === 'fuel' && condition.values.includes(electric?.id ?? ''),
  );
  const options = [
    ...engines.map((value) => ({ id: value.id, label: value.label, electric: false })),
    ...(electric ? [{ id: electric.id, label: 'Eléctrico', electric: true }] : []),
  ];
  return (
    <fieldset className="technical-branches cw-engine-picker">
      <legend>Motores permitidos</legend>
      <div className="technical-value-chips">
        {options.map((option) => (
          <label key={option.id}>
            <input
              type="checkbox"
              checked={option.electric ? selectedElectric : motors.includes(option.id)}
              onChange={(event) => {
                const checked = event.target.checked;
                const nextMotors = option.electric
                  ? motors
                  : selectedValues(motors, option.id, checked);
                onChange(
                  engineSelectionBranches(
                    nextMotors,
                    option.electric ? checked : selectedElectric,
                    electric,
                  ),
                );
              }}
            />
            {option.label}
          </label>
        ))}
      </div>
      <button type="button" className="text-button" onClick={onAdvanced}>
        Otras características
      </button>
    </fieldset>
  );
}

function ConditionValueChips({
  label,
  options,
  values,
  onChange,
}: {
  label: string;
  options: CatalogValue[];
  values: string[];
  onChange: (values: string[]) => void;
}) {
  return (
    <div className="technical-value-chips" role="group" aria-label={label}>
      {options.map((option) => (
        <label key={option.id}>
          <input
            type="checkbox"
            checked={values.includes(option.id)}
            onChange={(event) => onChange(selectedValues(values, option.id, event.target.checked))}
          />
          {option.label}
        </label>
      ))}
      {!options.length && <small>Sin valores de catálogo</small>}
    </div>
  );
}

function RuleConditionValues({
  condition,
  label,
  options,
  onChange,
}: {
  condition: TechnicalCondition;
  label: string;
  options: CatalogValue[];
  onChange: (values: string[]) => void;
}) {
  if (condition.attribute === 'padron') {
    return (
      <label>
        Padrones
        <input
          value={condition.values.join(', ')}
          onChange={(event) =>
            onChange(
              event.target.value
                .split(',')
                .map((value) => value.trim())
                .filter(Boolean),
            )
          }
        />
      </label>
    );
  }
  if (options.length <= 8) {
    return (
      <ConditionValueChips
        label={label}
        options={options}
        values={condition.values}
        onChange={onChange}
      />
    );
  }
  return (
    <MultiSelectFilter
      label={label}
      emptyLabel="Selecciona valores"
      options={options.map((value) => ({ value: value.id, label: value.label }))}
      selected={condition.values}
      onChange={onChange}
    />
  );
}

function RuleConditionEditor({
  condition,
  attributes,
  position,
  joined,
  options,
  onChange,
  onRemove,
}: {
  condition: TechnicalCondition;
  attributes: TechnicalCatalog['attributes'];
  position: string;
  joined: boolean;
  options: CatalogValue[];
  onChange: (condition: TechnicalCondition) => void;
  onRemove: () => void;
}) {
  return (
    <div className="technical-condition">
      <label>
        {joined ? 'Y' : 'Característica'}
        <select
          value={condition.attribute}
          onChange={(event) => onChange({ attribute: event.target.value, values: [] })}
        >
          {attributes.map((attribute) => (
            <option key={attribute.key} value={attribute.key}>
              {attribute.label}
            </option>
          ))}
          <option value="padron">Padrón</option>
        </select>
      </label>
      <RuleConditionValues
        condition={condition}
        label={'Valores permitidos ' + position}
        options={options}
        onChange={(values) => onChange({ ...condition, values })}
      />
      <button
        className="text-button"
        aria-label={'Quitar condición ' + position}
        onClick={onRemove}
      >
        Quitar
      </button>
    </div>
  );
}

function emptyCondition(): TechnicalCondition {
  return { attribute: 'engine_make', values: [] };
}

function RuleBranch({
  branch,
  index,
  attributes,
  options,
  onChange,
  onRemove,
}: {
  branch: TechnicalCondition[];
  index: number;
  attributes: TechnicalCatalog['attributes'];
  options: Map<string, CatalogValue[]>;
  onChange: (branch: TechnicalCondition[]) => void;
  onRemove: () => void;
}) {
  return (
    <div className="technical-branch">
      <div className="technical-branch-title">
        <strong>{index ? 'O' : 'Configuración 1'}</strong>
        <button
          className="text-button"
          aria-label={'Quitar configuración ' + (index + 1)}
          onClick={onRemove}
        >
          Quitar
        </button>
      </div>
      {branch.map((condition, position) => (
        <RuleConditionEditor
          key={position}
          condition={condition}
          attributes={attributes}
          position={index + 1 + '.' + (position + 1)}
          joined={position !== 0}
          options={options.get(condition.attribute) ?? []}
          onChange={(next) =>
            onChange(branch.map((value, inner) => (inner === position ? next : value)))
          }
          onRemove={() => onChange(branch.filter((_, inner) => inner !== position))}
        />
      ))}
      <button className="text-button" onClick={() => onChange([...branch, emptyCondition()])}>
        + Condición
      </button>
    </div>
  );
}

function BranchEditor({
  title,
  branches,
  onChange,
  catalog,
}: {
  title: string;
  branches: RuleBranches;
  onChange: (value: RuleBranches) => void;
  catalog: TechnicalCatalog;
}) {
  const [advanced, setAdvanced] = useState(false);
  const options = useMemo(() => groupTechnicalValues(catalog.values), [catalog.values]);
  const electric = electricFuel(options.get('fuel') ?? []);
  if (
    title === 'Compatible con' &&
    !advanced &&
    branches.every((branch) => containsOnlyEngines(branch, electric))
  ) {
    return (
      <EngineBranchEditor
        branches={branches}
        engines={options.get('engine_make') ?? []}
        electric={electric}
        onChange={onChange}
        onAdvanced={() => setAdvanced(true)}
      />
    );
  }
  return (
    <fieldset className="technical-branches">
      <legend>{title}</legend>
      {branches.map((branch, i) => (
        <RuleBranch
          key={i}
          branch={branch}
          index={i}
          attributes={catalog.attributes}
          options={options}
          onRemove={() => onChange(branches.filter((_, index) => index !== i))}
          onChange={(next) =>
            onChange(branches.map((value, index) => (index === i ? next : value)))
          }
        />
      ))}
      <button
        className="button secondary"
        onClick={() => onChange([...branches, [emptyCondition()]])}
      >
        + Alternativa
      </button>
    </fieldset>
  );
}

type RuleEditorProps = {
  variant?: ComponentVariant | null;
  variants: ComponentVariant[];
  initialCodes?: string[];
  component: string;
  system: string;
  code: string;
  codes: string[];
  policy?: CompatibilityPolicy;
  policies: CompatibilityPolicy[];
  catalog: TechnicalCatalog;
  description: string;
  onCancel: () => void;
  onSaved: () => void;
  onBusyChange: (busy: boolean) => void;
};

function ruleExclusions(
  policy: CompatibilityPolicy | undefined,
  variant: ComponentVariant | null | undefined,
  subject: CompatibilityPolicy | undefined,
  subjectVariant: ComponentVariant | undefined,
) {
  if (policy?.association_conflict) return policy.target_exclusions ?? [];
  const sources = [variant, policy, subject, subjectVariant];
  return sources.map((source) => source?.exclusions).find((conditions) => conditions != null) ?? [];
}

function initialRuleCodes(isVariant: boolean, initialCodes: string[] | undefined, code: string) {
  if (isVariant) return [];
  return initialCodes?.length ? initialCodes : [code];
}

function inheritedComponentAlternatives(
  policy: CompatibilityPolicy | undefined,
  policies: CompatibilityPolicy[],
  system: string,
) {
  return (
    policy?.component_alternatives ??
    policies.find((item) => item.system === system)?.component_alternatives ??
    []
  );
}

function referenceSubjectVersion(
  subject: CompatibilityPolicy | undefined,
  variant: ComponentVariant | null | undefined,
  subjectVariant: ComponentVariant | undefined,
) {
  return (
    subject?.subject_version ?? variant?.subject_version ?? subjectVariant?.subject_version ?? null
  );
}

function useRuleReferences(props: RuleEditorProps) {
  const [policy] = useState(props.policy);
  const [policies] = useState(props.policies);
  const [variants] = useState(props.variants);
  const [policyByCode] = useState(() => new Map(policies.map((item) => [item.code, item])));
  const systemVariants = useMemo(
    () => variants.filter((variant) => variant.system === props.system),
    [variants, props.system],
  );
  const subject = policies.find(
    (item) => !item.association_conflict && item.system === props.system,
  );
  const subjectVariant = systemVariants[0];
  return {
    policy,
    policyByCode,
    variants,
    systemVariants,
    subject,
    subjectVariant,
    componentAlternatives: inheritedComponentAlternatives(policy, policies, props.system),
    subjectVersion: referenceSubjectVersion(subject, props.variant, subjectVariant),
  };
}

type RuleReferences = ReturnType<typeof useRuleReferences>;

function initialRuleVariant(policy?: CompatibilityPolicy) {
  return policy?.association_conflict ? '' : (policy?.variant_id ?? '');
}

function useRuleVariantSelection(props: RuleEditorProps, references: RuleReferences) {
  const { policy, systemVariants } = references;
  const isVariant = props.variant !== undefined;
  const [name, setName] = useState(props.variant?.name ?? '');
  const [variantId, setVariantId] = useState(() => initialRuleVariant(policy));
  const [inherit, setInherit] = useState(policy?.inherit_variant ?? false);
  const [inheritComponent, setInheritComponent] = useState(Boolean(policy?.inherited_component));
  const selectedVariant = systemVariants.find((item) => item.id === variantId);
  return {
    isVariant,
    name,
    setName,
    variantId,
    setVariantId,
    inherit,
    setInherit,
    inheritComponent,
    setInheritComponent,
    selectedVariant,
  };
}

function initialRuleAlternatives(
  variant: ComponentVariant | null | undefined,
  policy: CompatibilityPolicy | undefined,
) {
  return variant?.alternatives ?? policy?.alternatives ?? [[emptyCondition()]];
}

function initialRuleActive(
  variant: ComponentVariant | null | undefined,
  policy: CompatibilityPolicy | undefined,
) {
  return variant?.active ?? policy?.own_active ?? policy?.active ?? true;
}

function useRuleConditions(variant: RuleEditorProps['variant'], references: RuleReferences) {
  const { policy, subject, subjectVariant } = references;
  const [alternatives, setAlternatives] = useState(() => initialRuleAlternatives(variant, policy));
  const [exclusions, setExclusions] = useState(() =>
    ruleExclusions(policy, variant, subject, subjectVariant),
  );
  const [active, setActive] = useState(() => initialRuleActive(variant, policy));
  const [reason, setReason] = useState('');
  return {
    alternatives,
    setAlternatives,
    exclusions,
    setExclusions,
    active,
    setActive,
    reason,
    setReason,
  };
}

function useRuleDraft(props: RuleEditorProps) {
  const references = useRuleReferences(props);
  const selection = useRuleVariantSelection(props, references);
  const conditions = useRuleConditions(props.variant, references);
  const [selectedCodes, setSelectedCodes] = useState(() =>
    initialRuleCodes(selection.isVariant, props.initialCodes, props.code),
  );
  return { ...references, ...selection, ...conditions, selectedCodes, setSelectedCodes };
}

type RuleDraft = ReturnType<typeof useRuleDraft>;

function validBranches(branches: RuleBranches) {
  return branches.every(
    (branch) => branch.length > 0 && branch.every((condition) => condition.values.length > 0),
  );
}

function inheritsComponent(draft: RuleDraft) {
  return !draft.isVariant && !draft.selectedVariant && draft.inheritComponent;
}

function inheritsVariant(draft: RuleDraft) {
  return !draft.isVariant && draft.inherit && Boolean(draft.selectedVariant);
}

function validRule(system: string, draft: RuleDraft) {
  if (!system || !validBranches(draft.exclusions)) return false;
  if (inheritsComponent(draft) && draft.componentAlternatives.length > 0) return true;
  if (inheritsVariant(draft)) return true;
  return (!draft.active || draft.alternatives.length > 0) && validBranches(draft.alternatives);
}

function expectedSubjectVersion(current: CompatibilityPolicy | undefined, draft: RuleDraft) {
  if (current?.association_conflict) return current.target_subject_version ?? null;
  return current?.subject_version ?? draft.subjectVersion;
}

function declarationVariant(draft: RuleDraft) {
  const variant = draft.isVariant ? undefined : draft.selectedVariant;
  return {
    variant_id: variant?.id ?? null,
    inherit_variant: Boolean(variant) && draft.inherit,
    variant_expected_version: variant?.version ?? null,
  };
}

function declarationBody(target: string, props: RuleEditorProps, draft: RuleDraft) {
  const current = draft.policyByCode.get(target);
  const useComponent = inheritsComponent(draft);
  return {
    component: props.component,
    system: props.system,
    code: target,
    alternatives: useComponent ? [] : draft.alternatives,
    inherit_component: useComponent,
    exclusions: draft.exclusions,
    active: draft.active,
    reason: draft.reason,
    ...declarationVariant(draft),
    expected_version: current?.version || null,
    subject_expected_version: expectedSubjectVersion(current, draft),
  };
}

function useRulePreview(snapshot: string, valid: boolean, paginated: boolean) {
  const [request, setRequest] = useState(snapshot);
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    if (paginated) setOffset(0);
    const timer = window.setTimeout(() => setRequest(snapshot), 300);
    return () => window.clearTimeout(timer);
  }, [snapshot, paginated]);
  const ready = valid && request === snapshot;
  const route = paginated ? base + '/simular?offset=' + offset : base + '/simular';
  const queryKey = paginated
    ? ['compatibility-preview', request, offset]
    : ['compatibility-preview', request];
  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) =>
      appApi<CompatibilityPreview>(route, { method: 'POST', body: request, signal }),
    enabled: ready,
    retry: false,
    gcTime: paginated ? 60_000 : undefined,
  });
  return {
    query,
    data: ready && query.isSuccess && !query.isFetching ? query.data : undefined,
    offset,
    setOffset,
  };
}

type RulePreview = ReturnType<typeof useRulePreview>;

function saveRule(props: RuleEditorProps, draft: RuleDraft) {
  const { variant, code } = props;
  if (!draft.isVariant) {
    return appApi(base + '/lote', {
      method: 'POST',
      body: JSON.stringify({
        declarations: draft.selectedCodes.map((target) => declarationBody(target, props, draft)),
      }),
    });
  }
  const path = variant ? base + '/variantes/' + variant.id : base + '/variantes';
  return appApi(path, {
    method: variant ? 'PUT' : 'POST',
    body: JSON.stringify({
      ...declarationBody(code, props, draft),
      name: draft.name,
      expected_version: variant?.version ?? null,
      assignments: draft.selectedCodes.map((target) => ({
        code: target,
        expected_version: draft.policyByCode.get(target)?.version ?? null,
      })),
    }),
  });
}

function VariantCreationFields({ props, draft }: { props: RuleEditorProps; draft: RuleDraft }) {
  if (props.variant) return null;
  return (
    <>
      <label>
        Nombre de la variante
        <input
          value={draft.name}
          maxLength={300}
          placeholder="Aceite 15W40"
          onChange={(event) => draft.setName(event.target.value)}
        />
      </label>
      <MultiSelectFilter
        label="Códigos"
        emptyLabel="Elegir códigos"
        selected={draft.selectedCodes}
        options={props.codes.map((code) => ({ value: code, label: code }))}
        onChange={draft.setSelectedCodes}
      />
    </>
  );
}

function ownRuleAlternatives(policy: CompatibilityPolicy | undefined, fallback: RuleBranches) {
  return policy?.own_alternatives?.length ? policy.own_alternatives : fallback;
}

function VariantUseField({ draft, variant }: { draft: RuleDraft; variant: ComponentVariant }) {
  return (
    <label>
      Uso
      <select
        value={draft.inherit ? 'shared' : 'own'}
        onChange={(event) => {
          const shared = event.target.value === 'shared';
          draft.setInherit(shared);
          if (!shared)
            draft.setAlternatives(ownRuleAlternatives(draft.policy, variant.alternatives));
        }}
      >
        <option value="shared">Uso compartido</option>
        <option value="own">Compatibilidad específica</option>
      </select>
    </label>
  );
}

function RuleVariantSelection({ draft }: { draft: RuleDraft }) {
  return (
    <>
      <label>
        Variante
        <select
          value={draft.variantId}
          onChange={(event) => {
            const id = event.target.value;
            const next = draft.variants.find((item) => item.id === id);
            draft.setVariantId(id);
            draft.setInherit(Boolean(next));
            if (next) draft.setAlternatives(next.alternatives);
          }}
        >
          <option value="">Sin variante</option>
          {draft.systemVariants.map((variant) => (
            <option key={variant.id} value={variant.id}>
              {variant.name}
            </option>
          ))}
        </select>
      </label>
      {draft.selectedVariant && <VariantUseField draft={draft} variant={draft.selectedVariant} />}
    </>
  );
}

function ComponentUseField({ draft }: { draft: RuleDraft }) {
  if (draft.isVariant || draft.selectedVariant || !draft.componentAlternatives.length) return null;
  return (
    <label>
      Compatibilidad
      <select
        value={draft.inheritComponent ? 'shared' : 'own'}
        onChange={(event) => {
          const shared = event.target.value === 'shared';
          draft.setInheritComponent(shared);
          if (!shared)
            draft.setAlternatives(ownRuleAlternatives(draft.policy, draft.componentAlternatives));
        }}
      >
        <option value="shared">Usar la del componente</option>
        <option value="own">Compatibilidad específica</option>
      </select>
    </label>
  );
}

function InheritedRuleSummary({ draft, catalog }: { draft: RuleDraft; catalog: TechnicalCatalog }) {
  const policy = (
    draft.selectedVariant
      ? { ...draft.policy, ...draft.selectedVariant }
      : {
          ...draft.policy,
          active: true,
          alternatives: draft.componentAlternatives,
          exclusions: draft.exclusions,
        }
  ) as CompatibilityPolicy;
  return <CodeCompatibilitySummary loading={false} policy={policy} catalog={catalog} />;
}

function RuleConditions({ draft, catalog }: { draft: RuleDraft; catalog: TechnicalCatalog }) {
  const showInherited = inheritsVariant(draft) || inheritsComponent(draft);
  return (
    <>
      {draft.policy?.association_conflict && (
        <p className="technical-warning">Clasificación modificada. La regla requiere revisión.</p>
      )}
      <ComponentUseField draft={draft} />
      {showInherited ? (
        <InheritedRuleSummary catalog={catalog} draft={draft} />
      ) : (
        <BranchEditor
          title="Compatible con"
          branches={draft.alternatives}
          onChange={draft.setAlternatives}
          catalog={catalog}
        />
      )}
    </>
  );
}

function RulePreviewResults({
  preview,
  catalog,
  paginated,
  label,
}: {
  preview: RulePreview;
  catalog: TechnicalCatalog;
  paginated: boolean;
  label: string;
}) {
  if (!preview.data) return null;
  const { items, total, counts, states } = preview.data;
  return (
    <section aria-label={label}>
      <CompatibilitySample items={items} total={total} />
      <details>
        <summary>Ver {total} vehículos</summary>
        {paginated && <StateCounts counts={counts} states={states} />}
        <CompatibilityTable items={items} catalog={catalog} />
        {paginated && total > 25 && (
          <Pager offset={preview.offset} total={total} onChange={preview.setOffset} />
        )}
      </details>
    </section>
  );
}

function RulePreviewStatus({
  preview,
  catalog,
  valid,
}: {
  preview: RulePreview;
  catalog: TechnicalCatalog;
  valid: boolean;
}) {
  return (
    <>
      {preview.query.error && (
        <ErrorBox error={preview.query.error} retry={() => void preview.query.refetch()} />
      )}
      {valid && !preview.data && !preview.query.error && (
        <small role="status">Revisando vehículos…</small>
      )}
      <RulePreviewResults
        preview={preview}
        catalog={catalog}
        paginated
        label="Previsualización de compatibilidad"
      />
    </>
  );
}

function AdditionalRuleCodes({
  code,
  codes,
  draft,
}: {
  code: string;
  codes: string[];
  draft: RuleDraft;
}) {
  if (draft.isVariant) return null;
  return (
    <>
      <fieldset className="technical-code-grid">
        <legend>Aplicar también a</legend>
        {codes
          .filter((value) => value !== code)
          .map((value) => (
            <label key={value} className="technical-checkbox">
              <input
                type="checkbox"
                checked={draft.selectedCodes.includes(value)}
                onChange={(event) => {
                  const checked = event.target.checked;
                  draft.setSelectedCodes((current) => selectedValues(current, value, checked));
                }}
              />
              {value}
            </label>
          ))}
      </fieldset>
      {draft.selectedCodes.length > 1 && (
        <p className="technical-warning">
          Se reemplazarán las reglas de {draft.selectedCodes.join(', ')}.
        </p>
      )}
    </>
  );
}

function RuleMoreOptions({ props, draft }: { props: RuleEditorProps; draft: RuleDraft }) {
  return (
    <details className="technical-more-options">
      <summary>Más opciones</summary>
      <BranchEditor
        title="No aplica · todos los códigos del componente"
        branches={draft.exclusions}
        onChange={draft.setExclusions}
        catalog={props.catalog}
      />
      <label className="technical-checkbox">
        <input
          type="checkbox"
          checked={draft.active}
          onChange={(event) => draft.setActive(event.target.checked)}
        />
        Regla activa
      </label>
      <label>
        Motivo
        <input
          value={draft.reason}
          maxLength={2000}
          onChange={(event) => draft.setReason(event.target.value)}
        />
      </label>
      <AdditionalRuleCodes code={props.code} codes={props.codes} draft={draft} />
    </details>
  );
}

function RuleEditorActions({
  draft,
  pending,
  previewed,
  system,
  onCancel,
  onSave,
  error,
}: {
  draft: RuleDraft;
  pending: boolean;
  previewed: boolean;
  system: string;
  onCancel: () => void;
  onSave: () => void;
  error: Error | null;
}) {
  const missingNameOrCodes = draft.isVariant ? !draft.name.trim() : !draft.selectedCodes.length;
  const saveLabel = draft.isVariant ? 'Guardar variante' : 'Guardar uso';
  return (
    <>
      {!system && <p className="technical-warning">Asigna un sistema al componente.</p>}
      {error && <ErrorBox error={error} />}
      <div className="technical-actions technical-save-bar">
        <button className="button secondary" disabled={pending} onClick={onCancel}>
          Cancelar
        </button>
        <button
          className="button primary"
          disabled={!previewed || pending || missingNameOrCodes}
          onClick={onSave}
        >
          {pending ? 'Guardando…' : saveLabel}
        </button>
      </div>
    </>
  );
}

function RuleEditor(props: RuleEditorProps) {
  const { description, catalog, code, system, onSaved, onBusyChange, onCancel } = props;
  const draft = useRuleDraft(props);
  const invalidate = useTechnicalInvalidation();
  const valid = validRule(system, draft);
  const snapshot = JSON.stringify({ ...declarationBody(code, props, draft), reason: '' });
  const preview = useRulePreview(snapshot, valid, true);
  const save = useMutation({
    mutationFn: () => saveRule(props, draft),
    onSuccess: () => {
      invalidate();
      onSaved();
    },
  });
  useEffect(() => onBusyChange(save.isPending), [save.isPending, onBusyChange]);
  return (
    <div className="technical-rule-editor technical-rule-simple">
      {description && <p className="technical-code-description">{description}</p>}
      {draft.isVariant ? (
        <VariantCreationFields props={props} draft={draft} />
      ) : (
        <RuleVariantSelection draft={draft} />
      )}
      <RuleConditions draft={draft} catalog={catalog} />
      <RulePreviewStatus preview={preview} valid={valid} catalog={catalog} />
      <RuleMoreOptions props={props} draft={draft} />
      <RuleEditorActions
        draft={draft}
        pending={save.isPending}
        previewed={Boolean(preview.data)}
        system={system}
        onCancel={onCancel}
        onSave={() => save.mutate()}
        error={save.error}
      />
    </div>
  );
}

export function ComponentRuleDialog({
  component,
  system,
  code,
  catalog,
  alternatives: initial,
  exclusions = [],
  onClose,
  onSave,
}: {
  component: string;
  system: string;
  code: string;
  catalog: TechnicalCatalog;
  alternatives: TechnicalCondition[][];
  exclusions?: TechnicalCondition[][];
  onClose: () => void;
  onSave: (alternatives: TechnicalCondition[][]) => Promise<unknown>;
}) {
  const [alternatives, setAlternatives] = useState<TechnicalCondition[][]>(initial);
  const snapshot = JSON.stringify({
    component,
    system,
    code,
    alternatives,
    exclusions,
    active: true,
  });
  const valid = validBranches(alternatives);
  const preview = useRulePreview(snapshot, valid && Boolean(code), false);
  const save = useMutation({ mutationFn: () => onSave(alternatives) });
  return (
    <Modal
      title="Compatibilidad del componente"
      description={component}
      open
      layer={1}
      onClose={onClose}
      busy={save.isPending}
      wide
    >
      <div className="cw-form">
        <BranchEditor
          title="Compatible con"
          branches={alternatives}
          onChange={setAlternatives}
          catalog={catalog}
        />
        {preview.query.error && <ErrorBox error={preview.query.error} />}{' '}
        <RulePreviewResults
          label="Vista previa de compatibilidad"
          preview={preview}
          catalog={catalog}
          paginated={false}
        />
        {!code && <p className="cw-caption">Asocia un código para previsualizar los vehículos.</p>}
        {save.error && <ErrorBox error={save.error} />}
        <div className="cw-inline-actions">
          <button className="button secondary" disabled={save.isPending} onClick={onClose}>
            Cancelar
          </button>
          <button
            className="button primary"
            disabled={!valid || save.isPending || (!preview.data && Boolean(code))}
            onClick={() => save.mutate()}
          >
            Guardar compatibilidad
          </button>
        </div>
      </div>
    </Modal>
  );
}

function CompatibilitySample({ items, total }: { items: CompatibilityItem[]; total: number }) {
  return (
    <div className="cw-compatibility-sample">
      <strong>Vista previa · {total} vehículos</strong>
      {items.slice(0, 6).map((item) => (
        <div key={item.padron + item.code}>
          <a
            href={`/app/ficha/vehiculos/${encodeURIComponent(item.padron)}?vehicleSection=technical`}
          >
            {item.padron}
          </a>
          <span>
            {item.attributes.engine_make?.value ||
              item.attributes.gearbox_make?.value ||
              item.attributes.fuel?.value ||
              'Sin dato técnico'}
          </span>
          <span className={`compatibility-state state-${item.state}`}>{item.label}</span>
        </div>
      ))}
    </div>
  );
}

function StateCounts({
  counts,
  states,
}: {
  counts: Record<string, number>;
  states: Record<string, string>;
}) {
  return (
    <div className="technical-counts">
      {Object.entries(counts).map(([state, count]) => (
        <span key={state}>
          {states[state]}: <strong>{count}</strong>
        </span>
      ))}
    </div>
  );
}

function Pager({
  offset,
  total,
  onChange,
}: {
  offset: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  return (
    <div className="technical-actions">
      <button
        className="button secondary"
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - 25))}
      >
        Anterior
      </button>
      <span>
        {total ? offset + 1 : 0}–{Math.min(offset + 25, total)} de {total}
      </span>
      <button
        className="button secondary"
        disabled={offset + 25 >= total}
        onClick={() => onChange(offset + 25)}
      >
        Siguiente
      </button>
    </div>
  );
}

function CompatibilityManagementLink({ item }: { item: CompatibilityItem }) {
  if (!item.component) return null;
  const code = encodeURIComponent(item.code);
  const conflict = item.state === 'conflict';
  const href = conflict
    ? '/app/componentes/codigos?edit_code=' + code
    : '/app/componentes/controlados?edit_component=' +
      encodeURIComponent(item.component) +
      '&compatibilityCode=' +
      code;
  return (
    <>
      <small>{item.component}</small>
      <a className="text-button" href={href}>
        {conflict ? 'Revisar clasificación' : 'Gestionar regla'}
      </a>
    </>
  );
}

function compatibilityConditionText(
  condition: CompatibilityItem['alternatives'][number]['conditions'][number],
  catalog: CatalogLabels,
) {
  const attribute = catalog.attributes.get(condition.attribute) || condition.attribute;
  const values = condition.values.map((value) => catalog.values.get(value) || value).join(' / ');
  return attribute + ' = ' + values + '; observado: ' + (condition.actual || 'Sin dato');
}

function CompatibilityDetails({
  item,
  catalog,
}: {
  item: CompatibilityItem;
  catalog: CatalogLabels;
}) {
  return (
    <details>
      <summary>Ver condiciones</summary>
      {Object.values(item.attributes).map((field) => (
        <p key={field.attribute}>
          {field.label}: {field.value || 'Desconocido'}
        </p>
      ))}
      {item.alternatives.map((branch, i) => (
        <p key={i}>
          Alternativa {i + 1}:{' '}
          {branch.conditions
            .map((condition) => compatibilityConditionText(condition, catalog))
            .join(' · ')}
        </p>
      ))}
      {item.policy_version && <small>Versión de declaración: {item.policy_version}</small>}
    </details>
  );
}

function CompatibilityRow({
  item,
  catalog,
  showPadron,
}: {
  item: CompatibilityItem;
  catalog: CatalogLabels;
  showPadron: boolean;
}) {
  return (
    <tr>
      {showPadron && (
        <td>
          <a
            href={
              '/app/ficha/vehiculos/' +
              encodeURIComponent(item.padron) +
              '?vehicleSection=technical'
            }
          >
            {item.padron}
          </a>
        </td>
      )}
      <td>
        <strong>{item.code}</strong>
        <CompatibilityManagementLink item={item} />
      </td>
      <td>
        <span className={`compatibility-state state-${item.state}`}>{item.label}</span>
      </td>
      <td>
        {item.reason}
        <CompatibilityDetails item={item} catalog={catalog} />
      </td>
    </tr>
  );
}

function CompatibilityTable({
  items,
  catalog,
  fixedPadron = '',
}: {
  items: CompatibilityItem[];
  catalog?: TechnicalCatalog;
  fixedPadron?: string;
}) {
  const names = useMemo(() => catalogLabels(catalog), [catalog]);
  return (
    <div className="technical-table-scroll">
      <table className="technical-results">
        <caption>Compatibilidad por padrón y código</caption>
        <thead>
          <tr>
            {!fixedPadron && <th>Padrón</th>}
            <th>Código ERP</th>
            <th>Resultado</th>
            <th>Explicación</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <CompatibilityRow
              key={item.padron + ':' + item.code}
              item={item}
              catalog={names}
              showPadron={!fixedPadron}
            />
          ))}
        </tbody>
      </table>
      {!items.length && <p>No hay resultados para esta selección.</p>}
    </div>
  );
}

type CompatibilityFilters = {
  code: string;
  state: string;
  engine: string;
  gearbox: string;
  chassis: string;
  offset: number;
};
type ChangeCompatibilityFilter = (
  key: Exclude<keyof CompatibilityFilters, 'offset'>,
  value: string,
) => void;

function CompatibilityFiltersBar({
  data,
  filters: { code, state },
  fixedCode,
  listId,
  onChange,
}: {
  data: CompatibilityPanel;
  filters: CompatibilityFilters;
  fixedCode: boolean;
  listId: string;
  onChange: ChangeCompatibilityFilter;
}) {
  return (
    <div className="technical-filters">
      {!fixedCode && (
        <label>
          Filtrar código ERP
          <input
            value={code}
            onChange={(event) => onChange('code', event.target.value.toUpperCase())}
            list={listId}
          />
        </label>
      )}
      <datalist id={listId}>
        {data.candidates.map((c) => (
          <option key={c.code} value={c.code}>
            {c.description}
          </option>
        ))}
      </datalist>
      <label>
        Estado de compatibilidad
        <select value={state} onChange={(event) => onChange('state', event.target.value)}>
          <option value="">Todos</option>
          {Object.entries(data.states).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

const TECHNICAL_RESULT_FILTERS = [
  ['engine_make', 'Motor', 'engine'],
  ['gearbox_make', 'Caja', 'gearbox'],
  ['chassis', 'Chasis', 'chassis'],
] as const;

function CompatibilityTechnicalFilters({
  filters,
  catalog,
  onChange,
}: {
  filters: CompatibilityFilters;
  catalog?: TechnicalCatalog;
  onChange: ChangeCompatibilityFilter;
}) {
  const active = TECHNICAL_RESULT_FILTERS.some(([, , key]) => filters[key]);
  return (
    <details className="technical-extra-filters">
      <summary>
        Filtrar por motor, caja o chasis
        {active ? ' · Filtros activos' : ''}
      </summary>
      <div className="technical-filters">
        {TECHNICAL_RESULT_FILTERS.map(([attribute, label, key]) => (
          <label key={attribute}>
            Filtrar {label}
            <select value={filters[key]} onChange={(event) => onChange(key, event.target.value)}>
              <option value="">Todos</option>
              {catalog && <CatalogValueOptions catalog={catalog} attribute={attribute} />}
            </select>
          </label>
        ))}
      </div>
    </details>
  );
}

export function CompatibilityResults({
  component = '',
  system = '',
  padron = '',
  initialCode = '',
  fixedCode = false,
}: {
  component?: string;
  system?: string;
  padron?: string;
  initialCode?: string;
  fixedCode?: boolean;
}) {
  const [filters, setFilters] = useState<CompatibilityFilters>({
    code: initialCode,
    state: '',
    engine: '',
    gearbox: '',
    chassis: '',
    offset: 0,
  });
  const change: ChangeCompatibilityFilter = (key, value) =>
    setFilters((current) => ({ ...current, [key]: value, offset: 0 }));
  const setOffset = (offset: number) => setFilters((current) => ({ ...current, offset }));
  const catalog = useQuery({
    queryKey: ['technical-catalog'],
    queryFn: ({ signal }) => technicalCatalog(signal),
  });
  const params = new URLSearchParams({
    component,
    system,
    padron,
    ...filters,
    offset: String(filters.offset),
  });
  const panel = useQuery({
    queryKey: ['compatibility', 'results', params.toString()],
    queryFn: ({ signal }) => appApi<CompatibilityPanel>(`${base}/resultados?${params}`, { signal }),
  });
  return (
    <section className="technical-compatibility-results" aria-label="Consulta de compatibilidad">
      <h3>{padron ? 'Compatibilidad con este vehículo' : `Vehículos del código ${initialCode}`}</h3>
      <p>
        {padron
          ? 'Consulta qué códigos se pueden usar según los datos técnicos de este padrón.'
          : 'Consulta en qué padrones se puede usar este código y por qué.'}
      </p>
      {panel.error && <ErrorBox error={panel.error} />}
      {panel.data && (
        <>
          <PublicationStatus value={panel.data.publication} />
          <CompatibilityFiltersBar
            data={panel.data}
            filters={filters}
            fixedCode={fixedCode}
            listId={`compatibility-codes-${component || padron}`}
            onChange={change}
          />
          {!padron && (
            <CompatibilityTechnicalFilters
              filters={filters}
              catalog={catalog.data}
              onChange={change}
            />
          )}
          <StateCounts counts={panel.data.counts} states={panel.data.states} />
          <CompatibilityTable
            items={panel.data.items}
            catalog={catalog.data}
            fixedPadron={padron}
          />
          <Pager offset={filters.offset} total={panel.data.total} onChange={setOffset} />
        </>
      )}
    </section>
  );
}
