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
  CircleDollarSign,
  Grip,
  Layers3,
  MoveDiagonal2,
  Plus,
  Repeat2,
  ArrowRightLeft,
  X,
} from 'lucide-react';
import {
  change,
  compact,
  minimum,
  reorder,
  titles,
  type Kind,
  type Tile,
} from './analysisDashboardLayout';
import './styles/analysis-dashboard-grid.css';
import { catalog } from './analysisCardCatalog';
import { containerType, containerTypes } from './analysisContainers';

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
  base: Tile[];
  tile: Tile;
  startX: number;
  startY: number;
  grabX: number;
  grabY: number;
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

function useTileBody() {
  const body = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState(0);
  const [born, setBorn] = useState(true);
  useEffect(() => {
    const timer = setTimeout(() => setBorn(false), 320);
    return () => clearTimeout(timer);
  }, []);
  useEffect(() => {
    const node = body.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) =>
      setHeight(Math.floor(entry.contentRect.height)),
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return { body, height, born };
}

const springFields = ['x', 'y', 'w', 'h'] as const;
const stationary = (): Rect => ({ x: 0, y: 0, w: 0, h: 0 });
const emptyRect: Partial<Rect> = {};

function paintTile(element: HTMLDivElement, value: Rect) {
  element.style.transform = `translate3d(${value.x.toFixed(2)}px,${value.y.toFixed(2)}px,0)`;
  element.style.width = value.w.toFixed(2) + 'px';
  element.style.height = value.h.toFixed(2) + 'px';
}

function advanceSpring(geometry: Rect, target: Rect, velocity: Rect, step: number) {
  let moving = false;
  for (const key of springFields) {
    const distance = target[key] - geometry[key];
    velocity[key] += (distance * 280 - velocity[key] * 26) * step;
    geometry[key] += velocity[key] * step;
    if (Math.abs(distance) > 0.15 || Math.abs(velocity[key]) > 0.4) moving = true;
  }
  return moving;
}

function animateTile(
  element: HTMLDivElement,
  target: Rect,
  geometry: Rect,
  velocity: Rect,
  settled: (target: Rect) => void,
) {
  let frame = 0;
  let previous = performance.now();
  paintTile(element, geometry);
  function tick(now: number) {
    const dt = Math.min(0.032, Math.max(0.008, (now - previous) / 1000));
    previous = now;
    const moving = advanceSpring(geometry, target, velocity, dt);
    if (moving) {
      paintTile(element, geometry);
      frame = requestAnimationFrame(tick);
    } else {
      settled({ ...target });
      paintTile(element, target);
    }
  }
  frame = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(frame);
}

function useSpringRect(
  root: React.RefObject<HTMLDivElement | null>,
  rect: Rect | null,
  immediate: boolean,
  reduced: boolean,
) {
  const current = useRef<Rect | null>(null);
  const velocity = useRef(stationary());
  const { x, y, w, h } = rect ?? emptyRect;
  useLayoutEffect(() => {
    const element = root.current;
    if (!element || !rect) {
      current.current = null;
      return;
    }
    const target = { ...rect };
    if (!current.current || immediate || reduced) {
      current.current = target;
      velocity.current = stationary();
      paintTile(element, target);
      return;
    }
    return animateTile(element, target, current.current, velocity.current, (next) => {
      current.current = next;
    });
  }, [root, x, y, w, h, immediate, reduced]);
}

function springCardClass(born: boolean, positioned: boolean, active: boolean, leaving: boolean) {
  return (
    'dashboard-card-shell' +
    (born ? ' is-new' : '') +
    (positioned ? ' positioned' : '') +
    (active ? ' is-moving' : '') +
    (leaving ? ' is-leaving' : '')
  );
}

function springCardStyle(tile: Tile, rect: Rect | null): React.CSSProperties {
  if (rect)
    return { transform: `translate3d(${rect.x}px,${rect.y}px,0)`, width: rect.w, height: rect.h };
  const spec = catalog[tile.id];
  const historical = spec.domain === 'historical_demand' && spec.visual === 'indicator';
  const minHeight = historical
    ? Math.max(160, tile.h * 56 - 16)
    : tile.id === 'evolution'
      ? 272
      : tile.h * 72 - 16;
  return {
    minHeight,
    height: historical
      ? minHeight
      : spec.source === 'extended'
        ? Math.max(320, tile.h * 72 - 16)
        : undefined,
    gridColumn: tile.w >= 10 ? '1/-1' : undefined,
  };
}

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
  const root = useRef<HTMLDivElement>(null);
  const { body, height, born } = useTileBody();
  useSpringRect(root, rect, immediate, reduced);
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
      className={springCardClass(born, Boolean(rect), active, leaving)}
      inert={leaving || undefined}
      style={springCardStyle(tile, rect)}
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

type GridSize = { outer: number; canvas: number };
type GridPointer = Pointer<HTMLElement>;
type GridKey = Pick<React.KeyboardEvent, 'key' | 'preventDefault'>;
type GridAnnounce = (message: string) => void;
const gridStep = (canvas: number) => (canvas + 16) / 12;

function useGridViewport(editing: boolean) {
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ outer: 1000, canvas: 1000 });
  const previousWidth = useRef(size.canvas);
  const widthChanged = previousWidth.current !== size.canvas;
  useLayoutEffect(() => {
    previousWidth.current = size.canvas;
  }, [size.canvas]);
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
  return { root, canvas, size, widthChanged };
}

