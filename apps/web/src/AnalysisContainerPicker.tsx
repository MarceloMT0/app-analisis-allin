import { useMemo, useRef, useState } from 'react';
import {
  ArrowRightLeft,
  BarChart3,
  CalendarDays,
  Gauge,
  Table2,
  Box,
  Coins,
  Repeat2,
  History,
  BusFront,
  CalendarClock,
  ShieldCheck,
  Layers3,
  Check,
  Search,
} from 'lucide-react';
import {
  catalog,
  cardVisualType,
  unavailableDomain,
  type CardFilter,
  type Kind,
} from './analysisCardCatalog';
import {
  containerType,
  containerTypes,
  chartFamilies,
  transferFilters,
  type ContainerType,
} from './analysisContainers';
import type { Tile } from './analysisDashboardLayout';
import { Modal } from './ui';
import { searchHint } from './textSearch';
import {
  containerChoices,
  containerPreview,
  containerScopeLabel,
  sharedContainerScope,
  type ContainerCategory,
} from './analysisContainerChoices';
import './styles/analysis-containers.css';

export const containerIcons = {
  indicator: Gauge,
  chart: BarChart3,
  table: Table2,
  timeline: CalendarDays,
};
export type ContainerSelection = { from: Kind | null; type: ContainerType; changeType?: boolean };
export type ContainerSaveError = { message: string; sessionAllowed: boolean };

function categoryIcon(group: string) {
  if (/costo/i.test(group)) return Coins;
  if (/repetici|recurrencia|casos/i.test(group)) return Repeat2;
  if (/históri|vida/i.test(group)) return History;
  if (/calidad|cobertura/i.test(group)) return ShieldCheck;
  if (/flota/i.test(group)) return BusFront;
  if (/programaci|mantenimiento/i.test(group)) return CalendarClock;
  if (/salidas|demanda/i.test(group)) return Box;
  return Layers3;
}

type PickerProps = {
  selection: ContainerSelection;
  tiles: Tile[];
  filter: CardFilter;
  onClose: () => void;
  onApply: (to: Kind, changeType: boolean, sessionOnly: boolean) => ContainerSaveError | void;
};

function useContainerSelection({
  selection,
  tiles,
  onApply,
}: Pick<PickerProps, 'selection' | 'tiles' | 'onApply'>) {
  const [type, setType] = useState(selection.type);
  const [changeType, setChangeType] = useState(!!selection.changeType);
  const [query, setQuery] = useState('');
  const [family, setFamily] = useState('');
  const [chosen, setChosen] = useState<Kind | null>(selection.from);
  const [error, setError] = useState<ContainerSaveError | null>(null);
  const [category, setCategory] = useState(selection.from ? catalog[selection.from].group : '');
  const body = useRef<HTMLDivElement>(null);
  const { categories, count } = useMemo(
    () => containerChoices(type, family, query),
    [type, family, query],
  );
  const active = categories.find(({ group }) => group === category) || categories[0];
  const from = selection.from;
  const next = chosen && containerType(chosen) === type ? chosen : null;
  const preview = useMemo(
    () => containerPreview(tiles, from, next, changeType),
    [tiles, from, next, changeType],
  );

  function selectType(value: ContainerType) {
    setType(value);
    setFamily('');
    setError(null);
    setChosen(null);
  }
  function selectCategory(value: string) {
    setCategory(value);
    body.current?.scrollTo({ top: 0 });
  }
  function selectCard(id: Kind) {
    setChosen(id);
    setCategory(catalog[id].group);
    setError(null);
  }
  function apply(sessionOnly = false) {
    if (!next || preview.error) return;
    setError(onApply(next, changeType, sessionOnly) || null);
  }
  return {
    type,
    changeType,
    query,
    family,
    error,
    body,
    categories,
    count,
    active,
    from,
    next,
    preview,
    setQuery,
    setFamily,
    selectType,
    selectCategory,
    selectCard,
    apply,
    unlockType: () => setChangeType(true),
  };
}

type PickerState = ReturnType<typeof useContainerSelection>;

