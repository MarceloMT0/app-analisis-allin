import { openNavigation, openView } from './navigationHelpers';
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
      .getByRole('dialog')
      .getByRole('heading', { name: 'ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90', exact: true }),
  ).toBeVisible();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('region', { name: 'Por revisar', exact: true })).toBeVisible();
  await expect(
    dialog.getByRole('link', { name: 'Revisar frecuencias ↗', exact: true }),
  ).toHaveAttribute('href', /frequencyCode=2801.0011.N/);
  await dialog.getByText('Datos de origen', { exact: true }).click();
  await expect(dialog.getByText('ACEITE DE TRANSMISIÓN API GL-4 SAE 80W90').first()).toBeVisible();
  await expect(dialog.getByText('14 movimientos · última salida 28 ago. 2026')).toBeVisible();
  await expect(dialog.getByText('Componente importado')).toBeVisible();
  await dialog.getByLabel('Componente controlado').fill('ACEITE CAJA');
  await dialog.getByLabel('Sistema', { exact: true }).fill('TRANSMISION');
  await dialog.locator('summary').filter({ hasText: 'Códigos equivalentes' }).click();
  await dialog.getByLabel('Añadir código equivalente', { exact: true }).fill('0109.0012.n');
  await dialog.getByLabel('Añadir código equivalente', { exact: true }).press('Enter');
  await expect(dialog.getByRole('list', { name: 'Códigos equivalentes añadidos' })).toContainText(
    '0109.0012.N',
  );
  await dialog.getByRole('button', { name: 'Quitar equivalente 0109.0012.N', exact: true }).click();
  await expect(dialog.getByText('Sin códigos equivalentes', { exact: true })).toBeVisible();
  await dialog.getByLabel('Añadir código equivalente', { exact: true }).fill('0109.0012.N');
  await expect(dialog.getByLabel('Motivo de la corrección')).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Guardar', exact: true }).click();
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

test('pending classification filters unclassified codes and preserves the selection on reload', async ({
  page,
}) => {
  await fixture(page);
  const unclassified = {
    ...item,
    code: 'QA-SIN-CLASIFICAR',
    status: 'unclassified',
    effective_component: '',
    effective_system: '',
    issues: [],
  };
  await page.route('**/preventivos/componentes?*', async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const statuses = params.getAll('status');
    expect(statuses.length).toBeGreaterThan(0);
    const items = [item, unclassified, secondItem].filter(
      (value) => !statuses.length || statuses.includes(value.status),
    );
    return route.fulfill({
      json: {
        items,
        total: items.length,
        offset: Number(params.get('offset') || 0),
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
          { value: 'conflict', label: 'Con conflicto' },
          { value: 'corrected', label: 'Corregido' },
        ],
        batch_key: 'QA',
      },
    });
  });
  await page.goto('/app/componentes/pendientes');
  await expect(page.getByRole('button', { name: 'Familia', exact: true })).toHaveCount(0);
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toBeVisible();
  await page.getByRole('button', { name: 'Estado', exact: true }).click();
  await expect(page.getByRole('checkbox', { name: 'Corregido', exact: true })).toHaveCount(0);
  const response = page.waitForResponse(
    (r) => new URL(r.url()).searchParams.get('status') === 'unclassified',
  );
  await page.getByRole('checkbox', { name: 'Sin clasificar', exact: true }).check();
  await response;
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toHaveCount(0);
  await expect(page.getByRole('row', { name: /QA-SIN-CLASIFICAR/ })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('row', { name: /2801\.0011\.N/ })).toHaveCount(0);
  await expect(page.getByRole('row', { name: /QA-SIN-CLASIFICAR/ })).toBeVisible();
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
  const dialog = page.getByRole('dialog', { name: 'ALTERNADOR', exact: true });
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
        settings.frequency_exceptions.v10 = body.frequency_exceptions;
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
  const workspace = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
  await expect(workspace.getByLabel('Opciones del componente', { exact: true })).toBeVisible();
  await workspace.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(workspace.getByLabel('Opciones del componente', { exact: true })).not.toBeVisible();
  await expect(workspace.getByRole('button', { name: 'Nueva variante', exact: true })).toHaveCount(
    0,
  );
  await workspace.getByRole('button', { name: 'Añadir excepción a 10W40', exact: true }).click();
  const editor = page.getByRole('dialog', { name: 'Nueva excepción', exact: true });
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

test('manages component names and inline frequencies without family forms', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const component = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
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
  const renamed = page.getByRole('dialog', { name: 'LUBRICANTE MOTOR', exact: true });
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
  await page.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await page
    .getByRole('button', { name: 'Definir sistema en Productos y uso', exact: true })
    .click();
  await expect(
    page.getByRole('button', { name: 'Definir sistema del componente', exact: true }),
  ).toBeVisible();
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
  const workspace = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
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
  await expect(input).toHaveCount(0);
  await workspace.getByRole('tab', { name: 'Frecuencias', exact: true }).click();
  await expect(input).toHaveValue('45000');
  await workspace.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await workspace.getByRole('tab', { name: 'Consumo', exact: true }).click();
  await expect(workspace.getByText('120 %', { exact: false })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await workspace.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
});