function useGridReducedMotion() {
  const [reduced, setReduced] = useState(
    () => matchMedia('(prefers-reduced-motion: reduce)').matches,
  );
  useEffect(() => {
    const media = matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduced(media.matches);
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  return reduced;
}

function leavingTiles(previous: Tile[], next: Tile[]) {
  const currentIds = new Set(next.map((tile) => tile.id));
  const previousIds = new Set(previous.map((tile) => tile.id));
  const position = (tile: Tile) => `${tile.x}:${tile.y}`;
  const replacements = new Set(next.filter((tile) => !previousIds.has(tile.id)).map(position));
  return previous.filter((tile) => !currentIds.has(tile.id) && !replacements.has(position(tile)));
}

function useLeavingTiles(tiles: Tile[], reduced: boolean) {
  const last = useRef(tiles);
  const [leaving, setLeaving] = useState<Tile[]>([]);
  useLayoutEffect(() => {
    const removed = leavingTiles(last.current, tiles);
    last.current = tiles;
    if (removed.length) setLeaving(removed);
    const timer = setTimeout(() => setLeaving([]), reduced ? 0 : 300);
    return () => clearTimeout(timer);
  }, [tiles, reduced]);
  return leaving;
}

type GestureRefs = {
  active: React.RefObject<Gesture | null>;
  frame: React.RefObject<number>;
  setGesture: (gesture: Gesture | null) => void;
};

function clearGridGesture({ active, frame, setGesture }: GestureRefs) {
  cancelAnimationFrame(frame.current);
  active.current = null;
  setGesture(null);
}

function useGestureState(editing: boolean, announce: GridAnnounce) {
  const [gesture, setGesture] = useState<Gesture | null>(null);
  const active = useRef<Gesture | null>(null);
  const frame = useRef(0);
  useEffect(() => () => cancelAnimationFrame(frame.current), []);
  useEffect(() => {
    if (!editing && active.current) clearGridGesture({ active, frame, setGesture });
  }, [editing]);
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !active.current) return;
      event.preventDefault();
      clearGridGesture({ active, frame, setGesture });
      announce('Movimiento cancelado');
    };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [announce]);
  return { gesture, active, frame, setGesture };
}

type GridGestureContext = GestureRefs & {
  editing: boolean;
  positioned: boolean;
  tiles: Tile[];
  canvas: React.RefObject<HTMLDivElement | null>;
  width: number;
  onChange: (tiles: Tile[]) => void;
  announce: GridAnnounce;
};

