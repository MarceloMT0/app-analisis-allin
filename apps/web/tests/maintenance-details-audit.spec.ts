import { IsRestoringProvider, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test } from '@playwright/test';
import { createServer, type ViteDevServer } from 'vite';
import { date } from '../src/api';
import type {
  Detail,
  Maintenance,
  MaintenanceExecutionItem,
  PreventiveStatus,
  VehicleSheetComponent,
} from '../src/api';

let vite: ViteDevServer;
let VehicleSystemTiles: typeof import('../src/VehicleModules').VehicleSystemTiles;
let CompatibleParts: typeof import('../src/CompatibleParts').CompatibleParts;
let MaintenanceHistory: typeof import('../src/VehicleMaintenanceHistory').MaintenanceHistory;
let VehicleMaintenanceOverview: typeof import('../src/VehicleMaintenanceOverview').VehicleMaintenanceOverview;

test.beforeAll(async () => {
  vite = await createServer({
    configFile: false,
    appType: 'custom',
    esbuild: { jsx: 'automatic' },
    optimizeDeps: { noDiscovery: true, include: [] },
    server: { middlewareMode: true, hmr: false, watch: null },
  });
  ({ VehicleSystemTiles } = await vite.ssrLoadModule('/src/VehicleModules.tsx'));
  ({ CompatibleParts } = await vite.ssrLoadModule('/src/CompatibleParts.tsx'));
  ({ MaintenanceHistory } = await vite.ssrLoadModule('/src/VehicleMaintenanceHistory.tsx'));
  ({ VehicleMaintenanceOverview } = await vite.ssrLoadModule(
    '/src/VehicleMaintenanceOverview.tsx',
  ));
});

test.afterAll(() => vite?.close());

test('vehicle tiles preserve icon aliases, accents and matching priority', () => {
  const systems = [
    ['Dirección', 'direccion'],
    ['MOTOR Y DIRECCIÓN', 'direccion'],
    ['ACEITE MOTOR', 'motor'],
    ['EMBRAGUE', 'embrague'],
    ['FRENO', 'frenos'],
    ['REFRIGERACIÓN', 'refrigeracion'],
    ['HIDRÁULICO', 'hidraulico'],
    ['ACEITE', 'hidraulico'],
    ['ELÉCTRICO', 'electrico'],
    ['NEUMÁTICO', 'neumatico'],
    ['POLEA', 'poleas-fajas'],
    ['FAJAS', 'poleas-fajas'],
    ['Caja', 'otros-sistemas'],
  ];
  for (const [name, expected] of systems) {
    const html = renderToStaticMarkup(
      createElement(VehicleSystemTiles, {
        groups: [{ name, items: [], attentionCount: 0, counts: [] }],
        onSelect: () => {},
      }),
    );
    expect(html).toContain(`/assets/ficha-modular/${expected}.svg`);
  }
});

test('vehicle tiles show the attention badges or the full counts as appropriate', () => {
  const part: VehicleSheetComponent = {
    component: 'FILTRO',
    system: 'MOTOR',
    state: 'Vigente',
    planned: true,
    catalog_codes: [],
    plan_codes: [],
    last_codes: [],
    progress: {
      frequency_km: null,
      frequency_source: '',
      frequency_source_rows: [],
      distance_km: null,
      percent: null,
      bar_percent: null,
      remaining_km: null,
      over_plan: false,
      distance_label: '',
      reason: '',
      evidence: null,
    },
  };
  const counts = ['Vencido', 'Proximo', 'Vigente', 'Revisar'].map((value) => ({ value, count: 1 }));
  const tile = (attentionCount: number) =>
    renderToStaticMarkup(
      createElement(VehicleSystemTiles, {
        groups: [{ name: part.system, items: [part], attentionCount, counts }],
        onSelect: () => {},
      }),
    );
  expect(tile(1)).toContain('1 componente</span>');
  expect(tile(1)).toContain('badge red');
  expect(tile(1)).toContain('badge orange');
  expect(tile(1)).toContain('badge neutral');
  expect(tile(1)).not.toContain('badge green');
  expect(tile(0)).toContain('badge green');
});

const scope = { padron: 'QA-001', component: 'FILTRO', system: 'MOTOR', calculationId: 'qa-run' };

function compatibleMarkup(
  changes: Partial<typeof scope> = {},
  result?: { status: string; items: { code: string; description: string }[]; message?: string },
) {
  const client = new QueryClient();
  if (result)
    client.setQueryData(
      ['compatible-parts', scope.calculationId, scope.padron, scope.component, scope.system],
      result,
    );
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(
        IsRestoringProvider,
        { value: Boolean(result) },
        createElement(CompatibleParts, { ...scope, ...changes }),
      ),
    ),
  );
}

