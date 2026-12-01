import { deferResponse, openNavigation, openView } from './navigationHelpers';
import { expect, test, type Page } from './officeFixture';
import { workspaceFixture } from './workspaceFixture';

const item = {
  code: '2801.0011.N',
  erp_name: 'ACEITE AVANTGARDE SAE 50 R0125 | LUKOIL',
  erp_description: 'ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90',
  erp_movement_count: 14,
  erp_last_movement_date: '2026-08-28',
  erp_description_variants: 1,
  imported_component: 'ACEITE MOTOR',
  imported_system: 'SISTEMAS GENERALES',
  effective_component: 'ACEITE MOTOR',
  effective_system: 'SISTEMAS GENERALES',
  equivalent_codes: [],
  families: ['FAMILIA A'],
  activities: ['CAMBIAR ACEITE DE CAJA'],
  plan_usages: [
    {
      source_row: 33,
      family: 'FAMILIA A',
      activity: 'CAMBIAR ACEITE DE CAJA',
      activity_types: ['CAMBIO'],
      maintenance_types: ['MP4'],
      frequency_km: 60000,
    },
  ],
  frequency_km: 60000,
  status: 'conflict',
  issues: ['El maestro contiene clasificaciones diferentes para el mismo código.'],
  observations: [
    {
      kind: 'classification_conflict' as const,
      message: 'El maestro contiene clasificaciones diferentes para el mismo código.',
      family: '',
      activity: '',
      source_row: null,
    },
  ],
  classification_version: null,
  affected_vehicle_count: 7,
};

const erpDescriptions = [
  {
    description: 'ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90',
    movement_count: 14,
    last_movement_date: '2026-08-28',
  },
];

const controlledGroup = {
  component: 'ACEITE MOTOR',
  system: 'SISTEMAS GENERALES',
  systems: ['SISTEMAS GENERALES'],
  codes: ['0109.0012.N', '2801.0011.N'],
  families: ['FAMILIA A'],
  issues: [],
  affected_vehicle_count: 7,
};

const secondItem = {
  ...item,
  code: '0109.0012.N',
  erp_name: 'ACEITE DE TRANSMISIÓN',
  erp_description: null,
  erp_movement_count: 0,
  erp_last_movement_date: null,
  erp_description_variants: 0,
  activities: ['CAMBIAR ACEITE'],
  status: 'correct' as const,
  issues: [],
};

async function fixture(page: Page, options: { liquidQuota?: boolean } = {}) {
  const writes: unknown[] = [];
  let savedControlled: Record<string, unknown> | null = null;
  let substituteCodes = ['2801.0012.N', '2801.0013.N'];
  let substituteVersion: number | null = null;
  const outputQuotaPolicies = options.liquidQuota
    ? [
        {
          family: 'FAMILIA A',
          policy_type: 'liquid' as const,
          unit: 'GL',
          quota_quantity: null,
          window_km: 15000,
          tolerance_percent: 20,
          minimum_samples: 10,
          effective_limit: null,
          reason: 'Cupo líquido de prueba.',
          version: 1,
        },
      ]
    : [];
  await page.route('**/preventivos/**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === '/preventivos/panel') {
      return route.fulfill({
        json: {
          items: [],
          total: 0,
          fleet_total: 7,
          alert_total: 0,
          offset: 0,
          limit: 25,
          families: ['FAMILIA A'],
          states: [],
          state_options: [],
          next_mps: [],
          sort_options: [{ value: 'padron_asc', label: 'Padrón: A a Z' }],
          batch_key: 'QA',
          calculated_at: '2026-09-05T10:00:00Z',
          calculation_id: 'qa',
          pending_jobs: 0,
          running_jobs: 0,
          latest_job_status: null,
        },
      });
    }
    if (url.pathname === '/preventivos/componentes/historial') {
      return route.fulfill({ json: [] });
    }
    if (url.pathname === '/preventivos/componentes/planes/sustitutos') {
      const payload = request.postDataJSON();
      writes.push(payload);
      substituteCodes = payload.substitute_codes;
      substituteVersion = (substituteVersion ?? 0) + 1;
      return route.fulfill({
        json: {
          primary_code: payload.primary_code,
          substitute_codes: substituteCodes,
          version: substituteVersion,
        },
      });
    }
    if (url.pathname === '/preventivos/componentes/planes') {
      return route.fulfill({
        json: {
          family: 'FAMILIA A',
          families: ['FAMILIA A'],
          maintenance_types: ['MP0', 'MP1', 'MP2', 'MP3', 'MP4', 'MP5'],
          vehicle_count: 7,
          sequence_steps: [
            {
              current_maintenance: 'MP1',
              next_maintenance: 'MP2',
              interval_km: 15000,
              imported_interval_km: 15000,
              override_version: null,
            },
            {
              current_maintenance: 'MP2',
              next_maintenance: 'MP3',
              interval_km: 15000,
              imported_interval_km: 15000,
              override_version: null,
            },
            {
              current_maintenance: 'MP3',
              next_maintenance: 'MP4',
              interval_km: 15000,
              imported_interval_km: 15000,
              override_version: null,
            },
            {
              current_maintenance: 'MP4',
              next_maintenance: 'MP1',
              interval_km: 15000,
              imported_interval_km: 15000,
              override_version: null,
            },
          ],
          special_maintenances: [
            {
              base_maintenance: 'MP4',
              special_maintenance: 'MP5',
              milestone_km: 120000,
              repetition_km: 240000,
              tolerance_km: 7500,
            },
          ],
          activities: [
            {
              family: 'FAMILIA A',
              activity: 'CAMBIAR ACEITE DE CAJA',
              component: 'ACEITE MOTOR',
              system: 'SISTEMAS GENERALES',
              activity_role: 'change',
              activity_types: ['CAMBIO'],
              maintenance_types: ['MP4'],
              codes: ['2801.0011.N'],
              frequency_km: 60000,
              frequency_role: 'component_interval',
              conflicting: false,
              source_rows: [33],
              parts: [
                {
                  code: '2801.0011.N',
                  associated_codes: substituteCodes,
                  substitution_version: substituteVersion,
                  description: 'Aceite SAE 50',
                  component: 'ACEITE MOTOR',
                  quantity_by_mp: { MP4: 2.5 },
                  unit: 'L',
                  source_row: 33,
                },
              ],
            },
            {
              family: 'FAMILIA A',
              activity: 'CAMBIAR ACEITE DE CAJA',
              component: 'FILTRO ACEITE',
              system: 'SISTEMAS GENERALES',
              activity_role: 'change',
              activity_types: ['CAMBIO'],
              maintenance_types: ['MP4'],
              codes: ['3004.0059.N'],
              frequency_km: 60000,
              frequency_role: 'component_interval',
              conflicting: false,
              source_rows: [34],
              parts: [
                {
                  code: '3004.0059.N',
                  associated_codes: [],
                  description: 'Filtro principal',
                  component: 'FILTRO ACEITE',
                  quantity_by_mp: { MP4: 1 },
                  unit: 'UN',
                  source_row: 34,
                },
              ],
            },
            {
              family: 'FAMILIA A',
              activity: 'AJUSTAR TURBO Y CAMBIAR SI CORRESPONDE',
              component: 'TURBO',
              system: 'SISTEMAS GENERALES',
              activity_role: 'change',
              activity_types: ['CAMBIO', 'INSPECCION'],
              maintenance_types: ['MP4'],
              codes: ['0204.5605.N'],
              frequency_km: 60000,
              frequency_role: 'component_interval',
              conflicting: false,
              source_rows: [35],
            },
            {
              family: 'FAMILIA A',
              activity: 'REVISAR SOPORTES DE MOTOR',
              component: 'SOPORTE MOTOR',
              system: 'MOTOR',
              activity_role: 'review',
              activity_types: ['INSPECCION'],
              maintenance_types: ['MP4'],
              codes: ['2202.0005.N'],
              frequency_km: 60000,
              frequency_role: 'component_interval',
              conflicting: false,
              source_rows: [36],
            },
            {
              family: 'FAMILIA A',
              activity: 'VERIFICAR FRENOS',
              component: 'FORRO DELANTERO',
              system: 'FRENOS',
              activity_role: 'review',
              activity_types: ['INSPECCION'],
              maintenance_types: ['MP4'],
              codes: ['2603.0007.N'],
              frequency_km: 30000,
              frequency_role: 'component_interval',
              conflicting: false,
              source_rows: [37],
            },
            {
              family: 'FAMILIA A',
              activity: 'VERIFICAR FRENOS',
              component: 'FORRO POSTERIOR',
              system: 'FRENOS',
              activity_role: 'review',
              activity_types: ['INSPECCION'],
              maintenance_types: ['MP4'],
              codes: ['2603.0027.N'],
              frequency_km: 30000,
              frequency_role: 'component_interval',
              conflicting: false,
              source_rows: [38],
            },
          ],
          batch_key: 'QA',
        },
      });
    }
    if (url.pathname === '/preventivos/componentes/planes/secuencia/intervalo') {
      writes.push(request.postDataJSON());
      return route.fulfill({
        json: {
          current_maintenance: 'MP1',
          next_maintenance: 'MP2',
          interval_km: 18000,
          imported_interval_km: 15000,
          override_version: 1,
        },
      });
    }
    if (url.pathname === '/preventivos/componentes/agrupados/correccion') {
      const body = request.postDataJSON();
      writes.push(body);
      savedControlled = {
        group: {
          ...controlledGroup,
          component: body.component,
          system: body.system,
          systems: [body.system],
          codes: body.codes,
        },
        codes: body.codes.map((code: string) => ({
          item: {
            ...item,
            code,
            effective_component: body.component,
            effective_system: body.system,
          },
          erp_descriptions: code === item.code ? erpDescriptions : [],
        })),
        frequencies: body.frequencies.length
          ? body.frequencies.map((value: object) => ({
              ...value,
              conflicting: false,
              override_version: 1,
            }))
          : (savedControlled?.frequencies ?? [
              {
                family: 'FAMILIA A',
                frequency_km: 60000,
                conflicting: false,
                override_version: null,
              },
            ]),
        classification_versions: Object.fromEntries(body.codes.map((code: string) => [code, 1])),
        is_in_plan: true,
        available_families: ['FAMILIA A'],
        independent_policy: null,
        output_quota_policies: body.output_quota_policies.map(
          (value: { expected_version: number | null }) => ({
            ...value,
            version: (value.expected_version ?? 0) + 1,
            effective_limit: null,
            reason: '',
          }),
        ),
      };
      return route.fulfill({ json: savedControlled });
    }
    if (url.pathname === '/preventivos/componentes/agrupados/detalle') {
      if (savedControlled) return route.fulfill({ json: savedControlled });
      return route.fulfill({
        json: {
          group: controlledGroup,
          codes: [
            { item: secondItem, erp_descriptions: [] },
            { item, erp_descriptions: erpDescriptions },
          ],
          frequencies: [
            {
              family: 'FAMILIA A',
              frequency_km: 60000,
              conflicting: false,
              override_version: null,
            },
          ],
          classification_versions: { '0109.0012.N': null, '2801.0011.N': null },
          is_in_plan: true,
          available_families: ['FAMILIA A'],
          independent_policy: null,
          output_quota_policies: outputQuotaPolicies,
        },
      });
    }
    if (url.pathname === '/preventivos/componentes/agrupados') {
      return route.fulfill({
        json: {
          items: [controlledGroup],
          total: 1,
          offset: 0,
          limit: 50,
          systems: ['SISTEMAS GENERALES', 'MOTOR'],
          families: ['FAMILIA A'],
          batch_key: 'QA',
        },
      });
    }
    if (url.pathname.endsWith('/clasificacion-variantes')) {
      return route.fulfill({
        json: { variants: [], current_variant_id: null, policy_version: null },
      });
    }
    if (url.pathname === '/preventivos/componentes/2801.0011.N/correccion') {
      writes.push(request.postDataJSON());
      return route.fulfill({
        json: {
          item: {
            ...item,
            effective_component: 'ACEITE CAJA',
            effective_system: 'TRANSMISION',
            status: 'corrected',
            classification_version: 1,
          },
          classification_id: '11111111-1111-1111-1111-111111111111',
          classification_reason: 'La salida corresponde a la caja.',
          frequency_overrides: [],
          erp_descriptions: erpDescriptions,
        },
      });
    }
    if (url.pathname === '/preventivos/componentes/2801.0011.N') {
      return route.fulfill({
        json: {
          item,
          classification_id: null,
          classification_reason: null,
          frequency_overrides: [],
          erp_descriptions: erpDescriptions,
        },
      });
    }
    if (url.pathname === '/preventivos/componentes') {
      return route.fulfill({
        json: {
          items: [item],
          total: 1,
          offset: 0,
          limit: 30,
          review_total: 1,
          unclassified_total: 0,
          conflict_total: 0,
          corrected_total: 0,
          components: ['ACEITE MOTOR', 'ACEITE CAJA'],
          component_systems: {
            'ACEITE MOTOR': ['SISTEMAS GENERALES'],
            'ACEITE CAJA': ['TRANSMISION'],
          },
          systems: ['SISTEMAS GENERALES', 'TRANSMISION'],
          families: ['FAMILIA A'],
          statuses: [
            { value: 'pending', label: 'Pendiente' },
            { value: 'corrected', label: 'Corregido' },
          ],
          batch_key: 'QA',
        },
      });
    }
    return route.fulfill({ status: 404, json: { detail: 'No cubierto' } });
  });
  await workspaceFixture(page, {
    getDetail: () =>
      savedControlled ?? {
        group: controlledGroup,
        codes: [
          { item, erp_descriptions: erpDescriptions },
          { item: secondItem, erp_descriptions: [] },
        ],
        frequencies: [{ family: 'FAMILIA A', frequency_km: 60000, override_version: null }],
        classification_versions: {},
        is_in_plan: true,
        available_families: ['FAMILIA A'],
        independent_policy: null,
        output_quota_policies: outputQuotaPolicies,
      },
    setDetail: (value) => {
      savedControlled = value;
    },
    onWrite: (body) => writes.push(body),
    compatibility: true,
  });
  return writes;
}

async function selectComponent(page: Page, name: string) {
  await page.getByRole('button', { name: 'Componente controlado', exact: true }).click();
  await page
    .getByRole('combobox', { name: 'Buscar componente controlado', exact: true })
    .fill(name);
  await page.getByRole('option', { name, exact: true }).click();
}

test('detach all confirms the full component even when the search shows one code', async ({
  page,
}, testInfo) => {
  const writes = await fixture(page);
  const detachments: unknown[] = [];
  await page.route('**/preventivos/componentes/agrupados/desasociar-codigos', (route) => {
    detachments.push(route.request().postDataJSON());
    return route.fulfill({ json: { detached: 2 } });
  });
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    detachments.length
      ? route.fulfill({
          json: {
            group: { ...controlledGroup, codes: [] },
            codes: [],
            classification_versions: {},
            frequencies: [],
            available_families: [],
            output_quota_policies: [],
          },
        })
      : route.fallback(),
  );
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=SISTEMAS+GENERALES',
  );
  const board = page.getByRole('region', { name: 'En este componente' });
  const codes = board.locator('[data-code]');
  await expect(codes).toHaveCount(2);
  await page.getByRole('textbox', { name: 'Buscar código o producto' }).fill(item.code);
  await expect(codes).toHaveCount(1);

  const menu = page.getByLabel('Opciones del componente', { exact: true });
  const detach = page.getByRole('button', { name: 'Desasociar todos los códigos', exact: true });
  const dialog = page.getByRole('dialog', { name: 'Desasociar todos los códigos', exact: true });
  await menu.click();
  await detach.click();
  await expect(dialog).toContainText('Los 2 códigos pasarán a Sin clasificar');
  await expect(dialog.getByRole('button', { name: 'Cancelar', exact: true })).toBeFocused();
  await dialog.screenshot({ path: testInfo.outputPath('confirmation-desktop.png') });
  const desktop = page.viewportSize()!;
  await page.setViewportSize({ width: 390, height: 844 });
  await dialog.screenshot({ path: testInfo.outputPath('confirmation-mobile.png') });
  await page.setViewportSize(desktop);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(menu).toBeFocused();
  expect(detachments).toHaveLength(0);

  await menu.click();
  await detach.click();
  await dialog.getByRole('button', { name: 'Desasociar todos', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(detachments).toEqual([
    {
      component: controlledGroup.component,
      system: controlledGroup.system,
      expected_batch_key: 'QA',
      expected_codes: controlledGroup.codes,
      classification_versions: { '0109.0012.N': null, '2801.0011.N': null },
    },
  ]);
  expect(writes).toHaveLength(0);
  await expect(board).toContainText('0 en uso · 0 fuera de uso');
  await menu.click();
  await expect(detach).toBeDisabled();
});