function newGridGesture(
  event: GridPointer,
  tile: Tile,
  bounds: DOMRect,
  width: number,
  base: Tile[],
  resize: boolean,
): Gesture {
  const geometry = rectOf(tile, width);
  return {
    pointerId: event.pointerId,
    id: tile.id,
    resize,
    base,
    tile,
    startX: event.clientX,
    startY: event.clientY,
    grabX: event.clientX - bounds.left - geometry.x,
    grabY: event.clientY - bounds.top - geometry.y,
    moved: false,
    inside: true,
    preview: base,
    floating: geometry,
  };
}

function startGridGesture(
  context: GridGestureContext,
  event: GridPointer,
  tile: Tile,
  resize = false,
) {
  const { active, editing, positioned, canvas, width, tiles, setGesture } = context;
  if (!editing || !positioned || event.button !== 0 || active.current || !canvas.current) return;
  event.preventDefault();
  event.currentTarget.setPointerCapture(event.pointerId);
  const base = structuredClone(tiles);
  const gesture = newGridGesture(
    event,
    tile,
    canvas.current.getBoundingClientRect(),
    width,
    base,
    resize,
  );
  active.current = gesture;
  setGesture({ ...gesture });
}

function pointerInside(bounds: DOMRect, x: number, y: number) {
  return x >= bounds.left && x <= bounds.right && y >= bounds.top && y <= bounds.bottom;
}

function resizeGestureTile(gesture: Gesture, width: number, x: number, y: number, old: Rect) {
  const min = minimum(gesture.id);
  return {
    ...old,
    w: Math.max(min[0] * gridStep(width) - 16, Math.min(width - old.x, old.w + x - gesture.startX)),
    h: Math.max(min[1] * 72 - 16, Math.min(704, old.h + y - gesture.startY)),
  };
}

function floatingTile(gesture: Gesture, bounds: DOMRect, width: number, x: number, y: number) {
  const old = rectOf(gesture.tile, width);
  if (gesture.resize) return resizeGestureTile(gesture, width, x, y, old);
  return { ...old, x: x - bounds.left - gesture.grabX, y: y - bounds.top - gesture.grabY };
}

function projectGridGesture(gesture: Gesture, width: number) {
  const { base, id, floating, resize } = gesture;
  if (!gesture.inside) return base;
  const step = gridStep(width);
  const patch = resize
    ? { w: Math.round((floating.w + 16) / step), h: Math.round((floating.h + 16) / 72) }
    : { x: Math.round(floating.x / step), y: Math.round(floating.y / 72) };
  return change(base, id, patch);
}

function autoScrollGrid(y: number) {
  if (y > innerHeight - 45) window.scrollBy(0, 14);
  else if (y < 60) window.scrollBy(0, -14);
}

function gestureForPointer({ active }: GestureRefs, pointerId: number) {
  const gesture = active.current;
  return gesture?.pointerId === pointerId ? gesture : null;
}

function moveGridGesture(context: GridGestureContext, event: GridPointer) {
  const { canvas, width, frame, setGesture } = context;
  const gesture = gestureForPointer(context, event.pointerId);
  if (!gesture || !canvas.current) return;
  const bounds = canvas.current.getBoundingClientRect();
  const { clientX: x, clientY: y } = event;
  gesture.moved ||= Math.hypot(x - gesture.startX, y - gesture.startY) > 4;
  gesture.inside = pointerInside(bounds, x, y);
  gesture.floating = floatingTile(gesture, bounds, width, x, y);
  gesture.preview = projectGridGesture(gesture, width);
  cancelAnimationFrame(frame.current);
  frame.current = requestAnimationFrame(() => setGesture({ ...gesture }));
  autoScrollGrid(y);
}

function finishGridGesture(context: GridGestureContext, event: GridPointer) {
  const gesture = gestureForPointer(context, event.pointerId);
  if (!gesture) return;
  moveGridGesture(context, event);
  clearGridGesture(context);
  if (event.type !== 'pointercancel' && gesture.inside && gesture.moved) {
    context.onChange(compact(gesture.preview));
    context.announce(
      titles[gesture.id] + (gesture.resize ? ' redimensionada' : ' colocada en la parrilla'),
    );
    return;
  }
  context.announce('Gesto cancelado; se conserva la distribución anterior');
}

