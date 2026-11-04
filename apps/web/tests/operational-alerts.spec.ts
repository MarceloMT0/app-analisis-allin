import { expect, test } from './officeFixture';

const kinds = { incompatibility: 0, overdue: 1, liquid: 0, repeated: 0 };
const summary = {
  available: true,
  calculation_id: 'run-1',
  batch_key: 'QA',
  cutoff: '2026-11-03',
  counts: kinds,
  total: 1,
  indeterminate: 0,
  pending_update: false,
  components: [{ id: 'radiator', component: 'RADIADOR', system: 'MOTOR' }],
  compatibility_from: '2026-11-04',
  repeated_from: '2026-10-05',
};
const item = {
  id: 'case-1',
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
const thresholds = {
  enabled: { incompatibility: true, overdue: true, liquid: true, repeated: true },
  liquid_multiple: 2,
  repeated_life_percent: 20,
  installed_multiple: 2,
  overdue_percent: 150,
};

test('severe alerts preserve comments after a conflict and load evidence only when opened', async ({
  page,
}) => {
  let evidence = 0,
    actions = 0;
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: { batch_key: 'QA', publications: {}, revisions: {}, active: false, import: null },
    }),
  );
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen') return route.fulfill({ json: summary });
    if (url.pathname === '/alertas')
      return route.fulfill({ json: { items: [item], total: 1, offset: 0, limit: 25 } });
    if (url.pathname.endsWith('/acciones')) {
      actions++;
      return route.fulfill({
        status: 409,
        json: { detail: 'Otra persona actualizó el caso. Se conserva tu comentario.' },
      });
    }
    if (url.pathname.endsWith('/evidencia')) {
      evidence++;
      return route.fulfill({
        json: {
          items: [
            {
              date: '2026-10-01',
              work_order: 'OT-1',
              description: 'Radiador',
              code: 'RAD-01',
              quantity: 1,
              unit: 'UN',
            },
          ],
          total: 1,
          offset: 0,
          limit: 50,
        },
      });
    }
    return route.fulfill({ json: { ...item, calculation_id: 'run-1', history: [] } });
  });
  await page.goto('/app/alertas/bandeja');
  await expect(
    page.getByRole('button', { name: 'Vencimientos severos 1', exact: true }),
  ).toBeVisible();
  await page.getByRole('button').filter({ hasText: 'Padrón 101' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('16,000 / 10,000 km', { exact: false })).toBeVisible();
  expect(evidence).toBe(0);
  await dialog.locator('summary').filter({ hasText: 'Ver salidas y evidencia' }).click();
  await expect(dialog.getByText('OT-1', { exact: false })).toBeVisible();
  expect(evidence).toBe(1);
  await dialog
    .getByRole('combobox', { name: 'Estado de atención', exact: true })
    .selectOption('resolved');
  await expect(dialog.getByRole('button', { name: 'Guardar atención' })).toBeDisabled();
  await dialog.getByLabel('Observación', { exact: true }).fill('Se revisó el radiador');
  await dialog.getByRole('button', { name: 'Guardar atención' }).click();
  await expect(
    dialog.getByText('Otra persona actualizó el caso. Se conserva tu comentario.'),
  ).toBeVisible();
  await expect(dialog.getByLabel('Observación', { exact: true })).toHaveValue(
    'Se revisó el radiador',
  );
  expect(actions).toBe(1);
  await dialog.getByRole('button', { name: 'Actualizar caso y conservar comentario' }).click();
  await expect(dialog.getByLabel('Observación', { exact: true })).toHaveValue(
    'Se revisó el radiador',
  );
  expect(actions).toBe(1);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
});

