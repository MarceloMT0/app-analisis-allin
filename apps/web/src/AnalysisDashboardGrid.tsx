import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
  type PointerEvent as Pointer,
} from 'react';
import {
  BarChart3,
  BusFront,
  ChartNoAxesCombined,
  ChevronRight,
  CircleDollarSign,
  Gauge,
  Grip,
  Layers3,
  MoveDiagonal2,
  Plus,
  Repeat2,
  Table2,
  CalendarDays,
  ArrowRightLeft,
  X,
} from 'lucide-react';
import { createPortal } from 'react-dom';
import {
  change,
  compact,
  defaultTile,
  kinds,
  minimum,
  reorder,
  titles,
  type Kind,
  type Tile,
} from './analysisDashboardLayout';
import './styles/analysis-dashboard-grid.css';
import {
  catalog,
  groups,
  cardVisualType,
  visualTypes,
  unavailableDomain,
} from './analysisCardCatalog';
import { textSearch, searchHint } from './textSearch';
import { containerType, containerTypes, type ContainerType } from './analysisContainers';

const icons = {
  outputs: BarChart3,
  cost: CircleDollarSign,
  repeated: Repeat2,
  evolution: ChartNoAxesCombined,
  components: Layers3,
  vehicles: BusFront,
};
type Rect = { x: number; y: number; w: number; h: number };
type Gesture = {
  pointerId: number;
  id: Kind;
  resize: boolean;
  palette: boolean;
  base: Tile[];
  tile: Tile;
  startX: number;
  startY: number;
  grabX: number;
  grabY: number;
  pointerX: number;
  pointerY: number;
  moved: boolean;
  inside: boolean;
  preview: Tile[];
  floating: Rect;
};
const rectOf = (tile: Tile, width: number): Rect => ({
  x: (tile.x * (width + 16)) / 12,
  y: tile.y * 72,
  w: (tile.w * (width + 16)) / 12 - 16,
  h: tile.h * 72 - 16,
});

