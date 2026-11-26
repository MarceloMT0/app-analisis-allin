import { expect, test, type Page } from './officeFixture';
import { deferResponse } from './navigationHelpers';
import type { Detail } from '../src/api';

async function detailFixture(page: Page, publication: string | null) {
  const data: Detail = {
    vehicle: {
      padron: 'QA-001',
      plate: 'QA-001',
      family: 'FAMILIA QA',
      operational_status: 'OPERATIVO',
      preventive_state: null,
      next_maintenance_type: null,
      remaining_km: null,
    },
    current_odometer_km: null,
    last_odometer_date: null,
    maintenance_history: [],
    preventive_status: null,
    next_maintenance_package: null,
  };
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: { preventive_status: { calculation_id: publication, status: 'pending' } },
        revisions: {},
        import: null,
        active: false,
      },
    }),
  );
  await page.route('**/preventivos/padrones/QA-001*', (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/alertas')) return route.fulfill({ json: [] });
    return route.fulfill({ json: data });
  });
  await page.route('**/preventivos/panel?*', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        fleet_total: 0,
        alert_total: 0,
        families: [],
        state_options: [],
        next_mps: [],
        sort_options: [],
        offset: 0,
        limit: 25,
        calculation_id: publication,
      },
    }),
  );
  return data;
}

test('scheduled vehicle replaces its pending notice with a retryable error and then its history', async ({
  page,
}) => {
  const data = await detailFixture(page, 'qa-run');
  const pending = deferResponse();
  let available = false;
  await page.route('**/preventivos/padrones/QA-001?*', async (route) => {
    await pending.promise;
    if (!available)
      return route.fulfill({ status: 503, json: { detail: 'El padrón no está disponible.' } });
    return route.fulfill({ json: data });
  });
  await page.goto(
    '/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001&scheduleDetailTab=history',
  );
  const dialog = page.getByRole('dialog', { name: 'Padrón QA-001', exact: true });
  const loading = dialog.getByText('Cargando vehículo…', { exact: true });
  await expect(loading).toBeVisible();
  await expect(dialog).toHaveAccessibleDescription('Consultando información del vehículo');
  pending.resolve();
  await expect(dialog.getByText('El padrón no está disponible.')).toBeVisible();
  await expect(loading).toHaveCount(0);
  available = true;
  await dialog.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(dialog.getByRole('heading', { name: 'Historial de mantenimientos' })).toBeVisible();
  await expect(dialog).toHaveAccessibleDescription('FAMILIA QA');
});

test('a maintenance transition protects an edited reason and locks the action after a conflict', async ({
  page,
}) => {
  const data = await detailFixture(page, 'qa-run');
  data.maintenance_history.push({
    id: 'qa-mp',
    source: 'app',
    performed_on: '2026-11-01',
    maintenance_type: 'MP2',
    work_order: null,
    odometer_km: null,
    notes: null,
    status: 'confirmed',
    version: 5,
    allowed_statuses: ['voided'],
  });
  const writes: unknown[] = [];
  await page.route('**/preventivos/mantenimientos/qa-mp/estado', (route) => {
    expect(route.request().method()).toBe('PATCH');
    writes.push(route.request().postDataJSON());
    return route.fulfill({ status: 409, json: { detail: 'El MP cambió en otra sesión.' } });
  });
  await page.goto(
    '/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001&scheduleDetailTab=history',
  );
  const vehicle = page.getByRole('dialog', { name: 'Padrón QA-001', exact: true });
  const open = vehicle.getByRole('button', { name: 'Anular', exact: true });
  const transition = page.getByRole('dialog', { name: 'Anular MP2', exact: true });
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true });
  const cancel = transition.getByRole('button', { name: 'Cancelar', exact: true });
  await open.click();
  await expect(transition.getByText(/OT sin número/)).toBeVisible();
  await cancel.click();
  await expect(transition).toHaveCount(0);
  await expect(guard).toHaveCount(0);

  await open.click();
  const reason = transition.getByLabel('Motivo u observación');
  await reason.fill('Revisión QA');
  await cancel.click();
  await guard.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(reason).toHaveValue('Revisión QA');
  const submit = transition.getByRole('button', { name: 'Anular MP', exact: true });
  await submit.click();
  await expect(transition.getByRole('alert')).toContainText('El MP cambió en otra sesión.');
  await expect(submit).toBeDisabled();
  const repeated = page
    .waitForRequest(
      (request) => request.method() === 'PATCH' && request.url().endsWith('/qa-mp/estado'),
      { timeout: 750 },
    )
    .then(
      () => true,
      () => false,
    );
  await transition.locator('form').evaluate((form: HTMLFormElement) => form.requestSubmit());
  expect(await repeated).toBe(false);
  expect(writes).toEqual([{ status: 'voided', expected_version: 5, reason: 'Revisión QA' }]);
});

