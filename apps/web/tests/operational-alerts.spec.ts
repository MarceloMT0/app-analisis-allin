import { expect, test } from './officeFixture';
import { deferResponse } from './navigationHelpers';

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
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar' });
  await expect(guard).toBeVisible();
  await guard.getByRole('button', { name: 'Seguir editando' }).click();
  await expect(page.getByLabel('Vencimientos', { exact: true })).toHaveValue('180');
  await page.getByLabel('Aplicar a').selectOption('radiator');
  await guard.getByRole('button', { name: 'Descartar y salir' }).click();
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

test('second page, pinned reload and return links preserve the selected case', async ({ page }) => {
  const reads: URL[] = [];
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    reads.push(url);
    if (route.request().method() !== 'GET') return route.abort();
    if (url.pathname === '/alertas/resumen')
      return route.fulfill({
        json: { ...summary, calculation_id: url.searchParams.get('calculation_id') || 'run-2' },
      });
    if (url.pathname === '/alertas') {
      const offset = Number(url.searchParams.get('offset') || 0);
      const items = Array.from({ length: 26 }, (_, index) => ({
        ...item,
        id: `case-${index + 1}`,
        padron: String(index + 101),
      }));
      return route.fulfill({ json: { items: items.slice(offset, offset + 25), total: 26 } });
    }
    return route.fulfill({
      json: { ...item, id: 'case-26', padron: '126', calculation_id: 'run-1', history: [] },
    });
  });
  await page.goto('/app/alertas/bandeja?alertsCalculation=run-1&offset=25&query=1*');
  await expect(page.locator('.sa-row')).toHaveCount(1);
  await page.locator('.sa-row').click();
  await expect(page).toHaveURL(/offset=25/);
  const dialog = page.getByRole('dialog', { name: 'RADIADOR', exact: true });
  await expect(dialog).toBeVisible();
  const href = await dialog.getByRole('link', { name: 'Abrir ficha del bus' }).getAttribute('href');
  expect(new URL(href!, 'http://localhost').pathname).toBe('/app/flota/vehiculos/126');
  expect(new URL(href!, 'http://localhost').searchParams.get('alertsReturn')).toContain(
    'alert_case=case-26',
  );
  await page.reload();
  await expect(page.getByRole('dialog', { name: 'RADIADOR', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('#alert-case-26')).toBeFocused();
  await expect(page).toHaveURL(/offset=25/);
  await expect(page).not.toHaveURL(/alert_case=/);
  expect(
    reads
      .filter((u) => u.pathname === '/alertas')
      .every((u) => u.searchParams.get('calculation_id') === 'run-1'),
  ).toBe(true);
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page).not.toHaveURL(/offset=|query=/);
  await expect(page).toHaveURL(/alertsCalculation=run-1/);
  await expect(page.locator('.sa-row')).toHaveCount(25);
});

