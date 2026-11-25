import { expect, test, type Page } from './officeFixture';

declare global {
  interface Window {
    planSearchCalls: number;
  }
}

const root = '/app/mantenimiento/planes';
const step = {
  current_maintenance: 'MP1',
  next_maintenance: 'MP2',
  interval_km: 15000,
  imported_interval_km: 15000,
  override_version: null,
};

async function server(page: Page) {
  const writes: Record<string, unknown>[] = [];
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({ json: { active: false, revisions: {}, publications: {} } }),
  );
  await page.route('**/preventivos/componentes/planes**', (route) => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON();
      writes.push(body);
      return route.fulfill({
        json: { ...step, interval_km: body.interval_km, override_version: 1 },
      });
    }
    return route.fulfill({
      json: {
        family: 'QA FAMILIA',
        families: ['QA FAMILIA'],
        vehicle_count: 2,
        maintenance_types: ['MP1', 'MP2'],
        batch_key: 'QA',
        sequence_steps: [step],
        special_maintenances: [],
        activities: [
          {
            family: 'QA FAMILIA',
            activity: 'QA EVIDENCIA: CAMBIAR FILTRO',
            component: 'FILTRO',
            system: 'MOTOR',
            activity_role: 'change',
            activity_types: ['CAMBIO'],
            maintenance_types: ['MP1', 'MP2'],
            codes: ['QA.N'],
            frequency_km: 15000,
            frequency_role: 'sequence_interval',
            conflicting: false,
            source_rows: [1],
            parts: [
              {
                code: 'QA.N',
                description: 'Filtro de prueba',
                component: 'FILTRO',
                associated_codes: ['QA.R'],
                inactive_associated_codes: [],
                substitution_version: 1,
                source_row: 1,
                is_active: true,
                quantity_by_mp: { MP1: 0, MP2: 2.5 },
                unit: 'UN',
              },
            ],
          },
        ],
      },
    });
  });
  return writes;
}

test('opening plan details keeps the search result and zero quantity without rescanning text', async ({
  page,
}) => {
  await server(page);
  await page.addInitScript(() => {
    window.planSearchCalls = 0;
    const normalize = String.prototype.normalize;
    String.prototype.normalize = function (form) {
      if (String(this).startsWith('QA EVIDENCIA:')) window.planSearchCalls++;
      return normalize.call(this, form);
    };
  });
  const calls = () => page.evaluate(() => window.planSearchCalls);
  await page.goto(root + '?planMp=MP1&activitySearch=*evidencia*filtro*');
  const filter = page.getByRole('button', { name: 'Abrir FILTRO', exact: true });
  await expect(filter).toBeVisible();
  await expect(page.getByRole('cell', { name: '0 UN', exact: true })).toBeVisible();
  const before = await calls();
  expect(before).toBeGreaterThan(0);
  await filter.click();
  await expect(page.locator('.plan-expanded-row')).toContainText('Filtro de prueba');
  await expect(page.locator('.plan-expanded-row')).toContainText('0 UN');
  expect(await calls()).toBe(before);

  await page.goto(root + '?activity=' + encodeURIComponent('QA EVIDENCIA: CAMBIAR FILTRO'));
  await expect(page.locator('.plan-expanded-row')).toContainText('Filtro de prueba');
  await page.goto(root + '?reviewCode=QA.N');
  await expect(page.getByLabel('Mostrar MP', { exact: true })).toHaveValue('MP1');
  await expect(page.locator('.plan-expanded-row')).toContainText('Filtro de prueba');

  await page.goto(root + '?planMp=MP1&activityRole=constructor');
  await expect(filter).toBeVisible();
});

test('the interval editor honors the server maximum before submitting a recalculation', async ({
  page,
}) => {
  const writes = await server(page);
  await page.goto(root);
  await page.getByRole('button', { name: 'Editar recorrido de MP1 a MP2' }).click();
  const dialog = page.getByRole('dialog');
  const interval = dialog.getByLabel('Nuevo recorrido en km');
  const save = dialog.getByRole('button', { name: 'Guardar y recalcular' });
  await dialog.getByLabel('Motivo del cambio').fill('Ajuste de prueba');
  await interval.fill('10000001');
  await expect(save).toBeDisabled({ timeout: 1000 });
  expect(writes).toEqual([]);
  await interval.fill('10000000');
  await expect(save).toBeEnabled();
  await save.click();
  await expect(dialog).toHaveCount(0);
  expect(writes).toEqual([
    {
      family: 'QA FAMILIA',
      current_maintenance: 'MP1',
      next_maintenance: 'MP2',
      interval_km: 10000000,
      reason: 'Ajuste de prueba',
      expected_version: null,
      recalculate: true,
    },
  ]);
});
