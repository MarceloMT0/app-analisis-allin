import { expect, test, type Page } from './officeFixture';

const stateOptions = [
  { value: 'vencido', label: 'Vencido' },
  { value: 'proximo', label: 'Próximo' },
  { value: 'al_dia', label: 'Al día' },
  { value: 'sin_plan', label: 'Sin plan' },
  { value: 'revisar', label: 'Revisar' },
  { value: 'sin_registro', label: 'Sin registro' },
];

async function fixture(page: Page) {
  const requests: URL[] = [];
  const writes: string[] = [];
  // Explicit synthetic server results; no calls to the real database.
  const cases = [
    ['Vencido MP1', 'MP1', 'vencido'],
    ['Proximo MP2', 'MP2', 'proximo'],
    ['Al dia', 'MP3', 'al_dia'],
    ['Revisar', 'MP10', 'revisar'],
    ['Sin plan de mantenimiento', '', 'sin_plan'],
    ['Sin registro', '', 'sin_registro'],
    ['Corresponde MP4', 'MP4', 'vencido'],
    ['Inoperativo', 'MP2', ''],
  ];
  const fleet = Array.from({ length: 64 }, (_, i) => ({
    padron: 'QA-' + String(i).padStart(3, '0'),
    plate: 'PLACA-' + i,
    family: i < 32 ? 'Familia A' : 'Familia B',
    operational_status: 'OPERATIVO',
    preventive_state: cases[i % 8][0],
    next_maintenance_type: cases[i % 8][1],
    filterGroup: cases[i % 8][2],
    remaining_km: 100,
  }));
  await page.route('**/preventivos/**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    if (route.request().method() !== 'GET') {
      writes.push(route.request().url());
      return route.abort();
    }
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/publicaciones/estado'))
      return route.fulfill({
        json: {
          batch_key: 'QA',
          revisions: {},
          active: false,
          import: null,
          publications: { preventive_status: { calculation_id: 'qa', status: 'updated' } },
        },
      });
    requests.push(url);
    const p = url.searchParams;
    const states = p.getAll('states'),
      mps = p.getAll('next_mp');
    const query = p.get('query') || '',
      families = p.getAll('family');
    const filtered = fleet.filter(
      (v) =>
        (!states.length || states.includes(v.filterGroup)) &&
        (!mps.length || mps.includes(v.next_maintenance_type)) &&
        (!query || v.padron.includes(query)) &&
        (!families.length || families.includes(v.family)),
    );
    const sort = p.get('sort') || 'padron_asc';
    const priority = ['vencido', 'proximo', 'revisar', 'sin_registro', 'sin_plan', 'al_dia', ''];
    const ordered = [...filtered].sort((a, b) => {
      if (sort === 'padron_desc') return b.padron.localeCompare(a.padron);
      if (sort === 'priority') {
        return (
          priority.indexOf(a.filterGroup) - priority.indexOf(b.filterGroup) ||
          a.remaining_km - b.remaining_km ||
          a.padron.localeCompare(b.padron)
        );
      }
      if (sort === 'remaining_desc') {
        return b.remaining_km - a.remaining_km || a.padron.localeCompare(b.padron);
      }
      if (sort === 'remaining_asc') {
        return a.remaining_km - b.remaining_km || a.padron.localeCompare(b.padron);
      }
      return a.padron.localeCompare(b.padron);
    });
    const offset = Number(p.get('offset') || 0);
    return route.fulfill({
      json: {
        items: ordered.slice(offset, offset + 25),
        total: filtered.length,
        fleet_total: 64,
        alert_total: 0,
        attention_total: 24,
        offset,
        limit: 25,
        families: ['Familia A', 'Familia B'],
        states: cases.map((c) => c[0]),
        state_options: stateOptions,
        next_mps: ['MP1', 'MP2', 'MP3', 'MP4', 'MP10'],
        sort_options: [
          { value: 'padron_asc', label: 'Padrón: A a Z' },
          { value: 'padron_desc', label: 'Padrón: Z a A' },
          { value: 'priority', label: 'Prioridad de atención' },
          { value: 'remaining_asc', label: 'Km restantes: menor a mayor' },
          { value: 'remaining_desc', label: 'Km restantes: mayor a menor' },
        ],
        batch_key: 'QA',
        calculation_id: 'qa',
        calculated_at: '2026-09-04T15:00:00Z',
        pending_jobs: 0,
        running_jobs: 0,
        latest_job_status: null,
      },
    });
  });
  await page.goto('/app/preventivos/vehiculos');
  await expect(
    page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-000' }),
  ).toBeVisible();
  return { requests, writes };
}

