import { test, expect, type Page } from './officeFixture';
import { textSearch } from '../src/textSearch';

const A = '00000000-0000-4000-8000-000000000001',
  B = '00000000-0000-4000-8000-000000000002';
const root = '/app/datos/salidas/repeticiones';
const caseTypes = [
  'LIQUID_OVERUSE',
  'REPEATED',
  'CLOSE_OUTPUT',
  'REVIEW',
  'QUOTA_EXCEEDED',
  'MULTIPLE_CODES',
  'CONDITION_UNRESOLVED',
];
const priority = ['critical', 'high', 'medium', 'review', 'unknown'];
const rows = Array.from({ length: 63 }, (_, i) => ({
  id: i + 1,
  case_type: caseTypes[i % 7],
  reason_code: 'QA',
  severity: priority[i % 5],
  padron: i % 2 ? '814' : '805',
  family: i % 2 ? 'VW' : 'AG',
  component: i % 2 ? 'FILTRO ACEITE' : 'ACEITE MOTOR',
  system: 'MOTOR',
  start_date: '2026-10-01',
  end_date: '2026-10-' + String(28 - (i % 5)).padStart(2, '0'),
  start_km: 0,
  end_km: i ? 5000 : null,
  quantity_total: i === 3 ? null : i === 0 ? 0 : 4,
  unit: 'GLN',
  event_count: 12,
  codes: ['OIL-' + i + '.N'],
  median_quantity: i === 0 ? 0 : null,
  median_scope: 'fleet',
  median_sample_count: 10,
  days_between: 0,
  km_between: i === 0 ? 0 : i === 3 ? null : 5000,
  frequency_km: 10000,
  life_percent: 50,
  quota_quantity: i === 4 ? 3 : null,
  tolerance_percent: 0,
  effective_limit: i === 0 ? 0 : i === 4 ? 3 : null,
  window_km: 15000,
  excess_quantity: i === 4 ? 1 : null,
  usage_percent: i === 0 ? 0 : i === 4 ? 133.3 : null,
  incomplete: i === 3,
  issues: i === 3 ? ['Falta lectura válida de kilometraje.'] : [],
  events: Array.from({ length: 12 }, (_, j) => ({
    date: '2026-10-' + String(j + 1).padStart(2, '0'),
    work_order: 'U' + String(i).padStart(4, '0') + '-' + j,
    padron: i % 2 ? '814' : '805',
    family: i % 2 ? 'VW' : 'AG',
    component: i % 2 ? 'FILTRO ACEITE' : 'ACEITE MOTOR',
    system: 'MOTOR',
    codes: ['OIL-' + i + '.N'],
    descriptions: [
      i % 2 ? 'FILTRO ACEITE LF16015 | FLEETGUARD' : 'ACEITE RUBIA OPTIMA 3500 | 10W40 | TOTAL',
    ],
    quantity: i === 3 ? null : i === 0 ? 0 : 1,
    unit: 'GLN',
    odometer_km: i === 0 ? 0 : i === 3 ? null : j * 1000,
    frequency_km: 10000,
    condition: 'NUEVO',
  })),
}));
async function fixture(page: Page) {
  const reads: URL[] = [],
    writes: string[] = [],
    state = { latest: A, detailFails: false, listFails: false };
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method())
      ? route.fallback()
      : (writes.push(route.request().url()), route.abort()),
  );
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        active: false,
        revisions: {},
        publications: { preventive_status: { calculation_id: state.latest, status: 'updated' } },
      },
    }),
  );
  await page.route('**/preventivos/publicaciones/cobertura*', (route) => {
    reads.push(new URL(route.request().url()));
    return route.fulfill({
      json: {
        calculation_id: new URL(route.request().url()).searchParams.get('calculation_id'),
        batch_key: 'QA',
        salidas_through: '2026-10-28',
        kilometraje_through: '2026-10-28',
      },
    });
  });
  await page.route('**/analisis/salidas-repetidas**', (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const url = new URL(route.request().url());
    reads.push(url);
    const calculation = url.searchParams.get('calculation_id') || state.latest;
    if (![A, B].includes(calculation))
      return route.fulfill({ status: 404, json: { detail: 'Publicación no disponible' } });
    const all = rows.map((row) =>
      calculation === B ? { ...row, id: row.id + 1000, component: 'VERSIÓN B' } : row,
    );
    const context = {
      calculation_id: calculation,
      source_calculation_id: calculation,
      batch_key: 'QA',
      calculated_at: '2026-10-28T12:00:00Z',
    };
    if (/\/salidas-repetidas\/\d+$/.test(url.pathname)) {
      if (state.detailFails)
        return route.fulfill({
          status: 503,
          json: { detail: 'Evidencia temporalmente no disponible' },
        });
      const item = all.find((r) => r.id === Number(url.pathname.split('/').at(-1)));
      return item
        ? route.fulfill({ json: { ...context, item } })
        : route.fulfill({ status: 404, json: { detail: 'Caso ajeno a la publicación' } });
    }
    if (state.listFails)
      return route.fulfill({ status: 503, json: { detail: 'Lista temporalmente no disponible' } });
    let filtered = all.filter((r) =>
      textSearch(url.searchParams.get('query') || '').fields(
        [
          r.component,
          r.system,
          r.padron,
          r.family,
          ...r.codes,
          ...r.events.flatMap((e) => [e.work_order, ...e.descriptions]),
        ],
        true,
      ),
    );
    for (const key of ['family', 'component', 'padron', 'case_type', 'severity'] as const) {
      const values = url.searchParams.getAll(key);
      if (values.length) filtered = filtered.filter((r) => values.includes(r[key]));
    }
    if (url.searchParams.get('date_from'))
      filtered = filtered.filter((r) => r.end_date >= url.searchParams.get('date_from')!);
    if (url.searchParams.get('date_to'))
      filtered = filtered.filter((r) => r.start_date <= url.searchParams.get('date_to')!);
    filtered.sort(
      (a, b) =>
        (url.searchParams.get('sort') === 'priority'
          ? priority.indexOf(a.severity) - priority.indexOf(b.severity)
          : 0) ||
        b.end_date.localeCompare(a.end_date) ||
        b.id - a.id,
    );
    const offset = Number(url.searchParams.get('offset') || 0),
      limit = Number(url.searchParams.get('limit') || 30),
      counts: Record<string, number> = {};
    filtered.forEach((r) => (counts[r.case_type] = (counts[r.case_type] || 0) + 1));
    return route.fulfill({
      json: {
        ...context,
        rules_version: 'qa',
        items: filtered
          .slice(offset, offset + limit)
          .map((r) =>
            url.searchParams.get('include_events') === 'false' ? { ...r, events: [] } : r,
          ),
        total: filtered.length,
        offset,
        limit,
        counts,
        families: ['AG', 'VW'],
        components: ['ACEITE MOTOR', 'FILTRO ACEITE'],
        padrones: ['805', '814'],
        case_types: caseTypes.map((value) => ({
          value,
          label:
            value === 'REPEATED'
              ? 'Salida repetida'
              : value === 'LIQUID_OVERUSE'
                ? 'Líquido sobre lo habitual'
                : value,
        })),
        severities: priority.map((value) => ({
          value,
          label:
            (
              { critical: 'Crítico', high: 'Alto', medium: 'Medio', review: 'Revisar' } as Record<
                string,
                string
              >
            )[value] || value,
        })),
      },
    });
  });
  return { reads, writes, state };
}

