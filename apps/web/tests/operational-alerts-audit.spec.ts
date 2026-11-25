import { expect, test } from './officeFixture';

const caseId = 'case-evidence';
const summary = {
  available: true,
  calculation_id: 'run-1',
  batch_key: 'QA',
  cutoff: '2026-11-03',
  counts: { incompatibility: 0, overdue: 1, liquid: 0, repeated: 0 },
  total: 1,
  indeterminate: 0,
  pending_update: false,
  components: [{ id: 'radiator', component: 'RADIADOR', system: 'MOTOR' }],
  compatibility_from: '2026-11-04',
  repeated_from: '2026-10-05',
};
const item = {
  id: caseId,
  version: 1,
  episode: 1,
  kind: 'overdue',
  padron: '101',
  subject_id: 'radiator',
  component: 'RADIADOR',
  system: 'MOTOR',
  family: 'FAMILIA A',
  codes: ['RAD-01'],
  title: 'Vencimiento severo',
  event_date: '2026-11-03',
  metrics: { distance_km: 16000, frequency_km: 10000, percent: 160, excess_km: 6000 },
  condition_state: 'detected',
  status: 'pending',
  persists: false,
};

test('a refreshed alert starts evidence on the first page of the adopted publication', async ({
  page,
}) => {
  let current = 'run-1';
  const evidenceReads: [string | null, string | null][] = [];
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    const calculation = url.searchParams.get('calculation_id') || current;
    if (url.pathname === '/alertas/resumen') {
      return route.fulfill({ json: { ...summary, calculation_id: calculation } });
    }
    if (url.pathname === '/alertas') {
      return route.fulfill({ json: { items: [item], total: 1 } });
    }
    if (url.pathname.endsWith('/evidencia')) {
      const offset = url.searchParams.get('offset');
      evidenceReads.push([calculation, offset]);
      return route.fulfill({
        json: {
          items: [{ description: 'Radiador', work_order: `${calculation}-OT-${offset}` }],
          total: 52,
        },
      });
    }
    if (url.pathname.endsWith('/acciones')) {
      current = 'run-2';
      return route.fulfill({ status: 409, json: { detail: 'La publicación cambió.' } });
    }
    return route.fulfill({
      json: {
        ...item,
        version: calculation === 'run-2' ? 2 : 1,
        calculation_id: calculation,
        history: [],
      },
    });
  });

  await page.goto(`/app/alertas/bandeja?alertsCalculation=run-1&alert_case=${caseId}`);
  const dialog = page.getByRole('dialog', { name: 'RADIADOR', exact: true });
  await dialog.getByText('Ver salidas y evidencia', { exact: true }).click();
  await expect(dialog.getByText('run-1-OT-0')).toBeVisible();
  await dialog.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(dialog.getByText('run-1-OT-50')).toBeVisible();
  await dialog.getByLabel('Observación', { exact: true }).fill('Conservar la revisión');
  await dialog.getByRole('button', { name: 'Guardar atención', exact: true }).click();
  await expect(dialog.getByRole('alert')).toContainText('La publicación cambió.');
  await dialog.getByRole('button', { name: 'Actualizar caso y conservar comentario' }).click();
  await expect(dialog.getByLabel('Observación', { exact: true })).toHaveValue(
    'Conservar la revisión',
  );
  await expect(dialog.getByText('run-2-OT-0')).toBeVisible();
  expect(evidenceReads).toEqual([
    ['run-1', '0'],
    ['run-1', '50'],
    ['run-2', '0'],
  ]);
});

test('the component picker filters by wildcard while retaining the selected component', async ({
  page,
}) => {
  const components = [
    ...summary.components,
    { id: 'shaft', component: 'ÁRBOL', system: 'TRANSMISIÓN' },
    { id: 'pump', component: 'BOMBA', system: 'HIDRÁULICO' },
  ];
  const requests: URLSearchParams[] = [];
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen') {
      return route.fulfill({ json: { ...summary, components } });
    }
    requests.push(url.searchParams);
    return route.fulfill({ json: { items: [item], total: 26 } });
  });
  await page.goto('/app/alertas/bandeja?alertsCalculation=run-1&subject=radiator&offset=25');
  const component = page.getByRole('combobox', { name: 'Componente', exact: true });
  await expect(component).toHaveValue('radiator');
  await page.getByText('Buscar componente', { exact: true }).click();
  await page
    .getByRole('textbox', { name: 'Buscar componente', exact: true })
    .fill('*arb*transmision*');
  await expect(component.getByText('ÁRBOL · TRANSMISIÓN')).not.toHaveAttribute('hidden', '');
  await expect(component.getByText('RADIADOR · MOTOR')).not.toHaveAttribute('hidden', '');
  await expect(component.getByText('BOMBA · HIDRÁULICO')).toHaveAttribute('hidden', '');
  await component.selectOption('shaft');
  await expect.poll(() => requests.at(-1)?.get('subject_id')).toBe('shaft');
  expect(requests.at(-1)?.get('offset')).toBe('0');
});

test('an incompatibility explains its allowed, excluded and observed configurations', async ({
  page,
}) => {
  const incompatible = {
    ...item,
    kind: 'incompatibility',
    codes: ['RAD-01', 'RAD-02'],
    metrics: {
      allowed_configurations: ['Motor Volvo'],
      excluded_configurations: ['Motor Eléctrico'],
      attributes: {
        engine_make: { value: 'FPT', label: 'Motor observado' },
        gearbox: { value: 'AL3' },
      },
    },
  };
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const path = new URL(route.request().url()).pathname;
    if (path === '/alertas/resumen') return route.fulfill({ json: summary });
    if (path === '/alertas') return route.fulfill({ json: { items: [incompatible], total: 1 } });
    return route.fulfill({ json: { ...incompatible, calculation_id: 'run-1', history: [] } });
  });
  await page.goto(`/app/alertas/bandeja?alertsCalculation=run-1&alert_case=${caseId}`);
  const dialog = page.getByRole('dialog', { name: 'RADIADOR', exact: true });
  await expect(dialog.getByRole('heading', { name: 'Condición evaluada' })).toBeVisible();
  await expect(dialog.getByText('RAD-01 · RAD-02', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Permitido: Motor Volvo', { exact: true })).toBeVisible();
  await expect(dialog.getByText('No aplica: Motor Eléctrico', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Motor observado: FPT', { exact: true })).toBeVisible();
  await expect(dialog.getByText('gearbox: AL3', { exact: true })).toBeVisible();
});