test('compatible parts with no calculation explains the missing publication', () => {
  const html = compatibleMarkup({ calculationId: '' });
  expect(html).toContain('No hay un cálculo publicado para consultar repuestos compatibles.');
  expect(html).not.toContain('Consultando repuestos');
});

test('compatible parts distinguishes a missing component, loading and the published outcomes', () => {
  expect(compatibleMarkup({ component: '' })).toContain('Asigna un componente');
  expect(compatibleMarkup()).toContain('Consultando repuestos');

  const pending = compatibleMarkup({}, { status: 'pending', items: [], message: 'Pendiente QA' });
  expect(pending).toContain('Pendiente QA');
  expect(pending).toContain('Actualizar compatibilidad');
  expect(compatibleMarkup({}, { status: 'ready', items: [] })).toContain(
    'No hay repuestos activos con compatibilidad confirmada',
  );
  const ready = compatibleMarkup(
    {},
    {
      status: 'ready',
      items: [
        { code: 'QA-ACEITE', description: 'Aceite de prueba' },
        { code: 'QA-FILTRO', description: '' },
      ],
    },
  );
  expect(ready).toContain('Aceite de prueba');
  expect(ready).toContain('Descripción no disponible');
  expect(ready).toContain('QA-FILTRO');
});

test('reopening compatibility refreshes a cached result immediately', () => {
  const client = new QueryClient();
  const timestamp = Date.now();
  const actualNow = Date.now;
  try {
    Date.now = () => timestamp;
    client.setQueryData(
      ['compatible-parts', scope.calculationId, scope.padron, scope.component, scope.system],
      { status: 'ready', items: [{ code: 'QA-FILTRO', description: 'Resultado anterior' }] },
    );
    const html = renderToStaticMarkup(
      createElement(QueryClientProvider, { client }, createElement(CompatibleParts, scope)),
    );
    expect(html).toContain('Consultando repuestos');
    expect(html).not.toContain('Resultado anterior');
  } finally {
    Date.now = actualNow;
  }
});

const historyRecord: Maintenance = {
  id: 'qa',
  source: 'app',
  performed_on: '2026-11-18',
  maintenance_type: 'MP2',
  work_order: 'OT-QA',
  odometer_km: 15000,
  notes: 'Observación de prueba',
  status: 'draft',
  version: 1,
  allowed_statuses: ['confirmed', 'voided'],
};

const historyItem: MaintenanceExecutionItem = {
  id: 'item-qa',
  plan_source_row: 24,
  item_kind: 'change',
  code: 'QA-FILTRO',
  component: 'FILTRO',
  system: 'MOTOR',
  description: 'Filtro completo',
  activity: 'Cambiar filtro',
  activity_types: ['CAMBIO'],
  quantity: 1,
  unit: 'UN',
  completed: true,
  observation: null,
};

function historyMarkup(items: Maintenance[]) {
  return renderToStaticMarkup(createElement(MaintenanceHistory, { items, onTransition: () => {} }));
}

test('maintenance history preserves notes, permitted actions and unavailable old execution data', () => {
  expect(historyMarkup([])).toContain('Sin mantenimientos registrados');
  const html = historyMarkup([historyRecord]);
  expect(html).toContain('<summary>Observación</summary>');
  expect(html).toContain('Observación de prueba');
  expect(html).toContain('OT-QA');
  expect(html).toContain('>Allin<');
  expect(html).toContain('>Confirmar</button>');
  expect(html).toContain('text-danger">Anular</button>');
  expect(html).not.toContain('elementos realizados');

  const legacy = historyMarkup([
    {
      ...historyRecord,
      source: 'excel',
      notes: null,
      work_order: null,
      allowed_statuses: [],
      execution_items: [],
    },
  ]);
  expect(legacy).toContain('Excel · solo lectura');
  expect(legacy).not.toContain('<button');
  expect(legacy).not.toContain('elementos realizados');
});

