import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test } from '@playwright/test';
import { createServer, type ViteDevServer } from 'vite';
import type { MaintenancePlan, PlannedItem } from '../src/api';
import {
  emptyExecution,
  executionObservations,
  executionScope,
  recordExecutionObservation,
  submittedExecution,
} from '../src/MaintenanceExecutionState';
import {
  matchedMaintenancePlan,
  useMaintenanceOperationPlan,
} from '../src/MaintenanceOperationPlan';

const part: PlannedItem = {
  source_row: 20,
  master_source_rows: [],
  kind: 'change',
  code: 'QA.N',
  description: 'Filtro de prueba',
  component: 'FILTRO',
  system: 'MOTOR',
  activity: 'Cambiar filtro',
  activity_types: ['CAMBIO'],
  quantity: 2,
  unit: 'UN',
  warnings: [],
};
const task: PlannedItem = {
  ...part,
  source_row: 21,
  kind: 'task',
  activity: '',
  code: '',
  component: '',
};
const missingPart = {
  ...part,
  source_row: 22,
  code: '',
  component: '',
  quantity: null,
  unit: '',
};

const plan: MaintenancePlan = {
  batch_id: 'qa-batch',
  batch_key: 'QA',
  padron: 'QA-001',
  family: 'FAMILIA QA',
  maintenance_type: 'MP2',
  available_mps: ['MP1', 'MP2'],
  status: 'ready',
  message: '',
  items: [part, task, missingPart],
  part_groups: [{ activity: part.activity, items: [part, missingPart] }],
  independent_tasks: [task],
};

test('registration accepts only the plan for the current bus and requested MP', () => {
  expect(matchedMaintenancePlan(plan, 'QA-001', '')).toBe(plan);
  expect(matchedMaintenancePlan(plan, 'QA-001', 'MP2')).toBe(plan);
  expect(matchedMaintenancePlan(plan, 'QA-001', 'MP1')).toBeUndefined();
  expect(matchedMaintenancePlan(plan, 'QA-002', '')).toBeUndefined();
  expect(matchedMaintenancePlan({ ...plan, maintenance_type: '' }, 'QA-001', '')).toBeUndefined();
  expect(matchedMaintenancePlan(undefined, 'QA-001', 'MP2')).toBeUndefined();
});

test('a failed plan read is not retried automatically', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } });
  const actualFetch = globalThis.fetch;
  const reads: string[] = [];
  globalThis.fetch = async (url) => {
    reads.push(String(url));
    return reads.length === 1
      ? Response.json({ detail: 'Plan no disponible' }, { status: 503 })
      : Response.json(plan);
  };
  function Probe() {
    useMaintenanceOperationPlan('QA-001', 'MP2');
    return null;
  }
  try {
    renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(Probe)));
    const query = client.getQueryCache().getAll()[0];
    await expect(query.fetch()).rejects.toThrow('Plan no disponible');
    expect(reads).toEqual(['/preventivos/padrones/QA-001/plan-mantenimiento?maintenance_type=MP2']);
  } finally {
    client.clear();
    globalThis.fetch = actualFetch;
  }
});

test('only exclusions from the active plan enter the execution payload', () => {
  const scope = executionScope(plan);
  const initial = recordExecutionObservation(emptyExecution, scope, 20, '');
  const withReason = recordExecutionObservation(initial, scope, 21, 'Pendiente QA');
  expect(submittedExecution(plan.items, executionObservations(withReason, scope))).toEqual([
    { source_row: 20, completed: false, observation: null },
    { source_row: 21, completed: false, observation: 'Pendiente QA' },
    { source_row: 22, completed: true, observation: null },
  ]);
  const restored = recordExecutionObservation(withReason, scope, 20, null);
  expect(executionObservations(restored, scope)).toEqual({ 21: 'Pendiente QA' });
  expect(executionObservations(initial, scope)).toEqual({ 20: '' });

  const next = executionScope({ ...plan, batch_id: 'new-batch' });
  expect(executionObservations(restored, next)).toEqual({});
  expect(recordExecutionObservation(restored, next, 22, 'Nuevo').observations).toEqual({
    22: 'Nuevo',
  });
});

test.describe('execution checklist rendering', () => {
  let vite: ViteDevServer;
  let Checklist: typeof import('../src/MaintenanceExecutionChecklist').MaintenanceExecutionChecklist;

  test.beforeAll(async () => {
    vite = await createServer({
      configFile: false,
      appType: 'custom',
      esbuild: { jsx: 'automatic' },
      optimizeDeps: { noDiscovery: true, include: [] },
      server: { middlewareMode: true, hmr: false, watch: null },
    });
    ({ MaintenanceExecutionChecklist: Checklist } = await vite.ssrLoadModule(
      '/src/MaintenanceExecutionChecklist.tsx',
    ));
  });

  test.afterAll(() => vite?.close());

  function markup(current: MaintenancePlan, observations: Record<number, string> = {}) {
    return renderToStaticMarkup(
      createElement(Checklist, {
        plan: current,
        disabled: false,
        observations,
        onObservation: () => {},
        onCompleteAll: () => {},
      }),
    );
  }

  test('uses the published groups, quantities and explicit fallback labels', () => {
    const html = markup(plan);
    expect(html).toContain('Trabajos independientes');
    expect(html).toContain('<strong>Trabajo del plan</strong>');
    expect(html).toContain('Repuestos<span>2</span>');
    expect(html).toContain('<small>QA.N · FILTRO · 2 UN</small>');
    expect(html).toContain('<small>Código o componente controlado pendiente</small>');
    expect(html).not.toContain('Marcar todo realizado');
    expect(html).not.toContain('¿Por qué no se realizó?');

    const partial = markup({
      ...plan,
      independent_tasks: [],
      part_groups: [{ activity: part.activity, items: [part] }],
    });
    expect(partial).not.toContain('Trabajos independientes');
    expect(partial).toContain('Repuestos<span>1</span>');

    const absent = markup({
      ...plan,
      family: '',
      items: [],
      independent_tasks: [],
      part_groups: [],
      message: 'No hay plan QA',
    });
    expect(absent).toContain('Familia sin familia');
    expect(absent).toContain('No hay plan QA');
  });

  test('counts pending work and hides sections with no published rows', () => {
    const html = markup({ ...plan, items: [task], part_groups: [] }, { 21: 'Falta autorización' });
    expect(html).toContain('<span>1</span>');
    expect(html).not.toContain('id="parts-title"');
    expect(html).toContain('Marcar todo realizado');
    expect(html).toContain('1 elemento no realizado');
    expect(html).toContain('¿Por qué no se realizó?');
    expect(html).toContain('Falta autorización');
    expect(markup(plan, { 20: '', 21: '' })).toContain('2 elementos no realizados');
  });
});
