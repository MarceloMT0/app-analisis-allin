import { useRef, useState } from 'react';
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
  groups,
  kinds,
  unavailableDomain,
  isHistorical,
  type Kind,
} from './analysisCardCatalog';
import {
  containerType,
  containerTypes,
  chartFamily,
  chartFamilies,
  replaceContainer,
  transferFilters,
  type ContainerType,
} from './analysisContainers';
import { defaultTile, type Tile } from './analysisDashboardLayout';
import type { CardFilter } from './analysisCardCatalog';
import { Modal } from './ui';
import { searchHint, textSearch } from './textSearch';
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

export default function AnalysisContainerPicker({
  selection,
  tiles,
  filter,
  onClose,
  onApply,
}: {
  selection: ContainerSelection;
  tiles: Tile[];
  filter: CardFilter;
  onClose: () => void;
  onApply: (to: Kind, changeType: boolean, sessionOnly: boolean) => ContainerSaveError | void;
}) {
  const [type, setType] = useState(selection.type);
  const [changeType, setChangeType] = useState(!!selection.changeType);
  const [query, setQuery] = useState('');
  const [family, setFamily] = useState('');
  const [chosen, setChosen] = useState<Kind | null>(selection.from);
  const [error, setError] = useState<ContainerSaveError | null>(null);
  const [category, setCategory] = useState(selection.from ? catalog[selection.from].group : '');
  const body = useRef<HTMLDivElement>(null);
  const match = textSearch(query, { words: true, ignoreAccents: true });
  const options = kinds.filter(
    (id) =>
      containerType(id) === type &&
      (!family || chartFamily(id) === family) &&
      match(
        [
          catalog[id].title,
          catalog[id].group,
          cardVisualType(id),
          containerTypes[type].label,
          type === 'chart' ? chartFamily(id) : '',
        ].join(' '),
      ),
  );
  const categories = groups
    .map((group) => ({
      group,
      cards: options.filter((id) => catalog[id].group === group),
    }))
    .filter(({ cards }) => cards.length);
  const active = categories.find(({ group }) => group === category) || categories[0];
  const next = chosen && containerType(chosen) === type ? chosen : null;
  let preview = next ? defaultTile(next) : null,
    previewError = '';
  try {
    if (next && selection.from)
      preview = replaceContainer(tiles, selection.from, next, changeType).find(
        (t) => t.id === next,
      )!;
  } catch (e) {
    previewError = (e as Error).message;
  }
  const previous = tiles.find((t) => t.id === selection.from);
  const grew =
    preview &&
    previous &&
    (preview.w !== previous.w || preview.h !== previous.h || preview.x !== previous.x);
  const transfer = next && selection.from ? transferFilters(selection.from, next, filter) : null;
  const scopeLabel = (id: Kind) =>
    isHistorical(id)
      ? 'Período seleccionado'
      : catalog[id].time === 'horizon' || catalog[id].source === 'projection'
        ? 'Horizonte futuro'
        : 'Estado al corte';
  const scopes = new Set(active?.cards.map(scopeLabel));
  const sharedScope = scopes.size === 1 ? [...scopes][0] : null;
  const TypeIcon = containerIcons[type];
  function selectCategory(value: string) {
    setCategory(value);
    body.current?.scrollTo({ top: 0 });
  }
  function apply(sessionOnly = false) {
    if (!next || previewError) return;
    setError(onApply(next, changeType, sessionOnly) || null);
  }
  return (
    <Modal
      open
      title={
        !selection.from
          ? 'Añadir contenedor'
          : changeType
            ? 'Cambiar tipo de contenedor'
            : 'Cambiar contenido'
      }
      description={
        selection.from ? 'Actual: ' + catalog[selection.from].title : 'Elige el tipo y su contenido'
      }
      onClose={onClose}
      closeOnOutside
      wide
      className="analysis-container-picker"
    >
      <div className="container-picker-toolbar">
        {!selection.from || changeType ? (
          <div className="container-type-options" role="group" aria-label="Tipo de contenedor">
            {(Object.keys(containerTypes) as ContainerType[]).map((value) => {
              const Icon = containerIcons[value];
              return (
                <button
                  key={value}
                  type="button"
                  aria-pressed={type === value}
                  onClick={() => {
                    setType(value);
                    setFamily('');
                    setError(null);
                    setChosen(null);
                  }}
                >
                  <Icon size={20} aria-hidden="true" />
                  <strong>{containerTypes[value].label}</strong>
                  <small>{containerTypes[value].description}</small>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="container-picker-type">
            <span className="container-type-pill">
              <TypeIcon size={18} aria-hidden="true" />
              {containerTypes[type].label}
            </span>
            <button className="text-button" onClick={() => setChangeType(true)}>
              <ArrowRightLeft size={15} /> Cambiar tipo
            </button>
          </div>
        )}
        <div className="container-picker-filters">
          <label>
            Buscar contenido
            <span className="container-picker-search">
              <Search size={18} aria-hidden="true" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                title={searchHint}
                placeholder="Buscar contenido…"
                autoFocus
              />
            </span>
          </label>
          {type === 'chart' && (
            <label>
              Tipo de gráfico
              <select value={family} onChange={(e) => setFamily(e.target.value)}>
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
      <div className="container-picker-body" ref={body}>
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
        <section
          className="container-picker-results"
          id="container-picker-results"
          role="region"
          aria-label="Contenidos disponibles"
          tabIndex={0}
        >
          {!options.length && <p>Sin coincidencias para esta búsqueda.</p>}
          {active && (
            <>
              <div className="container-picker-category-heading">
                <h3>{active.group}</h3>
                <small>
                  {sharedScope || 'Contexto indicado en cada contenido'}
                  {query && ` · ${options.length} coincidencias en ${categories.length} categorías`}
                </small>
              </div>
              <div className="container-picker-options">
                {active.cards.map((id) => {
                  const present = id !== selection.from && tiles.some((t) => t.id === id);
                  return (
                    <button
                      type="button"
                      key={id}
                      aria-pressed={next === id}
                      disabled={present}
                      onClick={() => {
                        setChosen(id);
                        setCategory(catalog[id].group);
                        setError(null);
                      }}
                      className="container-content-option"
                    >
                      <span className="container-option-title">
                        <strong>{catalog[id].title}</strong>
                        {id === selection.from && (
                          <small className="container-option-badge">Actual</small>
                        )}
                        {next === id && <Check size={18} aria-hidden="true" />}
                      </span>
                      {(present || !sharedScope || type === 'chart' || unavailableDomain(id)) && (
                        <small>
                          {[
                            type === 'chart' ? cardVisualType(id) : '',
                            !sharedScope ? scopeLabel(id) : '',
                            present ? 'Ya visible' : '',
                            unavailableDomain(id) ? 'Requiere datos no publicados' : '',
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                        </small>
                      )}
                    </button>
                  );
                })}
              </div>
            </>
          )}
        </section>
      </div>
      <div className="container-picker-footer">
        <div className="container-picker-review" aria-live="polite">
          <strong>{next ? 'Seleccionado: ' + catalog[next].title : 'Elige un contenido'}</strong>
          <small>
            <Check size={15} aria-hidden="true" />
            La publicación y los filtros globales se mantienen.
          </small>
          {transfer && (
            <details className="container-picker-filter-details">
              <summary>Detalles de filtros</summary>
              {transfer && (
                <small>
                  {transfer.kept.length
                    ? 'Se conservan: ' + transfer.kept.join(', ') + '.'
                    : 'Sin filtros locales compatibles.'}
                </small>
              )}
              {selection.from && next !== selection.from && (
                <small>La página del contenido nuevo comienza al inicio.</small>
              )}
            </details>
          )}
          {!!transfer?.removed.length && (
            <p>No se aplican al contenido nuevo: {transfer.removed.join(', ')}.</p>
          )}
          {grew && (
            <p>
              Requiere {preview!.w} × {preview!.h} celdas. Se ampliará el espacio y solo se
              desplazarán los contenedores que coincidan.
            </p>
          )}
          {previewError && <p role="alert">{previewError}</p>}
          {error && <p role="alert">{error.message}</p>}
        </div>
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
            disabled={!next || !!previewError || next === selection.from}
            onClick={() => apply()}
          >
            {selection.from ? 'Aplicar contenido' : 'Añadir contenedor'}
          </button>
        </div>
      </div>
    </Modal>
  );
}