function loseGridGesture(context: GridGestureContext, event: GridPointer) {
  if (!gestureForPointer(context, event.pointerId)) return;
  clearGridGesture(context);
  context.announce('Movimiento cancelado');
}

function cancelGridGesture(context: GridGestureContext, event: React.KeyboardEvent) {
  if (event.key !== 'Escape' || !context.active.current) return;
  event.stopPropagation();
  event.preventDefault();
  clearGridGesture(context);
  context.announce('Movimiento cancelado');
}

const gridArrows: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

function removeGridTile(context: GridGestureContext, id: Kind) {
  context.onChange(compact(context.tiles.filter((tile) => tile.id !== id)));
  context.announce(titles[id] + ' quitada');
}

function applyGridKey(context: GridGestureContext, event: GridKey, tile: Tile, resize = false) {
  if (event.key === 'Delete') {
    event.preventDefault();
    removeGridTile(context, tile.id);
    return;
  }
  const delta = gridArrows[event.key];
  if (!delta) return;
  const [x, y] = delta;
  event.preventDefault();
  const next = context.positioned
    ? change(
        context.tiles,
        tile.id,
        resize ? { w: tile.w + x, h: tile.h + y } : { x: tile.x + x, y: tile.y + y },
      )
    : reorder(context.tiles, tile.id, y || x);
  context.onChange(next);
  const item = next.find((item) => item.id === tile.id)!;
  context.announce(
    `${titles[tile.id]}: columna ${item.x + 1}, fila ${item.y + 1}, tamaño ${item.w} por ${item.h}`,
  );
}

type CardCallbacks = {
  controls: (tile: Tile) => ReactNode;
  content: (tile: Tile, height: number) => ReactNode;
  onReplaceContainer: (id: Kind) => void;
};

function tileMovement(tile: Tile, gesture: Gesture | null) {
  if (gesture?.id !== tile.id || !gesture.moved) return { active: false, floating: null };
  return { active: true, floating: gesture.inside ? gesture.floating : null };
}

function WorkspaceTile({
  tile,
  context,
  gesture,
  leaving,
  widthChanged,
  reduced,
  controls,
  content,
  onReplaceContainer,
}: CardCallbacks & {
  tile: Tile;
  context: GridGestureContext;
  gesture: Gesture | null;
  leaving: boolean;
  widthChanged: boolean;
  reduced: boolean;
}) {
  const { active, floating } = tileMovement(tile, gesture);
  const rect = context.positioned ? floating || rectOf(tile, context.width) : null;
  return (
    <SpringCard
      tile={tile}
      rect={rect}
      immediate={widthChanged || Boolean(floating)}
      reduced={reduced}
      leaving={leaving}
      editing={context.editing}
      active={active}
      controls={controls}
      content={content}
      begin={(event, tile, resize) => startGridGesture(context, event, tile, resize)}
      keyboard={(event, tile, resize) => applyGridKey(context, event, tile, resize)}
      remove={(id) => removeGridTile(context, id)}
      replace={onReplaceContainer}
    />
  );
}

function GridSnap({ gesture, width }: { gesture: Gesture | null; width: number }) {
  if (!gesture?.inside) return null;
  const selected = gesture.preview.find((tile) => tile.id === gesture.id);
  if (!selected) return null;
  const { x: left, y: top, w, h } = rectOf(selected, width);
  return (
    <div
      className="dashboard-snap"
      data-snap={selected.id}
      style={{ left, top, width: w, height: h }}
    >
      <span>
        {selected.w} × {selected.h}
      </span>
    </div>
  );
}

function dashboardCanvasStyle(
  positioned: boolean,
  size: GridSize,
  rows: number,
): React.CSSProperties {
  if (positioned)
    return {
      height: rows * 72 - 16,
      '--dashboard-step': gridStep(size.canvas) + 'px',
    } as React.CSSProperties;
  return { gridTemplateColumns: size.outer >= 600 ? 'repeat(2,minmax(0,1fr))' : 'minmax(0,1fr)' };
}