/** Spring geometry adapted from Parrilla/Moxen; React owns every card. See Moxen-LICENSE.txt. */
function SpringCard({
  tile,
  rect,
  immediate,
  reduced,
  leaving,
  editing,
  active,
  controls,
  content,
  begin,
  keyboard,
  remove,
  replace,
}: {
  tile: Tile;
  rect: Rect | null;
  immediate: boolean;
  reduced: boolean;
  leaving: boolean;
  editing: boolean;
  active: boolean;
  controls: (tile: Tile) => ReactNode;
  content: (tile: Tile, height: number) => ReactNode;
  begin: (event: Pointer<HTMLElement>, tile: Tile, resize?: boolean) => void;
  keyboard: (
    event: Pick<React.KeyboardEvent, 'key' | 'preventDefault'>,
    tile: Tile,
    resize?: boolean,
  ) => void;
  remove: (id: Kind) => void;
  replace: (id: Kind) => void;
}) {
  const root = useRef<HTMLDivElement>(null),
    body = useRef<HTMLDivElement>(null);
  const current = useRef<Rect | null>(null),
    velocity = useRef({ x: 0, y: 0, w: 0, h: 0 });
  const [height, setHeight] = useState(0);
  const [born, setBorn] = useState(true);
  useEffect(() => {
    const timer = setTimeout(() => setBorn(false), 320);
    return () => clearTimeout(timer);
  }, []);
  useEffect(() => {
    if (!body.current) return;
    const observer = new ResizeObserver(([entry]) =>
      setHeight(Math.floor(entry.contentRect.height)),
    );
    observer.observe(body.current);
    return () => observer.disconnect();
  }, []);
  useLayoutEffect(() => {
    const el = root.current;
    if (!el || !rect) {
      current.current = null;
      return;
    }
    const target = { ...rect };
    let frame = 0,
      previous = performance.now();
    function paint(value: Rect) {
      if (!el) return;
      el.style.transform = `translate3d(${value.x.toFixed(2)}px,${value.y.toFixed(2)}px,0)`;
      el.style.width = value.w.toFixed(2) + 'px';
      el.style.height = value.h.toFixed(2) + 'px';
    }
    if (!current.current || immediate || reduced) {
      current.current = target;
      velocity.current = { x: 0, y: 0, w: 0, h: 0 };
      paint(target);
      return;
    }
    paint(current.current);
    function tick(now: number) {
      const dt = Math.min(0.032, Math.max(0.008, (now - previous) / 1000));
      previous = now;
      let moving = false;
      for (const key of ['x', 'y', 'w', 'h'] as const) {
        const distance = target[key] - current.current![key];
        velocity.current[key] += (distance * 280 - velocity.current[key] * 26) * dt;
        current.current![key] += velocity.current[key] * dt;
        if (Math.abs(distance) > 0.15 || Math.abs(velocity.current[key]) > 0.4) moving = true;
      }
      if (!moving) current.current = { ...target };
      paint(current.current!);
      if (moving) frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [rect?.x, rect?.y, rect?.w, rect?.h, immediate, reduced]);
  const Icon = icons[tile.id as keyof typeof icons] || Layers3;
  return (
    <div
      ref={root}
      data-widget={tile.id}
      data-container-type={containerType(tile.id)}
      data-x={tile.x}
      data-y={tile.y}
      data-w={tile.w}
      data-h={tile.h}
      className={
        'dashboard-card-shell' +
        (born ? ' is-new' : '') +
        (rect ? ' positioned' : '') +
        (active ? ' is-moving' : '') +
        (leaving ? ' is-leaving' : '')
      }
      inert={leaving || undefined}
      style={
        rect
          ? { transform: `translate3d(${rect.x}px,${rect.y}px,0)`, width: rect.w, height: rect.h }
          : {
              minHeight:
                catalog[tile.id].domain === 'historical_demand' &&
                catalog[tile.id].visual === 'indicator'
                  ? Math.max(160, tile.h * 56 - 16)
                  : tile.id === 'evolution'
                    ? 272
                    : tile.h * 72 - 16,
              height:
                catalog[tile.id].domain === 'historical_demand' &&
                catalog[tile.id].visual === 'indicator'
                  ? Math.max(160, tile.h * 56 - 16)
                  : catalog[tile.id].source === 'extended'
                    ? Math.max(320, tile.h * 72 - 16)
                    : undefined,
              gridColumn: tile.w >= 10 ? '1/-1' : undefined,
            }
      }
    >
      <article className={'dashboard-tile' + (editing ? ' editable' : '')}>
        <header
          onPointerDown={(event) => {
            if (!(event.target as HTMLElement).closest('button,input,a,select')) begin(event, tile);
          }}
        >
          <div
            className="dashboard-card-heading"
            title={containerTypes[containerType(tile.id)].singular}
          >
            <span className="dashboard-card-symbol">
              <Icon size={17} />
            </span>
            <h2>{titles[tile.id]}</h2>
          </div>
          {controls(tile)}
          {editing && (
            <div className="dashboard-card-edit-actions">
              <button
                className="icon-button dashboard-container-choice"
                aria-label={'Cambiar contenido de ' + titles[tile.id]}
                title={'Cambiar contenido · ' + containerTypes[containerType(tile.id)].singular}
                onClick={() => replace(tile.id)}
              >
                <ArrowRightLeft size={16} />
              </button>
              <button
                className="dashboard-grip icon-button"
                aria-label={'Mover ' + titles[tile.id]}
                title="Arrastra la cabecera o usa las flechas"
                onPointerDown={(event) => {
                  event.stopPropagation();
                  begin(event, tile);
                }}
                onKeyDown={(event) => keyboard(event, tile)}
              >
                <Grip size={18} />
              </button>
              <button
                className="icon-button dashboard-remove"
                aria-label={'Quitar ' + titles[tile.id]}
                onClick={() => remove(tile.id)}
              >
                <X size={17} />
              </button>
            </div>
          )}
        </header>
        <div className="dashboard-tile-body" ref={body}>
          {leaving ? null : content(tile, height)}
        </div>
        {editing &&
          (rect ? (
            <button
              className="dashboard-resize"
              aria-label={'Cambiar tamaño de ' + titles[tile.id]}
              title="Arrastra esta esquina para cambiar el tamaño"
              onPointerDown={(event) => begin(event, tile, true)}
              onKeyDown={(event) => keyboard(event, tile, true)}
            >
              <MoveDiagonal2 size={20} />
            </button>
          ) : (
            <footer>
              <button
                onClick={(event) =>
                  keyboard({ key: 'ArrowUp', preventDefault: () => event.preventDefault() }, tile)
                }
              >
                Subir
              </button>
              <button
                onClick={(event) =>
                  keyboard({ key: 'ArrowDown', preventDefault: () => event.preventDefault() }, tile)
                }
              >
                Bajar
              </button>
            </footer>
          ))}
      </article>
    </div>
  );
}

export function AnalysisDashboardGrid({
  tiles,
  editing,
  onChange,
  controls,
  content,
  onAddContainer,
  onReplaceContainer,
}: {
  tiles: Tile[];
  editing: boolean;
  onChange: (tiles: Tile[]) => void;
  controls: (tile: Tile) => ReactNode;
  content: (tile: Tile, height: number) => ReactNode;
  onAddContainer: (type: ContainerType) => void;
  onReplaceContainer: (id: Kind) => void;
}) {
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});
  const [paletteSearch, setPaletteSearch] = useState('');
  const root = useRef<HTMLDivElement>(null),
    canvas = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ outer: 1000, canvas: 1000 });
  const [reduced, setReduced] = useState(
    () => matchMedia('(prefers-reduced-motion: reduce)').matches,
  );
  const [gesture, setGesture] = useState<Gesture | null>(null),
    active = useRef<Gesture | null>(null);
  const [announcement, announce] = useState(''),
    [leaving, setLeaving] = useState<Tile[]>([]);
  const last = useRef(tiles),
    frame = useRef(0),
    clickBlocked = useRef(false);
  const previousWidth = useRef(size.canvas);
  const widthChanged = previousWidth.current !== size.canvas;
  useLayoutEffect(() => {
    previousWidth.current = size.canvas;
  }, [size.canvas]);
  useEffect(() => {
    const media = matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduced(media.matches);
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  useLayoutEffect(() => {
    const measure = () =>
      setSize((previous) => {
        const next = {
          outer: root.current?.clientWidth || 0,
          canvas: canvas.current?.clientWidth || 0,
        };
        return previous.outer === next.outer && previous.canvas === next.canvas ? previous : next;
      });
    const observer = new ResizeObserver(measure);
    if (root.current) observer.observe(root.current);
    if (canvas.current) observer.observe(canvas.current);
    measure();
    return () => observer.disconnect();
  }, [editing]);
  useLayoutEffect(() => {
    const removed = last.current.filter(
      (old) =>
        !tiles.some((tile) => tile.id === old.id) &&
        !tiles.some(
          (tile) =>
            tile.x === old.x &&
            tile.y === old.y &&
            !last.current.some((previous) => previous.id === tile.id),
        ),
    );
    last.current = tiles;
    if (removed.length) setLeaving(removed);
    const timer = setTimeout(() => setLeaving([]), reduced ? 0 : 300);
    return () => clearTimeout(timer);
  }, [tiles, reduced]);
  useEffect(() => () => cancelAnimationFrame(frame.current), []);
  useEffect(() => {
    if (!editing && active.current) {
      cancelAnimationFrame(frame.current);
      active.current = null;
      setGesture(null);
    }
  }, [editing]);
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !active.current) return;
      event.preventDefault();
      cancelAnimationFrame(frame.current);
      clickBlocked.current = active.current.palette;
      active.current = null;
      setGesture(null);
      announce('Movimiento cancelado');
    };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, []);
  // Editing stays usable on laptop-sized content areas. Phone layouts retain explicit ordering controls.
  const positioned = editing ? size.outer >= 600 : size.outer >= 960;
  const available = gesture?.preview || tiles;
  const renderTiles = [
    ...available,
    ...leaving.filter((old) => !available.some((tile) => tile.id === old.id)),
  ];
  const rows =
    Math.max(editing ? 7 : 1, ...available.map((tile) => tile.y + tile.h)) + (editing ? 2 : 0);
  function remove(id: Kind) {
    onChange(compact(tiles.filter((tile) => tile.id !== id)));
    announce(titles[id] + ' quitada');
  }
  function add(id: Kind) {
    if (tiles.some((tile) => tile.id === id)) return;
    const tile = defaultTile(id);
    onChange(
      compact([
        ...tiles,
        { ...tile, x: 0, y: Math.max(0, ...tiles.map((tile) => tile.y + tile.h)) },
      ]),
    );
    announce(titles[id] + ' añadida');
  }
  function start(event: Pointer<HTMLElement>, tile: Tile, resize = false, palette = false) {
    if (!editing || !positioned || event.button !== 0 || active.current) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    const bounds = canvas.current!.getBoundingClientRect(),
      geometry = rectOf(tile, size.canvas);
    const base = structuredClone(tiles),
      isNew = !base.some((item) => item.id === tile.id);
    const g: Gesture = {
      pointerId: event.pointerId,
      id: tile.id,
      resize,
      palette,
      base,
      tile: { ...tile },
      startX: event.clientX,
      startY: event.clientY,
      grabX: palette ? geometry.w / 2 : event.clientX - bounds.left - geometry.x,
      grabY: palette ? 24 : event.clientY - bounds.top - geometry.y,
      pointerX: event.clientX,
      pointerY: event.clientY,
      moved: false,
      inside: !palette,
      preview: base,
      floating: geometry,
    };
    active.current = g;
    setGesture({ ...g });
    if (palette && isNew)
      announce('Arrastra ' + titles[tile.id] + ' y suelta dentro de la parrilla');
  }
  function move(event: Pointer<HTMLElement>) {
    const g = active.current;
    if (!g || event.pointerId !== g.pointerId) return;
    const bounds = canvas.current!.getBoundingClientRect();
    g.pointerX = event.clientX;
    g.pointerY = event.clientY;
    g.moved ||= Math.hypot(event.clientX - g.startX, event.clientY - g.startY) > 4;
    g.inside =
      event.clientX >= bounds.left &&
      event.clientX <= bounds.right &&
      event.clientY >= bounds.top &&
      event.clientY <= bounds.bottom;
    const step = (size.canvas + 16) / 12,
      old = rectOf(g.tile, size.canvas);
    const raw = g.resize
      ? { ...old, w: old.w + event.clientX - g.startX, h: old.h + event.clientY - g.startY }
      : {
          ...old,
          x: event.clientX - bounds.left - g.grabX,
          y: event.clientY - bounds.top - g.grabY,
        };
    const min = minimum(g.id);
    if (g.resize) {
      raw.w = Math.max(min[0] * step - 16, Math.min(size.canvas - old.x, raw.w));
      raw.h = Math.max(min[1] * 72 - 16, Math.min(704, raw.h));
    }
    g.floating = raw;
    const base = g.base.some((tile) => tile.id === g.id) ? g.base : [...g.base, g.tile];
    g.preview = g.inside
      ? change(
          base,
          g.id,
          g.resize
            ? { w: Math.round((raw.w + 16) / step), h: Math.round((raw.h + 16) / 72) }
            : { x: Math.round(raw.x / step), y: Math.round(raw.y / 72) },
        )
      : g.base;
    cancelAnimationFrame(frame.current);
    frame.current = requestAnimationFrame(() => setGesture({ ...g }));
    if (event.clientY > innerHeight - 45) window.scrollBy(0, 14);
    else if (event.clientY < 60) window.scrollBy(0, -14);
  }
  function finish(event: Pointer<HTMLElement>) {
    const g = active.current;
    if (!g || event.pointerId !== g.pointerId) return;
    move(event);
    cancelAnimationFrame(frame.current);
    const accept = event.type !== 'pointercancel' && g.inside && g.moved;
    active.current = null;
    setGesture(null);
    clickBlocked.current = g.palette && g.moved && event.type === 'pointerup';
    if (accept) {
      onChange(compact(g.preview));
      announce(titles[g.id] + (g.resize ? ' redimensionada' : ' colocada en la parrilla'));
    } else announce('Gesto cancelado; se conserva la distribución anterior');
  }
  function keyboard(
    event: Pick<React.KeyboardEvent, 'key' | 'preventDefault'>,
    tile: Tile,
    resize = false,
  ) {
    if (event.key === 'Delete') {
      event.preventDefault();
      remove(tile.id);
      return;
    }
    const delta: Record<string, number[]> = {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    };
    const d = delta[event.key];
    if (!d) return;
    event.preventDefault();
    const next = positioned
      ? change(
          tiles,
          tile.id,
          resize ? { w: tile.w + d[0], h: tile.h + d[1] } : { x: tile.x + d[0], y: tile.y + d[1] },
        )
      : reorder(tiles, tile.id, d[1] || d[0]);
    onChange(next);
    const item = next.find((item) => item.id === tile.id)!;
    announce(
      `${titles[tile.id]}: columna ${item.x + 1}, fila ${item.y + 1}, tamaño ${item.w} por ${item.h}`,
    );
  }
  const selected = gesture?.inside ? gesture.preview.find((tile) => tile.id === gesture.id) : null;
  const ghost = gesture?.palette && !gesture.inside && gesture.moved;
  return (
    <div
      ref={root}
      className={
        'dashboard-workspace' +
        (editing ? ' customizing' : '') +
        (size.outer < 600 ? ' palette-small' : '') +
        (size.outer >= 1000 ? ' palette-aside' : '')
      }
      onPointerMove={move}
      onPointerUp={finish}
      onPointerCancel={finish}
      onLostPointerCapture={(event) => {
        if (!active.current || active.current.pointerId !== event.pointerId) return;
        cancelAnimationFrame(frame.current);
        active.current = null;
        setGesture(null);
        announce('Movimiento cancelado');
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && active.current) {
          event.stopPropagation();
          event.preventDefault();
          cancelAnimationFrame(frame.current);
          active.current = null;
          setGesture(null);
          clickBlocked.current = true;
          announce('Movimiento cancelado');
        }
      }}
    >
      <div
        ref={canvas}
        className={
          'dashboard-grid' + (positioned ? ' spatial' : ' flow') + (editing ? ' is-editing' : '')
        }
        style={
          positioned
            ? ({
                height: rows * 72 - 16,
                '--dashboard-step': (size.canvas + 16) / 12 + 'px',
              } as React.CSSProperties)
            : {
                gridTemplateColumns:
                  size.outer >= 600 ? 'repeat(2,minmax(0,1fr))' : 'minmax(0,1fr)',
              }
        }
        aria-label={editing ? 'Parrilla de tarjetas' : 'Tarjetas de análisis'}
      >
        {editing && positioned && (
          <div className="dashboard-canvas-label" aria-hidden="true">
            {positioned ? 'Arrastra aquí tus tarjetas' : 'Organiza tus tarjetas'}
          </div>
        )}
        {selected && positioned && (
          <div
            className="dashboard-snap"
            data-snap={selected.id}
            style={{
              left: rectOf(selected, size.canvas).x,
              top: rectOf(selected, size.canvas).y,
              width: rectOf(selected, size.canvas).w,
              height: rectOf(selected, size.canvas).h,
            }}
          >
            <span>
              {selected.w} × {selected.h}
            </span>
          </div>
        )}
        {!available.length && (
          <p className="dashboard-empty-grid">Elige una tarjeta o arrástrala desde la paleta.</p>
        )}
        {renderTiles.map((tile) => {
          const moving = gesture?.id === tile.id;
          return (
            <SpringCard
              key={tile.id}
              tile={tile}
              rect={
                positioned
                  ? moving && gesture.inside && gesture.moved
                    ? gesture.floating
                    : rectOf(tile, size.canvas)
                  : null
              }
              immediate={widthChanged || (!!moving && !!gesture?.inside && gesture.moved)}
              reduced={reduced}
              leaving={!available.some((item) => item.id === tile.id)}
              editing={editing}
              active={!!moving && gesture!.moved}
              controls={controls}
              content={content}
              begin={start}
              keyboard={keyboard}
              remove={remove}
              replace={onReplaceContainer}
            />
          );
        })}
      </div>
      {editing && (
        <aside className="dashboard-widget-palette" aria-label="Elegir tarjetas">
          <header>
            <strong>Tarjetas</strong>
            <span>
              {tiles.length} de {kinds.length}
            </span>
          </header>
          <p>Marca las que quieres mostrar. Arrástralas para ubicarlas.</p>
          <div
            className="dashboard-container-actions"
            role="group"
            aria-label="Añadir por tipo de contenedor"
          >
            {(Object.keys(containerTypes) as ContainerType[]).map((type) => {
              const Icon = {
                indicator: Gauge,
                chart: BarChart3,
                table: Table2,
                timeline: CalendarDays,
              }[type];
              return (
                <button
                  key={type}
                  className="button secondary"
                  aria-label={'Añadir contenedor: ' + containerTypes[type].label}
                  onClick={() => onAddContainer(type)}
                >
                  <Icon size={15} />
                  {containerTypes[type].singular}
                </button>
              );
            })}
          </div>
          <label className="dashboard-palette-search">
            Buscar tarjeta
            <input
              type="search"
              value={paletteSearch}
              onChange={(e) => setPaletteSearch(e.target.value)}
              title={searchHint}
              placeholder="Nombre, categoría o tipo…"
            />
          </label>
          {groups.map((group) => {
            const matches = kinds.filter(
              (id) =>
                catalog[id].group === group &&
                textSearch(paletteSearch, { words: true, ignoreAccents: true })(
                  titles[id] + ' ' + group + ' ' + cardVisualType(id),
                ),
            );
            if (!matches.length) return null;
            return (
              <details
                key={group}
                className="dashboard-palette-group"
                open={!!paletteSearch || !!openGroups[group]}
                onToggle={(event) => {
                  if (paletteSearch) return;
                  const value = event.currentTarget.open;
                  setOpenGroups((previous) =>
                    previous[group] === value ? previous : { ...previous, [group]: value },
                  );
                }}
              >
                <summary>
                  <ChevronRight size={16} aria-hidden="true" />
                  <span>{group}</span>
                  <small>{matches.length}</small>
                </summary>
                {(paletteSearch || openGroups[group]) &&
                  visualTypes.map((type) => {
                    const cards = matches.filter((id) => cardVisualType(id) === type);
                    if (!cards.length) return null;
                    const TypeIcon =
                      type === 'Indicadores'
                        ? Gauge
                        : type === 'Gráficos de barras'
                          ? BarChart3
                          : ChartNoAxesCombined;
                    return (
                      <details
                        key={type}
                        className="dashboard-palette-type"
                        role="group"
                        aria-label={type + ' de ' + group}
                        open
                      >
                        <summary>
                          <ChevronRight
                            className="dashboard-type-chevron"
                            size={14}
                            aria-hidden="true"
                          />
                          <TypeIcon size={15} aria-hidden="true" />
                          <span>{type}</span>
                          <small>{cards.length}</small>
                        </summary>
                        {cards.map((id) => {
                          const present = tiles.some((tile) => tile.id === id),
                            Icon = icons[id as keyof typeof icons] || Layers3;
                          return (
                            <div
                              key={id}
                              className={'dashboard-palette-item' + (present ? ' present' : '')}
                            >
                              <button
                                className="dashboard-palette-drag"
                                aria-label={(present ? 'Ubicar ' : 'Añadir ') + titles[id]}
                                onPointerDown={(event) =>
                                  start(
                                    event,
                                    tiles.find((tile) => tile.id === id) || defaultTile(id),
                                    false,
                                    true,
                                  )
                                }
                                onClick={() => {
                                  if (clickBlocked.current) {
                                    clickBlocked.current = false;
                                    return;
                                  }
                                  if (!present) add(id);
                                }}
                                title="Arrastra esta tarjeta a la parrilla"
                              >
                                <Icon size={21} />
                                <span>
                                  <strong>{titles[id]}</strong>
                                  <small>
                                    {unavailableDomain(id)
                                      ? 'Requiere datos no publicados'
                                      : catalog[id].time === 'horizon'
                                        ? 'Horizonte futuro'
                                        : catalog[id].time === 'cutoff'
                                          ? 'Estado al corte'
                                          : catalog[id].source === 'projection'
                                            ? 'Horizonte futuro'
                                            : ['preventive', 'parts', 'composition'].includes(
                                                  catalog[id].source,
                                                )
                                              ? 'Estado al corte'
                                              : 'Período seleccionado'}
                                  </small>
                                </span>
                                <Grip size={15} />
                              </button>
                              <label>
                                <input
                                  type="checkbox"
                                  checked={present}
                                  aria-label={'Mostrar ' + titles[id]}
                                  onChange={() => (present ? remove(id) : add(id))}
                                />
                                <span>{present ? 'Visible' : 'Añadir'}</span>
                              </label>
                            </div>
                          );
                        })}
                      </details>
                    );
                  })}
              </details>
            );
          })}
          <small className="dashboard-edit-hint">
            {positioned
              ? 'Arrastra desde la cabecera. Usa la esquina para cambiar el tamaño.'
              : 'Usa Subir y Bajar para ordenar.'}
          </small>
        </aside>
      )}
      {ghost &&
        createPortal(
          <div
            className="dashboard-palette-ghost"
            style={{ left: gesture.pointerX - 100, top: gesture.pointerY - 24 }}
          >
            <Plus size={20} />
            {titles[gesture.id]}
          </div>,
          document.body,
        )}
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>
    </div>
  );
}
