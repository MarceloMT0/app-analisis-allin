import { test, expect, type Page } from './officeFixture';
import type { Locator } from '@playwright/test';

async function pick(dialog: Locator, label: string, search: string, index = 0) {
  await dialog.getByRole('combobox', { name: label, exact: true }).nth(index).click();
  const input = dialog.getByRole('combobox', {
    name: 'Buscar ' + label.toLocaleLowerCase('es'),
    exact: true,
  });
  await input.fill(search);
  await input.press('Enter');
}
const workRecord = {
  id: '01000000-0000-4000-8000-000000000001',
  padron: '805',
  component: 'ACEITE MOTOR',
  system: 'MOTOR',
  condition: 'repair',
  code: 'OIL.N',
  quantity: 2,
  life_km: 7500,
  odometer_km: 10000,
  performed_on: '2026-10-01',
  notes: 'Revisión del taller',
  campaign_name: '',
  is_active: true,
  version: 1,
};

async function mockWorks(page: Page) {
  const writes: { path: string; body: Record<string, unknown> }[] = [];
  let saved = false;
  await page.route('**/preventivos/publicaciones/estado', (r) =>
    r.fulfill({ json: { active: false, revisions: {}, publications: {} } }),
  );
  await page.route('**/ficha/intervenciones**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url()),
      path = url.pathname;
    if (route.request().method() !== 'GET') {
      const body = route.request().postDataJSON();
      writes.push({ path, body });
      if (path.endsWith('/anular'))
        return route.fulfill({
          status: 409,
          json: { detail: 'El trabajo cambió. Actualiza la vista.' },
        });
      if (body.notes === 'incierto')
        return route.fulfill({
          status: 503,
          json: { detail: 'Resultado de escritura incierto. Revisa el historial.' },
        });
      saved = true;
      return route.fulfill({ status: 201, json: { items: [workRecord] } });
    }
    if (path.endsWith('/opciones'))
      return route.fulfill({
        json: {
          components: [
            {
              component: 'ACEITE MOTOR',
              system: 'MOTOR',
              codes: ['OIL.N'],
              products: [{ code: 'OIL.N', description: 'ACEITE MOTOR 10W40 | TOTAL' }],
            },
          ],
          vehicles: [
            { padron: '1805', family: 'QA' },
            { padron: '805', family: 'QA' },
          ],
        },
      });
    if (path.endsWith('/kilometraje'))
      return route.fulfill({ json: { odometer_km: 10000.248, reading_date: '2026-10-01' } });
    if (path.endsWith('/frecuencias'))
      return route.fulfill({
        json: { items: [{ padron: '805', new_km: 15000, repair_km: 7500 }] },
      });
    if (path.includes('/registros/')) return route.fulfill({ json: workRecord });
    if (path.endsWith('/campanas')) return route.fulfill({ json: [] });
    const offset = Number(url.searchParams.get('offset') || 0),
      query = url.searchParams.get('query');
    return route.fulfill({
      json: {
        items: query === '*sin*resultado*' ? [] : [workRecord],
        total: query === '*sin*resultado*' ? 0 : saved ? 27 : 26,
        has_more: offset === 0 && !query,
        components: [{ component: 'ACEITE MOTOR', system: 'MOTOR' }],
      },
    });
  });
  return writes;
}

