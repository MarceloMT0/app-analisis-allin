import { expect, test } from '@playwright/test';
import { createElement, isValidElement, type ComponentProps, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer, type ViteDevServer } from 'vite';

type WorkspaceTile = typeof import('../src/WorkspaceCodeTile').WorkspaceCodeTile;
type Tile = ComponentProps<WorkspaceTile>;
type Source = NonNullable<Tile['source']>;
type Row = NonNullable<Tile['row']>;
type Policy = NonNullable<Tile['policy']>;

const code = 'SYN-001';
let vite: ViteDevServer;
let WorkspaceCodeTile: WorkspaceTile;

test.beforeAll(async () => {
  vite = await createServer({
    configFile: false,
    appType: 'custom',
    esbuild: { jsx: 'automatic' },
    optimizeDeps: { noDiscovery: true, include: [] },
    server: { middlewareMode: true, hmr: false, watch: null },
  });
  ({ WorkspaceCodeTile } = await vite.ssrLoadModule('/src/WorkspaceCodeTile.tsx'));
});

test.afterAll(() => vite?.close());

const noAction = () => undefined;
const tile: Tile = {
  id: code,
  variants: [
    {
      id: 'variant-a',
      name: 'Modelo A',
      subject_id: 'subject',
      component: 'Filtro',
      system: 'Motor',
      alternatives: [],
      exclusions: [],
      active: true,
      version: 1,
      subject_version: 2,
    },
  ],
  tileBusy: false,
  dragging: false,
  ownFrequency: false,
  onDragStart: noAction,
  onDragEnd: noAction,
  onActivity: noAction,
  onMove: noAction,
  onChooseDestination: noAction,
  onCompatibility: noAction,
  onFrequency: noAction,
  onDetails: noAction,
  onDismiss: noAction,
};

const row: Row = {
  item: {
    code,
    erp_name: 'Nombre del catálogo',
    erp_description: null,
    erp_movement_count: 0,
    erp_last_movement_date: null,
    erp_description_variants: 0,
    imported_component: 'Filtro',
    imported_system: 'Motor',
    effective_component: 'Filtro',
    effective_system: 'Motor',
    equivalent_codes: [],
    families: [],
    activities: [],
    plan_usages: [],
    frequency_km: null,
    status: 'correct',
    classification_version: null,
    affected_vehicle_count: 0,
    issues: [],
  },
  erp_descriptions: [
    { description: 'Descripción ERP', movement_count: 1, last_movement_date: null },
  ],
};

const source: Source = {
  code,
  description: 'Nombre de la bandeja',
  destinations: ['component', 'variant-a', 'unknown'],
  dismissed: false,
  is_active: true,
  activity_version: null,
  classification_version: null,
  policy_version: null,
};

const specific: Policy = {
  id: 'policy',
  subject_id: 'subject',
  component: 'Filtro',
  system: 'Motor',
  code,
  active: true,
  alternatives: [[{ attribute: 'motor', values: ['QA'] }]],
  exclusions: [],
  version: 1,
  subject_version: 2,
  reason: '',
};

function render(props: Partial<Tile>) {
  return renderToStaticMarkup(createElement(WorkspaceCodeTile, { ...tile, ...props }));
}

type TileElementProps = { children?: ReactNode; onClick?: () => void };

function findAction(node: ReactNode, label: string): (() => void) | undefined {
  if (Array.isArray(node)) {
    for (const child of node) {
      const action = findAction(child, label);
      if (action) return action;
    }
  }
  if (!isValidElement<TileElementProps>(node)) return undefined;
  if (node.type === 'button' && node.props.children === label) return node.props.onClick;
  if (typeof node.type === 'function') {
    const Component = node.type;
    if (typeof Component.prototype?.render !== 'function') {
      return findAction(Reflect.apply(Component, undefined, [node.props]), label);
    }
  }
  return findAction(node.props.children, label);
}

test('associated tiles expose ERP evidence, state, and their editing menu', () => {
  const available = render({ row, policy: specific, ownFrequency: true });
  expect(available).toContain('<strong>Descripción ERP</strong>');
  expect(available).toContain('draggable="true"');
  expect(available).toContain('Desmarcar para dejar fuera de uso');
  expect(available).toContain('Compatibilidad específica');
  expect(available).toContain('Frecuencia específica');
  expect(available).toContain('Desasociar');
  expect(available).toContain('Mover a…');
  expect(available).toContain('Ver detalle');

  const disabled = render({
    row: { item: { ...row.item, is_active: false }, erp_descriptions: [] },
    policy: { ...specific, association_conflict: true },
    tileBusy: true,
    dragging: true,
  });
  expect(disabled).toContain('<strong>Nombre del catálogo</strong>');
  expect(disabled).toContain('draggable="false"');
  expect(disabled).toContain('cw-tile-inactive cw-dragging');
  expect(disabled).toContain('Marcar para reactivar');
  expect(disabled).toContain('Fuera de uso');
  expect(disabled).toContain('Revisar asociación');
  expect(disabled).not.toContain('Compatibilidad específica');
  expect(disabled).not.toContain('Frecuencia específica');
  expect(render({ row: undefined })).toContain('<strong>' + code + '</strong>');
});

test('suggestions prefer their provided source and distinguish direct, known, and unknown destinations', () => {
  const offered = render({ source, row });
  expect(offered).toContain('<strong>Nombre de la bandeja</strong>');
  expect(
    [...offered.matchAll(/<button[^>]*>(Asociar[^<]+)<\/button>/g)].map((entry) => entry[1]),
  ).toEqual(['Asociar sin variante', 'Asociar a Modelo A', 'Asociar a variante']);
  expect(offered).toContain('Descartar');
  expect(offered).not.toContain('Desasociar');
  expect(render({ source: { ...source, destinations: [] } })).toContain('Clasificar…');
  const absentName = render({ source, variants: [{ ...tile.variants[0], name: '' }] });
  expect(absentName).toContain('>Asociar a </button>');

  const discarded = render({ source: { ...source, dismissed: true } });
  expect(discarded).toContain('Volver a sugerir');
  expect(discarded).not.toContain('Asociar');
  const inactive = render({ source: { ...source, description: '', is_active: false }, row });
  expect(inactive).toContain('<strong>Descripción ERP</strong>');
  expect(inactive).toContain('Fuera de uso');
  expect(inactive).not.toContain('Descartar');
  expect(inactive).not.toContain('Asociar');
  expect(
    render({
      row: { ...row, item: { ...row.item, is_active: true } },
      source: { ...source, is_active: false },
    }),
  ).toContain('draggable="false"');
});

test('compatibility tags only mark active specific alternatives', () => {
  for (const policy of [
    { ...specific, active: false },
    { ...specific, inherit_variant: true },
    { ...specific, inherited_component: true },
    { ...specific, alternatives: [] },
  ]) {
    expect(render({ row, policy })).not.toContain('Compatibilidad específica');
  }
  expect(render({ source: { ...source, is_active: true }, tileBusy: true })).toContain(
    'draggable="false"',
  );
});

test('discarding and restoring a suggestion request opposite states', () => {
  const changes: boolean[] = [];
  const onDismiss = (dismissed: boolean) => changes.push(dismissed);
  const suggested = createElement(WorkspaceCodeTile, { ...tile, source, onDismiss });
  const discarded = createElement(WorkspaceCodeTile, {
    ...tile,
    source: { ...source, dismissed: true },
    onDismiss,
  });
  findAction(suggested, 'Descartar')?.();
  findAction(discarded, 'Volver a sugerir')?.();
  expect(changes).toEqual([true, false]);
});