test('settings require a current preview and restore general without creating variants', async ({
  page,
}) => {
  let previews = 0;
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: { batch_key: 'QA', publications: {}, revisions: {}, active: false, import: null },
    }),
  );
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const path = new URL(route.request().url()).pathname;
    if (path === '/alertas/resumen') return route.fulfill({ json: summary });
    if (path === '/alertas/configuracion' && route.request().method() === 'GET')
      return route.fulfill({
        json: {
          version: 1,
          thresholds,
          components: [
            {
              id: 'radiator',
              component: 'RADIADOR',
              system: 'MOTOR',
              version: 2,
              own: true,
              thresholds,
            },
          ],
          compatibility_from: '2026-11-04',
        },
      });
    if (path === '/alertas/configuracion/simular') {
      previews++;
      return route.fulfill({ status: 202, json: { id: 'simulation', status: 'pending' } });
    }
    if (path === '/alertas/configuracion/simular/simulation')
      return route.fulfill({
        json: {
          id: 'simulation',
          status: 'completed',
          result: { total: 1, counts: kinds, added: 0, removed: 0 },
        },
      });
    return route.fulfill({
      status: 409,
      json: { detail: 'La configuración cambió. Se conserva tu borrador.' },
    });
  });
  await page.goto('/app/alertas/configuracion');
  await page.getByLabel('Motivo del cambio').fill('Ajuste de prueba');
  await expect(page.getByRole('button', { name: 'Guardar configuración' })).toBeDisabled();
  await page.getByRole('button', { name: 'Previsualizar', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: '1 casos severos' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Guardar configuración' })).toBeEnabled();
  await page.getByLabel('Vencimientos', { exact: true }).fill('180');
  await expect(page.getByRole('button', { name: 'Guardar configuración' })).toBeDisabled();
  await page.getByRole('button', { name: 'Previsualizar', exact: true }).click();
  await page.getByRole('button', { name: 'Guardar configuración' }).click();
  await expect(page.getByText('La configuración cambió. Se conserva tu borrador.')).toBeVisible();
  await expect(page.getByLabel('Vencimientos', { exact: true })).toHaveValue('180');
  expect(previews).toBe(2);
  await page.getByRole('button', { name: 'Actualizar configuración y conservar borrador' }).click();
  await expect(page.getByLabel('Vencimientos', { exact: true })).toHaveValue('180');
  await expect(page.getByLabel('Motivo del cambio')).toHaveValue('Ajuste de prueba');
  await expect(page.getByRole('button', { name: 'Guardar configuración' })).toBeDisabled();
  await page.getByLabel('Aplicar a').selectOption('radiator');
  await page.getByRole('button', { name: 'Usar general', exact: true }).click();
  await expect(page.getByText('Se aplicará la configuración general.')).toBeVisible();
});

test('a new publication is offered without mixing the visible list', async ({ page }) => {
  let next = false;
  const calculations: string[] = [];
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: {
          preventive_status: { calculation_id: 'base', status: 'published' },
          component_compatibility: { calculation_id: 'technical', status: 'published' },
          operational_alerts: { calculation_id: next ? 'run-2' : 'run-1', status: 'published' },
        },
        revisions: {},
        active: false,
        import: null,
      },
    }),
  );
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen')
      return route.fulfill({ json: { ...summary, calculation_id: next ? 'run-2' : 'run-1' } });
    calculations.push(url.searchParams.get('calculation_id')!);
    return route.fulfill({ json: { items: [item], total: 1, offset: 0, limit: 25 } });
  });
  await page.goto('/app/alertas/bandeja');
  await expect(page.locator('.sa-row')).toHaveCount(1);
  next = true;
  await page.evaluate(() => window.dispatchEvent(new Event('allin:operation')));
  const update = page
    .locator('.sa-toolbar')
    .getByRole('button', { name: 'Actualizar vista', exact: true });
  await expect(update).toBeVisible();
  expect(calculations.every((id) => id === 'run-1')).toBe(true);
  await update.click();
  await expect.poll(() => calculations.at(-1)).toBe('run-2');
});

test('a viewer can inspect an alert without editing its attention', async ({ page }) => {
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'viewer', username: 'consulta' } }),
  );
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen') return route.fulfill({ json: summary });
    if (url.pathname === '/alertas')
      return route.fulfill({ json: { items: [item], total: 1, offset: 0, limit: 25 } });
    return route.fulfill({ json: { ...item, calculation_id: 'run-1', history: [] } });
  });
  await page.goto('/app/alertas/bandeja');
  await page.locator('.sa-row').click();
  await expect(
    page.getByRole('dialog').getByRole('heading', { name: 'Historial de atención' }),
  ).toBeVisible();
  await expect(page.getByRole('button', { name: 'Guardar atención' })).toHaveCount(0);
});

test('attention filters request the selected state without mixing active and attended cases', async ({
  page,
}) => {
  const requests: URL[] = [];
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen') return route.fulfill({ json: summary });
    requests.push(url);
    return route.fulfill({ json: { items: [], total: 0, offset: 0, limit: 25 } });
  });
  await page.goto('/app/alertas/bandeja');
  await page.getByRole('combobox', { name: 'Mostrar', exact: true }).selectOption('resolved');
  await expect
    .poll(() =>
      requests.some(
        (url) =>
          url.searchParams.get('view') === 'attended' &&
          url.searchParams.get('attention') === 'resolved',
      ),
    )
    .toBe(true);
  await page.getByRole('combobox', { name: 'Mostrar', exact: true }).selectOption('in_progress');
  await expect
    .poll(() =>
      requests.some(
        (url) =>
          url.searchParams.get('view') === 'active' &&
          url.searchParams.get('attention') === 'in_progress',
      ),
    )
    .toBe(true);
});
