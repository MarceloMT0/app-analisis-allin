import { openNavigation, openView } from './navigationHelpers';
import { expect, test, type Page } from '@playwright/test';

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
  status: 'pending',
  issues: ['La actividad del plan no coincide claramente con la clasificación del maestro.'],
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
      writes.push(request.postDataJSON());
      return route.fulfill({
        json: {
          group: {
            ...controlledGroup,
            component: 'LUBRICANTE MOTOR',
            system: 'MOTOR',
            systems: ['MOTOR'],
            codes: ['2801.0011.N', '3004.0059.N'],
          },
          codes: [
            { item, erp_descriptions: erpDescriptions },
            {
              item: { ...item, code: '3004.0059.N' },
              erp_descriptions: [],
            },
          ],
          frequencies: [
            {
              family: 'FAMILIA A',
              frequency_km: 45000,
              conflicting: false,
              override_version: 1,
            },
          ],
          classification_versions: { '2801.0011.N': 1, '3004.0059.N': 1 },
          is_in_plan: true,
          available_families: ['FAMILIA A'],
          independent_policy: null,
          output_quota_policies: outputQuotaPolicies,
        },
      });
    }
    if (url.pathname === '/preventivos/componentes/agrupados/detalle') {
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
  return writes;
}

test('reviews and saves a component correction without editing Excel', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openNavigation(page);
  await expect(
    page.getByRole('link', { name: 'Componentes controlados', exact: true }),
  ).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('navigation', { name: 'Vistas de Preventivos' })).not.toBeVisible();
  await expect(
    page.getByRole('heading', { name: 'Componentes controlados', exact: true, level: 1 }),
  ).toBeVisible();
  await openView(page, 'Pendientes de clasificación');
  await expect(page.getByText('Pendientes por revisar')).toBeVisible();
  await expect(page.getByText('2801.0011.N', { exact: true })).toBeVisible();
  const pendingRow = page.getByRole('row', { name: /2801\.0011\.N/ });
  await expect(pendingRow.getByText('ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90')).toBeVisible();
  await expect(
    pendingRow.getByText('Referencia Maestro/Plan: ACEITE AVANTGARDE SAE 50 R0125 | LUKOIL'),
  ).toBeVisible();
  await pendingRow.getByRole('cell', { name: 'ACEITE MOTOR' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Descripción en salidas ERP')).toBeVisible();
  await expect(dialog.getByText('ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90')).toBeVisible();
  await expect(dialog.getByText('14 movimientos · última salida 28 ago. 2026')).toBeVisible();
  await expect(dialog.getByText('Componente en el maestro')).toBeVisible();
  await dialog.getByLabel('Componente controlado').fill('ACEITE CAJA');
  await dialog.getByLabel('Sistema', { exact: true }).fill('TRANSMISION');
  await dialog.getByLabel('Códigos equivalentes').fill('0109.0012.N');
  await expect(dialog.getByLabel('Motivo de la corrección')).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Guardar y recalcular' }).click();
  await expect(page.getByText('Corrección guardada.')).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0]).not.toHaveProperty('reason');
  expect(writes[0]).toMatchObject({
    component: 'ACEITE CAJA',
    system: 'TRANSMISION',
    equivalent_codes: ['0109.0012.N'],
    recalculate: true,
  });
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

  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openView(page, 'Pendientes de clasificación');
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
        independent_policy: null,
        output_quota_policies: [],
      },
    }),
  );
  await page.route(/\/preventivos\/componentes\/agrupados\/correccion$/, async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    writes.push(route.request().postDataJSON());
    await route.fulfill({
      json: {
        group: outsideGroup,
        codes: [],
        frequencies: [],
        classification_versions: { 'ALT-A.N': 1, 'ALT-B.N': 1 },
        is_in_plan: false,
        available_families: ['FAMILIA A', 'FAMILIA B'],
        independent_policy: {
          default_frequency_km: 180000,
          vary_by_code: true,
          vary_by_family: true,
          restrict_codes_by_family: true,
          frequency_rules: [{ code: 'ALT-B.N', family: 'FAMILIA B', frequency_km: 150000 }],
          code_families: [
            { code: 'ALT-A.N', families: ['FAMILIA A'] },
            { code: 'ALT-B.N', families: ['FAMILIA B'] },
          ],
          reason: 'Se configura control independiente.',
          version: 1,
        },
        output_quota_policies: [],
      },
    });
  });

  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openView(page, 'Componentes controlados');
  await page.getByRole('row', { name: /ALTERNADOR/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Frecuencia base').fill('180000');
  await dialog.getByLabel(/Frecuencia diferente por código/).check();
  await dialog.getByLabel(/Frecuencia diferente por familia/).check();
  await dialog.getByLabel(/No todos los códigos sirven/).check();
  await dialog.locator('.independent-rule-form select').nth(0).selectOption('ALT-B.N');
  await dialog.locator('.independent-rule-form select').nth(1).selectOption('FAMILIA B');
  await dialog.locator('.independent-rule-form input[type="number"]').fill('150000');
  await dialog.getByRole('button', { name: 'Agregar', exact: true }).last().click();
  const compatibilityRows = dialog.locator('.family-compatibility details');
  await compatibilityRows.nth(0).locator('summary').click();
  await compatibilityRows.nth(0).getByLabel('FAMILIA B').uncheck();
  await compatibilityRows.nth(1).locator('summary').click();
  await compatibilityRows.nth(1).getByLabel('FAMILIA A').uncheck();
  await expect(dialog.getByText('Resumen del cambio')).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Guardar cambios' }).click();

  expect(writes).toHaveLength(1);
  expect(writes[0]).not.toHaveProperty('reason');
  expect(writes[0]).toMatchObject({
    independent_policy: {
      default_frequency_km: 180000,
      vary_by_code: true,
      vary_by_family: true,
      restrict_codes_by_family: true,
      frequency_rules: [{ code: 'ALT-B.N', family: 'FAMILIA B', frequency_km: 150000 }],
      code_families: [
        { code: 'ALT-A.N', families: ['FAMILIA A'] },
        { code: 'ALT-B.N', families: ['FAMILIA B'] },
      ],
    },
  });
});