test('draft attention survives outside close and an uncertain write blocks resubmission', async ({
  page,
}) => {
  let writes = 0;
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const path = new URL(route.request().url()).pathname;
    if (path === '/alertas/resumen') return route.fulfill({ json: summary });
    if (path === '/alertas') return route.fulfill({ json: { items: [item], total: 1 } });
    if (path.endsWith('/acciones')) {
      writes++;
      return route.abort('failed');
    }
    return route.fulfill({ json: { ...item, calculation_id: 'run-1', history: [] } });
  });
  await page.goto('/app/alertas/bandeja');
  await page.locator('.sa-row').click();
  const dialog = page.getByRole('dialog', { name: 'RADIADOR', exact: true });
  await dialog.getByLabel('Observación', { exact: true }).fill('Comprobar con taller');
  await page.mouse.click(2, 300);
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar' });
  await expect(guard).toBeVisible();
  await guard.getByRole('button', { name: 'Seguir editando' }).click();
  await expect(dialog.getByLabel('Observación', { exact: true })).toHaveValue(
    'Comprobar con taller',
  );
  await dialog.getByRole('button', { name: 'Guardar atención' }).click();
  await expect(dialog.getByRole('button', { name: 'Guardar atención' })).toBeDisabled();
  await expect(dialog.getByText('El envío está bloqueado.', { exact: false })).toBeVisible();
  await dialog.getByRole('button', { name: 'Actualizar caso y conservar comentario' }).click();
  await expect(dialog.getByRole('button', { name: 'Guardar atención' })).toBeDisabled();
  expect(writes).toBe(1);
  await page.keyboard.press('Escape');
  await guard.getByRole('button', { name: 'Descartar y salir' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('changing the alert kind hides rows from the previous filter while the list loads', async ({
  page,
}) => {
  const started = deferResponse();
  const data = deferResponse();
  const liquid = {
    ...item,
    id: 'liquid-1',
    kind: 'liquid',
    component: 'ACEITE MOTOR',
    metrics: { ratio: 3 },
  };
  await page.route('**/alertas/resumen**', (route) =>
    route.fulfill({ json: { ...summary, counts: { ...kinds, liquid: 1 } } }),
  );
  await page.route('**/alertas?**', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('kind') !== 'liquid')
      return route.fulfill({ json: { items: [item], total: 1 } });
    started.resolve();
    await data.promise;
    return route.fulfill({ json: { items: [liquid], total: 1 } });
  });
  await page.goto('/app/alertas/bandeja?alertsCalculation=run-1');
  const oldRow = page.locator('.sa-row').filter({ hasText: 'RADIADOR' });
  await expect(oldRow).toBeVisible();
  await page.getByRole('button', { name: 'Consumo elevado 1', exact: true }).click();
  await started.promise;
  try {
    await expect(oldRow).toHaveCount(0);
    await expect(page.getByText('Cargando casos…', { exact: true })).toBeVisible();
  } finally {
    data.resolve();
  }
  await expect(page.locator('.sa-row').filter({ hasText: 'ACEITE MOTOR' })).toContainText(
    '3× el promedio comparable',
  );
  expect(new URL(page.url()).searchParams.get('alertsCalculation')).toBe('run-1');
});

test('alert details display the published metric and reference for each kind', async ({ page }) => {
  const cases = [
    {
      id: 'quota',
      kind: 'repeated',
      component: 'FILTRO CUPO',
      metrics: { case_type: 'QUOTA_EXCEEDED', quantity: 2, unit: 'UN', quota: 1 },
      observation: 'Cantidad observada',
      reference: 'Cupo: 1 UN',
    },
    {
      id: 'interval',
      kind: 'repeated',
      component: 'FILTRO INTERVALO',
      metrics: { km_between: 20, frequency_km: 100, life_percent: 20 },
      observation: 'Recorrido entre salidas',
      reference: 'Referencia: 100 km · 20% de vida',
    },
    {
      id: 'liquid',
      kind: 'liquid',
      component: 'ACEITE MOTOR',
      metrics: {
        ratio: 3,
        quantity_gallons: 6,
        difference_percent: 200,
        reference_gallons: 2,
        reference_count: 10,
      },
      observation: 'Consumo observado',
      reference: '3× el promedio comparable · +200%',
    },
    {
      id: 'incompatible',
      kind: 'incompatibility',
      component: 'BOMBA INCOMPATIBLE',
      metrics: { reason: '' },
      observation: 'Motivo del caso',
      reference: '',
    },
  ];
  const items = cases.map(({ observation, reference, ...value }) => ({ ...item, ...value }));
  await page.route('**/alertas/resumen**', (route) =>
    route.fulfill({
      json: {
        ...summary,
        counts: { overdue: 0, repeated: 2, liquid: 1, incompatibility: 1 },
        total: items.length,
      },
    }),
  );
  await page.route('**/alertas?**', (route) =>
    route.fulfill({ json: { items, total: items.length } }),
  );
  await page.route('**/alertas/*?**', (route) => {
    const id = new URL(route.request().url()).pathname.split('/').at(-1);
    const value = items.find((candidate) => candidate.id === id);
    if (!value) return route.fallback();
    return route.fulfill({ json: { ...value, calculation_id: 'run-1', history: [] } });
  });
  await page.goto('/app/alertas/bandeja?alertsCalculation=run-1');
  for (const value of cases) {
    await page.locator('.sa-row').filter({ hasText: value.component }).click();
    const dialog = page.getByRole('dialog', { name: value.component, exact: true });
    await expect(dialog.getByText(value.observation, { exact: true })).toBeVisible();
    if (value.reference)
      await expect(dialog.getByText(value.reference, { exact: true })).toBeVisible();
    else
      await expect(
        dialog.getByText('No cumple la compatibilidad declarada', { exact: true }),
      ).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(dialog).toBeHidden();
  }
});