test('work selectors search with keyboard and wildcards, keep Escape local, and save product identity by description', async ({
  page,
}) => {
  const writes = await mockWorks(page);
  await page.goto('/app/mantenimiento/trabajos');
  await page.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  const dialog = page.getByRole('dialog');
  const padron = dialog.getByRole('combobox', { name: 'Padrón', exact: true });
  await padron.focus();
  await page.keyboard.type('805');
  const search = dialog.getByRole('combobox', { name: 'Buscar padrón', exact: true });
  await expect(search).toHaveValue('805');
  await expect(dialog.getByRole('option').first()).toContainText('805');
  await expect(dialog.getByRole('option').first()).not.toContainText('1805');
  await search.fill('80*');
  await search.press('ArrowDown');
  await search.press('Enter');
  await expect(padron).toContainText('805');
  await expect(padron).toBeFocused();
  await padron.press('ArrowDown');
  await search.press('End');
  await expect(search).toHaveAttribute(
    'aria-activedescendant',
    (await dialog.getByRole('option').last().getAttribute('id'))!,
  );
  await search.press('Home');
  await expect(search).toHaveAttribute(
    'aria-activedescendant',
    (await dialog.getByRole('option').first().getAttribute('id'))!,
  );
  await search.press('Escape');
  await expect(dialog).toHaveCount(1);
  await expect(padron).toHaveAttribute('aria-expanded', 'false');
  await pick(dialog, 'Componente controlado', '*ACEITE*MOTOR*');
  await expect(dialog.getByText('7,500 km', { exact: true })).toBeVisible();
  await dialog.getByRole('radio', { name: 'Reemplazo nuevo', exact: true }).check();
  await expect(dialog.locator('.intervention-life')).toContainText('15,000 km');
  await expect(dialog.getByLabel('Observación del componente', { exact: true })).toBeVisible();
  await expect(dialog.getByLabel('Observación general', { exact: true })).toBeVisible();
  await pick(dialog, 'Producto instalado (opcional)', '*aceite*TOTAL*');
  const product = dialog.getByRole('combobox', {
    name: 'Producto instalado (opcional)',
    exact: true,
  });
  await expect(product.locator('strong')).toHaveText('ACEITE MOTOR 10W40 | TOTAL');
  await expect(product.locator('small')).toHaveText('OIL.N');
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    expect((await dialog.boundingBox())!.width).toBeLessThanOrEqual(width);
  }
  await dialog.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes).toHaveLength(1);
  expect(writes[0].body).toMatchObject({
    items: [{ code: 'OIL.N', component: 'ACEITE MOTOR', system: 'MOTOR', condition: 'new' }],
    vehicles: [{ padron: '805' }],
  });
});