function ContainerTypeSelector({ state }: { state: PickerState }) {
  const { type, from, changeType, selectType, unlockType } = state;
  const TypeIcon = containerIcons[type];
  if (from && !changeType)
    return (
      <div className="container-picker-type">
        <span className="container-type-pill">
          <TypeIcon size={18} aria-hidden="true" />
          {containerTypes[type].label}
        </span>
        <button className="text-button" onClick={unlockType}>
          <ArrowRightLeft size={15} /> Cambiar tipo
        </button>
      </div>
    );
  return (
    <div className="container-type-options" role="group" aria-label="Tipo de contenedor">
      {(Object.keys(containerTypes) as ContainerType[]).map((value) => {
        const Icon = containerIcons[value];
        return (
          <button
            key={value}
            type="button"
            aria-pressed={type === value}
            onClick={() => selectType(value)}
          >
            <Icon size={20} aria-hidden="true" />
            <strong>{containerTypes[value].label}</strong>
            <small>{containerTypes[value].description}</small>
          </button>
        );
      })}
    </div>
  );
}

function ContainerToolbar({ state }: { state: PickerState }) {
  const { type, query, setQuery, family, setFamily, active, categories, selectCategory } = state;
  return (
    <div className="container-picker-toolbar">
      <ContainerTypeSelector state={state} />
      <div className="container-picker-filters">
        <label>
          Buscar contenido
          <span className="container-picker-search">
            <Search size={18} aria-hidden="true" />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              title={searchHint}
              placeholder="Buscar contenido…"
              autoFocus
            />
          </span>
        </label>
        {type === 'chart' && (
          <label>
            Tipo de gráfico
            <select value={family} onChange={(event) => setFamily(event.target.value)}>
              <option value="">Todos los gráficos</option>
              {chartFamilies.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <label className="container-picker-mobile-category">
        Categoría
        <select
          value={active?.group || ''}
          onChange={(event) => selectCategory(event.target.value)}
          disabled={!categories.length}
        >
          {!categories.length && <option value="">Sin coincidencias</option>}
          {categories.map(({ group, cards }) => (
            <option key={group} value={group}>
              {group} ({cards.length})
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

function ContainerCategoryNav({ state }: { state: PickerState }) {
  const { categories, active, selectCategory } = state;
  return (
    <nav className="container-picker-categories" aria-label="Categorías de contenido">
      {categories.map(({ group, cards }) => {
        const Icon = categoryIcon(group);
        return (
          <button
            key={group}
            type="button"
            aria-current={active?.group === group ? 'true' : undefined}
            onClick={() => selectCategory(group)}
          >
            <Icon size={20} aria-hidden="true" />
            <span>{group}</span>
            <small>{cards.length}</small>
          </button>
        );
      })}
    </nav>
  );
}

function ContainerChoice({
  id,
  chosen,
  present,
  current,
  chart,
  sharedScope,
  selectCard,
}: {
  id: Kind;
  chosen: boolean;
  present: boolean;
  current: boolean;
  chart: boolean;
  sharedScope: string | null;
  selectCard: (id: Kind) => void;
}) {
  const description = [
    chart ? cardVisualType(id) : '',
    sharedScope ? '' : containerScopeLabel(id),
    present ? 'Ya visible' : '',
    unavailableDomain(id) ? 'Requiere datos no publicados' : '',
  ]
    .filter(Boolean)
    .join(' · ');
  return (
    <button
      type="button"
      aria-pressed={chosen}
      disabled={present}
      onClick={() => selectCard(id)}
      className="container-content-option"
    >
      <span className="container-option-title">
        <strong>{catalog[id].title}</strong>
        {current && <small className="container-option-badge">Actual</small>}
        {chosen && <Check size={18} aria-hidden="true" />}
      </span>
      {description && <small>{description}</small>}
    </button>
  );
}

function ContainerChoicesInCategory({
  state,
  active,
  occupied,
}: {
  state: PickerState;
  active: ContainerCategory;
  occupied: ReadonlySet<Kind>;
}) {
  const { type, query, count, categories, from, next, selectCard } = state;
  const scope = sharedContainerScope(active.cards);
  return (
    <>
      <div className="container-picker-category-heading">
        <h3>{active.group}</h3>
        <small>
          {scope || 'Contexto indicado en cada contenido'}
          {query && ` · ${count} coincidencias en ${categories.length} categorías`}
        </small>
      </div>
      <div className="container-picker-options">
        {active.cards.map((id) => (
          <ContainerChoice
            key={id}
            id={id}
            current={id === from}
            chosen={id === next}
            present={id !== from && occupied.has(id)}
            chart={type === 'chart'}
            sharedScope={scope}
            selectCard={selectCard}
          />
        ))}
      </div>
    </>
  );
}

function ContainerResults({ state, tiles }: { state: PickerState; tiles: Tile[] }) {
  const occupied = useMemo(() => new Set(tiles.map(({ id }) => id)), [tiles]);
  const { body, active, count } = state;
  return (
    <div className="container-picker-body" ref={body}>
      <ContainerCategoryNav state={state} />
      <section
        className="container-picker-results"
        id="container-picker-results"
        role="region"
        aria-label="Contenidos disponibles"
        tabIndex={0}
      >
        {!count && <p>Sin coincidencias para esta búsqueda.</p>}
        {active && <ContainerChoicesInCategory state={state} active={active} occupied={occupied} />}
      </section>
    </div>
  );
}

function ContainerTransfer({
  from,
  next,
  filter,
}: {
  from: Kind | null;
  next: Kind | null;
  filter: CardFilter;
}) {
  if (!from || !next) return null;
  const { kept, removed } = transferFilters(from, next, filter);
  return (
    <>
      <details className="container-picker-filter-details">
        <summary>Detalles de filtros</summary>
        <small>
          {kept.length
            ? 'Se conservan: ' + kept.join(', ') + '.'
            : 'Sin filtros locales compatibles.'}
        </small>
        {from !== next && <small>La página del contenido nuevo comienza al inicio.</small>}
      </details>
      {removed.length > 0 && <p>No se aplican al contenido nuevo: {removed.join(', ')}.</p>}
    </>
  );
}

function ContainerReview({ state, filter }: { state: PickerState; filter: CardFilter }) {
  const { from, next, preview, error } = state;
  return (
    <div className="container-picker-review" aria-live="polite">
      <strong>{next ? 'Seleccionado: ' + catalog[next].title : 'Elige un contenido'}</strong>
      <small>
        <Check size={15} aria-hidden="true" />
        La publicación y los filtros globales se mantienen.
      </small>
      <ContainerTransfer from={from} next={next} filter={filter} />
      {preview.growth && (
        <p>
          Requiere {preview.growth.w} × {preview.growth.h} celdas. Se ampliará el espacio y solo se
          desplazarán los contenedores que coincidan.
        </p>
      )}
      {preview.error && <p role="alert">{preview.error}</p>}
      {error && <p role="alert">{error.message}</p>}
    </div>
  );
}

function ContainerActions({ state, onClose }: { state: PickerState; onClose: () => void }) {
  const { from, next, preview, error, apply } = state;
  return (
    <div className="header-actions container-picker-actions">
      <button className="button secondary" onClick={onClose}>
        Cancelar
      </button>
      {error?.sessionAllowed && (
        <button className="button secondary" onClick={() => apply(true)}>
          Aplicar esta sesión
        </button>
      )}
      <button
        className="button primary"
        disabled={!next || !!preview.error || next === from}
        onClick={() => apply()}
      >
        {from ? 'Aplicar contenido' : 'Añadir contenedor'}
      </button>
    </div>
  );
}

export default function AnalysisContainerPicker(props: PickerProps) {
  const { tiles, filter, onClose } = props;
  const state = useContainerSelection(props);
  const { from, changeType } = state;
  return (
    <Modal
      open
      title={
        !from
          ? 'Añadir contenedor'
          : changeType
            ? 'Cambiar tipo de contenedor'
            : 'Cambiar contenido'
      }
      description={from ? 'Actual: ' + catalog[from].title : 'Elige el tipo y su contenido'}
      onClose={onClose}
      closeOnOutside
      wide
      className="analysis-container-picker"
    >
      <ContainerToolbar state={state} />
      <ContainerResults state={state} tiles={tiles} />
      <div className="container-picker-footer">
        <ContainerReview state={state} filter={filter} />
        <ContainerActions state={state} onClose={onClose} />
      </div>
    </Modal>
  );
}