test('oil proposals load on demand, recover from a failed read and open the exact catalog code', async ({
  page,
}) => {
  const writes = await fixture(page);
  let state: 'empty' | 'error' | 'records' = 'empty';
  let reads = 0;
  const releaseEmpty = deferResponse();
  await page.route('**/preventivos/componentes/compatibilidades/propuestas', async (route) => {
    reads++;
    if (state === 'empty') {
      await releaseEmpty.promise;
      return route.fulfill({ json: { items: [] } });
    }
    if (state === 'error')
      return route.fulfill({ status: 503, json: { detail: 'Propuestas no disponibles' } });
    return route.fulfill({
      json: {
        items: [
          { code: item.code, descriptions: ['ACEITE 15W40', 'REFERENCIA ERP'], grade: '15W40' },
          { code: 'QA-OIL.N', descriptions: ['ACEITE SIN VISCOSIDAD'], grade: null },
        ],
      },
    });
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=SISTEMAS+GENERALES',
  );
  const menu = page.getByLabel('Opciones del componente', { exact: true });
  const open = page.getByRole('button', { name: 'Propuestas de aceite', exact: true });
  const dialog = page.getByRole('dialog', { name: 'Propuestas de aceite', exact: true });
  await expect(menu).toBeVisible();
  expect(reads).toBe(0);
  await menu.click();
  await open.click();
  await expect(dialog.getByText('Consultando propuestas…', { exact: true })).toBeVisible();
  releaseEmpty.resolve();
  await expect(dialog.getByText('Sin propuestas pendientes', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  state = 'error';
  await page.reload();
  await menu.click();
  await open.click();
  await expect(dialog.getByRole('alert')).toContainText('Propuestas no disponibles');
  state = 'records';
  await dialog.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(dialog.getByText('Revisar viscosidad', { exact: true })).toBeVisible();
  const proposal = dialog.getByRole('article').filter({ hasText: item.code });
  await expect(proposal).toContainText('ACEITE 15W40 · REFERENCIA ERP');
  await proposal.getByRole('button', { name: 'Revisar código', exact: true }).click();
  await expect(page).toHaveURL(/\/app\/catalogo\/componentes\/detalle\?.*edit_code=2801\.0011\.N/);
  await expect(page.getByRole('button', { name: 'Guardar', exact: true })).toBeVisible();
  await expect(dialog).toHaveCount(0);
  expect(writes).toEqual([]);
});

test('component tracking saves separately from code use, survives reload and restores imported value', async ({
  page,
}) => {
  const writes = (await fixture(page)) as Record<string, unknown>[];
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=SISTEMAS+GENERALES&section=configuracion',
  );
  const control = page.getByRole('switch', { name: 'Controlar en Ficha', exact: true });
  await expect(control).toBeChecked();
  await control.focus();
  await control.press('Space');
  await expect(control).not.toBeChecked();
  expect(writes.filter((row) => row.action === 'tracking')).toEqual([
    expect.objectContaining({ action: 'tracking', ficha_tracking: false }),
  ]);
  expect(writes.some((row) => 'active' in row || 'is_active' in row)).toBe(false);
  await page.reload();
  await expect(control).not.toBeChecked();
  await expect(
    page.getByRole('heading', { name: 'Seguimiento del componente', exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole('button', { name: 'Usar valor importado (Sí)', exact: true }),
  ).not.toBeVisible();
  await page.getByText('Opciones avanzadas', { exact: true }).click();
  await page.getByRole('button', { name: 'Usar valor importado (Sí)', exact: true }).click();
  await expect(control).toBeChecked();
  expect(writes.filter((row) => row.action === 'tracking').at(-1)).toMatchObject({
    ficha_tracking: null,
  });
  await page.getByRole('tab', { name: 'Productos y uso', exact: true }).click();
  await page.getByRole('tab', { name: 'Configuración', exact: true }).click();
  await expect(control).toBeChecked();
  await page.getByRole('button', { name: 'Volver a la consulta', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('tracking failures retain the confirmed value and retry reads the configuration', async ({
  page,
}) => {
  await fixture(page);
  let fail = true;
  await page.route('**/preventivos/componentes/mesa/configuracion', (route) => {
    if (route.request().method() === 'PATCH' && fail)
      return route.fulfill({
        status: 409,
        json: { detail: 'La configuración cambió. Actualiza el componente.' },
      });
    return route.fallback();
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=SISTEMAS+GENERALES&section=configuracion',
  );
  const control = page.getByRole('switch', { name: 'Controlar en Ficha', exact: true });
  await expect(control).toBeChecked();
  await control.click();
  await expect(
    page.getByText('La configuración cambió. Actualiza el componente.', { exact: true }),
  ).toBeVisible();
  await expect(control).toBeChecked();
  fail = false;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await control.click();
  await expect(control).not.toBeChecked();
});

test('component tracking stays readable at small widths and respects consultation permissions', async ({
  page,
}, testInfo) => {
  const writes = await fixture(page);
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, username: 'consulta', role: 'viewer' } }),
  );
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=SISTEMAS+GENERALES&section=configuracion',
  );
  const control = page.getByRole('switch', { name: 'Controlar en Ficha', exact: true });
  await expect(control).toBeDisabled();
  for (const width of [1440, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(control).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);
    await page.screenshot({ path: testInfo.outputPath(`tracking-${width}.png`), fullPage: true });
  }
  expect(writes).toEqual([]);
});

test('keyword save includes typed text without requiring Add and persists after reopening and reload', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('button', { name: 'Palabras clave', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: 'Editar', exact: true }).click();
  const editor = page.getByRole('dialog', { name: 'Palabras clave', exact: true });
  await editor.getByLabel('Nueva palabra clave').fill('*filtro*aire*');
  await editor.getByRole('button', { name: 'Guardar palabras clave', exact: true }).click();
  await expect(editor).toHaveCount(0);
  expect(writes).toEqual([expect.objectContaining({ patterns: ['*filtro*aire*'] })]);
  await page.getByRole('button', { name: 'Palabras clave', exact: true }).first().click();
  await expect(page.getByRole('dialog')).toContainText('*filtro*aire*');
  await page.keyboard.press('Escape');
  await page.reload();
  await page.getByRole('button', { name: 'Palabras clave', exact: true }).first().click();
  await expect(page.getByRole('dialog')).toContainText('*filtro*aire*');
});

test('keyword save preserves the input on error, retries, and combines added and pending words', async ({
  page,
}) => {
  const writes = await fixture(page);
  let fail = true;
  await page.route('**/preventivos/componentes/mesa/configuracion', (route) => {
    if (route.request().method() === 'PATCH' && fail) {
      fail = false;
      return route.fulfill({
        status: 503,
        json: { detail: 'No se pudo guardar la configuración.' },
      });
    }
    return route.fallback();
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('button', { name: 'Palabras clave', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: 'Editar', exact: true }).click();
  const editor = page.getByRole('dialog');
  const input = editor.getByLabel('Nueva palabra clave');
  await input.fill('*aire*');
  await input.press('Enter');
  await input.fill('  *filtro*  ');
  await editor.getByRole('button', { name: 'Guardar palabras clave' }).click();
  await expect(editor.getByRole('alert')).toContainText('No se pudo guardar');
  await expect(input).toHaveValue('  *filtro*  ');
  await expect(editor.getByLabel('Quitar *aire*')).toBeVisible();
  expect(writes).toEqual([]);
  await editor.getByRole('button', { name: 'Guardar palabras clave' }).click();
  await expect(editor).toHaveCount(0);
  expect(writes).toEqual([expect.objectContaining({ patterns: ['*aire*', '*filtro*'] })]);
});

test('keyword save enforces the twenty-word limit, deduplicates pending words and allows clearing', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const open = async () => {
    await page.getByRole('button', { name: 'Palabras clave', exact: true }).first().click();
    await page.getByRole('dialog').getByRole('button', { name: 'Editar', exact: true }).click();
  };
  await open();
  const editor = page.getByRole('dialog');
  const input = editor.getByLabel('Nueva palabra clave');
  for (let i = 0; i < 20; i++) {
    await input.fill('*pieza' + i + '*');
    await input.press('Enter');
  }
  await input.fill('*otra*');
  await editor.getByRole('button', { name: 'Guardar palabras clave' }).click();
  await expect(editor.getByRole('alert')).toContainText('Usa hasta 20 palabras clave.');
  expect(writes).toEqual([]);
  await input.fill('*PIEZA0*');
  await editor.getByRole('button', { name: 'Guardar palabras clave' }).click();
  await expect(editor).toHaveCount(0);
  expect(writes).toEqual([
    expect.objectContaining({ patterns: Array.from({ length: 20 }, (_, i) => '*pieza' + i + '*') }),
  ]);
  await open();
  for (let i = 0; i < 20; i++) await editor.getByLabel('Quitar *pieza' + i + '*').click();
  await editor.getByRole('button', { name: 'Guardar palabras clave' }).click();
  await expect(editor).toHaveCount(0);
  expect(writes.at(-1)).toMatchObject({ patterns: [] });
});

test('variant keyword save includes pending text and keeps it separate from component keywords', async ({
  page,
}) => {
  const writes = await fixture(page);
  const variant = {
    id: '22222222-2222-2222-2222-222222222222',
    subject_id: 'subject',
    component: 'ACEITE MOTOR',
    system: 'SISTEMAS GENERALES',
    name: 'Filtro principal',
    active: true,
    alternatives: [],
    exclusions: [],
    version: 1,
    subject_version: 1,
    keywords: [] as string[],
    keyword_version: null as number | null,
  };
  await page.route('**/preventivos/componentes/compatibilidades**', (route) => {
    if (route.request().method() === 'PUT') {
      const body = route.request().postDataJSON();
      writes.push(body);
      variant.keywords = body.patterns;
      variant.keyword_version = (variant.keyword_version ?? 0) + 1;
      return route.fulfill({
        json: { patterns: variant.keywords, version: variant.keyword_version },
      });
    }
    return route.fulfill({
      json: {
        publication: {
          status: 'updated',
          calculated_at: null,
          calculation_id: null,
          batch_key: 'QA',
        },
        variants: [variant],
        policies: [],
        candidates: [],
        proposals: [],
        items: [],
        total: 0,
        counts: {},
        states: {},
      },
    });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('button', { name: 'Palabras clave', exact: true }).first().click();
  await page
    .getByRole('dialog')
    .locator('.cw-keyword-scopes > div')
    .filter({ hasText: 'Filtro principal' })
    .getByRole('button', { name: 'Editar', exact: true })
    .click();
  const editor = page.getByRole('dialog');
  await editor.getByLabel('Nueva palabra clave').fill('*primario*');
  await editor.getByRole('button', { name: 'Guardar palabras clave' }).click();
  await expect(editor).toHaveCount(0);
  expect(writes).toEqual([
    expect.objectContaining({ patterns: ['*primario*'], expected_version: null }),
  ]);
  await page.getByRole('button', { name: 'Palabras clave', exact: true }).first().click();
  const scopes = page.getByRole('dialog').locator('.cw-keyword-scopes > div');
  await expect(scopes.filter({ hasText: 'Filtro principal' })).toContainText('*primario*');
  await expect(
    scopes.filter({ has: page.getByText('ACEITE MOTOR', { exact: true }) }),
  ).toContainText('Sin palabras clave');
});

test('new catalog preserves the filtered query, section, history and return focus', async ({
  page,
}, testInfo) => {
  const writes = await fixture(page);
  const origin =
    '/app/catalogo/componentes?query=aceite&system=SISTEMAS+GENERALES&system=MOTOR&offset=50&sort=codes_desc';
  await page.goto(origin);
  await expect(
    page
      .getByRole('navigation', { name: 'Áreas de Allin', exact: true })
      .locator(':scope > div > a'),
  ).toHaveText(['Inicio', 'Alertas', 'Flota', 'Mantenimiento', 'Catálogo', 'Datos']);
  const entry = page.locator('[id="catalog-component-ACEITE%20MOTOR"]');
  await entry.click();
  await expect(page).toHaveURL(/entity_system=SISTEMAS\+GENERALES/);
  await expect(
    page.getByRole('heading', { name: 'ACEITE MOTOR', exact: true, level: 1 }),
  ).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(page).toHaveURL(/section=frecuencias/);
  await page.reload();
  await expect(page.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await page.getByRole('tab', { name: 'Control de salidas', exact: true }).click();
  await page.goBack();
  await expect(page.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await page.goForward();
  await expect(page.getByRole('tab', { name: 'Control de salidas', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await page.getByRole('tab', { name: 'Productos y uso', exact: true }).click();
  await page.screenshot({ path: testInfo.outputPath('catalog-desktop.png'), fullPage: true });
  await page.getByRole('button', { name: 'Volver a la consulta', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(origin.replaceAll('?', '\\?').replaceAll('+', '\\+')));
  await expect(entry).toBeFocused();
  await entry.click();
  await page
    .getByRole('navigation', { name: 'Ubicación', exact: true })
    .getByRole('link', { name: 'Componentes', exact: true })
    .click();
  await expect(page).toHaveURL(new RegExp(origin.replaceAll('?', '\\?').replaceAll('+', '\\+')));
  expect(writes).toHaveLength(0);
});

test('component tabs round-trip their URL sections and clear the frequency shortcut', async ({
  page,
}) => {
  await fixture(page);
  const origin = new URLSearchParams({
    entity_component: 'ACEITE MOTOR',
    entity_system: 'SISTEMAS GENERALES',
    section: 'control-salidas',
    frequencyCode: item.code,
    inboxQuery: 'ACEITE*',
  });
  await page.goto(`/app/catalogo/componentes/detalle?${origin}`, { waitUntil: 'domcontentloaded' });
  const tabs = page.getByRole('tablist', { name: 'Configuración del componente' });
  await expect(tabs.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  for (const [label, section] of [
    ['Plan preventivo', 'plan-preventivo'],
    ['Configuración', 'configuracion'],
    ['Control de salidas', 'control-salidas'],
    ['Frecuencias', 'frecuencias'],
    ['Productos y uso', 'productos'],
  ]) {
    const tab = tabs.getByRole('tab', { name: label, exact: true });
    await tab.click();
    await expect(tab).toHaveAttribute('aria-selected', 'true');
    const params = new URL(page.url()).searchParams;
    expect(params.get('section')).toBe(section);
    expect(params.has('frequencyCode')).toBe(false);
    expect(params.get('inboxQuery')).toBe('ACEITE*');
  }
  await page.goBack({ waitUntil: 'domcontentloaded' });
  await expect(tabs.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
});

test('new component page saves the existing frequency command and protects failed drafts', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/catalogo/componentes?query=aceite');
  await page.locator('[id="catalog-component-ACEITE%20MOTOR"]').click();
  await page.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await page
    .getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true })
    .click();
  const input = page.getByRole('spinbutton', {
    name: 'Frecuencia en km de Frecuencia general',
    exact: true,
  });
  await input.fill('45000');
  await page.getByRole('button', { name: 'Volver a la consulta', exact: true }).click();
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true });
  await guard.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(input).toHaveValue('45000');
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(page.getByText('45,000 km', { exact: true })).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatchObject({
    component: 'ACEITE MOTOR',
    system: 'SISTEMAS GENERALES',
    action: 'frequency',
    scope: 'component',
    frequency_km: 45000,
  });
  const conflicts: unknown[] = [];
  await page.route('**/preventivos/componentes/mesa/configuracion', (route) => {
    if (route.request().method() === 'GET') return route.fallback();
    conflicts.push(route.request().postDataJSON());
    return route.fulfill({
      status: 409,
      json: { detail: 'La versión cambió. Actualiza antes de guardar.' },
    });
  });
  await page
    .getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true })
    .click();
  await input.fill('47000');
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(page.getByText('La versión cambió. Actualiza antes de guardar.')).toBeVisible();
  await expect(input).toHaveValue('47000');
  await page.goBack();
  await guard.getByRole('button', { name: 'Seguir editando', exact: true }).click();
  await expect(input).toHaveValue('47000');
  await page.getByRole('tab', { name: 'Productos y uso', exact: true }).click();
  await guard.getByRole('button', { name: 'Descartar y salir', exact: true }).click();
  await page.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(input).toHaveCount(0);
  expect(conflicts).toHaveLength(1);
});

test('new ERP code page classifies with the same contract and returns to the query', async ({
  page,
}, testInfo) => {
  const writes = await fixture(page);
  await page.goto('/app/catalogo/codigos?query=2801&offset=30');
  await page
    .getByRole('row', { name: /2801\.0011\.N/ })
    .getByRole('button')
    .first()
    .click();
  await expect(page).toHaveURL(/\/app\/catalogo\/codigos\/2801\.0011\.N/);
  await selectComponent(page, 'ACEITE CAJA');
  await expect(page.getByLabel('Sistema', { exact: true })).toHaveValue('TRANSMISION');
  await page.getByRole('button', { name: 'Volver a la consulta', exact: true }).click();
  await page
    .getByRole('dialog', { name: 'Cambios sin guardar' })
    .getByRole('button', { name: 'Seguir editando' })
    .click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: testInfo.outputPath('catalog-code-mobile.png'), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(page).toHaveURL(/\/app\/catalogo\/codigos\?query=2801&offset=30$/);
  await expect(page.locator('[id="catalog-code-2801.0011.N"]')).toBeFocused();
  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatchObject({
    component: 'ACEITE CAJA',
    system: 'TRANSMISION',
    expected_version: null,
    recalculate: true,
  });
});

test('new unclassified view is strict and remains separate from catalog review', async ({
  page,
}) => {
  await fixture(page);
  const observed: string[][] = [];
  await page.route('**/preventivos/componentes?*', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const statuses = params.getAll('status');
    const onlyObservations = params.get('observations_only') === 'true';
    observed.push(statuses);
    await route.fulfill({
      json: {
        total: 2,
        offset: 0,
        limit: 30,
        review_total: 2,
        unclassified_total: 1,
        conflict_total: 0,
        corrected_total: 0,
        components: ['ACEITE MOTOR'],
        systems: ['SISTEMAS GENERALES'],
        families: ['FAMILIA A'],
        statuses: [
          { value: 'unclassified', label: 'Sin clasificar' },
          { value: 'pending', label: 'Pendiente' },
        ],
        batch_key: 'QA',
        items: onlyObservations
          ? [item]
          : [item, { ...item, code: 'QA-SIN-CLASIFICAR', status: 'unclassified' }],
      },
    });
  });
  await page.goto('/app/catalogo/por-clasificar');
  await expect(page.getByRole('row', { name: /QA-SIN-CLASIFICAR/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toHaveCount(0);
  expect(observed.at(-1)).toEqual(['unclassified']);
  await page
    .getByRole('navigation', { name: 'Vistas de Catálogo' })
    .getByRole('link', { name: 'Con observaciones' })
    .click();
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toBeVisible();
  expect(observed.at(-1)).toEqual([]);
  await expect(
    page.getByRole('heading', { name: 'Con observaciones', exact: true, level: 1 }),
  ).toBeVisible();
  await expect(page).toHaveTitle(/Con observaciones/);
});

test('new navigation adapts legacy selections and ignores the retired classic layout', async ({
  page,
}) => {
  await fixture(page);
  await page.goto(
    '/app/componentes/controlados?edit_component=ACEITE%20MOTOR&frequencyCode=2801.0011.N',
  );
  await expect(page.getByRole('region', { name: 'ACEITE MOTOR', exact: true })).toBeVisible();
  await page
    .getByRole('region', { name: 'ACEITE MOTOR', exact: true })
    .getByRole('button', { name: 'Volver a la consulta', exact: true })
    .click();
  await page.goto('/app/catalogo/componentes');
  await expect(page).toHaveURL(/\/app\/catalogo\/componentes/);
  await page.goto(
    '/app/componentes/controlados?edit_component=ACEITE%20MOTOR&frequencyCode=2801.0011.N',
  );
  await expect(
    page.getByRole('heading', { name: 'ACEITE MOTOR', level: 1, exact: true }),
  ).toBeVisible();
  await expect(page.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await expect(page).toHaveURL(/entity_component=ACEITE\+MOTOR/);
  await page.goto(
    '/app/componentes/controlados?edit_component=ACEITE%20MOTOR&frequencyCode=2801.0011.N&layout=classic',
  );
  await expect(page.getByRole('region', { name: 'ACEITE MOTOR', exact: true })).toBeVisible();
  await expect(page).toHaveURL(/\/app\/catalogo\/componentes\/detalle/);
  await page.goto('/app/catalogo/componentes?edit_component=ACEITE%20MOTOR');
  await expect(
    page.getByRole('heading', { name: 'ACEITE MOTOR', level: 1, exact: true }),
  ).toBeVisible();
  await expect(page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true })).toHaveCount(0);
});

test('a component without an assigned system can still read unclassified products', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({
      json: {
        group: { ...controlledGroup, system: '', systems: [] },
        codes: [{ item: { ...item, effective_system: '' }, erp_descriptions: [] }],
        frequencies: [],
        classification_versions: {},
        available_families: [],
        output_quota_policies: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/mesa/bandeja?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect(params.get('system')).toBe('');
    return route.fulfill({
      json: {
        items:
          params.get('view') === 'all'
            ? [
                {
                  code: 'QA-01.N',
                  description: 'PRODUCTO SIN CLASIFICAR',
                  is_active: true,
                  activity_version: null,
                  classification_version: null,
                  policy_version: null,
                  destinations: [],
                  dismissed: false,
                },
              ]
            : [],
        total: 1,
        counts: { all: 1, suggested: 0, discarded: 0 },
        offset: 0,
        limit: 25,
        batch_key: 'QA',
      },
    });
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=',
  );
  const inbox = page.getByRole('complementary', { name: 'Sin clasificar', exact: true });
  await inbox.getByRole('button', { name: 'Todos', exact: true }).click();
  await expect(inbox.getByText('PRODUCTO SIN CLASIFICAR', { exact: true })).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('new component page flags mixed systems without exposing a shared editor', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.route('**/preventivos/componentes/agrupados/detalle?*', async (route) => {
    await route.fulfill({
      json: {
        group: { ...controlledGroup, system: '', systems: ['MOTOR', 'TRANSMISION'] },
        codes: [{ item, erp_descriptions: [] }],
        frequencies: [],
        classification_versions: {},
        available_families: [],
        output_quota_policies: [],
      },
    });
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR',
  );
  await expect(
    page.getByRole('heading', { name: 'Revisa el sistema antes de editar reglas compartidas' }),
  ).toBeVisible();
  await expect(page.getByRole('tab')).toHaveCount(0);
  await page.getByRole('button', { name: /2801\.0011\.N/ }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('new catalog remains usable on mobile with keyboard navigation and no eager fleet requests', async ({
  page,
}, testInfo) => {
  const writes = await fixture(page);
  const heavy: string[] = [];
  page.on('request', (request) => {
    if (/\/(panel|proyeccion|analisis)\??/.test(new URL(request.url()).pathname))
      heavy.push(request.url());
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/catalogo/componentes');
  await expect(page.getByRole('navigation', { name: 'Áreas de Allin', exact: true })).toBeHidden();
  await page.getByRole('button', { name: 'Menú de Allin', exact: true }).click();
  const nav = page.getByRole('navigation', { name: 'Vistas de Catálogo' });
  await expect(nav).toBeVisible();
  await nav.getByRole('link', { name: 'Componentes', exact: true }).focus();
  await page.keyboard.press('Enter');
  await page.locator('[id="catalog-component-ACEITE%20MOTOR"]').click();
  await expect(page.getByRole('navigation', { name: 'Áreas de Allin', exact: true })).toBeHidden();
  await page.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(page.getByText('60,000 km', { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('catalog-mobile.png'), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(heavy).toEqual([]);
  expect(writes).toHaveLength(0);
});

test('new catalog respects the consultation profile without sending writes', async ({ page }) => {
  const writes = await fixture(page);
  await page.route('**/auth/me', (route) =>
    route.fulfill({ json: { enabled: true, role: 'viewer', username: 'consulta' } }),
  );
  await page.route('**/system/sources', (route) => route.fulfill({ json: [] }));
  await page.goto('/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR');
  await page.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(page.getByText('60,000 km', { exact: true })).toBeVisible();
  await page
    .getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true })
    .click();
  await page
    .getByRole('spinbutton', { name: 'Frecuencia en km de Frecuencia general', exact: true })
    .fill('45000');
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(
    page.getByText('Tu cuenta es de consulta. Solicita el cambio al administrador.'),
  ).toBeVisible();
  expect(writes).toHaveLength(0);
});

test('new route adapters preserve the old views, identities and repeated filters', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/app/catalogo/componentes');
  const results = await page.evaluate(async () => {
    const modulePath = '/src/reorganization.ts';
    const routingPath = '/src/navigation.ts';
    const adapter = await import(modulePath);
    const routing = await import(routingPath);
    const oldPaths = [
      '/app',
      '/app/alertas/bandeja',
      '/app/alertas/configuracion',
      ...[
        'vehiculos',
        'componentes',
        'componentes-criticos',
        'consumo-liquidos',
        'intervenciones',
      ].map((view) => '/app/ficha/' + view),
      ...['resumen', 'por-componente', 'vida-historica', 'salidas-repetidas'].map(
        (view) => '/app/analisis/' + view,
      ),
      ...['vehiculos', 'alertas', 'importaciones'].map((view) => '/app/preventivos/' + view),
      ...['controlados', 'codigos', 'planes', 'pendientes', 'historial'].map(
        (view) => '/app/componentes/' + view,
      ),
      '/app/proyeccion/preventiva',
      '/app/ficha/vehiculos/QA-001',
      '/app/ficha/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=MOTOR',
      '/app/componentes/controlados?edit_component=ACEITE+MOTOR&frequencyCode=ERP1&compatibilityCode=ERP2',
      '/app/componentes/codigos?edit_code=ERP1',
    ];
    return oldPaths.map((path) => {
      const original =
        path +
        (path.includes('?') ? '&' : '?') +
        'query=aceite&system=MOTOR&system=FRENOS&offset=50';
      const destination = adapter.reorganizedLocation(original);
      const route = routing.resolveRoute(destination);
      const before = routing.resolveRoute(original);
      const classic = routing.resolveRoute(adapter.classicLocation(destination));
      return {
        original,
        destination,
        valid: route.valid && classic.valid,
        identity: route.entity === before.entity && classic.entity === before.entity,
        filters:
          route.params.get('query') === 'aceite' &&
          (original.startsWith('/app/analisis/resumen')
            ? route.params.getAll('outputsSystem')
            : route.params.getAll('system')
          ).join(',') === 'MOTOR,FRENOS' &&
          (original.startsWith('/app/proyeccion/preventiva')
            ? route.params.get('scheduleOffset') === '50'
            : route.params.get('offset') === '50'),
        sameView: original.startsWith('/app/preventivos/alertas')
          ? route.params.get('target') === 'mp' && route.params.get('kind') === 'overdue'
          : original.startsWith('/app/proyeccion/preventiva')
            ? route.params.get('scheduleTab') === 'buses' &&
              destination.startsWith('/app/mantenimiento/programacion')
            : original.startsWith('/app/analisis/resumen')
              ? destination.startsWith('/app/datos/salidas?')
              : before.base === route.base,
      };
    });
  });
  expect(results).toHaveLength(25);
  expect(
    results.filter(
      (result) => !result.valid || !result.identity || !result.filters || !result.sameView,
    ),
  ).toEqual([]);
});

test('legacy forecast demand links retain their own offset when redirected to Programación', async ({}) => {
  const destination = reorganizedLocation(
    '/app/proyeccion/preventiva?forecastTab=demand&demandOffset=50&offset=25&calculation_id=run-1',
  );
  const url = new URL(destination, 'http://127.0.0.1');
  expect(url.pathname).toBe('/app/mantenimiento/programacion');
  expect(url.searchParams.get('scheduleTab')).toBe('demand');
  expect(url.searchParams.get('scheduleCalculation')).toBe('run-1');
  expect(url.searchParams.get('demandProductOffset')).toBe('50');
  expect(url.searchParams.get('scheduleOffset')).toBe('25');
});

test('wildcards filter local product descriptions and code prefixes without losing rows', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR');
  const products = page.locator('article[data-code]');
  await expect(products).toHaveCount(2);
  const search = page.getByRole('textbox', { name: 'Buscar código o producto', exact: true });
  await expect(search).toHaveAttribute('title', /Usa \*/);
  await search.fill('2801*');
  await expect(products).toHaveCount(1);
  await expect(products.first()).toHaveAttribute('data-code', '2801.0011.N');
  await search.fill('*.N');
  await expect(products).toHaveCount(2);
  await search.fill('*TRANSMISIÓN*ACEITE*');
  await expect(products).toHaveCount(0);
  await search.fill('*ACEITE*TRANSMISIÓN*');
  await expect(products).toHaveCount(2);
  await search.fill('');
  await expect(products).toHaveCount(2);
  expect(writes).toEqual([]);
});

test('catalog ignores retired family filters on every list and removes the fixed status badge', async ({
  page,
}) => {
  await fixture(page);
  const requests: URL[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.startsWith('/preventivos/componentes'))
      requests.push(new URL(request.url()));
  });
  for (const path of [
    '/app/catalogo/componentes',
    '/app/catalogo/codigos',
    '/app/catalogo/por-clasificar',
    '/app/catalogo/codigos?view=revision',
  ]) {
    await page.goto(path + (path.includes('?') ? '&' : '?') + 'family=FAMILIA+A&family=FAMILIA+B');
    await expect(page.getByRole('button', { name: 'Familia', exact: true })).toHaveCount(0);
    await expect(page.locator('.component-filters .component-status')).toHaveCount(0);
    await expect(page).not.toHaveURL(/[?&]family=/);
  }
  expect(requests.length).toBeGreaterThan(0);
  expect(requests.every((url) => !url.searchParams.has('family'))).toBe(true);
});

for (const [layout, codeUrl] of [
  ['page', '/app/catalogo/codigos/2801.0011.N?codeTab=uso&family=FAMILIA+A'],
  ['dialog', '/app/componentes/codigos?edit_code=2801.0011.N&codeTab=uso&family=FAMILIA+A'],
]) {
  test(`${layout}: classification picker loads direct-link options and searches accents, words and wildcards`, async ({
    page,
  }, testInfo) => {
    const writes = await fixture(page);
    await page.route('**/preventivos/componentes?*', async (route) => {
      const params = new URL(route.request().url()).searchParams;
      if (params.get('limit') !== '1') return route.fallback();
      expect(params.get('limit')).toBe('1');
      expect(params.get('activity')).toBe('all');
      return route.fulfill({
        json: {
          items: [],
          components: ['ACEITE MOTOR', 'FILTRO DE ACEITE', 'FILTRO ÓRGANO'],
          component_systems: {
            'ACEITE MOTOR': ['SISTEMAS GENERALES'],
            'FILTRO DE ACEITE': ['MOTOR'],
            'FILTRO ÓRGANO': [],
          },
          systems: ['MOTOR'],
          families: [],
          statuses: [],
          total: 0,
        },
      });
    });
    await page.goto(codeUrl);
    await expect(page.getByRole('heading', { name: /ACEITE DE TRANSMISIÓN/ })).toBeVisible();
    await expect(page).not.toHaveURL(/codeTab=|family=/);
    await expect(page.getByRole('tab')).toHaveCount(0);
    await expect(page.getByText('Datos de origen', { exact: true })).toHaveCount(0);
    const trigger = page.getByRole('button', { name: 'Componente controlado', exact: true });
    await trigger.click();
    const search = page.getByRole('combobox', {
      name: 'Buscar componente controlado',
      exact: true,
    });
    await search.fill('organo filtro');
    await expect(page.getByRole('option')).toHaveCount(1);
    await expect(page.getByRole('option', { name: 'FILTRO ÓRGANO', exact: true })).toBeVisible();
    await search.fill('*aceite*filtro*');
    await expect(page.getByText('Sin coincidencias. Prueba otras palabras o usa *.')).toBeVisible();
    await search.fill('filtro*aceite');
    await expect(page.getByRole('option')).toHaveCount(1);
    await page.setViewportSize({ width: 390, height: 844 });
    const create = page.getByRole('button', { name: 'Nuevo componente', exact: true });
    await create.scrollIntoViewIfNeeded();
    expect(
      await create.evaluate((node) => {
        const box = node.getBoundingClientRect();
        return node.contains(
          document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2),
        );
      }),
    ).toBe(true);
    await page.screenshot({
      path: testInfo.outputPath('classification-picker-mobile.png'),
      fullPage: true,
    });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await search.press('Escape');
    await expect(trigger).toBeFocused();
    await expect(trigger).toHaveText('ACEITE MOTOR');
    await trigger.click();
    await search.fill('aceite filtro');
    await search.press('ArrowDown');
    await search.press('Enter');
    await expect(trigger).toHaveText('FILTRO DE ACEITE');
    expect(writes).toHaveLength(0);
    await page.getByRole('button', { name: 'Guardar', exact: true }).click();
    expect(writes).toHaveLength(1);
    expect(writes[0]).toMatchObject({
      component: 'FILTRO DE ACEITE',
      system: 'MOTOR',
      expected_version: null,
      recalculate: true,
    });
  });
}
test('classification picker retries an option lookup and keeps creation separate from wildcard search', async ({
  page,
}) => {
  const writes = await fixture(page);
  const alternatives = Array.from({ length: 42 }, (_, index) => `COMPONENTE QA ${index + 1}`);
  let available = false;
  await page.route('**/preventivos/componentes?*', (route) =>
    available
      ? route.fulfill({
          json: { items: [], components: ['ACEITE MOTOR', ...alternatives], systems: ['MOTOR'] },
        })
      : route.fulfill({ status: 503, json: { detail: 'Opciones no disponibles' } }),
  );
  await page.goto('/app/catalogo/codigos/2801.0011.N');
  await page.getByRole('button', { name: 'Componente controlado', exact: true }).click();
  const search = page.getByRole('combobox', { name: 'Buscar componente controlado' });
  await search.fill('*aceite*');
  await expect(page.getByText('No se pudo cargar el catálogo.')).toBeVisible();
  available = true;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.getByRole('option', { name: 'ACEITE MOTOR', exact: true })).toBeVisible();
  await expect(search).toHaveValue('*aceite*');
  await search.fill('');
  await expect(page.getByRole('option')).toHaveCount(40);
  await page.getByRole('button', { name: 'Mostrar más', exact: true }).click();
  await expect(page.getByRole('option')).toHaveCount(43);
  await search.fill('*aceite*');
  await page.getByRole('button', { name: 'Nuevo componente', exact: true }).click();
  const name = page.getByLabel('Nombre del nuevo componente', { exact: true });
  await expect(name).toHaveValue('');
  await page.getByRole('button', { name: 'Volver a buscar', exact: true }).click();
  await expect(search).toHaveValue('*aceite*');
  await page.getByRole('button', { name: 'Nuevo componente', exact: true }).click();
  await name.fill('LUBRICANTE DE CAJA');
  await name.press('Enter');
  await expect(page.getByRole('button', { name: 'Componente controlado', exact: true })).toHaveText(
    'LUBRICANTE DE CAJA',
  );
  expect(writes).toHaveLength(0);
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatchObject({ component: 'LUBRICANTE DE CAJA' });
});

test('classification conflict retains the selected component and never retries the write', async ({
  page,
}) => {
  await fixture(page);
  const writes: unknown[] = [];
  await page.route('**/preventivos/componentes/2801.0011.N/correccion', (route) => {
    writes.push(route.request().postDataJSON());
    return route.fulfill({
      status: 409,
      json: { detail: 'La clasificación cambió. Revisa antes de guardar.' },
    });
  });
  await page.goto('/app/catalogo/codigos/2801.0011.N');
  await selectComponent(page, 'ACEITE CAJA');
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(page.getByText('La clasificación cambió. Revisa antes de guardar.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Componente controlado', exact: true })).toHaveText(
    'ACEITE CAJA',
  );
  expect(writes).toHaveLength(1);
});

test('reviews and saves a component correction without editing Excel', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/app/catalogo/componentes');
  await openNavigation(page);
  await expect(page.getByRole('link', { name: 'Componentes', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await expect(page.getByRole('navigation', { name: 'Vistas de Preventivos' })).not.toBeVisible();
  await expect(
    page.getByRole('heading', { name: 'Componentes', exact: true, level: 1 }),
  ).toBeVisible();
  await openView(page, 'Con observaciones');
  await expect(
    page.getByRole('heading', { name: 'Con observaciones', exact: true, level: 2 }),
  ).toBeVisible();
  await expect(page.getByText('2801.0011.N', { exact: true })).toBeVisible();
  const pendingRow = page.getByRole('row', { name: /2801\.0011\.N/ });
  await expect(pendingRow.getByText('ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90')).toBeVisible();
  await expect(
    pendingRow.getByText('Referencia Maestro/Plan: ACEITE AVANTGARDE SAE 50 R0125 | LUKOIL'),
  ).toHaveCount(0);
  const description = pendingRow.locator('.component-description-title');
  const code = pendingRow.locator('.component-erp-code');
  await expect(description).toHaveText('ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90');
  await expect(code).toHaveText('2801.0011.N');
  expect(
    await description.evaluate((el) =>
      el.nextElementSibling?.classList.contains('component-erp-code'),
    ),
  ).toBe(true);
  await description.click();
  await expect(
    page
      .getByRole('region', { name: item.erp_description, exact: true })
      .getByRole('heading', { name: 'ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90', exact: true }),
  ).toBeVisible();
  const dialog = page.getByRole('region', { name: item.erp_description, exact: true });
  await expect(dialog.getByRole('region', { name: 'Por revisar', exact: true })).toHaveCount(0);
  await expect(dialog.getByText('Datos de origen', { exact: true })).toHaveCount(0);
  await expect(dialog.getByRole('tab')).toHaveCount(0);
  await selectComponent(page, 'ACEITE CAJA');
  await expect(dialog.getByLabel('Sistema', { exact: true })).toHaveValue('TRANSMISION');
  await expect(dialog.getByText('Códigos equivalentes', { exact: true })).toHaveCount(0);
  await expect(dialog.getByLabel('Motivo de la corrección')).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(page.getByText('Corrección guardada.')).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0]).not.toHaveProperty('reason');
  expect(writes[0]).toMatchObject({
    component: 'ACEITE CAJA',
    system: 'TRANSMISION',
    equivalent_codes: [],
    recalculate: true,
  });
});

test('observations exclude unclassified and keep corrected codes with unresolved issues on reload', async ({
  page,
}) => {
  await fixture(page);
  const corrected = {
    ...item,
    code: 'QA-CORRECTED',
    status: 'corrected',
    classification_version: 3,
  };
  const unclassified = {
    ...item,
    code: 'QA-SIN-CLASIFICAR',
    status: 'unclassified',
    effective_component: '',
    effective_system: '',
  };
  await page.route('**/preventivos/componentes?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect(params.get('observations_only')).toBe('true');
    const statuses = params.getAll('status');
    const items = [item, corrected, unclassified, secondItem].filter(
      (value) =>
        value.effective_component &&
        value.issues.length &&
        (!statuses.length || statuses.includes(value.status)),
    );
    return route.fulfill({
      json: {
        items,
        total: items.length,
        offset: 0,
        limit: 30,
        review_total: 3,
        observation_total: 2,
        unclassified_total: 1,
        conflict_total: 0,
        corrected_total: 1,
        components: ['ACEITE MOTOR'],
        systems: ['SISTEMAS GENERALES'],
        families: [],
        statuses: [
          { value: 'pending', label: 'Pendiente' },
          { value: 'corrected', label: 'Corregido' },
          { value: 'unclassified', label: 'Sin clasificar' },
        ],
        batch_key: 'QA',
      },
    });
  });
  await page.goto('/app/componentes/pendientes');
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /QA-CORRECTED/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /QA-SIN-CLASIFICAR/ })).toHaveCount(0);
  await page.getByRole('button', { name: 'Estado', exact: true }).click();
  await expect(page.getByRole('checkbox', { name: 'Sin clasificar', exact: true })).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'Corregido', exact: true }).check();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toHaveCount(0);
  await expect(page.getByRole('row', { name: /QA-CORRECTED/ })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('row', { name: /QA-CORRECTED/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toHaveCount(0);
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toBeVisible();
});

test('shows loading feedback while pending components arrive', async ({ page }) => {
  await fixture(page);
  let releasePending!: () => void;
  const pendingResponse = new Promise<void>((resolve) => {
    releasePending = resolve;
  });
  await page.route('**/preventivos/componentes?*', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const sort = new URL(route.request().url()).searchParams.get('sort');
    if (sort !== 'status') return route.fallback();
    await pendingResponse;
    return route.fallback();
  });

  await page.goto('/app/catalogo/componentes');
  await openView(page, 'Con observaciones');
  await expect(page.getByRole('status')).toHaveText('Cargando pendientes…');
  releasePending();
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toBeVisible();
  await expect(page.getByRole('status')).toHaveCount(0);
});

test('configures an outside-plan component with frequency and family options', async ({ page }) => {
  await fixture(page);
  const writes: Record<string, unknown>[] = [];
  const outsideItem = {
    ...item,
    code: 'ALT-A.N',
    erp_name: 'ALTERNADOR A',
    erp_description: 'ALTERNADOR 24V MARCA A',
    effective_component: 'ALTERNADOR',
    effective_system: 'ELECTRICO',
    imported_component: 'ALTERNADOR',
    imported_system: 'ELECTRICO',
    families: [],
    activities: [],
    plan_usages: [],
    frequency_km: null,
    status: 'correct' as const,
    issues: [],
  };
  const outsideGroup = {
    component: 'ALTERNADOR',
    system: 'ELECTRICO',
    systems: ['ELECTRICO'],
    codes: ['ALT-A.N', 'ALT-B.N'],
    families: [],
    issues: [],
    affected_vehicle_count: 0,
  };
  let savedPolicy: Record<string, unknown> | null = null;
  await page.unroute('**/preventivos/**');
  await page.route('**/preventivos/panel**', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        fleet_total: 1,
        alert_total: 0,
        offset: 0,
        limit: 25,
        families: ['FAMILIA A', 'FAMILIA B'],
        states: [],
        state_options: [],
        next_mps: [],
        sort_options: [],
        batch_key: 'QA',
        calculated_at: null,
        calculation_id: null,
        pending_jobs: 0,
        running_jobs: 0,
        latest_job_status: null,
      },
    }),
  );
  await page.route('**/preventivos/componentes/historial**', (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route(/\/preventivos\/componentes\/agrupados(?:\?.*)?$/, (route) =>
    route.fulfill({
      json: {
        items: [outsideGroup],
        total: 1,
        offset: 0,
        limit: 50,
        systems: ['ELECTRICO'],
        families: [],
        batch_key: 'QA',
      },
    }),
  );
  await page.route(/\/preventivos\/componentes\/agrupados\/detalle(?:\?.*)?$/, (route) =>
    route.fulfill({
      json: {
        group: outsideGroup,
        codes: [
          { item: outsideItem, erp_descriptions: [] },
          {
            item: { ...outsideItem, code: 'ALT-B.N', erp_name: 'ALTERNADOR B' },
            erp_descriptions: [],
          },
        ],
        frequencies: [],
        classification_versions: { 'ALT-A.N': null, 'ALT-B.N': null },
        is_in_plan: false,
        available_families: ['FAMILIA A', 'FAMILIA B'],
        independent_policy: savedPolicy,
        output_quota_policies: [],
      },
    }),
  );
  await page.route(/\/preventivos\/componentes\/agrupados\/correccion$/, async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const body = route.request().postDataJSON();
    writes.push(body);
    if (body.independent_policy)
      savedPolicy = {
        ...body.independent_policy,
        reason: '',
        version: Number(savedPolicy?.version ?? 0) + 1,
      };
    await route.fulfill({
      json: {
        group: outsideGroup,
        codes: [],
        frequencies: [],
        classification_versions: { 'ALT-A.N': 1, 'ALT-B.N': 1 },
        is_in_plan: false,
        available_families: ['FAMILIA A', 'FAMILIA B'],
        independent_policy: savedPolicy,
        output_quota_policies: [],
      },
    });
  });

  await workspaceFixture(page, {
    getDetail: () => ({
      group: outsideGroup,
      codes: [
        { item: outsideItem, erp_descriptions: [] },
        { item: { ...outsideItem, code: 'ALT-B.N' }, erp_descriptions: [] },
      ],
      frequencies: [],
      classification_versions: {},
      is_in_plan: false,
      available_families: ['FAMILIA A', 'FAMILIA B'],
      independent_policy: savedPolicy,
      output_quota_policies: [],
    }),
    onWrite: (body) => writes.push(body),
    compatibility: true,
  });
  await page.goto('/app/componentes/controlados?edit_component=ALTERNADOR');
  const dialog = page.getByRole('region', { name: 'ALTERNADOR', exact: true });
  await dialog.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await dialog
    .getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true })
    .click();
  await dialog
    .getByRole('spinbutton', { name: 'Frecuencia en km de Frecuencia general', exact: true })
    .fill('180000');
  await dialog.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(
    dialog.getByRole('button', { name: 'Editar frecuencia de ALT-B.N', exact: true }),
  ).toHaveCount(0);
  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatchObject({
    action: 'frequency',
    scope: 'component',
    frequency_km: 180000,
  });
  await expect(dialog.getByRole('combobox', { name: 'Familia', exact: true })).toHaveCount(0);
});

test('frequency hierarchy keeps product structure separate and saves technical exceptions', async ({
  page,
}) => {
  await fixture(page);
  const variant = {
    id: 'v10',
    name: '10W40',
    component: 'ACEITE MOTOR',
    system: 'SISTEMAS GENERALES',
    version: 1,
    subject_version: 1,
    subject_id: 'subject',
    active: true,
    alternatives: [],
    exclusions: [],
  };
  const settings = {
    version: 1,
    keywords: [],
    dismissed_codes: [],
    default_alternatives: [],
    default_frequency_km: 15000,
    variant_frequencies: { v10: 10000 } as Record<string, number>,
    code_frequencies: {},
    frequency_exceptions: {} as Record<
      string,
      { id: string; conditions: { attribute: string; values: string[] }[]; frequency_km: number }[]
    >,
  };
  const writes: Record<string, unknown>[] = [];
  await page.route('**/preventivos/componentes/mesa/bandeja?**', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        counts: { all: 0, suggested: 0, discarded: 0 },
        batch_key: 'QA',
        offset: 0,
        limit: 25,
      },
    }),
  );
  await page.route('**/ficha/catalogo-tecnico', (route) =>
    route.fulfill({
      json: {
        attributes: [
          { key: 'gearbox_make', label: 'Caja de cambios' },
          { key: 'family', label: 'Familia' },
          { key: 'engine_make', label: 'Motor' },
        ],
        values: [
          { id: 'meritor', attribute: 'gearbox_make', label: 'MERITOR' },
          { id: 'fpt', attribute: 'engine_make', label: 'FPT' },
        ],
        aliases: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/compatibilidades/configuracion?**', (route) =>
    route.fulfill({
      json: {
        publication: {
          status: 'updated',
          batch_key: 'QA',
          calculation_id: null,
          calculated_at: null,
        },
        policies: [
          {
            code: '2801.0011.N',
            variant_id: 'v10',
            version: 1,
            active: true,
            alternatives: [],
            exclusions: [],
            component: 'ACEITE MOTOR',
            system: 'SISTEMAS GENERALES',
          },
        ],
        variants: [variant],
        proposals: [],
        states: {},
        items: [],
        total: 0,
        counts: {},
        candidates: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/mesa/configuracion**', async (route) => {
    if (route.request().method() === 'PATCH') {
      const body = route.request().postDataJSON();
      writes.push(body);
      settings.version++;
      if (body.action === 'frequency_exceptions')
        settings.frequency_exceptions[body.scope === 'component' ? 'component' : 'v10'] =
          body.frequency_exceptions;
      if (body.action === 'frequency' && body.frequency_km === null)
        delete settings.variant_frequencies.v10;
      return route.fulfill({ json: settings });
    }
    return route.fulfill({
      json: {
        settings,
        frequency_results: {
          component: { km: 15000, origin: 'component' },
          v10: { km: settings.variant_frequencies.v10 ?? 15000, origin: 'variant' },
        },
        items: [],
        total: 0,
        counts: { all: 0, suggested: 0, discarded: 0 },
        batch_key: 'QA',
      },
    });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const workspace = page.getByRole('region', { name: 'ACEITE MOTOR', exact: true });
  await expect(workspace.getByLabel('Opciones del componente', { exact: true })).toBeVisible();
  await workspace.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(workspace.getByLabel('Opciones del componente', { exact: true })).not.toBeVisible();
  await expect(workspace.getByRole('button', { name: 'Nueva variante', exact: true })).toHaveCount(
    0,
  );
  await workspace.getByRole('button', { name: 'Añadir excepción a 10W40', exact: true }).click();
  const editor = page.getByRole('dialog', { name: 'Nueva excepción', exact: true });
  await expect(editor.locator('option[value="family"]')).toHaveCount(0);
  await expect(
    editor.getByRole('button', { name: 'Guardar excepción', exact: true }),
  ).toBeDisabled();
  await editor.getByRole('button', { name: 'Valores 1', exact: true }).click();
  await editor.getByRole('checkbox', { name: 'MERITOR', exact: true }).check();
  await editor.getByRole('button', { name: 'Valores 1', exact: true }).click();
  await editor
    .getByRole('spinbutton', { name: 'Frecuencia de la excepción', exact: true })
    .fill('15000');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await editor.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
  await editor.getByRole('button', { name: 'Guardar excepción', exact: true }).click();
  await expect(editor).toHaveCount(0);
  await expect(workspace.getByText('Caja de cambios: MERITOR', { exact: true })).toBeVisible();
  expect(writes[0]).toMatchObject({
    action: 'frequency_exceptions',
    scope: 'variant',
    variant_id: 'v10',
    variant_expected_version: 1,
    expected_version: 1,
    frequency_exceptions: [
      { frequency_km: 15000, conditions: [{ attribute: 'gearbox_make', values: ['meritor'] }] },
    ],
  });
  await workspace.getByRole('button', { name: 'Usar general', exact: true }).click();
  await expect(workspace.getByText('Usa la frecuencia general', { exact: true })).toBeVisible();
  await expect(workspace.getByText('Caja de cambios: MERITOR', { exact: true })).toBeVisible();
  expect(await workspace.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
  await workspace
    .getByLabel('Opciones de excepción Caja de cambios: MERITOR', { exact: true })
    .click();
  await workspace.getByRole('button', { name: 'Eliminar excepción', exact: true }).click();
  await page
    .getByRole('dialog', { name: 'Eliminar excepción', exact: true })
    .getByRole('button', { name: 'Eliminar excepción', exact: true })
    .click();
  await expect(workspace.getByText('Caja de cambios: MERITOR', { exact: true })).toHaveCount(0);
  await workspace.getByRole('button', { name: 'Añadir excepción a Frecuencia general' }).click();
  await editor.getByRole('button', { name: 'Valores 1', exact: true }).click();
  await editor.getByRole('checkbox', { name: 'MERITOR', exact: true }).check();
  await editor.getByRole('button', { name: 'Valores 1', exact: true }).click();
  await editor.getByRole('spinbutton', { name: 'Frecuencia de la excepción' }).fill('12000');
  await editor.getByRole('button', { name: 'Guardar excepción' }).click();
  await expect(workspace.getByText('12,000 km', { exact: true })).toBeVisible();
  expect(writes.at(-1)).toMatchObject({ action: 'frequency_exceptions', scope: 'component' });
  expect(writes.at(-1)).not.toHaveProperty('variant_id');
});

test('component plan associates existing and new activities, then toggles one MP', async ({
  page,
}) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  const writes: Record<string, unknown>[] = [];
  const planned = { activity: 'Cambiar aceite', activity_type: 'CAMBIO' };
  const slots = new Map<string, { included: boolean; version: number | null; items: unknown[] }>([
    ['MP1', { included: false, version: null, items: [] }],
    ['MP2', { included: false, version: null, items: [] }],
  ]);
  const slot = (mp: string) => {
    const state = slots.get(mp)!;
    return {
      batch_key: 'QA',
      families: { 'FAMILIA A': ['MP1', 'MP2'] },
      family: 'FAMILIA A',
      maintenance_type: mp,
      ...state,
      excluded: !!state.items.length && !state.included,
      activities: [planned],
      mp_versions: Object.fromEntries([...slots].map(([key, value]) => [key, value.version])),
    };
  };
  await page.route('**/preventivos/componentes/mesa/plan?**', (route) => {
    const mp = new URL(route.request().url()).searchParams.get('maintenance_type') || 'MP1';
    return route.fulfill({ json: slot(mp) });
  });
  await page.route('**/preventivos/componentes/mesa/plan', (route) => {
    const body = route.request().postDataJSON();
    writes.push(body);
    for (const mp of [body.maintenance_type, ...Object.keys(body.additional_mp_versions)]) {
      const state = slots.get(mp)!;
      state.included = body.included;
      state.version = (state.version ?? 0) + 1;
      for (const item of body.items) {
        state.items.push({
          ...item,
          activity_types: [item.activity_type],
          source: 'manual',
          source_row: -(state.items.length + 1),
        });
      }
    }
    return route.fulfill({ json: slot(body.maintenance_type) });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('tab', { name: 'Plan preventivo', exact: true }).click();
  const panel = page.getByRole('tabpanel', { name: 'Plan preventivo' });
  await panel.getByRole('button', { name: 'Asociar actividad' }).click();
  await panel
    .getByRole('combobox', { name: 'Actividad existente' })
    .selectOption({ label: 'Cambiar aceite · CAMBIO' });
  await panel.getByRole('combobox', { name: 'Código de producto' }).selectOption('2801.0011.N');
  await panel.getByRole('spinbutton', { name: 'Cantidad' }).fill('3');
  await panel.getByRole('checkbox', { name: 'MP2', exact: true }).check();
  expect(await panel.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
  await panel.getByRole('button', { name: 'Guardar e incluir' }).click();
  await expect(panel.getByRole('heading', { name: 'Incluido en este MP' })).toBeVisible();
  expect(writes[0]).toMatchObject({
    maintenance_type: 'MP1',
    additional_mp_versions: { MP2: null },
    items: [{ activity_source: 'existing', activity: 'Cambiar aceite', quantity: 3 }],
  });
  await panel.getByRole('combobox', { name: 'MP', exact: true }).selectOption('MP2');
  await panel.getByRole('button', { name: 'Quitar del plan' }).click();
  await expect(panel.getByRole('heading', { name: 'Quitado de este MP' })).toBeVisible();
  await panel.getByRole('button', { name: 'Volver a incluir' }).click();
  await expect(panel.getByRole('heading', { name: 'Incluido en este MP' })).toBeVisible();
  await panel.getByRole('button', { name: 'Asociar actividad' }).click();
  await panel.getByRole('combobox', { name: 'Origen de la actividad' }).selectOption('new');
  await panel.getByRole('textbox', { name: 'Actividad', exact: true }).fill('Revisar junta');
  await panel.getByRole('combobox', { name: 'Tipo de actividad' }).fill('INSPECCIÓN');
  await panel.getByRole('combobox', { name: 'Código de producto' }).selectOption('2801.0011.N');
  await panel.getByRole('button', { name: 'Guardar e incluir' }).click();
  await expect(panel.getByText('Revisar junta', { exact: true })).toBeVisible();
  expect(writes.at(-1)).toMatchObject({
    maintenance_type: 'MP2',
    items: [{ activity_source: 'new', activity: 'Revisar junta', quantity: null }],
  });
});

test('component catalog remains usable on a narrow screen', async ({ page }) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/catalogo/componentes');
  await openView(page, 'Códigos ERP');
  await expect(
    page.getByRole('heading', { name: 'Códigos ERP', level: 1, exact: true }),
  ).toBeVisible();
  await expect(page.getByText('2801.0011.N', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('manages component names and inline frequencies without family forms', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const component = page.getByRole('region', { name: 'ACEITE MOTOR', exact: true });
  await expect(
    component
      .getByRole('tabpanel', { name: 'Productos y uso', exact: true })
      .getByText('ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90'),
  ).toBeVisible();
  await component.getByLabel('Opciones del componente', { exact: true }).click();
  await component.getByRole('button', { name: 'Editar componente', exact: true }).click();
  const name = page.getByRole('dialog', { name: 'Editar componente', exact: true });
  await name.getByLabel('Nombre', { exact: true }).fill('LUBRICANTE MOTOR');
  await name.getByRole('combobox', { name: 'Sistema', exact: true }).fill('MOTOR');
  await name.getByRole('button', { name: 'Guardar', exact: true }).click();
  const renamed = page.getByRole('region', { name: 'LUBRICANTE MOTOR', exact: true });
  await renamed.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await renamed
    .getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true })
    .click();
  await renamed
    .getByRole('spinbutton', { name: 'Frecuencia en km de Frecuencia general', exact: true })
    .fill('45000');
  await renamed.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(renamed.getByText('45,000 km', { exact: true })).toHaveCount(1);
  expect(writes).toHaveLength(2);
  expect(writes[0]).toMatchObject({
    current_component: 'ACEITE MOTOR',
    component: 'LUBRICANTE MOTOR',
    system: 'MOTOR',
    frequencies: [],
  });
  expect(writes[1]).toMatchObject({
    component: 'LUBRICANTE MOTOR',
    action: 'frequency',
    scope: 'component',
    frequency_km: 45000,
  });
  await expect(renamed.getByRole('button', { name: 'Guardar cambios', exact: true })).toHaveCount(
    0,
  );
});

test('groups search keystrokes and shows progress until results arrive', async ({ page }) => {
  await fixture(page);
  const searched: string[] = [];
  let releaseSearch!: () => void;
  const searchResponse = new Promise<void>((resolve) => {
    releaseSearch = resolve;
  });
  await page.route('**/preventivos/componentes/agrupados?*', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    const search = new URL(route.request().url()).searchParams.get('query');
    if (!search) return route.fallback();
    searched.push(search);
    await searchResponse;
    return route.fulfill({
      json: {
        items: [{ ...controlledGroup, component: 'ACEITE CAJA' }],
        total: 1,
        offset: 0,
        limit: 50,
        systems: ['SISTEMAS GENERALES'],
        families: ['FAMILIA A'],
        batch_key: 'QA',
      },
    });
  });

  await page.goto('/app/catalogo/componentes');
  await expect(page.getByRole('row', { name: /ACEITE MOTOR/ })).toBeVisible();
  await page.getByLabel('Buscar componente controlado o código').pressSequentially('aceite', {
    delay: 25,
  });
  await expect(page.getByRole('status')).toHaveText('Buscando componentes…');
  releaseSearch();
  await expect(page.getByRole('row', { name: /ACEITE CAJA/ })).toBeVisible();
  await expect(page.getByRole('status')).toHaveCount(0);
  expect(searched).toEqual(['aceite']);
});

test('an ambiguous system cannot be silently chosen by a frequency edit', async ({ page }) => {
  const writes = await fixture(page);
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({
      json: {
        group: { ...controlledGroup, system: '', systems: ['MOTOR', 'TRANSMISION'] },
        codes: [
          { item, erp_descriptions: erpDescriptions },
          { item: secondItem, erp_descriptions: [] },
        ],
        frequencies: [
          { family: 'FAMILIA A', frequency_km: 60000, conflicting: false, override_version: null },
        ],
        classification_versions: {},
        is_in_plan: true,
        available_families: ['FAMILIA A'],
        independent_policy: null,
        output_quota_policies: [],
      },
    }),
  );
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await expect(page.getByRole('alert')).toContainText('sistema');
  await expect(
    page.getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true }),
  ).toHaveCount(0);
  expect(writes).toHaveLength(0);
});

test('frequency conflicts retain the inline draft and do not change consumption', async ({
  page,
}) => {
  await fixture(page, { liquidQuota: true });
  const requests: Record<string, unknown>[] = [];
  await page.route('**/preventivos/componentes/mesa/configuracion', (route) => {
    if (route.request().method() === 'GET') return route.fallback();
    requests.push(route.request().postDataJSON());
    return route.fulfill({
      status: 409,
      json: { detail: 'La versión cambió. Actualiza antes de guardar.' },
    });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const workspace = page.getByRole('region', { name: 'ACEITE MOTOR', exact: true });
  await workspace.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await workspace
    .getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true })
    .click();
  const input = workspace.getByRole('spinbutton', {
    name: 'Frecuencia en km de Frecuencia general',
    exact: true,
  });
  await input.fill('45000');
  await workspace.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(workspace.getByRole('alert')).toContainText('La versión cambió');
  await expect(input).toHaveValue('45000');
  expect(requests).toHaveLength(1);
  expect(requests[0]).toMatchObject({
    action: 'frequency',
    scope: 'component',
    frequency_km: 45000,
  });
  expect(requests[0].output_quota_policies).toBeUndefined();
  await workspace.getByRole('tab', { name: 'Productos y uso', exact: true }).click();
  const guard = page.getByRole('dialog', { name: 'Cambios sin guardar' });
  await expect(guard).toBeVisible();
  await guard.getByRole('button', { name: 'Seguir editando' }).click();
  await expect(input).toHaveValue('45000');
  await workspace.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await workspace.getByRole('tab', { name: 'Control de salidas', exact: true }).click();
  await expect(workspace.getByText('120 %', { exact: false })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await workspace.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
});

test('shows and edits the liquid control with conditional inline fields', async ({ page }) => {
  await fixture(page, { liquidQuota: true });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const dialog = page.getByRole('region', { name: 'ACEITE MOTOR', exact: true });
  await dialog.getByRole('tab', { name: 'Control de salidas', exact: true }).click();
  await expect(
    dialog.getByRole('heading', { name: 'Salidas repetidas', exact: true }),
  ).toBeVisible();
  await expect(dialog.getByText('120 %', { exact: false })).toBeVisible();
  await dialog.getByRole('button', { name: 'Editar', exact: true }).click();
  await expect(dialog.getByLabel('Margen sobre lo habitual', { exact: true })).toHaveValue('20');
  await dialog.getByText('Más opciones', { exact: true }).click();
  await expect(dialog.getByLabel('Unidad', { exact: true })).toHaveValue('GL');
});

test('edits and restores one component minimum on mobile', async ({ page }) => {
  const writes = await fixture(page, { liquidQuota: true });
  let configured: number | null = null;
  let version: number | null = null;
  await page.route('**/preventivos/componentes/mesa/cantidades-minimas**', (route) => {
    if (route.request().method() === 'PUT') {
      const body = route.request().postDataJSON();
      writes.push(body);
      configured = body.quantity == null ? null : Number(body.quantity);
      version = (version ?? 0) + 1;
    }
    return route.fulfill({
      json: {
        batch_key: 'QA',
        general: {
          quantity: configured ?? 2,
          source: configured == null ? 'excel' : 'component',
          own: configured != null,
          units: ['GLN', 'LTR'],
        },
        code_count: 2,
        settings_version: version,
        imported_quantities: [1, 2],
      },
    });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('tab', { name: 'Control de salidas', exact: true }).click();
  const card = page.getByRole('region', { name: 'Mínimo para reconocer un cambio' });
  await expect(card.getByRole('button', { name: 'Editar mínimo', exact: true })).toHaveCount(1);
  await expect(card.getByText('2 por salida', { exact: true })).toBeVisible();
  await expect(card.getByText(/GLN, LTR/)).toBeVisible();
  await card.getByRole('button', { name: 'Editar mínimo', exact: true }).click();
  await card.getByRole('spinbutton', { name: 'Cantidad mínima del componente' }).fill('0.5');
  expect(await card.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
  await card.getByRole('button', { name: 'Guardar mínimo' }).click();
  await expect(card.getByText('0.5 por salida', { exact: true })).toBeVisible();
  expect(writes.at(-1)).toEqual({
    component: 'ACEITE MOTOR',
    system: 'SISTEMAS GENERALES',
    scope: 'component',
    quantity: '0.5',
    expected_version: null,
    expected_batch_key: 'QA',
  });
  await card.getByText('Origen del mínimo', { exact: true }).click();
  await card.getByRole('button', { name: 'Usar mínimo del Maestro', exact: true }).click();
  await expect(card.getByText('2 por salida', { exact: true })).toBeVisible();
  expect(writes.at(-1)).toMatchObject({ quantity: null, expected_version: 1 });
  expect(writes).toHaveLength(2);
});

test('a minimum quantity conflict retains the draft and never retries the write', async ({
  page,
}) => {
  await fixture(page);
  let writes = 0;
  await page.route('**/preventivos/componentes/mesa/cantidades-minimas**', (route) => {
    if (route.request().method() === 'PUT') {
      writes++;
      return route.fulfill({
        status: 409,
        json: { detail: 'La versión cambió. Actualiza el formulario.' },
      });
    }
    return route.fulfill({
      json: {
        batch_key: 'QA',
        general: { quantity: 2, source: 'excel', own: false, units: ['GLN'] },
        code_count: 2,
        settings_version: null,
        imported_quantities: [2],
      },
    });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('tab', { name: 'Control de salidas', exact: true }).click();
  const card = page.getByRole('region', { name: 'Mínimo para reconocer un cambio' });
  await card.getByRole('button', { name: 'Editar mínimo', exact: true }).click();
  const input = card.getByRole('spinbutton', { name: 'Cantidad mínima del componente' });
  await input.fill('1.5');
  await card.getByRole('button', { name: 'Guardar mínimo' }).click();
  await expect(card.getByText('La versión cambió. Actualiza el formulario.')).toBeVisible();
  await expect(input).toHaveValue('1.5');
  expect(writes).toBe(1);
});

test('code details only assign component and system on mobile', async ({ page }) => {
  await fixture(page);
  await page.route('**/preventivos/componentes/2801.0011.N', (route) =>
    route.fulfill({
      json: {
        item: {
          ...item,
          frequency_km: 15000,
          status: 'correct',
          issues: [],
          plan_usages: [{ ...item.plan_usages[0], frequency_km: null }],
        },
        current_configuration: {
          frequency_km: 15000,
          frequency_min_km: 15000,
          frequency_max_km: 15000,
          frequency_state: 'uniform',
          frequency_source: 'General del componente',
          compatibility_defined: true,
          variant_name: 'Aceite 15W40',
          alternatives: ['Motor: FPT'],
          exclusions: [],
          policy_version: 3,
          variant_version: 2,
          batch_key: 'QA',
          revisions: { frequency: 2, compatibility: 3 },
          families: [
            {
              family: 'FAMILIA A',
              vehicles: 7,
              compatibility: { compatible: 7 },
              frequency_km: 15000,
              frequency_min_km: 15000,
              frequency_max_km: 15000,
              frequency_state: 'uniform',
              frequency_source: 'General del componente',
            },
          ],
        },
        erp_descriptions: erpDescriptions,
        classification_id: null,
      },
    }),
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/componentes/codigos?edit_code=2801.0011.N');
  const dialog = page.locator('.catalog-detail-page');
  await expect(
    dialog.getByRole('region', { name: 'Configuración actual', exact: true }),
  ).toHaveCount(0);
  await expect(dialog.getByRole('region', { name: 'Por revisar' })).toHaveCount(0);
  await expect(dialog.getByRole('tab')).toHaveCount(0);
  await expect(dialog.getByText('Datos de origen', { exact: true })).toHaveCount(0);
  await expect(dialog.getByText('Componente importado', { exact: true })).toHaveCount(0);
  await expect(dialog.getByText('Códigos equivalentes', { exact: true })).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: /Dejar de usar|Reactivar/ })).toHaveCount(0);
  await expect(
    dialog.getByRole('button', { name: 'Componente controlado', exact: true }),
  ).toBeVisible();
  await expect(dialog.getByLabel('Sistema', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
});

for (const [mode, url] of [
  ['page', '/app/catalogo/codigos/2801.0011.N'],
  ['dialog', '/app/componentes/codigos?edit_code=2801.0011.N'],
] as const) {
  test(`classification-only ${mode} preserves existing equivalences when saving`, async ({
    page,
  }) => {
    const writes = await fixture(page);
    const existingLinks = ['0109.0012.N', 'QA-EXISTING-LINK'];
    await page.route('**/preventivos/componentes/2801.0011.N', (route) =>
      route.fulfill({
        json: {
          item: { ...item, equivalent_codes: existingLinks, classification_version: 7 },
          erp_descriptions: erpDescriptions,
          classification_id: 12,
        },
      }),
    );
    await page.goto(url);
    await expect(
      page.getByRole('button', { name: 'Componente controlado', exact: true }),
    ).toBeVisible();
    await expect(page.getByText('Códigos equivalentes', { exact: true })).toHaveCount(0);
    await expect(page.getByLabel('Añadir código equivalente', { exact: true })).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Dejar de usar|Reactivar/ })).toHaveCount(0);
    await selectComponent(page, 'ACEITE CAJA');
    await expect(page.getByRole('combobox', { name: 'Sistema', exact: true })).toHaveValue(
      'TRANSMISION',
    );
    await page.getByRole('button', { name: 'Guardar', exact: true }).click();
    await expect(page.getByText('Corrección guardada.')).toBeVisible();
    expect(writes).toHaveLength(1);
    expect(writes[0]).toEqual({
      component: 'ACEITE CAJA',
      system: 'TRANSMISION',
      equivalent_codes: existingLinks,
      expected_version: 7,
      recalculate: true,
    });
  });
}

for (const [mode, url] of [
  ['page', '/app/catalogo/codigos/2801.0011.N'],
  ['dialog', '/app/componentes/codigos?edit_code=2801.0011.N'],
] as const) {
  for (const systems of [[], ['MOTOR'], ['MOTOR', 'TRANSMISION']]) {
    test(`${mode} assigns a component with ${systems.length} systems and clears the previous system`, async ({
      page,
    }) => {
      const writes = await fixture(page);
      await page.route('**/preventivos/componentes?*', (route) => {
        if (new URL(route.request().url()).searchParams.get('limit') !== '1')
          return route.fallback();
        return route.fulfill({
          json: {
            items: [],
            components: ['ACEITE MOTOR', 'ACEITE CAJA'],
            component_systems: { 'ACEITE MOTOR': ['SISTEMAS GENERALES'], 'ACEITE CAJA': systems },
            systems: ['SISTEMAS GENERALES', ...systems],
          },
        });
      });
      await page.goto(url);
      await selectComponent(page, 'ACEITE CAJA');
      const scope = page.getByRole('region', { name: 'Clasificación del código', exact: true });
      const system = scope.getByLabel('Sistema', { exact: true });
      const save = page.getByRole('button', { name: 'Guardar', exact: true });
      if (systems.length === 1) {
        await expect(system).toHaveValue('MOTOR');
        await expect(system).toHaveAttribute('readonly', '');
      } else {
        await expect(system).toHaveValue('');
        if (systems.length > 1) {
          await expect(save).toBeDisabled();
          await expect(system.getByRole('option')).toHaveText([
            'Selecciona un sistema',
            ...systems,
          ]);
          await system.selectOption('TRANSMISION');
        } else {
          await expect(
            scope.getByText('Este componente no tiene sistema. Puedes guardar el campo vacío.'),
          ).toBeVisible();
        }
      }
      await expect(save).toBeEnabled();
      expect(writes).toHaveLength(0);
      await save.click();
      await expect(page.getByText('Corrección guardada.')).toBeVisible();
      expect(writes).toHaveLength(1);
      expect(writes[0]).toMatchObject({
        component: 'ACEITE CAJA',
        system: systems.length > 1 ? 'TRANSMISION' : (systems[0] ?? ''),
        equivalent_codes: [],
        expected_version: null,
      });
    });
  }
}

test('system metadata loading blocks saving until the component associations are known', async ({
  page,
}) => {
  await fixture(page);
  let release: () => void = () => {};
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route('**/preventivos/componentes?*', async (route) => {
    if (new URL(route.request().url()).searchParams.get('limit') !== '1') return route.fallback();
    await pending;
    await route.fulfill({
      json: {
        items: [],
        components: ['ACEITE MOTOR'],
        systems: ['MOTOR'],
        component_systems: { 'ACEITE MOTOR': ['MOTOR'] },
      },
    });
  });
  await page.goto('/app/catalogo/codigos/2801.0011.N');
  const save = page.getByRole('button', { name: 'Guardar', exact: true });
  await expect(page.getByText('Consultando los sistemas del componente…')).toBeVisible();
  await expect(save).toBeDisabled();
  release();
  await expect(page.getByLabel('Sistema', { exact: true })).toHaveValue('MOTOR');
  await expect(save).toBeEnabled();
});

const existingVariant = {
  id: '22222222-2222-2222-2222-222222222222',
  name: 'Aceite 15W40',
  version: 2,
};
for (const [mode, url] of [
  ['page', '/app/catalogo/codigos/2801.0011.N'],
  ['dialog', '/app/componentes/codigos?edit_code=2801.0011.N'],
] as const) {
  test(`${mode} classifies and assigns an existing variant with one save`, async ({ page }) => {
    const writes = await fixture(page);
    await page.route('**/clasificacion-variantes?*', (route) => {
      const component = new URL(route.request().url()).searchParams.get('component');
      return route.fulfill({
        json: {
          variants: component === 'ACEITE CAJA' ? [existingVariant] : [],
          current_variant_id: null,
          policy_version: 5,
        },
      });
    });
    await page.goto(url);
    await expect(page.getByLabel('Variante', { exact: true })).toHaveCount(0);
    await selectComponent(page, 'ACEITE CAJA');
    const variant = page.getByLabel('Variante', { exact: true });
    await expect(variant).toBeVisible();
    await expect(variant.getByRole('option')).toHaveText(['Sin variante', existingVariant.name]);
    await variant.selectOption(existingVariant.id);
    expect(writes).toHaveLength(0);
    await page.getByRole('button', { name: 'Guardar', exact: true }).click();
    await expect(page.getByText('Corrección guardada.')).toBeVisible();
    expect(writes).toHaveLength(1);
    expect(writes[0]).toMatchObject({
      component: 'ACEITE CAJA',
      system: 'TRANSMISION',
      equivalent_codes: [],
      expected_version: null,
      variant_assignment: {
        variant_id: existingVariant.id,
        variant_expected_version: 2,
        expected_version: 5,
      },
    });
  });
}

test('variant conflict keeps the draft and changing component clears the previous variant', async ({
  page,
}) => {
  await fixture(page);
  const writes: Record<string, unknown>[] = [];
  await page.route('**/clasificacion-variantes?*', (route) =>
    route.fulfill({
      json: {
        variants: [existingVariant],
        current_variant_id: null,
        policy_version: 3,
      },
    }),
  );
  await page.route('**/preventivos/componentes/2801.0011.N/correccion', (route) => {
    writes.push(route.request().postDataJSON());
    return route.fulfill({ status: 409, json: { detail: 'La versión de la variante cambió.' } });
  });
  await page.goto('/app/catalogo/codigos/2801.0011.N');
  await page.getByLabel('Variante', { exact: true }).selectOption(existingVariant.id);
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(page.getByText('La versión de la variante cambió.')).toBeVisible();
  await expect(page.getByLabel('Variante', { exact: true })).toHaveValue(existingVariant.id);
  expect(writes).toHaveLength(1);
  await selectComponent(page, 'ACEITE CAJA');
  await expect(page.getByLabel('Variante', { exact: true })).toHaveValue('');
});

test('current variant is selected and unchanged saves preserve its association', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.route('**/clasificacion-variantes?*', (route) =>
    route.fulfill({
      json: {
        variants: [existingVariant],
        current_variant_id: existingVariant.id,
        policy_version: 3,
      },
    }),
  );
  await page.goto('/app/catalogo/codigos/2801.0011.N');
  await expect(page.getByLabel('Variante', { exact: true })).toHaveValue(existingVariant.id);
  await page.getByRole('button', { name: 'Guardar', exact: true }).click();
  await expect(page.getByText('Corrección guardada.')).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0]).not.toHaveProperty('variant_assignment');
});

test('variant loading failure blocks saving and retry restores the choices', async ({ page }) => {
  await fixture(page);
  let ready = false;
  await page.route('**/clasificacion-variantes?*', (route) =>
    ready
      ? route.fulfill({
          json: { variants: [existingVariant], current_variant_id: null, policy_version: null },
        })
      : route.fulfill({ status: 503, json: { detail: 'No se pudieron consultar las variantes.' } }),
  );
  await page.goto('/app/catalogo/codigos/2801.0011.N');
  await expect(page.getByText('No se pudieron consultar las variantes.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Guardar', exact: true })).toBeDisabled();
  ready = true;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.getByLabel('Variante', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Guardar', exact: true })).toBeEnabled();
});

for (const [name, url, pageSize] of [
  ['unclassified', '/app/catalogo/por-clasificar', 30],
  ['review', '/app/catalogo/codigos?view=revision', 30],
  ['legacy pending', '/app/componentes/pendientes', 30],
  ['ERP codes', '/app/catalogo/codigos', 50],
] as const) {
  test(`${name} pagination reaches every code and resets when searching`, async ({ page }) => {
    await fixture(page);
    const codes = Array.from(
      { length: 65 },
      (_, index) => `QA-PENDING-${String(index + 1).padStart(3, '0')}`,
    );
    const requests: { offset: number; limit: number; query: string | null; statuses: string[] }[] =
      [];
    await page.route('**/preventivos/componentes?*', (route) => {
      const params = new URL(route.request().url()).searchParams;
      const offset = Number(params.get('offset') ?? 0),
        limit = Number(params.get('limit') ?? 50);
      const query = params.get('query');
      requests.push({ offset, limit, query, statuses: params.getAll('status') });
      const matching = codes.filter((code) => !query || code.includes(query));
      return route.fulfill({
        json: {
          items: matching.slice(offset, offset + limit).map((code) => ({
            ...item,
            code,
            status: name === 'unclassified' ? 'unclassified' : 'pending',
          })),
          total: matching.length,
          offset,
          limit,
          review_total: 65,
          unclassified_total: 65,
          conflict_total: 0,
          corrected_total: 0,
          components: ['ACEITE MOTOR'],
          systems: ['SISTEMAS GENERALES'],
          component_systems: { 'ACEITE MOTOR': ['SISTEMAS GENERALES'] },
          families: [],
          statuses: [],
          batch_key: 'QA',
        },
      });
    });
    await page.goto(url);
    const pager = page.getByRole('navigation', { name: 'Páginas del catálogo', exact: true });
    const previous = pager.getByRole('button', { name: 'Anterior', exact: true });
    const next = pager.getByRole('button', { name: 'Siguiente', exact: true });
    await expect(pager).toContainText(`1–${pageSize} de 65`);
    await expect(previous).toBeDisabled();
    const seen: string[] = [];
    for (let offset = 0; offset < codes.length; offset += pageSize) {
      await expect(pager).toContainText(`${offset + 1}–${Math.min(offset + pageSize, 65)} de 65`);
      seen.push(
        ...(await page.locator('.component-table tbody .component-erp-code').allTextContents()),
      );
      if (offset + pageSize < codes.length) await next.click();
    }
    expect(seen).toEqual(codes);
    await expect(next).toBeDisabled();
    await expect(previous).toBeEnabled();
    await page.reload();
    const lastOffset = Math.floor(64 / pageSize) * pageSize;
    await expect(pager).toContainText(`${lastOffset + 1}–65 de 65`);
    await previous.click();
    await expect(pager).toContainText(`${lastOffset - pageSize + 1}–${lastOffset} de 65`);
    await next.click();
    await expect(pager).toContainText(`${lastOffset + 1}–65 de 65`);
    await page
      .getByRole('textbox', { name: 'Buscar componente por código o descripción ERP', exact: true })
      .fill('QA-PENDING-065');
    await expect(pager).toContainText('1–1 de 1');
    await expect(previous).toBeDisabled();
    await expect(next).toBeDisabled();
    expect(requests.at(-1)).toMatchObject({ offset: 0, limit: pageSize, query: 'QA-PENDING-065' });
    if (name === 'unclassified')
      expect(requests.every((request) => request.statuses.join() === 'unclassified')).toBe(true);
    expect(requests.every((request) => request.limit === pageSize)).toBe(true);
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(pager).toBeVisible();
    expect(await pager.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
  });
}

function auditFixtureEntries(component = 'ACEITE MOTOR') {
  return Array.from({ length: 123 }, (_, index) => ({
    id: `history-${index}`,
    entity_kind: 'frequency',
    entity_id: index === 0 || index === 75 ? 'same-entity' : `entity-${index}`,
    action: 'frequency_updated',
    actor: 'QA',
    occurred_at: '2026-11-04T12:00:00Z',
    previous_values: null,
    new_values: {
      component,
      code: `HISTORY-${index}`,
      frequency_km: 10000,
      active: index === 0 || index === 75,
      version: index === 75 ? 2 : 3,
    },
  }));
}

for (const url of ['/app/catalogo/historial', '/app/componentes/historial']) {
  test(`history loads beyond 100 entries and keeps older revisions protected: ${url}`, async ({
    page,
  }) => {
    await fixture(page);
    const entries = auditFixtureEntries();
    const offsets: number[] = [];
    await page.route('**/preventivos/componentes/historial**', (route) => {
      const params = new URL(route.request().url()).searchParams;
      const offset = Number(params.get('offset') ?? 0);
      expect(params.get('limit')).toBe('51');
      offsets.push(offset);
      return route.fulfill({ json: entries.slice(offset, offset + 51) });
    });
    await page.goto(url);
    const rows = page.locator('.component-history-row');
    await expect(rows).toHaveCount(50);
    await expect(page.getByRole('button', { name: 'Deshacer', exact: true })).toHaveCount(1);
    const more = page.getByRole('button', { name: 'Mostrar más cambios', exact: true });
    await more.click();
    await expect(rows).toHaveCount(100);
    await expect(page.getByRole('button', { name: 'Deshacer', exact: true })).toHaveCount(1);
    await more.click();
    await expect(rows).toHaveCount(123);
    await expect(more).toHaveCount(0);
    expect(await rows.locator('.history-change span').allTextContents()).toEqual(
      entries.map((entry) => entry.new_values.code),
    );
    expect([...new Set(offsets)]).toEqual([0, 50, 100]);
    if (url.includes('/catalogo/')) {
      // Reuse the loaded cache in the component's contextual history.
      await page
        .getByRole('navigation', { name: 'Vistas de Catálogo' })
        .getByRole('link', { name: 'Componentes', exact: true })
        .click();
      await page.locator('[id="catalog-component-ACEITE%20MOTOR"]').click();
      await page.getByLabel('Opciones del componente', { exact: true }).click();
      await page.getByRole('button', { name: 'Historial', exact: true }).click();
      await expect(page.getByRole('dialog').locator('.cw-workspace-history article')).toHaveCount(
        123,
      );
    }
  });
}

test('component history can reach matching changes older than the first 100 global events', async ({
  page,
}) => {
  await fixture(page);
  const entries = auditFixtureEntries('OTRO COMPONENTE').map((entry, index) =>
    index < 115
      ? entry
      : {
          ...entry,
          new_values: { ...entry.new_values, component: 'ACEITE MOTOR' },
        },
  );
  await page.route('**/preventivos/componentes/historial**', (route) => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset') ?? 0);
    return route.fulfill({ json: entries.slice(offset, offset + 51) });
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=SISTEMAS+GENERALES',
  );
  await page.getByLabel('Opciones del componente', { exact: true }).click();
  await page.getByRole('button', { name: 'Historial', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(
    dialog.getByText('Sin cambios de este componente en los registros cargados'),
  ).toBeVisible();
  const more = dialog.getByRole('button', { name: 'Mostrar más cambios', exact: true });
  await more.click();
  await more.click();
  await expect(dialog.locator('.cw-workspace-history article')).toHaveCount(8);
  await expect(more).toHaveCount(0);
});

test('controlled components paginate all groups without dropping the system filter', async ({
  page,
}) => {
  await fixture(page);
  const names = Array.from(
    { length: 65 },
    (_, index) => `QA-GROUP-${String(index).padStart(3, '0')}`,
  );
  await page.route('**/preventivos/componentes/agrupados?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    const offset = Number(params.get('offset') ?? 0),
      limit = Number(params.get('limit'));
    expect(limit).toBe(50);
    expect(params.getAll('system')).toEqual(['SISTEMAS GENERALES']);
    const query = params.get('query');
    const matching = names.filter((name) => !query || name.includes(query));
    return route.fulfill({
      json: {
        items: matching
          .slice(offset, offset + limit)
          .map((component) => ({ ...controlledGroup, component })),
        total: matching.length,
        offset,
        limit,
        systems: ['SISTEMAS GENERALES'],
        families: [],
        batch_key: 'QA',
      },
    });
  });
  await page.goto('/app/catalogo/componentes?system=SISTEMAS+GENERALES');
  const pager = page.getByRole('navigation', { name: 'Páginas del catálogo', exact: true });
  await expect(pager).toContainText('1–50 de 65');
  const labels = page.locator('.controlled-component-table tbody button.component-code');
  const first = await labels.allTextContents();
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pager).toContainText('51–65 de 65');
  expect([...first, ...(await labels.allTextContents())]).toEqual(names);
  await expect(pager.getByRole('button', { name: 'Siguiente', exact: true })).toBeDisabled();
  await pager.getByRole('button', { name: 'Anterior', exact: true }).click();
  await expect(pager).toContainText('1–50 de 65');
  await page
    .getByRole('textbox', { name: 'Buscar componente controlado o código', exact: true })
    .fill('QA-GROUP-064');
  await expect(pager).toContainText('1–1 de 1');
});

test('component inbox reaches every page and search resets its own offset', async ({ page }) => {
  await fixture(page);
  const secondPageRequested = deferResponse();
  const releaseSecondPage = deferResponse();
  const codes = Array.from(
    { length: 55 },
    (_, index) => `QA-INBOX-${String(index).padStart(3, '0')}`,
  );
  await page.route('**/preventivos/componentes/mesa/bandeja?*', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const offset = Number(params.get('offset') ?? 0),
      query = params.get('query');
    expect(params.get('component')).toBe('ACEITE MOTOR');
    expect(params.get('system')).toBe('SISTEMAS GENERALES');
    if (offset === 25 && !query) {
      secondPageRequested.resolve();
      await releaseSecondPage.promise;
    }
    const matching = codes.filter((code) => !query || code.includes(query));
    return route.fulfill({
      json: {
        items: matching.slice(offset, offset + 25).map((code) => ({
          code,
          description: code,
          classification_version: null,
          policy_version: null,
          is_active: true,
          activity_version: null,
          destinations: [],
          dismissed: false,
        })),
        total: matching.length,
        counts: { all: 55, suggested: 55, discarded: 0 },
        offset,
        limit: 25,
        batch_key: 'QA',
        subject_id: null,
      },
    });
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=SISTEMAS+GENERALES',
  );
  const inbox = page.getByRole('complementary', { name: 'Sin clasificar', exact: true });
  const pager = inbox.locator('.cw-inbox-pager');
  const cards = inbox.locator('.cw-inbox-codes [data-code]');
  await expect(pager).toContainText('1–25 de 55');
  const seen = await cards.evaluateAll((nodes) =>
    nodes.map((node) => node.getAttribute('data-code')),
  );
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  try {
    await secondPageRequested.promise;
    await expect(inbox.getByRole('status')).toContainText('Buscando…');
    await expect(pager).toContainText('1–25 de 55');
    await expect(cards.first()).toHaveAttribute('data-code', codes[0]);
    await expect(pager.getByRole('button', { name: 'Siguiente', exact: true })).toBeDisabled();
  } finally {
    releaseSecondPage.resolve();
  }
  await expect(pager).toContainText('26–50 de 55');
  seen.push(
    ...(await cards.evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-code')))),
  );
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pager).toContainText('51–55 de 55');
  seen.push(
    ...(await cards.evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-code')))),
  );
  expect(seen).toEqual(codes);
  await expect(pager.getByRole('button', { name: 'Siguiente', exact: true })).toBeDisabled();
  await pager.getByRole('button', { name: 'Anterior', exact: true }).click();
  await expect(pager).toContainText('26–50 de 55');
  await page
    .getByRole('textbox', { name: 'Buscar código o producto', exact: true })
    .fill('QA-INBOX-054');
  await expect(cards).toHaveCount(1);
  await expect(cards).toHaveAttribute('data-code', 'QA-INBOX-054');
  await expect(pager).toHaveCount(0);
});

test('component inbox hides suggestions during a pending change to discarded products', async ({
  page,
}) => {
  await fixture(page);
  const requested = deferResponse();
  const release = deferResponse();
  await page.route('**/preventivos/componentes/mesa/bandeja?*', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const discarded = params.get('view') === 'discarded';
    if (discarded) {
      requested.resolve();
      await release.promise;
    }
    const code = discarded ? 'QA-DISCARDED' : 'QA-SUGGESTED';
    return route.fulfill({
      json: {
        items: [
          {
            code,
            description: code,
            is_active: true,
            activity_version: null,
            classification_version: null,
            policy_version: null,
            destinations: [],
            dismissed: discarded,
          },
        ],
        total: 1,
        counts: { all: 2, suggested: 1, discarded: 1 },
        offset: 0,
        limit: 25,
        batch_key: 'QA',
      },
    });
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=SISTEMAS+GENERALES',
    { waitUntil: 'domcontentloaded' },
  );
  const inbox = page.getByRole('complementary', { name: 'Sin clasificar', exact: true });
  const old = inbox.locator('[data-code="QA-SUGGESTED"]');
  await expect(old).toBeVisible();
  try {
    await inbox.getByRole('button', { name: /^Descartados/ }).click();
    await requested.promise;
    await expect(inbox.getByRole('status')).toContainText('Buscando…');
    await expect(old).toHaveCount(0);
    await expect(inbox.getByText('Sin descartados', { exact: true })).toHaveCount(0);
  } finally {
    release.resolve();
  }
  await expect(inbox.locator('[data-code="QA-DISCARDED"]')).toBeVisible();
  await expect(inbox.getByRole('status')).toHaveCount(0);
});

test('board search groups assigned codes without repeating policy reads for each variant', async ({
  page,
}) => {
  await fixture(page);
  const codes = Array.from({ length: 24 }, (_, index) => `QA-BOARD-${index}`);
  const variants = Array.from({ length: 8 }, (_, index) => ({
    id: `variant-${index}`,
    name: index === 0 ? 'Destino principal' : `Variante ${index}`,
    subject_id: 'subject',
    component: 'ACEITE MOTOR',
    system: 'SISTEMAS GENERALES',
    active: true,
    alternatives: [],
    exclusions: [],
    version: 1,
    subject_version: 1,
  }));
  const policies = codes.map((code, index) => ({
    ...variants[index % variants.length],
    code,
    reason: '',
    variant_id: variants[index % variants.length].id,
    association_conflict: index === 8,
  }));
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({
      json: {
        group: { ...controlledGroup, codes },
        codes: codes.map((code) => ({ item: { ...item, code }, erp_descriptions: [] })),
        frequencies: [],
        classification_versions: {},
        is_in_plan: true,
        available_families: [],
        independent_policy: null,
        output_quota_policies: [],
      },
    }),
  );
  await page.route('**/preventivos/componentes/compatibilidades**', (route) =>
    route.fulfill({
      json: {
        publication: {
          status: 'updated',
          calculated_at: null,
          calculation_id: null,
          batch_key: 'QA',
        },
        variants,
        policies,
        items: [],
        total: 0,
        counts: {},
        states: {},
        candidates: [],
        proposals: [],
      },
    }),
  );
  await page.addInitScript(() => {
    const get = Map.prototype.get;
    Map.prototype.get = function (this: Map<unknown, unknown>, key: unknown) {
      const value = get.call(this, key);
      if (
        typeof key === 'string' &&
        key.startsWith('QA-BOARD-') &&
        value?.code === key &&
        'variant_id' in value
      )
        performance.mark('workspace-policy-lookup');
      return value;
    };
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=SISTEMAS+GENERALES',
    { waitUntil: 'domcontentloaded' },
  );
  const board = page.getByRole('region', { name: 'En este componente' });
  const cards = board.locator('[data-code]');
  await expect(cards).toHaveCount(codes.length);
  await expect(board.locator(`[data-scope="component"] [data-code="${codes[8]}"]`)).toBeVisible();
  await page.evaluate(() => performance.clearMarks('workspace-policy-lookup'));
  await page.getByRole('textbox', { name: 'Buscar código o producto' }).fill('*DESTINO*');
  await expect(cards).toHaveCount(2);
  expect(
    await cards.evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-code'))),
  ).toEqual([codes[0], codes[16]]);
  const lookups = await page.evaluate(
    () => performance.getEntriesByName('workspace-policy-lookup').length,
  );
  await test
    .info()
    .attach('Workspace policy lookups', { body: String(lookups), contentType: 'text/plain' });
  expect(lookups).toBeLessThanOrEqual(codes.length * 4);
  await page.getByRole('textbox', { name: 'Buscar código o producto' }).fill('QA-BOARD-0 ACEITE');
  await expect(cards).toHaveCount(1);
  await expect(cards).toHaveAttribute('data-code', codes[0]);
});

async function observedCodeFixture(
  page: Page,
  observations: import('../src/api').CatalogObservation[],
) {
  await fixture(page);
  const observed = {
    ...item,
    observations,
    issues: observations.map((value) => value.message),
    status: 'corrected',
    classification_version: 4,
  };
  await page.route('**/preventivos/componentes?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('observations_only') !== 'true') return route.fallback();
    return route.fulfill({
      json: {
        items: [observed],
        total: 61,
        offset: Number(params.get('offset') ?? 0),
        limit: 30,
        observation_total: 61,
        review_total: 70,
        unclassified_total: 9,
        conflict_total: 0,
        corrected_total: 1,
        components: ['ACEITE MOTOR'],
        component_systems: { 'ACEITE MOTOR': ['SISTEMAS GENERALES'] },
        systems: ['SISTEMAS GENERALES'],
        families: [],
        statuses: [],
        batch_key: 'QA',
      },
    });
  });
  await page.route('**/preventivos/componentes/2801.0011.N', (route) =>
    route.fulfill({
      json: {
        item: observed,
        classification_id: null,
        erp_descriptions: erpDescriptions,
      },
    }),
  );
}

test('classification observation opens the code context and returns to the exact filtered page after reload', async ({
  page,
}) => {
  await observedCodeFixture(page, item.observations);
  const origin = '/app/catalogo/codigos?view=revision&query=2801&offset=30';
  await page.goto(origin);
  await page
    .getByRole('row', { name: /2801\.0011\.N/ })
    .getByRole('button', { name: item.erp_description, exact: true })
    .click();
  await expect(page).toHaveURL(/\/app\/catalogo\/codigos\/2801\.0011\.N/);
  const context = page.getByRole('region', { name: 'Observación a revisar', exact: true });
  await expect(context).toContainText(item.issues[0]);
  await expect(
    page.getByRole('button', { name: 'Componente controlado', exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(context).toContainText(item.issues[0]);
  await page.getByRole('button', { name: 'Volver a la consulta', exact: true }).click();
  expect(new URL(page.url()).pathname + new URL(page.url()).search).toBe(origin);
});

for (const kind of ['frequency_missing', 'frequency_conflict'] as const) {
  test(`${kind} opens the affected family and code in the plan, then its operational frequencies`, async ({
    page,
  }) => {
    const observation = {
      kind,
      message: 'Problema de frecuencia en el plan importado.',
      family: 'FAMILIA B',
      activity: kind === 'frequency_missing' ? 'CAMBIAR ACEITE DE MOTOR' : '',
      source_row: null,
    };
    await observedCodeFixture(page, [observation]);
    let readFamily = '';
    await page.route('**/preventivos/componentes/planes?*', (route) => {
      readFamily = new URL(route.request().url()).searchParams.get('family') ?? '';
      const planItem = {
        family: readFamily,
        activity: 'CAMBIAR ACEITE DE MOTOR',
        component: 'ACEITE MOTOR',
        system: 'SISTEMAS GENERALES',
        activity_role: 'change',
        activity_types: ['CAMBIO'],
        maintenance_types: ['MP1'],
        codes: ['2801.0011.N'],
        frequency_km: null,
        frequency_role: 'component_interval',
        conflicting: kind === 'frequency_conflict',
        source_rows: [33],
        parts: [],
      };
      return route.fulfill({
        json: {
          family: readFamily,
          families: ['FAMILIA A', 'FAMILIA B'],
          maintenance_types: ['MP1'],
          vehicle_count: 3,
          sequence_steps: [],
          special_maintenances: [],
          batch_key: 'QA',
          activities: [planItem, { ...planItem, activity: 'OTRA ACTIVIDAD', codes: ['OTHER.N'] }],
        },
      });
    });
    const origin = '/app/catalogo/codigos?view=revision&offset=30';
    await page.goto(origin);
    await page
      .getByRole('link', { name: /Problema de frecuencia.*Ver problema en el plan/ })
      .click();
    await expect(page).toHaveURL(/\/app\/mantenimiento\/planes/);
    const context = page.getByRole('region', { name: 'Observación a revisar', exact: true });
    await expect(context).toContainText(observation.message);
    await expect(context).toContainText('FAMILIA B');
    await expect(context).toContainText('El problema está en el plan importado.');
    await expect(page.locator('.plan-parts-table .plan-row-trigger')).toHaveCount(1);
    expect(readFamily).toBe('FAMILIA B');
    await expect(page.locator('.plan-entry-detail')).toContainText('CAMBIAR ACEITE DE MOTOR');
    await page
      .getByRole('link', { name: 'Editar frecuencias del componente', exact: true })
      .click();
    await expect(page.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    await expect(
      page.getByRole('heading', { name: 'Frecuencia general', exact: true }),
    ).toBeVisible();
    await context.getByRole('link', { name: 'Volver a Con observaciones', exact: true }).click();
    expect(new URL(page.url()).pathname + new URL(page.url()).search).toBe(origin);
  });
}

test('each observation keeps its own destination and obsolete unclassified filters cannot hide the review queue', async ({
  page,
}) => {
  await observedCodeFixture(page, [
    item.observations[0],
    {
      kind: 'frequency_conflict',
      message: 'Conflicto de frecuencias.',
      family: 'FAMILIA A',
      activity: '',
      source_row: null,
    },
  ]);
  await page.goto('/app/catalogo/codigos?view=revision&status=unclassified&offset=30');
  await expect(page).not.toHaveURL(/status=|offset=/);
  const links = page
    .getByRole('list', { name: 'Observaciones de 2801.0011.N', exact: true })
    .getByRole('link');
  await expect(links).toHaveCount(2);
  await expect(links.nth(0)).toHaveAttribute('href', /\/catalogo\/codigos\/2801/);
  await expect(links.nth(1)).toHaveAttribute('href', /\/mantenimiento\/planes/);
});

for (const kind of ['frequency_current_missing', 'association_conflict'] as const) {
  test(`${kind} opens the existing operational editor for the exact code`, async ({ page }) => {
    await observedCodeFixture(page, [
      {
        kind,
        message: 'Observación de la configuración vigente.',
        family: '',
        activity: '',
        source_row: null,
      },
    ]);
    await page.goto('/app/catalogo/codigos?view=revision');
    await page
      .getByRole('list', { name: 'Observaciones de 2801.0011.N', exact: true })
      .getByRole('link')
      .click();
    await expect(page).toHaveURL(/\/app\/catalogo\/componentes\/detalle/);
    const url = new URL(page.url());
    expect(url.searchParams.get('entity_component')).toBe('ACEITE MOTOR');
    expect(url.searchParams.get('entity_system')).toBe('SISTEMAS GENERALES');
    if (kind === 'frequency_current_missing') {
      expect(url.searchParams.get('frequencyCode')).toBe('2801.0011.N');
      await expect(page.getByRole('tab', { name: 'Frecuencias', exact: true })).toHaveAttribute(
        'aria-selected',
        'true',
      );
      await expect(
        page.getByRole('spinbutton', {
          name: 'Frecuencia en km de Frecuencia general',
          exact: true,
        }),
      ).toBeVisible();
    } else {
      expect(url.searchParams.get('compatibilityCode')).toBe('2801.0011.N');
      await expect(
        page
          .getByRole('dialog')
          .getByRole('heading', { name: 'Compatibilidad del código', exact: true }),
      ).toBeVisible();
    }
  });
}

test('technical observations link to affected vehicles, keeping the technical tab and review context', async ({
  page,
}) => {
  const observation = {
    kind: 'compatibility_missing_data' as const,
    message: 'Datos técnicos pendientes.',
    family: '',
    activity: '',
    source_row: null,
    padrons: ['17', '23'],
  };
  await observedCodeFixture(page, [observation]);
  await page.goto('/app/catalogo/codigos?view=revision&query=2801');
  const link = page.getByRole('link', {
    name: /Datos técnicos pendientes.*Revisar datos técnicos/,
  });
  const target = new URL((await link.getAttribute('href')) ?? '', 'http://127.0.0.1');
  expect(target.pathname).toBe('/app/flota/vehiculos/17');
  expect(target.searchParams.get('vehicleSection')).toBe('technical');
  expect(target.searchParams.get('reviewReturn')).toBe(
    '/app/catalogo/codigos?view=revision&query=2801',
  );
});

test('retired family frequency data and deep links cannot reopen the old editor', async ({
  page,
}) => {
  await fixture(page);
  await page.route('**/preventivos/componentes/mesa/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/configuracion'))
      return route.fulfill({
        json: {
          settings: {
            version: 7,
            keywords: [],
            dismissed_codes: [],
            default_alternatives: [],
            default_frequency_km: 60000,
            variant_frequencies: {},
            code_frequencies: { '2801.0011.N': 45000 },
            frequency_exceptions: {},
            family_frequencies: {
              'FAMILIA A': { '2801.0011.N': null },
              'FAMILIA B': { '2801.0011.N': 20000 },
            },
          },
          frequency_results: {
            component: {
              km: 60000,
              origin: 'component',
              inherited_km: 60000,
              inherited_origin: 'component',
            },
          },
          legacy_frequency_km: 60000,
          legacy_code_frequencies: {},
          batch_key: 'QA',
        },
      });
    if (path.endsWith('/bandeja'))
      return route.fulfill({
        json: {
          items: [],
          total: 0,
          counts: { all: 0, suggested: 0, discarded: 0 },
          offset: 0,
          limit: 25,
          batch_key: 'QA',
        },
      });
    return route.fallback();
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=SISTEMAS+GENERALES&section=frecuencias&frequencyFamily=FAMILIA+B',
  );
  await expect(
    page.getByRole('heading', { name: 'Frecuencia general', exact: true }),
  ).toBeVisible();
  await expect(page).not.toHaveURL(/frequencyFamily=/);
  await expect(
    page.getByRole('heading', { name: 'Excepciones por familia y código', exact: true }),
  ).toHaveCount(0);
  await expect(page.getByRole('dialog', { name: 'Editar excepción', exact: true })).toHaveCount(0);
  await expect(page.getByText('60,000 km', { exact: true })).toBeVisible();
});

test('an old MP comparison link reports that the observation is no longer current', async ({
  page,
}) => {
  await observedCodeFixture(page, []);
  const origin = '/app/catalogo/codigos?view=revision&query=2801';
  await page.goto(
    '/app/catalogo/codigos/2801.0011.N?reviewCode=2801.0011.N&reviewIssue=activity_mismatch&reviewReturn=' +
      encodeURIComponent(origin),
  );
  const context = page.getByRole('region', { name: 'Observación a revisar', exact: true });
  await expect(context).toContainText('Esta observación ya no aparece en el catálogo actual.');
  await expect(context).not.toContainText('La actividad del plan no coincide');
  await context.getByRole('link', { name: 'Volver a Con observaciones', exact: true }).click();
  expect(new URL(page.url()).pathname + new URL(page.url()).search).toBe(origin);
});

for (const [name, path] of [
  ['catalog', '/app/catalogo/codigos'],
  ['classic', '/app/componentes/codigos'],
]) {
  test(`${name}: MP membership without a frequency stays correct and shows an explicit absence`, async ({
    page,
  }) => {
    await fixture(page);
    const neutral = {
      ...item,
      frequency_km: null,
      frequency_min_km: null,
      frequency_max_km: null,
      frequency_state: 'undefined',
      status: 'correct',
      issues: [],
      observations: [],
    };
    await page.route('**/preventivos/componentes?*', (route) =>
      route.fulfill({
        json: {
          items: [neutral],
          total: 1,
          offset: 0,
          limit: 50,
          observation_total: 0,
          review_total: 0,
          unclassified_total: 0,
          conflict_total: 0,
          corrected_total: 0,
          components: ['ACEITE MOTOR'],
          component_systems: { 'ACEITE MOTOR': ['SISTEMAS GENERALES'] },
          systems: ['SISTEMAS GENERALES'],
          families: ['FAMILIA A'],
          statuses: [],
          batch_key: 'QA',
        },
      }),
    );
    await page.goto(path);
    const row = page.getByRole('row').filter({ has: page.getByText(item.code, { exact: true }) });
    await expect(row.getByText('Sin frecuencia definida', { exact: true })).toBeVisible();
    await expect(row.getByText('Correcto', { exact: true })).toBeVisible();
    await expect(row).not.toContainText('Por revisar');
    await expect(row).not.toContainText('Revisar frecuencia vigente');
  });
}

test('an unresolved current frequency rule keeps its warning while the absent value has a neutral label', async ({
  page,
}) => {
  await fixture(page);
  const warning = 'Faltan datos técnicos para evaluar una excepción de frecuencia.';
  await page.route('**/preventivos/componentes?*', (route) =>
    route.fulfill({
      json: {
        items: [
          {
            ...item,
            frequency_km: null,
            frequency_min_km: null,
            frequency_max_km: null,
            frequency_state: 'missing',
            status: 'pending',
            issues: [warning],
            observations: [
              {
                kind: 'frequency_technical_missing',
                message: warning,
                family: '',
                activity: '',
                source_row: null,
              },
            ],
          },
        ],
        total: 1,
        offset: 0,
        limit: 30,
        observation_total: 1,
        review_total: 1,
        unclassified_total: 0,
        conflict_total: 0,
        corrected_total: 0,
        components: ['ACEITE MOTOR'],
        component_systems: { 'ACEITE MOTOR': ['SISTEMAS GENERALES'] },
        systems: ['SISTEMAS GENERALES'],
        families: [],
        statuses: [],
        batch_key: 'QA',
      },
    }),
  );
  await page.goto('/app/catalogo/codigos?view=revision');
  const row = page.getByRole('row').filter({ has: page.getByText(item.code, { exact: true }) });
  await expect(row.getByText('Sin frecuencia definida', { exact: true })).toBeVisible();
  await expect(row.getByText('Pendiente', { exact: true })).toBeVisible();
  await expect(
    row.getByRole('link', { name: /Faltan datos técnicos.*Revisar frecuencia vigente/ }),
  ).toBeVisible();
});

test('a component without a system can read its undefined frequency without enabling writes', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.route('**/preventivos/componentes/agrupados/detalle?*', (route) =>
    route.fulfill({
      json: {
        group: { ...controlledGroup, system: '', systems: [] },
        codes: [{ item: { ...item, effective_system: '' }, erp_descriptions: [] }],
        frequencies: [],
        classification_versions: {},
        is_in_plan: true,
        available_families: ['FAMILIA A'],
        independent_policy: null,
        output_quota_policies: [],
      },
    }),
  );
  let settingsRead = false;
  await page.route('**/preventivos/componentes/mesa/configuracion?*', (route) => {
    expect(new URL(route.request().url()).searchParams.get('system')).toBe('');
    settingsRead = true;
    return route.fulfill({
      json: {
        settings: {
          version: null,
          keywords: [],
          dismissed_codes: [],
          default_alternatives: [],
          default_frequency_km: null,
          variant_frequencies: {},
          code_frequencies: {},
          frequency_exceptions: {},
        },
        frequency_results: { component: { km: null, origin: 'undefined' } },
        items: [],
        total: 0,
        counts: { all: 0, suggested: 0, discarded: 0 },
        batch_key: 'QA',
      },
    });
  });
  await page.goto(
    '/app/catalogo/componentes/detalle?entity_component=ACEITE%20MOTOR&section=frecuencias',
  );
  await expect(
    page.getByRole('heading', { name: 'Frecuencia general', exact: true }),
  ).toBeVisible();
  await expect(page.getByText('Sin frecuencia definida', { exact: true })).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Editar frecuencia de Frecuencia general', exact: true }),
  ).toBeDisabled();
  expect(settingsRead).toBe(true);
  expect(writes).toHaveLength(0);
});
import { reorganizedLocation } from '../src/reorganization';