test('priority, complete pages, whole row, evidence pages, reload and keyboard focus', async ({
  page,
}) => {
  const { reads, writes } = await fixture(page);
  await page.goto(root);
  await expect(page.getByRole('heading', { level: 1, name: 'Repeticiones' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
  await expect(page).toHaveURL(new RegExp('repeatedCalculation=' + A));
  await expect(page.locator('.repetitions-table tbody tr')).toHaveCount(25);
  await expect(page.locator('.repetitions-table tbody tr').first()).toContainText('Crítico');
  expect(reads.some((u) => /\/salidas-repetidas\/\d+$/.test(u.pathname))).toBe(false);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page.getByRole('navigation', { name: 'Páginas de casos' })).toContainText(
    '26–50 de 63',
  );
  await page.locator('.repetitions-table tbody tr').first().locator('td').nth(1).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  const id = new URL(page.url()).searchParams.get('repeatedCase');
  await expect(dialog.locator('.repetitions-evidence li')).toHaveCount(10);
  await dialog.getByRole('button', { name: 'Siguientes', exact: true }).click();
  await expect(dialog.locator('.repetitions-evidence li')).toHaveCount(2);
  await expect(page).toHaveURL(/offset=25/);
  await page.reload();
  await expect(dialog.locator('.repetitions-evidence li')).toHaveCount(2);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(page.locator('#repetition-' + id)).toBeFocused();
  await page.locator('#repetition-' + id).press('Enter');
  await expect(dialog).toBeVisible();
  await page.mouse.click(5, 5);
  await expect(dialog).toHaveCount(0);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page.locator('.repetitions-table tbody tr')).toHaveCount(13);
  await expect(page.locator('.repetitions-table tbody tr').last()).toContainText('unknown');
  expect(writes).toHaveLength(0);
});

test('wildcards, period, multiple filters, ordering and clearing operate on the full list', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(root + '?offset=25');
  await page.getByRole('textbox', { name: 'Buscar', exact: true }).fill('*aceite*total*');
  await expect(page.getByRole('navigation', { name: 'Páginas de casos' })).toContainText(
    '1–25 de 32',
  );
  await expect(page).not.toHaveURL(/offset=25/);
  await page.getByRole('button', { name: 'Padrón', exact: true }).click();
  await page.getByRole('checkbox', { name: '805', exact: true }).check();
  await page.getByRole('button', { name: 'Padrón', exact: true }).click();
  await expect(page.getByRole('navigation', { name: 'Páginas de casos' })).toContainText('de 32');
  await page.getByRole('button', { name: 'Más filtros', exact: true }).click();
  await page.getByRole('combobox', { name: 'Ordenar casos' }).selectOption('date_desc');
  await expect(page.getByText('Más recientes primero', { exact: true }).last()).toBeVisible();
  await page.getByRole('textbox', { name: 'Desde', exact: true }).fill('2026-11-01');
  await expect(page.getByText('Sin casos para esta consulta', { exact: true })).toBeVisible();
  await page.getByRole('textbox', { name: 'Hasta', exact: true }).fill('2026-10-01');
  await expect(page.getByRole('alert')).toContainText('Revisa el período');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByRole('navigation', { name: 'Páginas de casos' })).toContainText('de 63');
  await expect(page.getByRole('combobox', { name: 'Ordenar casos' })).toHaveValue('priority');
});

