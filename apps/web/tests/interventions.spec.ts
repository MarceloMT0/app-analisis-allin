import { test, expect } from './officeFixture';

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
        campaigns.push({ ...route.request().postDataJSON(), id: 'campaign-qa', version: 1 });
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
  await page.goto('/app/ficha/intervenciones');
  await page.getByRole('button', { name: 'Nueva campaña', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Nombre de la campaña').fill('Radiadores QA');
  await dialog
    .getByRole('combobox', { name: 'Componente', exact: true })
    .selectOption({ label: 'RADIADOR · REFRIGERACION' });
  await dialog.getByRole('button', { name: 'Personalizar km', exact: true }).click();
  await dialog.getByLabel('Vida personalizada (km)').fill('10000');
  await expect(dialog.getByLabel('Cantidad', { exact: true })).toHaveValue('1');
  await dialog.getByLabel('Cantidad', { exact: true }).fill('6');
  await dialog.getByRole('button', { name: '+ Componente', exact: true }).click();
  await dialog
    .getByRole('combobox', { name: 'Componente', exact: true })
    .nth(1)
    .selectOption({ label: 'TANQUE · REFRIGERACION' });
  await dialog.getByRole('combobox', { name: 'Trabajo', exact: true }).nth(1).selectOption('new');
  await dialog.getByRole('button', { name: 'Guardar campaña' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(campaigns).toHaveLength(1);
  expect(campaigns[0]).toMatchObject({ items: [{ quantity: 6 }, { quantity: 1 }] });
  await page.getByRole('button', { name: 'Añadir padrones' }).click();
  await dialog.getByRole('combobox', { name: 'Padrón', exact: true }).selectOption('1');
  await expect(dialog.getByLabel('Cantidad', { exact: true }).first()).toHaveValue('6');
  await dialog.getByLabel('Cantidad', { exact: true }).first().fill('4');
  await expect(dialog.getByText('20,000 km', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Personalizar km', exact: true }).click();
  await expect(dialog.getByLabel('Vida personalizada (km)').nth(1)).toHaveValue('20000');
  await dialog.getByLabel('Vida personalizada (km)').nth(1).fill('25000');
  await dialog.getByRole('button', { name: 'Usar automática', exact: true }).nth(1).click();
  await expect(dialog.getByText('20,000 km', { exact: true })).toBeVisible();

  await expect(dialog.getByLabel('Kilometraje al intervenir')).toHaveValue('10000');
  await dialog.getByRole('button', { name: '+ Padrón' }).click();
  await dialog.getByRole('combobox', { name: 'Padrón', exact: true }).nth(1).selectOption('2');
  await dialog.getByLabel('Kilometraje al intervenir').nth(1).fill('12000');
  await dialog.getByLabel('Observación general').fill('Proveedor externo');
  await dialog.getByRole('button', { name: 'Registrar y actualizar vencimientos' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(executions).toHaveLength(1);
  expect(executions[0]).toMatchObject({
    campaign_id: 'campaign-qa',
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
  await page.goto('/app/ficha/intervenciones');
  await page.getByRole('button', { name: 'Nueva campaña', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog
    .getByRole('combobox', { name: 'Componente', exact: true })
    .selectOption({ label: 'ABRAZADERA DE MUELLE · Sistema por definir' });
  await expect(
    dialog.getByText('Selecciona un padrón de referencia', { exact: true }),
  ).toBeVisible();
  await dialog
    .getByRole('combobox', { name: 'Padrón de referencia (opcional)', exact: true })
    .selectOption('1');
  await expect(dialog.getByText('Sin frecuencia configurada', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Según cada padrón', { exact: true })).toHaveCount(0);
  await expect(dialog.getByRole('combobox', { name: 'Trabajo', exact: true })).toHaveText(
    'ReparaciónReemplazo nuevo',
  );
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
  await page.getByRole('button', { name: 'Registrar intervención', exact: true }).click();
  const dialog = page.getByRole('dialog');
  const km = dialog.getByLabel('Kilometraje al intervenir');
  await dialog.getByRole('combobox', { name: 'Padrón', exact: true }).selectOption('1');
  await km.fill('999');
  releaseReading();
  await expect(dialog.getByRole('button', { name: 'Usar km importados' })).toBeVisible();
  await expect(km).toHaveValue('999');
  await dialog.getByRole('button', { name: 'Usar km importados' }).click();
  await expect(km).toHaveValue('200');
  await dialog.getByRole('combobox', { name: 'Padrón', exact: true }).selectOption('2');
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