test('maintenance history reports completed items and describes only pending execution', () => {
  const completed = historyMarkup([{ ...historyRecord, execution_items: [historyItem] }]);
  expect(completed).toContain('1 de 1 elementos realizados');
  expect(completed).toContain('Todos los repuestos y trabajos quedaron registrados');
  const html = historyMarkup([
    {
      ...historyRecord,
      execution_items: [
        historyItem,
        {
          ...historyItem,
          id: 'pending-description',
          completed: false,
          description: 'Repuesto pendiente',
          observation: 'Pendiente de compra',
        },
        {
          ...historyItem,
          id: 'pending-activity',
          completed: false,
          description: '',
          activity: 'Trabajo de prueba',
        },
        {
          ...historyItem,
          id: 'pending-code',
          completed: false,
          description: '',
          activity: '',
        },
      ],
    },
  ]);
  expect(html).toContain('1 de 4 elementos realizados');
  expect(html).toContain('Repuesto pendiente');
  expect(html).toContain('Pendiente de compra');
  expect(html).toContain('Trabajo de prueba');
  expect(html).toContain('QA-FILTRO');
  expect(html).not.toContain('Filtro completo');
});

const vehicle: Detail['vehicle'] = {
  padron: 'QA-001',
  plate: 'QA',
  family: 'FAMILIA QA',
  operational_status: 'OPERATIVO',
  preventive_state: null,
  next_maintenance_type: null,
  remaining_km: null,
};
const published: PreventiveStatus = {
  calculated_at: '2026-09-03T17:00:00Z',
  rules_version: 'qa-rules',
  current_odometer_km: 30000,
  last_odometer_date: '2026-09-03',
  last_maintenance_type: 'MP1',
  last_maintenance_date: '2026-08-09',
  last_work_order: 'OT-01',
  last_maintenance_source: 'excel',
  last_maintenance_odometer_km: 15000,
  odometer_anchor_date: '2026-08-09',
  odometer_anchor_source: 'IMPORTADO',
  next_maintenance_type: 'MP2',
  interval_km: 15000,
  target_odometer_km: 30000,
  remaining_km: 0,
  state: 'Al día',
  crossing_date: null,
  issues: [],
};

function overview(
  status: PreventiveStatus | null,
  overdue_special?: Detail['vehicle']['overdue_special'],
  busy = false,
) {
  return renderToStaticMarkup(
    createElement(VehicleMaintenanceOverview, {
      detail: {
        vehicle: { ...vehicle, overdue_special },
        current_odometer_km: null,
        last_odometer_date: null,
        maintenance_history: [],
        preventive_status: status,
        next_maintenance_package: null,
      },
      busy,
      register: () => {},
    }),
  );
}

test('the maintenance overview distinguishes unavailable readings, exact due and exceeded distance', () => {
  const missing = overview(null);
  expect(missing).toContain('Sin cálculo');
  expect(missing).toContain('Sin dato');
  expect(missing).toContain('Objetivo del MP');
  expect(missing).not.toContain('Detalle del cálculo');
  const due = overview(published);
  expect(due).toContain('Corresponde ahora');
  expect(due).not.toContain('Corresponde ahora<small>');
  expect(due).not.toContain('is-overdue');
  expect(due).toContain('<span class="muted">OPERATIVO</span>');
  expect(due).toContain('Importado de Excel');
  expect(due).toContain('OT-01');
  expect(due).toContain('IMPORTADO');
  expect(due).toContain(date(published.calculated_at, true));
  const exceeded = overview(
    {
      ...published,
      remaining_km: -900,
      last_maintenance_source: 'app',
      issues: [{ code: 'QA', severity: 'warning', message: 'Lectura tardía' }],
    },
    undefined,
    true,
  );
  expect(exceeded).toContain('Exceso de recorrido');
  expect(exceeded).toContain('is-overdue">900<small> km</small>');
  expect(exceeded).toContain('Registrado en Allin');
  expect(exceeded).toContain('Lectura tardía');
  expect(exceeded).toContain('El cálculo está actualizándose');
});

test('the extraordinary MP uses mileage from the previous MP and retains trace fallbacks', () => {
  const noDistance = overview(published, { distance_since_last_mp_km: null });
  expect(noDistance).toContain('Recorrido desde el último MP');
  expect(noDistance).toContain('Sin kilometraje del último MP');
  expect(noDistance).toContain('Hito del MP');
  const zero = overview(
    {
      ...published,
      last_maintenance_source: null,
      last_work_order: null,
      odometer_anchor_source: null,
      target_odometer_km: null,
    },
    { distance_since_last_mp_km: 0 },
  );
  expect(zero).toContain('0<small> km</small>');
  expect(zero).not.toContain('Corresponde ahora');
  expect(zero).toContain('<dt>Fuente del último MP</dt><dd>—</dd>');
  expect(zero).toContain('<dt>OT del último MP</dt><dd>—</dd>');
});