test('shows activities across MPs and keeps their components in the detail panel', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openView(page, 'Planes por familia');
  await expect(page.getByRole('heading', { name: 'Cómo avanza el plan' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Mantenimientos extraordinarios' })).toBeVisible();
  await expect(page.locator('.family-plan-node.selected')).toHaveText('MP1');
  await expect(page.getByRole('button', { name: 'MP0', exact: true })).toHaveCount(0);
  const table = page.locator('.family-plan-table');
  await expect(table.locator('tbody tr')).toHaveCount(4);
  const detail = page.getByLabel('Detalle de actividad');
  await expect(detail).toHaveCount(0);
  await expect(table.getByRole('columnheader', { name: 'MP4' })).toBeVisible();
  await page.getByRole('button', { name: 'MP4', exact: true }).first().click();
  await expect(table.getByRole('columnheader', { name: 'MP4' })).toHaveClass(/active-mp/);
  await table
    .getByRole('row', { name: /Cambiar aceite de caja/ })
    .locator('td')
    .nth(1)
    .click();
  await expect(detail.getByRole('heading', { name: 'Cambiar aceite de caja' })).toBeVisible();
  await expect(detail.getByText('Aceite motor')).toBeVisible();
  await expect(detail.getByText('Filtro aceite')).toBeVisible();
  await expect(detail.getByText('2801.0011.N')).toBeVisible();
  await expect(detail.getByText('2801.0012.N')).toBeVisible();
  await expect(detail.getByText('2801.0013.N')).toBeVisible();
  await expect(detail.getByText('3004.0059.N')).toBeVisible();
  await expect(detail.getByText('Aceite SAE 50')).toHaveCount(0);
  await detail.getByRole('button', { name: 'Quitar sustituto 2801.0012.N' }).click();
  await detail.getByLabel('Código ERP sustituto de 2801.0011.N').fill('0109.0012.N');
  await detail.getByRole('button', { name: 'Agregar' }).first().click();
  await detail.getByRole('button', { name: 'Guardar sustitutos' }).click();
  await expect(detail.getByText('0109.0012.N')).toBeVisible();
  expect(writes.at(-1)).toMatchObject({
    primary_code: '2801.0011.N',
    substitute_codes: ['0109.0012.N', '2801.0013.N'],
    expected_version: null,
  });
  await detail.getByRole('button', { name: 'Cerrar detalle' }).click();
  await expect(detail).toHaveCount(0);
  await expect(table.getByRole('row', { name: /Cambiar aceite de caja/ })).toBeVisible();
  await table
    .getByRole('row', { name: /Revisar soportes de motor/ })
    .locator('td')
    .last()
    .click();
  await expect(detail.getByRole('heading', { name: 'Revisar soportes de motor' })).toBeVisible();
  await expect(detail.getByText('Soporte motor')).toBeVisible();
  await expect(table).toBeVisible();
  await page.getByPlaceholder('Buscar actividad, componente o código ERP').fill('3004.0059.N');
  await expect(table.locator('tbody tr')).toHaveCount(1);
  await expect(detail).toHaveCount(0);
  await expect(table.getByText('Cambiar aceite de caja')).toBeVisible();
  await table.getByRole('row', { name: /Cambiar aceite de caja/ }).focus();
  await page.keyboard.press('Enter');
  await expect(detail.getByRole('heading', { name: 'Cambiar aceite de caja' })).toBeVisible();
  await page.getByPlaceholder('Buscar actividad, componente o código ERP').clear();
  await page.getByRole('button', { name: 'Tipo de trabajo', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Inspección', exact: true }).check();
  await page.keyboard.press('Escape');
  await expect(table.locator('tbody tr')).toHaveCount(2);
  await page.getByRole('button', { name: 'Filtrar por MP', exact: true }).click();
  await page.getByRole('checkbox', { name: 'MP4', exact: true }).check();
  await page.keyboard.press('Escape');
  await expect(table.locator('tbody tr')).toHaveCount(2);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('edits a plan transition from the kilometre flow', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openView(page, 'Planes por familia');
  await page.getByRole('button', { name: 'Editar recorrido de MP1 a MP2' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Valor original del Excel')).toBeVisible();
  await dialog.getByLabel('Nuevo recorrido en km').fill('18000');
  await dialog.getByLabel('Motivo del cambio').fill('Ajuste aprobado del plan.');
  await dialog.getByRole('button', { name: 'Guardar y recalcular' }).click();
  await expect(
    page.getByText('Kilometraje del plan actualizado. Se inició el recálculo.'),
  ).toBeVisible();
  expect(writes.at(-1)).toMatchObject({
    family: 'FAMILIA A',
    current_maintenance: 'MP1',
    next_maintenance: 'MP2',
    interval_km: 18000,
    expected_version: null,
    recalculate: true,
  });
});

test('component catalog remains usable on a narrow screen', async ({ page }) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openView(page, 'Códigos ERP');
  await expect(
    page.getByRole('heading', { name: 'Códigos ERP', level: 1, exact: true }),
  ).toBeVisible();
  await expect(page.getByText('2801.0011.N', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('manages the same data by controlled component', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openView(page, 'Componentes controlados');
  await expect(
    page.getByRole('heading', { name: 'Componentes controlados', exact: true, level: 1 }),
  ).toBeVisible();
  await page
    .getByRole('row', { name: /ACEITE MOTOR/ })
    .getByRole('cell', { name: 'SISTEMAS GENERALES' })
    .click();

  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90')).toBeVisible();
  await dialog.getByLabel('Nombre').fill('LUBRICANTE MOTOR');
  await dialog.getByLabel('Sistema').fill('MOTOR');
  await dialog.getByRole('button', { name: 'Quitar código 0109.0012.N' }).click({ force: true });
  await dialog.getByLabel('Código ERP para agregar').fill('3004.0059.N');
  await dialog.getByRole('button', { name: 'Agregar', exact: true }).click();
  await dialog.getByLabel(/FAMILIA A/).fill('45000');
  await dialog.getByRole('button', { name: 'Guardar cambios' }).click();

  await expect(page.getByText('Componente actualizado.')).toBeVisible();
  expect(writes).toHaveLength(1);
  expect(writes[0]).not.toHaveProperty('reason');
  expect(writes[0]).toMatchObject({
    current_component: 'ACEITE MOTOR',
    component: 'LUBRICANTE MOTOR',
    system: 'MOTOR',
    codes: ['2801.0011.N', '3004.0059.N'],
    expected_codes: ['0109.0012.N', '2801.0011.N'],
    frequencies: [{ family: 'FAMILIA A', frequency_km: 45000 }],
    recalculate: true,
  });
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

  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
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

test('shows a configured liquid quota in the component editor', async ({ page }) => {
  await fixture(page, { liquidQuota: true });
  await page.goto('/');
  await page.getByRole('link', { name: 'Componentes', exact: true }).click();
  await openView(page, 'Componentes controlados');
  await page.getByRole('row', { name: /ACEITE MOTOR/ }).click();

  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('heading', { name: 'Análisis de salidas' })).toBeVisible();
  await expect(dialog.getByLabel('Unidad exacta')).toHaveValue('GL');
  await expect(dialog.locator('.output-quota-limit')).toContainText('Referencia aplicada');
  await expect(dialog.locator('.output-quota-limit')).toContainText(
    'Mediana de otros buses + 20 %',
  );
});