test('shows and edits the liquid control with conditional inline fields', async ({ page }) => {
  await fixture(page, { liquidQuota: true });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const dialog = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
  await dialog.getByRole('tab', { name: 'Consumo', exact: true }).click();
  await expect(
    dialog.getByRole('heading', { name: 'Salidas repetidas', exact: true }),
  ).toBeVisible();
  await expect(dialog.getByText('120 %', { exact: false })).toBeVisible();
  await dialog.getByRole('button', { name: 'Editar', exact: true }).click();
  await expect(dialog.getByLabel('Margen sobre lo habitual', { exact: true })).toHaveValue('20');
  await dialog.getByText('Más opciones', { exact: true }).click();
  await expect(dialog.getByLabel('Unidad', { exact: true })).toHaveValue('GL');
});

test('edits and restores minimum change quantities inside Consumption on mobile', async ({
  page,
}) => {
  const writes = await fixture(page, { liquidQuota: true });
  let quantity = 2;
  let version: number | null = null;
  let source = 'excel';
  await page.route('**/preventivos/componentes/mesa/cantidades-minimas**', async (route) => {
    if (route.request().method() === 'PUT') {
      const body = route.request().postDataJSON();
      writes.push(body);
      quantity = body.quantity ?? 2;
      version = (version ?? 0) + 1;
      source = body.quantity == null ? 'excel' : 'override';
    }
    return route.fulfill({
      json: {
        batch_key: 'QA',
        general: { quantity: 2, source: 'excel', own: false, units: ['GLN'] },
        variants: [],
        settings_version: null,
        items: [
          {
            code: '2801.0011.N',
            description: 'Aceite QA',
            quantity,
            imported_quantities: [2],
            units: ['GLN'],
            source,
            version,
            variant_id: null,
            is_active: true,
            inherited_quantity: 2,
            inherited_source: 'excel',
          },
        ],
      },
    });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  const dialog = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
  await dialog.getByRole('tab', { name: 'Consumo', exact: true }).click();
  const card = dialog.getByRole('region', { name: 'Cantidad mínima para reconocer un cambio' });
  await card.getByText('1 código', { exact: true }).click();
  await card.getByRole('button', { name: 'Editar mínimo de 2801.0011.N' }).click();
  await card.getByLabel('Cantidad mínima de 2801.0011.N').fill('0.5');
  await card.getByRole('button', { name: 'Guardar mínimo', exact: true }).click();
  await expect(card.getByText('Propia del código')).toBeVisible();
  expect(writes.at(-1)).toEqual({
    component: 'ACEITE MOTOR',
    system: 'SISTEMAS GENERALES',
    scope: 'code',
    code: '2801.0011.N',
    quantity: 0.5,
    expected_version: null,
    expected_batch_key: 'QA',
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await card.getByRole('button', { name: 'Editar mínimo de 2801.0011.N' }).click();
  expect(await dialog.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
  await card.getByRole('button', { name: 'Usar dato de Excel', exact: true }).click();
  await expect(card.getByRole('button', { name: 'Editar mínimo de 2801.0011.N' })).toBeVisible();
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
        variants: [],
        settings_version: null,
        items: [
          {
            code: '2801.0011.N',
            description: 'Aceite QA',
            quantity: 2,
            imported_quantities: [2],
            units: ['GLN'],
            source: 'excel',
            version: null,
            variant_id: null,
            is_active: true,
            inherited_quantity: 2,
            inherited_source: 'excel',
          },
        ],
      },
    });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('tab', { name: 'Consumo', exact: true }).click();
  const card = page.getByRole('region', { name: 'Cantidad mínima para reconocer un cambio' });
  await card.getByText('1 código', { exact: true }).click();
  await card.getByRole('button', { name: 'Editar mínimo de 2801.0011.N' }).click();
  const input = card.getByLabel('Cantidad mínima de 2801.0011.N');
  await input.fill('1.5');
  await card.getByRole('button', { name: 'Guardar mínimo', exact: true }).click();
  await expect(card.getByText('La versión cambió. Actualiza el formulario.')).toBeVisible();
  await expect(input).toHaveValue('1.5');
  expect(writes).toBe(1);
});

test('minimums inherit general then variant and keep a code exception', async ({ page }) => {
  await fixture(page);
  let general: number | null = null;
  let variant: number | null = null;
  let own: number | null = null;
  let settingsVersion: number | null = null;
  let codeVersion: number | null = null;
  const writes: Record<string, unknown>[] = [];
  const variantId = 'minimum-variant';
  const code = '2801.0011.N';
  await page.route('**/preventivos/componentes/mesa/cantidades-minimas**', (route) => {
    if (route.request().method() === 'PUT') {
      const body = route.request().postDataJSON();
      writes.push(body);
      if (body.scope === 'component') general = body.quantity;
      else if (body.scope === 'variant') variant = body.quantity;
      else own = body.quantity;
      if (body.scope === 'code') codeVersion = (codeVersion ?? 0) + 1;
      else settingsVersion = (settingsVersion ?? 0) + 1;
    }
    const inherited = variant ?? general ?? 2;
    const source = variant != null ? 'variant' : general != null ? 'component' : 'excel';
    return route.fulfill({
      json: {
        batch_key: 'QA',
        settings_version: settingsVersion,
        general: {
          quantity: general ?? 2,
          own: general != null,
          source: general != null ? 'component' : 'excel',
          units: ['GLN'],
        },
        variants: [
          {
            id: variantId,
            name: 'Aceite QA',
            version: 1,
            quantity: inherited,
            source,
            own: variant != null,
            units: ['GLN'],
          },
        ],
        items: [
          {
            code,
            description: 'Aceite QA',
            quantity: own ?? inherited,
            imported_quantities: [2],
            units: ['GLN'],
            source: own != null ? 'override' : source,
            version: codeVersion,
            variant_id: variantId,
            is_active: true,
            inherited_quantity: inherited,
            inherited_source: source,
          },
        ],
      },
    });
  });
  await page.goto('/app/componentes/controlados?edit_component=ACEITE%20MOTOR');
  await page.getByRole('tab', { name: 'Consumo', exact: true }).click();
  const card = page.getByRole('region', { name: 'Cantidad mínima para reconocer un cambio' });
  await expect(card.getByText(code, { exact: true })).toHaveCount(0);
  await card.getByRole('button', { name: 'Editar mínimo general' }).click();
  await card.getByLabel('Cantidad mínima de Mínimo general', { exact: true }).fill('3');
  await card.getByRole('button', { name: 'Guardar mínimo' }).click();
  await expect(card.getByText('General del componente', { exact: true })).toBeVisible();
  expect(writes.at(-1)).toMatchObject({ scope: 'component', quantity: 3, expected_version: null });
  await card.getByRole('button', { name: 'Editar mínimo de Aceite QA', exact: true }).click();
  await card.getByLabel('Cantidad mínima de Aceite QA', { exact: true }).fill('4');
  await card.getByRole('button', { name: 'Guardar mínimo' }).click();
  await expect(card.getByText('Propia de esta variante', { exact: true })).toBeVisible();
  expect(writes.at(-1)).toMatchObject({
    scope: 'variant',
    quantity: 4,
    variant_id: variantId,
    expected_version: 1,
    variant_expected_version: 1,
  });
  await card.getByText('1 código', { exact: true }).click();
  await card.getByRole('button', { name: `Editar mínimo de ${code}`, exact: true }).click();
  await card.getByLabel(`Cantidad mínima de ${code}`, { exact: true }).fill('0.5');
  await card.getByRole('button', { name: 'Guardar mínimo' }).click();
  await expect(card.getByText('Propia del código', { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await card.getByRole('button', { name: 'Usar variante', exact: true }).click();
  await expect(card.getByText('De la variante', { exact: true })).toBeVisible();
  await card.getByRole('button', { name: 'Usar general', exact: true }).click();
  await expect(card.getByText('Propia de esta variante', { exact: true })).toHaveCount(0);
  await card.getByRole('button', { name: 'Usar dato de Excel', exact: true }).click();
  await expect(card.getByRole('button', { name: 'Usar dato de Excel', exact: true })).toHaveCount(
    0,
  );
  expect(writes).toHaveLength(6);
  expect(await card.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBe(true);
});

test('code details show current frequency and compatibility with old plan only in origin on mobile', async ({
  page,
}) => {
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
  const dialog = page.getByRole('dialog');
  const current = dialog.getByRole('region', { name: 'Configuración actual', exact: true });
  await expect(current).toContainText('15,000 km');
  await expect(current).toContainText('Motor: FPT');
  await expect(dialog.getByRole('region', { name: 'Por revisar' })).toHaveCount(0);
  await expect(dialog.getByText('Sin frecuencia en origen', { exact: true })).toBeHidden();
  await current.getByText('Ver por familia', { exact: true }).click();
  await expect(current).toContainText('7 compatibles');
  await expect(dialog.getByText('Componente importado', { exact: true })).toBeHidden();
  await expect(dialog.getByLabel('Añadir código equivalente', { exact: true })).toBeHidden();
  await dialog.locator('summary').filter({ hasText: 'Códigos equivalentes' }).click();
  await expect(dialog.getByLabel('Añadir código equivalente', { exact: true })).toBeVisible();
  await dialog.getByText('Datos de origen', { exact: true }).click();
  await expect(dialog.getByText('Componente importado', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Sin frecuencia en origen', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
});