test('a follow-up with uncertain outcome rejects a second form submission', async ({ page }) => {
  await detailFixture(page, 'qa-run');
  await page.route('**/preventivos/padrones/QA-001/alertas', (route) =>
    route.fulfill({
      json: [
        {
          id: 'qa-alert',
          title: 'Lectura pendiente',
          detail: 'Sin confirmar',
          padron: 'QA-001',
          severity: 'high',
          current_status: 'pending',
          last_action_at: null,
        },
      ],
    }),
  );
  let writes = 0;
  await page.route('**/preventivos/alertas/qa-alert/acciones', (route) => {
    expect(route.request().method()).toBe('POST');
    writes++;
    return route.fulfill({ status: 503, json: { detail: 'Sin respuesta confirmada' } });
  });
  await page.goto(
    '/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001&scheduleDetailTab=alerts',
  );
  const vehicle = page.getByRole('dialog', { name: 'Padrón QA-001', exact: true });
  await vehicle
    .getByRole('button', { name: 'Gestionar alerta Lectura pendiente del padrón QA-001' })
    .click();
  const dialog = page.getByRole('dialog', { name: 'Seguimiento de alerta', exact: true });
  const submit = dialog.getByRole('button', { name: 'Guardar seguimiento' });
  await submit.click();
  await expect(dialog.getByRole('alert')).toContainText('Sin respuesta confirmada');
  await expect(submit).toBeDisabled();
  const repeated = page
    .waitForRequest(
      (request) => request.method() === 'POST' && request.url().endsWith('/qa-alert/acciones'),
      { timeout: 750 },
    )
    .then(
      () => true,
      () => false,
    );
  await dialog.locator('form').evaluate((form: HTMLFormElement) => form.requestSubmit());
  expect(await repeated).toBe(false);
  expect(writes).toBe(1);
});

test('vehicle projection explains a missing publication without requesting projected products', async ({
  page,
}) => {
  let reads = 0;
  await detailFixture(page, null);
  await page.route('**/proyeccion/preventiva/vehiculos/QA-001?*', (route) => {
    reads++;
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto('/app/mantenimiento/programacion?vehicle=QA-001');
  const projection = page.getByRole('region', { name: 'Productos previstos por historial' });
  await expect(
    projection.getByText('No hay un cálculo publicado para consultar esta selección.'),
  ).toBeVisible();
  expect(reads).toBe(0);
});

test('vehicle projection requests only the selected publication when its tab opens', async ({
  page,
}) => {
  const reads: (string | null)[] = [];
  await detailFixture(page, 'qa-run');
  await page.route('**/proyeccion/preventiva/vehiculos/QA-001?*', (route) => {
    reads.push(new URL(route.request().url()).searchParams.get('calculation_id'));
    return route.fulfill({
      json: {
        items: [
          {
            need_id: 'excluded',
            selection_origin: 'plan',
            code: 'PLAN-QA',
            component: 'Fuera de selección',
            issues: [],
          },
          {
            need_id: 'included',
            selection_origin: 'flota',
            code: 'FLOTA-QA',
            component: 'FILTRO',
            description: 'Filtro compatible',
            selection_evidence: { work_order: 'OT-QA', padron: 'QA-002' },
            issues: ['Unidad no resuelta'],
          },
        ],
      },
    });
  });
  await page.goto(
    '/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001&scheduleDetailTab=history',
  );
  const dialog = page.getByRole('dialog', { name: 'Padrón QA-001', exact: true });
  await expect(dialog.getByRole('heading', { name: 'Historial de mantenimientos' })).toBeVisible();
  expect(reads).toEqual([]);
  await dialog.getByRole('tab', { name: 'Próximo MP', exact: true }).click();
  const projection = dialog.getByRole('region', { name: 'Productos previstos por historial' });
  await expect(projection.getByText('Filtro compatible · FLOTA-QA')).toBeVisible();
  await expect(projection.getByText('Historial de la flota')).toBeVisible();
  await expect(projection.getByText('Salida sin fecha · OT OT-QA · Padrón QA-002')).toBeVisible();
  await expect(projection.getByText('Revisar cantidad/unidad: Unidad no resuelta')).toBeVisible();
  await expect(projection.getByText('PLAN-QA')).toHaveCount(0);
  expect(reads).toEqual(['qa-run']);
});

test('a failed vehicle projection can retry the same publication and explain an empty selection', async ({
  page,
}) => {
  let available = false;
  const reads: (string | null)[] = [];
  await detailFixture(page, 'qa-run');
  await page.route('**/proyeccion/preventiva/vehiculos/QA-001?*', (route) => {
    reads.push(new URL(route.request().url()).searchParams.get('calculation_id'));
    if (!available)
      return route.fulfill({ status: 503, json: { detail: 'La selección no está disponible.' } });
    return route.fulfill({ json: { items: [{ selection_origin: 'unresolved' }] } });
  });
  await page.goto('/app/mantenimiento/programacion?scheduleCalculation=qa-run&vehicle=QA-001');
  const projection = page.getByRole('region', { name: 'Productos previstos por historial' });
  await expect(projection.getByText('La selección no está disponible.')).toBeVisible();
  available = true;
  await projection.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(
    projection.getByText('Sin un producto nuevo compatible seleccionado en esta publicación.'),
  ).toBeVisible();
  expect(reads.length).toBeGreaterThan(1);
  expect(reads.every((read) => read === 'qa-run')).toBe(true);
});