test('two multi-select filters combine, clear separately and reset pagination', async ({
  page,
}) => {
  const { requests, writes } = await fixture(page);
  const state = page.getByRole('button', { name: 'Estado', exact: true });
  const mp = page.getByRole('button', { name: 'Próximo MP', exact: true });
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(
    page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-025' }),
  ).toBeVisible();
  await state.click();
  const group = page.getByRole('group', { name: 'Opciones de Estado' });
  await expect(group.getByRole('checkbox')).toHaveCount(6);
  await expect(group).not.toContainText('MP1');
  await group.getByLabel('Vencido', { exact: true }).check();
  await group.getByLabel('Próximo', { exact: true }).check();
  await expect(page.getByRole('status')).toHaveText('24 buses');
  await expect(page.getByRole('button', { name: 'Anterior', exact: true })).toBeDisabled();
  await expect(state).toContainText('Próximo, Vencido');
  await mp.click();
  await expect(group).toHaveCount(0);
  const mpGroup = page.getByRole('group', { name: 'Opciones de Próximo MP' });
  await mpGroup.getByLabel('MP1', { exact: true }).check();
  await mpGroup.getByLabel('MP2', { exact: true }).check();
  await expect(page.getByRole('status')).toHaveText('16 buses');
  expect(requests.at(-1)?.searchParams.getAll('states')).toEqual(['proximo', 'vencido']);
  expect(requests.at(-1)?.searchParams.getAll('next_mp')).toEqual(['MP1', 'MP2']);
  await page.keyboard.press('Escape');
  await expect(mp).toBeFocused();
  await expect(mpGroup).toHaveCount(0);
  await page.getByRole('button', { name: 'Actualizar datos' }).click();
  await expect(page.getByRole('status')).toHaveText('16 buses');
  await state.click();
  await group.getByRole('button', { name: 'Quitar selección' }).click();
  await expect(page.getByRole('status')).toHaveText('24 buses'); // MP2 includes Inoperativo
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByRole('status')).toHaveText('64 buses');
  await expect(state).toContainText('Todos los estados');
  await expect(mp).toContainText('Todos los MP');
  expect(requests.at(-1)?.searchParams.getAll('states')).toEqual([]);
  expect(requests.at(-1)?.searchParams.getAll('next_mp')).toEqual([]);
  expect(writes).toEqual([]);
});

test('option rows toggle from text or padding, stay open and search all filters by name', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  await page.getByRole('button', { name: 'Estado', exact: true }).click();
  const group = page.getByRole('group', { name: 'Opciones de Estado' });
  const row = group.locator('label').filter({ hasText: /^Vencido$/ });
  const box = await row.boundingBox();
  // Right padding, away from both the checkbox and the option text.
  await row.click({ position: { x: box!.width - 8, y: box!.height / 2 } });
  await expect(group.getByRole('checkbox', { name: 'Vencido', exact: true })).toBeChecked();
  await expect(group).toBeVisible();
  await group.getByText('Próximo', { exact: true }).click();
  await expect(group.getByRole('checkbox', { name: 'Próximo', exact: true })).toBeChecked();
  await expect(group).toBeVisible();
  await expect(page.getByRole('status')).toHaveText('24 buses');
  const search = group.getByRole('searchbox', { name: 'Buscar opciones de Estado' });
  await search.fill('PROXIMO');
  await expect(group.getByRole('checkbox')).toHaveCount(1);
  await expect(group.getByRole('checkbox', { name: 'Próximo', exact: true })).toBeChecked();
  await search.fill('registro sin');
  await expect(group.getByRole('checkbox')).toHaveCount(1);
  await expect(group.getByRole('checkbox', { name: 'Sin registro', exact: true })).toBeVisible();
  await search.fill('no existe');
  await search.fill('*reg*');
  await expect(group.getByRole('checkbox')).toHaveCount(1);
  await search.fill('reg*');
  await expect(group.getByText('Sin coincidencias')).toBeVisible();
  await search.fill('*registro*sin*');
  await expect(group.getByText('Sin coincidencias')).toBeVisible();
  await search.fill('no existe');
  await expect(group.getByText('Sin coincidencias')).toBeVisible();
  await search.fill('');
  await expect(group.locator('input:checked')).toHaveCount(2);
  await group.getByText('Vencido', { exact: true }).click();
  await expect(group.getByRole('checkbox', { name: 'Vencido', exact: true })).not.toBeChecked();
  await expect(group).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(group).toBeHidden();
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await expect(page.getByRole('searchbox', { name: 'Buscar opciones de Familia' })).toBeVisible();
  expect(writes).toEqual([]);
});

test.describe('touch selection', () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });
  test('tapping names keeps the filter open for multiple choices', async ({ page }) => {
    const { writes } = await fixture(page);
    await page.getByRole('button', { name: 'Filtros', exact: true }).tap();
    await page.getByRole('button', { name: 'Estado', exact: true }).tap();
    const group = page.getByRole('group', { name: 'Opciones de Estado' });
    await group.getByText('Vencido', { exact: true }).tap();
    await group.getByText('Próximo', { exact: true }).tap();
    await expect(group.locator('input:checked')).toHaveCount(2);
    await expect(group).toBeVisible();
    await group.getByRole('searchbox').fill('proximo');
    await expect(group.getByRole('checkbox')).toHaveCount(1);
    await expect(group.getByRole('checkbox')).toBeChecked();
    expect(writes).toEqual([]);
  });
});