test('pinned calculation, explicit refresh and freshness use the same publication', async ({
  page,
}) => {
  const { state, reads } = await fixture(page);
  await page.goto(root + '?repeatedCalculation=' + A + '&offset=25');
  state.latest = B;
  await page.reload();
  await expect(page.getByText('Hay una versión más reciente.', { exact: false })).toBeVisible();
  await expect(page.locator('.repetitions-table')).not.toContainText('VERSIÓN B');
  const icon = page.getByRole('button', {
    name: 'Actualización de Salidas y Kilometraje',
    exact: true,
  });
  await icon.focus();
  await expect(page.getByRole('tooltip')).toContainText('28 oct. 2026');
  expect(
    reads
      .filter((u) => u.pathname.endsWith('/cobertura'))
      .map((u) => u.searchParams.get('calculation_id')),
  ).toContain(A);
  await icon.press('Escape');
  await page
    .locator('.page-heading')
    .getByRole('button', { name: 'Actualizar datos', exact: true })
    .click();
  await expect(page).toHaveURL(new RegExp('repeatedCalculation=' + B));
  await expect(page).not.toHaveURL(/offset=25/);
  await expect(page.locator('.repetitions-table')).toContainText('VERSIÓN B');
  await page.locator('.repetitions-trigger').first().click();
  await expect(page.getByRole('dialog')).toContainText('VERSIÓN B');
});