test('campaign editor keeps retired products visible as unresolved and uses the same searchable form', async ({
  page,
}) => {
  const writes = await mockWorks(page);
  await page.route('**/ficha/intervenciones/campanas', (route) =>
    route.request().method() === 'GET'
      ? route.fulfill({
          json: [
            {
              id: '02000000-0000-4000-8000-000000000001',
              name: 'Campaña antigua',
              notes: '',
              version: 1,
              items: [
                {
                  component: 'ACEITE MOTOR',
                  system: 'MOTOR',
                  code: 'RETIRED.N',
                  condition: 'repair',
                  quantity: 1,
                  life_km: 7500,
                  notes: '',
                },
              ],
            },
          ],
        })
      : route.fallback(),
  );
  await page.route(
    '**/ficha/intervenciones/campanas/02000000-0000-4000-8000-000000000001',
    async (route) => {
      if (route.request().method() !== 'GET') return route.fallback();
      return route.fulfill({
        json: {
          campaign: {
            id: '02000000-0000-4000-8000-000000000001',
            name: 'Campaña antigua',
            notes: '',
            version: 1,
            items: [
              {
                component: 'ACEITE MOTOR',
                system: 'MOTOR',
                code: 'RETIRED.N',
                condition: 'repair',
                quantity: 1,
                life_km: 7500,
                notes: '',
              },
            ],
          },
          bus_total: 0,
          active_records: 0,
          code_descriptions: {},
        },
      });
    },
  );
  await page.goto('/app/mantenimiento/campanas?campaign=02000000-0000-4000-8000-000000000001');
  await page.getByRole('button', { name: 'Editar campaña', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('alert')).toContainText('RETIRED.N');
  await expect(dialog.getByRole('button', { name: 'Guardar campaña', exact: true })).toBeDisabled();
  await pick(dialog, 'Producto instalado (opcional)', '*aceite*TOTAL*');
  await expect(dialog.getByRole('alert')).toHaveCount(0);
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    expect(await dialog.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(
      true,
    );
  }
  await dialog.getByRole('button', { name: 'Guardar campaña', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes).toHaveLength(1);
  expect(writes[0].body).toMatchObject({
    expected_version: 1,
    items: [{ code: 'OIL.N', quantity: 1 }],
  });
});

test('works retain page and detail on reload, support wildcard search and keyboard, and fit mobile', async ({
  page,
}) => {
  const writes = await mockWorks(page);
  await page.goto('/app/mantenimiento/trabajos');
  await expect(page.getByRole('heading', { level: 1, name: 'Trabajos' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
  await expect(page.getByRole('link', { name: 'Trabajos', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await expect(page.getByRole('link', { name: 'Campañas', exact: true })).not.toHaveAttribute(
    'aria-current',
  );
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/workOffset=25/);
  await page.getByRole('cell', { name: 'Padrón 805', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page).toHaveURL(/workOffset=25.*work=/);
  await page.reload();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('dialog').getByText('7,500 km', { exact: true })).toBeVisible();
  await page.route('**/ficha/padrones/805**', (route) =>
    route.fulfill({ status: 404, json: { detail: 'Ficha de prueba' } }),
  );
  await page.getByRole('link', { name: 'Abrir ficha del bus' }).click();
  await expect(page.getByRole('link', { name: 'Volver a Trabajos' })).toBeVisible();
  await page.getByRole('link', { name: 'Volver a Trabajos' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page).toHaveURL(/workOffset=25/);
  const trigger = page.getByRole('button', {
    name: 'Abrir trabajo de ACEITE MOTOR del padrón 805',
  });
  await expect(trigger).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.mouse.click(12, 200);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByPlaceholder('Padrón, componente u observación…').fill('*sin*resultado*');
  await expect(page.getByText('No hay trabajos para esta consulta')).toBeVisible();
  await expect(page).not.toHaveURL(/workOffset=/);
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(trigger).toBeVisible();
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
  }
  expect(writes).toEqual([]);
});

test('the work backdrop closes before the deferred outside listener registers', async ({
  page,
}) => {
  await mockWorks(page);
  await page.goto('/app/mantenimiento/trabajos?workOffset=25');
  const trigger = page.getByRole('button', {
    name: 'Abrir trabajo de ACEITE MOTOR del padrón 805',
  });
  await expect(trigger).toBeVisible();
  const now = new Date();
  await page.clock.install({ time: now });
  await page.clock.pauseAt(new Date(now.getTime() + 1_000));
  await trigger.press('Enter');
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  expect(
    await page.evaluate(() => document.elementFromPoint(12, 200)?.classList.contains('overlay')),
  ).toBe(true);
  await page.mouse.click(12, 200, { button: 'right' });
  await expect(dialog).toBeVisible();
  await page.keyboard.down('Control');
  try {
    await page.mouse.click(12, 200);
    await expect(dialog).toBeVisible();
  } finally {
    await page.keyboard.up('Control');
  }
  await page.mouse.click(12, 200);
  await expect(dialog).toHaveCount(0);
  await page.clock.resume();
  await expect(page).toHaveURL(/workOffset=25(?:&|$)/);
  await expect(trigger).toBeFocused();
});

test('works share the register form, protect drafts and block resubmission after uncertain writes', async ({
  page,
}) => {
  const writes = await mockWorks(page);
  await page.goto('/app/mantenimiento/trabajos?workOffset=25');
  await page.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Observación general', { exact: true }).fill('borrador');
  await page.mouse.click(12, 200);
  await expect(dialog.getByLabel('Observación general')).toHaveValue('borrador');
  await expect(page.getByRole('heading', { name: 'Cambios sin guardar' })).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('heading', { name: 'Cambios sin guardar' })).toBeVisible();
  await page.getByRole('button', { name: 'Seguir editando' }).click();
  await expect(dialog.getByLabel('Observación general')).toHaveValue('borrador');
  await pick(dialog, 'Padrón', '805', 0);
  await pick(dialog, 'Componente controlado', 'ACEITE MOTOR', 0);
  await expect(dialog.getByLabel('Kilometraje al intervenir')).toHaveValue('10000');
  await dialog.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL(/workOffset=25/);
  expect(writes).toHaveLength(1);
  expect(writes[0].body).toMatchObject({
    items: [{ quantity: 1, condition: 'repair' }],
    vehicles: [{ padron: '805', odometer_km: 10000.248 }],
  });
  await page.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  await pick(dialog, 'Padrón', '805', 0);
  await pick(dialog, 'Componente controlado', 'ACEITE MOTOR', 0);
  await dialog.getByLabel('Observación general', { exact: true }).fill('incierto');
  await dialog.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  await expect(dialog.getByRole('alert')).toContainText('incierto');
  await expect(
    dialog.getByRole('button', { name: 'Registrar trabajo', exact: true }),
  ).toBeDisabled();
  expect(writes).toHaveLength(2);
});

test('work annulment keeps the detail and reason on conflict, with version and no unintended writes', async ({
  page,
}) => {
  const writes = await mockWorks(page);
  await page.goto('/app/mantenimiento/trabajos?workOffset=25&work=' + workRecord.id);
  await page.getByRole('button', { name: 'Anular trabajo', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Anular trabajo', exact: true });
  await dialog.getByLabel('Motivo').fill('Registro duplicado');
  await dialog.getByRole('button', { name: 'Anular y actualizar vencimiento' }).click();
  await expect(dialog.getByRole('alert')).toContainText('El trabajo cambió');
  await expect(dialog.getByLabel('Motivo')).toHaveValue('Registro duplicado');
  expect(writes).toEqual([
    {
      path: '/ficha/intervenciones/' + workRecord.id + '/anular',
      body: { reason: 'Registro duplicado', expected_version: 1 },
    },
  ]);
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Descartar y salir' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(1);
  await expect(page).toHaveURL(/workOffset=25/);
});

test('work annulment declines a second submit after an uncertain result', async ({ page }) => {
  await mockWorks(page);
  const endpoint = '/ficha/intervenciones/' + workRecord.id + '/anular';
  let annulments = 0;
  await page.route('**' + endpoint, (route) => {
    annulments++;
    return route.fulfill({
      status: 503,
      json: { detail: 'Resultado incierto. Revisa el historial.' },
    });
  });

  await page.goto('/app/mantenimiento/trabajos?work=' + workRecord.id);
  await page.getByRole('button', { name: 'Anular trabajo', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Anular trabajo', exact: true });
  await dialog.getByLabel('Motivo').fill('Registro duplicado');
  const submit = dialog.getByRole('button', { name: 'Anular y actualizar vencimiento' });
  await submit.click();
  await expect(dialog.getByRole('alert')).toContainText('Resultado incierto');
  await expect(submit).toBeDisabled();

  const duplicate = page
    .waitForRequest((request) => new URL(request.url()).pathname === endpoint, { timeout: 750 })
    .then(
      () => true,
      () => false,
    );
  await dialog.locator('form').evaluate((form: HTMLFormElement) => form.requestSubmit());
  expect(await duplicate).toBe(false);
  expect(annulments).toBe(1);
});

test('creates a campaign and records different work on multiple buses without ERP writes', async ({
  page,
}) => {
  const campaigns: Record<string, unknown>[] = [];
  const executions: Record<string, unknown>[] = [];
  await page.route('**/preventivos/publicaciones/estado', (r) =>
    r.fulfill({
      json: {
        batch_key: 'QA',
        active: false,
        import: null,
        revisions: {},
        publications: {
          preventive_status: { calculation_id: 'qa', status: 'updated' },
          component_compatibility: { calculation_id: 'qa-c', status: 'updated' },
        },
      },
    }),
  );
  await page.route('**/ficha/intervenciones**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/kilometraje'))
      return route.fulfill({ json: { odometer_km: 10000, reading_date: '2026-10-29' } });
    if (path.endsWith('/opciones'))
      return route.fulfill({
        json: {
          components: [
            { component: 'RADIADOR', system: 'REFRIGERACION', codes: ['RAD'] },
            { component: 'TANQUE', system: 'REFRIGERACION', codes: ['TANK'] },
          ],
          vehicles: [
            { padron: '1', family: 'QA' },
            { padron: '2', family: 'QA' },
          ],
        },
      });
    if (path.endsWith('/frecuencias')) {
      const padrones = new URL(route.request().url()).searchParams.getAll('padron');
      return route.fulfill({
        json: {
          items: padrones.map((padron) => ({
            padron,
            new_km: padron === '1' ? 20000 : 30000,
            repair_km: padron === '1' ? 10000 : 15000,
          })),
        },
      });
    }
    if (path.includes('/referencias/'))
      return route.fulfill({
        json: {
          components: [
            { component: 'RADIADOR', system: 'REFRIGERACION', progress: { frequency_km: 20000 } },
          ],
        },
      });
    if (path.endsWith('/campanas')) {
      if (route.request().method() === 'POST') {
        campaigns.push({
          ...route.request().postDataJSON(),
          id: '02000000-0000-4000-8000-000000000001',
          version: 1,
        });
        return route.fulfill({ status: 201, json: campaigns[0] });
      }
      return route.fulfill({ json: campaigns });
    }
    if (route.request().method() === 'POST') {
      executions.push(route.request().postDataJSON());
      return route.fulfill({ status: 201, json: { items: [] } });
    }
    return route.fulfill({ json: { items: [], has_more: false } });
  });
  await page.route(
    '**/ficha/intervenciones/campanas/02000000-0000-4000-8000-000000000001',
    (route) =>
      route.fulfill({
        json: { campaign: campaigns[0], bus_total: 0, active_records: 0, code_descriptions: {} },
      }),
  );
  await page.goto('/app/mantenimiento/campanas');
  await page.getByRole('button', { name: 'Nueva campaña', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Nombre de la campaña').fill('Radiadores QA');
  await pick(dialog, 'Componente controlado', 'RADIADOR', 0);
  await dialog.getByRole('button', { name: 'Personalizar km', exact: true }).click();
  await dialog.getByLabel('Vida personalizada (km)').fill('10000');
  await expect(dialog.getByLabel('Cantidad', { exact: true })).toHaveValue('1');
  await dialog.getByLabel('Cantidad', { exact: true }).fill('6');
  await dialog.getByRole('button', { name: 'Añadir componente', exact: true }).click();
  await pick(dialog, 'Componente controlado', 'TANQUE', 1);
  await dialog.getByRole('radio', { name: 'Reemplazo nuevo', exact: true }).nth(1).check();
  await dialog.getByRole('button', { name: 'Guardar campaña' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(campaigns).toHaveLength(1);
  expect(campaigns[0]).toMatchObject({ items: [{ quantity: 6 }, { quantity: 1 }] });
  await page.getByRole('button', { name: 'Registrar trabajos', exact: true }).click();
  await pick(dialog, 'Padrón', '1', 0);
  await expect(dialog.getByLabel('Cantidad', { exact: true })).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Ajustar trabajos', exact: true }).click();
  await expect(dialog.getByRole('heading', { name: 'Trabajos', exact: true })).toBeFocused();
  await expect(dialog.getByLabel('Cantidad', { exact: true }).first()).toHaveValue('6');
  await dialog.getByLabel('Cantidad', { exact: true }).first().fill('4');
  await expect(dialog.getByText('20,000 km', { exact: true }).first()).toBeVisible();
  await dialog.getByRole('button', { name: 'Personalizar km', exact: true }).click();
  await expect(dialog.getByLabel('Vida personalizada (km)').nth(1)).toHaveValue('20000');
  await dialog.getByLabel('Vida personalizada (km)').nth(1).fill('25000');
  await dialog.getByRole('button', { name: 'Usar automática', exact: true }).nth(1).click();
  await expect(dialog.getByText('20,000 km', { exact: true }).first()).toBeVisible();

  await expect(dialog.getByLabel('Kilometraje al intervenir')).toHaveValue('10000');
  await dialog.getByRole('button', { name: 'Añadir bus', exact: true }).click();
  await pick(dialog, 'Padrón', '2', 1);
  await dialog
    .locator('.intervention-bus-card')
    .nth(1)
    .getByRole('button', { name: 'Editar', exact: true })
    .click();
  await dialog.getByLabel('Kilometraje al intervenir').nth(1).fill('12000');
  await dialog.getByLabel('Observación general', { exact: true }).fill('Proveedor externo');
  await dialog.getByRole('button', { name: 'Registrar padrones', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(executions).toHaveLength(1);
  expect(executions[0]).toMatchObject({
    campaign_id: '02000000-0000-4000-8000-000000000001',
    campaign_version: 1,
    vehicles: [
      { padron: '1', odometer_km: 10000 },
      { padron: '2', odometer_km: 12000 },
    ],
    items: [
      { condition: 'repair', life_km: 10000, quantity: 4 },
      { condition: 'new', life_km: null, quantity: 1 },
    ],
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
});

test('shows missing frequency for a component without a system instead of a misleading percentage', async ({
  page,
}) => {
  await page.route('**/preventivos/publicaciones/estado', (r) =>
    r.fulfill({ json: { active: false, publications: {}, revisions: {} } }),
  );
  await page.route('**/ficha/intervenciones**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/opciones'))
      return route.fulfill({
        json: {
          components: [{ component: 'ABRAZADERA DE MUELLE', system: '', codes: ['CLAMP'] }],
          vehicles: [{ padron: '1', family: 'QA' }],
        },
      });
    if (url.pathname.endsWith('/frecuencias')) {
      expect(url.searchParams.get('system')).toBe('');
      expect(url.searchParams.getAll('padron')).toEqual(['1']);
      return route.fulfill({ json: { items: [{ padron: '1', new_km: null, repair_km: null }] } });
    }
    return route.fulfill({
      json: url.pathname.endsWith('/campanas') ? [] : { items: [], has_more: false },
    });
  });
  await page.goto('/app/mantenimiento/campanas');
  await page.getByRole('button', { name: 'Nueva campaña', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await pick(dialog, 'Componente controlado', 'ABRAZADERA DE MUELLE', 0);
  await expect(
    dialog.getByText('Selecciona un padrón de referencia', { exact: true }),
  ).toBeVisible();
  await pick(dialog, 'Padrón de referencia (opcional)', '1');
  await expect(dialog.getByText('Sin frecuencia configurada', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Según cada padrón', { exact: true })).toHaveCount(0);
  await expect(dialog.getByRole('radio', { name: 'Reparación', exact: true })).toBeChecked();
  await expect(
    dialog.getByRole('radio', { name: 'Reemplazo nuevo', exact: true }),
  ).not.toBeChecked();
  await dialog.getByRole('button', { name: 'Personalizar km', exact: true }).click();
  await dialog.getByLabel('Vida personalizada (km)').fill('25000');
  await expect(dialog.getByLabel('Vida personalizada (km)')).toHaveValue('25000');
});

test('loads odometer by bus and date, preserves manual edits and clears missing readings', async ({
  page,
}) => {
  let releaseReading: () => void = () => {};
  const blocked = new Promise<void>((resolve) => {
    releaseReading = resolve;
  });
  await page.route('**/preventivos/publicaciones/estado', (r) =>
    r.fulfill({ json: { active: false, publications: {}, revisions: {} } }),
  );
  await page.route('**/ficha/intervenciones**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/opciones'))
      return route.fulfill({
        json: {
          components: [],
          vehicles: [
            { padron: '1', family: 'QA' },
            { padron: '2', family: 'QA' },
          ],
        },
      });
    if (url.pathname.endsWith('/kilometraje')) {
      if (url.searchParams.get('padron') === '1') await blocked;
      const missing = url.searchParams.get('performed_on') === '2026-09-01';
      const historical = url.searchParams.get('performed_on') === '2026-10-01';
      return route.fulfill({
        json: {
          odometer_km: missing ? null : historical ? 150 : 200,
          reading_date: missing ? null : '2026-10-01',
        },
      });
    }
    return route.fulfill({
      json: url.pathname.endsWith('/campanas') ? [] : { items: [], has_more: false },
    });
  });
  await page.goto('/app/ficha/intervenciones');
  await page.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  const dialog = page.getByRole('dialog');
  const km = dialog.getByLabel('Kilometraje al intervenir');
  await pick(dialog, 'Padrón', '1', 0);
  await km.fill('999');
  releaseReading();
  await expect(dialog.getByRole('button', { name: 'Usar km importados' })).toBeVisible();
  await expect(km).toHaveValue('999');
  await dialog.getByRole('button', { name: 'Usar km importados' }).click();
  await expect(km).toHaveValue('200');
  await pick(dialog, 'Padrón', '2', 0);
  await expect(km).toHaveValue('200');
  await dialog.getByLabel('Fecha', { exact: true }).fill('2026-10-01');
  await expect(km).toHaveValue('150');
  await dialog.getByLabel('Fecha', { exact: true }).fill('2026-09-01');
  await expect(km).toHaveValue('');
  await expect(
    dialog.getByText('Sin lectura para esta fecha. Indica el kilometraje.', { exact: true }),
  ).toBeVisible();
  await km.fill('0');
  await expect(km).toHaveValue('0');
});