function dashboardCanvasTiles(
  tiles: Tile[],
  gesture: Gesture | null,
  leaving: Tile[],
  editing: boolean,
) {
  const available = gesture?.preview || tiles;
  const ids = new Set(available.map((tile) => tile.id));
  const visible = [...available, ...leaving.filter((tile) => !ids.has(tile.id))];
  const rows =
    Math.max(editing ? 7 : 1, ...available.map((tile) => tile.y + tile.h)) + (editing ? 2 : 0);
  return { visible, ids, rows };
}

function DashboardCanvas({
  viewport,
  gesture,
  context,
  leaving,
  reduced,
  addButton,
  ...cards
}: CardCallbacks & {
  addButton: ReactNode;
  viewport: ReturnType<typeof useGridViewport>;
  gesture: Gesture | null;
  context: GridGestureContext;
  leaving: Tile[];
  reduced: boolean;
}) {
  const { positioned, editing } = context;
  const { size, canvas, widthChanged } = viewport;
  const { visible, ids, rows } = dashboardCanvasTiles(context.tiles, gesture, leaving, editing);
  const empty = !ids.size;
  return (
    <div
      ref={canvas}
      className={
        'dashboard-grid' +
        (positioned ? ' spatial' : ' flow') +
        (editing ? ' is-editing' : '') +
        (empty ? ' is-empty' : '')
      }
      style={empty ? undefined : dashboardCanvasStyle(positioned, size, rows)}
      aria-label={editing ? 'Parrilla de tarjetas' : 'Tarjetas de análisis'}
    >
      {positioned && <GridSnap gesture={gesture} width={size.canvas} />}
      {empty &&
        (editing ? (
          addButton
        ) : (
          <p className="dashboard-empty-grid">Aún no hay tarjetas en esta distribución.</p>
        ))}
      {(!editing || !empty) &&
        visible.map((tile) => (
          <WorkspaceTile
            key={tile.id}
            {...cards}
            tile={tile}
            context={context}
            gesture={gesture}
            leaving={!ids.has(tile.id)}
            widthChanged={widthChanged}
            reduced={reduced}
          />
        ))}
    </div>
  );
}

export function AnalysisDashboardGrid({
  tiles,
  editing,
  onChange,
  onAddContainer,
  ...cards
}: CardCallbacks & {
  tiles: Tile[];
  editing: boolean;
  onChange: (tiles: Tile[]) => void;
  onAddContainer: () => void;
}) {
  const viewport = useGridViewport(editing);
  const { size, root, canvas } = viewport;
  const [announcement, announce] = useState('');
  const gestureState = useGestureState(editing, announce);
  const reduced = useGridReducedMotion();
  const leaving = useLeavingTiles(tiles, reduced);
  const addButton = (
    <button
      type="button"
      className="button secondary dashboard-add-content"
      autoFocus={editing && tiles.length === 0}
      onClick={onAddContainer}
    >
      <Plus size={20} aria-hidden="true" />
      Añadir contenido
    </button>
  );
  const context = {
    ...gestureState,
    editing,
    positioned: size.outer >= (editing ? 600 : 960),
    tiles,
    canvas,
    width: size.canvas,
    onChange,
    announce,
  };
  return (
    <div
      ref={root}
      className="dashboard-workspace"
      onPointerMove={(event) => moveGridGesture(context, event)}
      onPointerUp={(event) => finishGridGesture(context, event)}
      onPointerCancel={(event) => finishGridGesture(context, event)}
      onLostPointerCapture={(event) => loseGridGesture(context, event)}
      onKeyDown={(event) => cancelGridGesture(context, event)}
    >
      {editing && tiles.length > 0 && <div className="dashboard-add-toolbar">{addButton}</div>}
      <DashboardCanvas
        {...cards}
        addButton={addButton}
        viewport={viewport}
        gesture={gestureState.gesture}
        context={context}
        leaving={leaving}
        reduced={reduced}
      />
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>
    </div>
  );
}