test('invalid publication has an explicit recovery and missing metrics are not zero', async ({
  page,
}) => {
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen')
      return url.searchParams.get('calculation_id') === 'missing'
        ? route.fulfill({ status: 404, json: { detail: 'Publicación de Alertas no encontrada.' } })
        : route.fulfill({ json: summary });
    if (url.pathname === '/alertas')
      return route.fulfill({
        json: {
          items: [
            {
              ...item,
              metrics: { distance_km: null, frequency_km: 10000, percent: null, excess_km: '  ' },
            },
          ],
          total: 1,
        },
      });
    return route.fulfill({ json: { ...item, calculation_id: 'run-1', history: [] } });
  });
  await page.goto('/app/alertas/bandeja?alertsCalculation=missing');
  await expect(page.getByRole('alert')).toContainText('Publicación de Alertas no encontrada.');
  await page.getByRole('button', { name: 'Abrir versión actual' }).click();
  await expect(page.locator('.sa-row')).toContainText('— km de exceso');
  await page.setViewportSize({ width: 320, height: 900 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
});

test('refreshing a conflicted case adopts its publication while preserving the comment', async ({
  page,
}) => {
  let current = 'run-1';
  const bodies: Record<string, unknown>[] = [];
  await page.route('**/alertas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname === '/alertas/resumen')
      return route.fulfill({
        json: { ...summary, calculation_id: url.searchParams.get('calculation_id') || current },
      });
    if (url.pathname === '/alertas') return route.fulfill({ json: { items: [item], total: 1 } });
    if (url.pathname.endsWith('/acciones')) {
      bodies.push(route.request().postDataJSON());
      if (bodies.length === 1) {
        current = 'run-2';
        return route.fulfill({
          status: 409,
          json: { detail: 'La publicación cambió. Actualiza el caso.' },
        });
      }
      return route.fulfill({
        json: { ...item, version: 2, status: 'reviewed', calculation_id: current, history: [] },
      });
    }
    return route.fulfill({
      json: {
        ...item,
        version: current === 'run-2' ? 2 : 1,
        calculation_id: url.searchParams.get('calculation_id'),
        history: [],
      },
    });
  });
  await page.goto('/app/alertas/bandeja?offset=25');
  await page.locator('.sa-row').click();
  const dialog = page.getByRole('dialog', { name: 'RADIADOR', exact: true });
  await dialog.getByLabel('Observación', { exact: true }).fill('Conservar este comentario');
  await dialog.getByRole('button', { name: 'Guardar atención' }).click();
  await expect(dialog.getByRole('alert')).toContainText('La publicación cambió');
  await dialog.getByRole('button', { name: 'Actualizar caso y conservar comentario' }).click();
  await expect(page).toHaveURL(/alertsCalculation=run-2/);
  await expect(page).not.toHaveURL(/offset=/);
  await expect(dialog.getByLabel('Observación', { exact: true })).toHaveValue(
    'Conservar este comentario',
  );
  await dialog.getByRole('button', { name: 'Guardar atención' }).click();
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1]).toMatchObject({
    calculation_id: 'run-2',
    expected_version: 2,
    comment: 'Conservar este comentario',
  });
});
