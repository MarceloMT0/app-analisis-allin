import { expect, test, type Page } from './officeFixture';
import { deferResponse } from './navigationHelpers';
import type { MaintenancePlan } from '../src/api';

async function openRegistration(page: Page) {
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: '',
        publications: { preventive_status: { calculation_id: null, status: 'pending' } },
        revisions: {},
        import: null,
        active: false,
      },
    }),
  );
  await page.goto('/app/mantenimiento/programacion');
  await page.getByRole('button', { name: 'Registrar MP', exact: true }).click();
  return page.getByRole('dialog', { name: 'Registrar mantenimiento' });
}

async function mockOperationPlan(page: Page, reads: (string | null)[] = []) {
  await page.route('**/preventivos/padrones/QA-001/plan-mantenimiento*', (route) => {
    const mp = new URL(route.request().url()).searchParams.get('maintenance_type');
    reads.push(mp);
    const item: MaintenancePlan['items'][number] = {
      source_row: mp === 'MP1' ? 1 : 2,
      master_source_rows: [],
      kind: 'change',
      code: 'QA-FILTRO',
      description: 'Filtro de prueba',
      component: 'FILTRO',
      system: 'MOTOR',
      activity: 'CAMBIAR FILTRO',
      activity_types: ['CAMBIO'],
      quantity: 1,
      unit: 'UN',
      warnings: [],
    };
    const response: MaintenancePlan = {
      batch_id: 'qa-batch-id',
      batch_key: 'qa-batch',
      padron: 'QA-001',
      family: 'FAMILIA QA',
      maintenance_type: mp ?? 'MP2',
      available_mps: ['MP1', 'MP2'],
      status: 'ready',
      message: '',
      items: [item],
      part_groups: [{ activity: item.activity, items: [item] }],
      independent_tasks: [],
    };
    return route.fulfill({ json: response });
  });
}

test('MP registration uses the default plan response and submits the selected plan rows', async ({
  page,
}) => {
  const reads: (string | null)[] = [];
  const writes: unknown[] = [];
  await mockOperationPlan(page, reads);
  await page.route('**/preventivos/mantenimientos', (route) => {
    expect(route.request().method()).toBe('POST');
    writes.push(route.request().postDataJSON());
    return route.fulfill({ status: 201, json: {} });
  });
  const dialog = await openRegistration(page);
  const save = dialog.getByRole('button', { name: 'Guardar y confirmar MP' });
  await expect(save).toBeDisabled();
  await dialog.getByLabel('Padrón', { exact: true }).fill('QA-001');
  await expect(dialog.getByRole('heading', { name: 'Ejecución del MP2' })).toBeVisible();
  expect(reads).toEqual([null]);

  await dialog.getByLabel('Realizado', { exact: true }).uncheck();
  await dialog.getByLabel('¿Por qué no se realizó?').fill('Pendiente de compra');
  await dialog.getByLabel('Tipo de MP', { exact: true }).selectOption('MP2');
  await expect(dialog.getByLabel('¿Por qué no se realizó?')).toHaveValue('Pendiente de compra');
  await dialog.getByLabel('Tipo de MP', { exact: true }).selectOption('MP1');
  await expect(dialog.getByRole('heading', { name: 'Ejecución del MP1' })).toBeVisible();
  await expect(dialog.getByLabel('Realizado', { exact: true })).toBeChecked();
  expect(reads).toEqual([null, 'MP1']);
  await dialog.getByLabel('Orden de trabajo').fill('OT-QA');
  await save.click();
  await expect(dialog).toHaveCount(0);
  expect(writes).toEqual([
    expect.objectContaining({
      padron: 'QA-001',
      maintenance_type: 'MP1',
      status: 'confirmed',
      execution_items: [{ source_row: 1, completed: true, observation: null }],
    }),
  ]);
});

test('MP registration reports a failed plan read without retries or an enabled submit', async ({
  page,
}) => {
  const pending = deferResponse();
  let reads = 0;
  await page.route('**/preventivos/padrones/QA-001/plan-mantenimiento*', async (route) => {
    reads++;
    await pending.promise;
    return route.fulfill({ status: 503, json: { detail: 'Plan temporalmente no disponible.' } });
  });
  const dialog = await openRegistration(page);
  const padron = dialog.getByLabel('Padrón', { exact: true });
  await expect(padron).toBeVisible();
  await expect(dialog.getByRole('alert')).toHaveCount(0);
  await padron.fill('QA-001');
  const loading = dialog.getByText('Cargando plan de la familia…', { exact: true });
  try {
    await expect(loading).toBeVisible();
  } finally {
    pending.resolve();
  }
  await expect(dialog.getByRole('alert')).toContainText('Plan temporalmente no disponible.');
  await expect(loading).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: 'Guardar y confirmar MP' })).toBeDisabled();
  expect(reads).toBe(1);
});

test('MP registration rejects a second form submit after an uncertain write', async ({ page }) => {
  await mockOperationPlan(page);
  let writes = 0;
  await page.route('**/preventivos/mantenimientos', (route) => {
    writes++;
    return route.fulfill({ status: 503, json: { detail: 'Resultado incierto.' } });
  });
  const dialog = await openRegistration(page);
  const save = dialog.getByRole('button', { name: 'Guardar y confirmar MP' });
  await dialog.getByLabel('Padrón', { exact: true }).fill('QA-001');
  await expect(dialog.getByRole('heading', { name: 'Ejecución del MP2' })).toBeVisible();
  await dialog.getByLabel('Orden de trabajo').fill('OT-QA');
  await save.click();
  await expect(dialog.getByRole('alert')).toContainText('Resultado incierto');
  await expect(save).toBeDisabled();
  const duplicate = page
    .waitForRequest(
      (request) => request.method() === 'POST' && request.url().endsWith('/mantenimientos'),
      { timeout: 750 },
    )
    .then(
      () => true,
      () => false,
    );
  await dialog.locator('form').evaluate((element: HTMLFormElement) => element.requestSubmit());
  expect(await duplicate).toBe(false);
  expect(writes).toBe(1);
});