test('sorting applies to the complete result and resets pagination', async ({ page }) => {
  const { requests, writes } = await fixture(page);
  const sort = page.getByLabel('Ordenar por', { exact: true });
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(
    page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-025' }),
  ).toBeVisible();
  await sort.selectOption('padron_desc');
  await expect(
    page.getByRole('button', { name: 'Abrir próximo MP del padrón QA-063' }),
  ).toBeVisible();
  await expect(page.getByRole('button', { name: 'Anterior', exact: true })).toBeDisabled();
  expect(requests.at(-1)?.searchParams.get('sort')).toBe('padron_desc');
  await sort.selectOption('priority');
  await expect(sort).toHaveValue('priority');
  expect(requests.at(-1)?.searchParams.get('sort')).toBe('priority');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(sort).toHaveValue('priority');
  expect(writes).toEqual([]);
});

test('families combine with state, retain selection and clear only their own filter', async ({
  page,
}) => {
  const { requests, writes } = await fixture(page);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  const families = page.getByRole('group', { name: 'Opciones de Familia' });
  await families.getByRole('checkbox', { name: 'Familia A', exact: true }).check();
  await expect(page.getByRole('status')).toHaveText('32 buses');
  await families.getByRole('checkbox', { name: 'Familia B', exact: true }).check();
  await expect(page.getByRole('status')).toHaveText('64 buses');
  expect(requests.at(-1)!.searchParams.getAll('family')).toEqual(['Familia A', 'Familia B']);
  expect(requests.at(-1)!.searchParams.get('offset')).toBe('0');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Estado', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Vencido', exact: true }).check();
  await expect(page.getByRole('status')).toHaveText('16 buses');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await expect(families.locator('input:checked')).toHaveCount(2);
  await families.getByRole('button', { name: 'Quitar selección' }).click();
  await expect(page.getByRole('button', { name: 'Estado', exact: true })).toContainText('Vencido');
  await expect.poll(() => requests.at(-1)!.searchParams.getAll('family')).toEqual([]);
  expect(writes).toEqual([]);
});

test('keyboard, no results, search/family combination and mobile dropdown geometry', async ({
  page,
}) => {
  const { writes } = await fixture(page);
  const state = page.getByRole('button', { name: 'Estado', exact: true });
  const mp = page.getByRole('button', { name: 'Próximo MP', exact: true });
  await state.focus();
  await page.keyboard.press('Space');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('searchbox', { name: 'Buscar opciones de Estado' })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('checkbox', { name: 'Vencido', exact: true })).toBeFocused();
  await page.keyboard.press('Space');
  await page.keyboard.press('Escape');
  await expect(state).toBeFocused();
  await mp.click();
  await page.getByRole('checkbox', { name: 'MP3', exact: true }).check();
  await page.keyboard.press('Escape');
  await expect(page.getByText('No hay buses para estos filtros.')).toBeVisible();
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Familia B', exact: true }).check();
  await page.keyboard.press('Escape');
  await page.getByLabel('Buscar por padrón o placa').fill('QA-032');
  await state.click();
  await page.getByRole('checkbox', { name: 'Vencido', exact: true }).check();
  await expect(page.getByRole('status')).toHaveText('1 buses');
  await page.screenshot({ path: 'test-results/filters-desktop.png' });
  await page.keyboard.press('Escape');
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(state).toBeHidden();
  await expect(page.getByLabel('Buscar por padrón o placa')).toBeVisible();
  const panelToggle = page.getByRole('button', { name: 'Filtros 2', exact: true });
  await panelToggle.click();
  await state.click();
  await page.getByRole('checkbox', { name: 'Sin registro', exact: true }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'test-results/filters-mobile.png' });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const menu = await page.getByRole('group', { name: 'Opciones de Estado' }).boundingBox();
  expect(menu!.x).toBeGreaterThanOrEqual(0);
  expect(menu!.x + menu!.width).toBeLessThanOrEqual(390);
  await page.keyboard.press('Escape');
  await expect(state).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(panelToggle).toBeFocused();
  await expect(state).toBeHidden();
  await page.getByRole('button', { name: 'Quitar Familia: Familia B' }).click();
  await expect(page.getByRole('button', { name: 'Quitar Estado: Vencido' })).toBeVisible();
  await expect(page).not.toHaveURL(/family=/);
  await expect(page).toHaveURL(/states=vencido/);
  expect(writes).toEqual([]);
});
