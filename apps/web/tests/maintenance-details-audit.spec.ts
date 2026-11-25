import { IsRestoringProvider, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test } from '@playwright/test';
import { createServer, type ViteDevServer } from 'vite';
import type { VehicleSheetComponent } from '../src/api';

let vite: ViteDevServer;
let VehicleSystemTiles: typeof import('../src/VehicleModules').VehicleSystemTiles;
let CompatibleParts: typeof import('../src/CompatibleParts').CompatibleParts;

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