test('case-specific evidence, zero/null, isolated retry, safe return and mobile layouts', async ({
  page,
}) => {
  const { state, writes } = await fixture(page);
  await page.goto(root + '?query=U0000');
  state.detailFails = true;
  await page.locator('.repetitions-trigger').first().click();
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText(
    'Evidencia temporalmente no disponible',
  );
  state.detailFails = false;
  await page.getByRole('dialog').getByRole('button', { name: 'Reintentar', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText('Líquido sobre lo habitual');
  await expect(dialog.locator('.repetitions-hero')).toContainText('0 GLN');
  await expect(dialog.locator('.repetitions-event-context').first()).toContainText('0 km');
  const trail = new URL(page.url());
  const actions = dialog.locator('footer.repetitions-actions');
  const bus = actions.getByRole('link', { name: 'Abrir ficha del bus', exact: true });
  const component = actions.getByRole('link', { name: 'Configurar componente', exact: true });
  await expect(bus).toHaveClass('button secondary');
  await expect(component).toHaveClass('text-button');
  for (const link of [bus, component]) {
    const href = new URL((await link.getAttribute('href'))!, trail);
    expect(href.searchParams.get('repeatedReturn')).toBe(trail.pathname + trail.search);
  }
  await dialog.getByText('Referencia del caso', { exact: true }).click();
  await expect(dialog).toContainText('Mediana de flota');
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    expect((await dialog.boundingBox())!.width).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  const before = new URL(page.url());
  await dialog.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await page.goto(
    '/app/mantenimiento/planes?repeatedReturn=' +
      encodeURIComponent(before.pathname + before.search),
  );
  await page.getByRole('link', { name: 'Volver a Repeticiones', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.goto(root + '?query=U0001');
  await page.locator('.repetitions-trigger').first().click();
  await expect(dialog).toContainText('Recorrido entre salidas');
  await expect(dialog).toContainText('5,000 km');
  await page.goto(root + '?query=U0003');
  await page.locator('.repetitions-trigger').first().click();
  await expect(dialog).toContainText('Cantidad no comparable');
  await expect(dialog).toContainText('Falta lectura válida');
  await expect(dialog).toContainText('Sin lectura de km');
  await page.goto(root + '?repeatedCalculation=invalid');
  await expect(page.getByRole('alert')).toContainText('La versión indicada no es válida');
  await page.getByRole('button', { name: 'Abrir versión actual', exact: true }).click();
  await expect(page.locator('.repetitions-trigger')).toHaveCount(25);
  expect(writes).toHaveLength(0);
});

test('list failure retries independently and history recovers filters and pages', async ({
  page,
}) => {
  const { state, writes } = await fixture(page);
  state.listFails = true;
  await page.goto(root);
  await expect(page.getByRole('alert')).toContainText('Lista temporalmente no disponible');
  state.listFails = false;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.locator('.repetitions-trigger')).toHaveCount(25);
  await page.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(page).toHaveURL(/offset=25/);
  await page.getByRole('button', { name: 'Más filtros', exact: true }).click();
  await page.getByRole('combobox', { name: 'Ordenar casos' }).selectOption('date_desc');
  await expect(page).not.toHaveURL(/offset=25/);
  await page.goBack();
  await expect(page).toHaveURL(/offset=25/);
  await page.goForward();
  await expect(page.getByRole('combobox', { name: 'Ordenar casos' })).toHaveValue('date_desc');
  await page.goto('/app/analisis/salidas-repetidas?layout=classic');
  await expect(page.locator('.repetitions-trigger')).toHaveCount(25);
  expect(writes).toHaveLength(0);
});
