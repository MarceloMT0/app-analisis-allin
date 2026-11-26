import { expect, test, type Page } from './officeFixture';
import { deferResponse } from './navigationHelpers';

const vehicle = {
  padron: 'QA-001',
  plate: 'TEST-001',
  family: 'FAMILIA QA',
  operational_status: 'OPERATIVO',
  brand: 'ALLIN TEST',
  manufacture_year: 2024,
  fuel: 'DIESEL',
  preventive_state: 'Proximo MP2',
  next_maintenance_type: 'MP2',
  remaining_km: 1200,
  component_attention_count: 1,
};

async function fixture(page: Page, withoutChange = false) {
  const writes: string[] = [];
  await page.route('**/preventivos/componentes/compatibilidades/resultados?**', (route) =>
    route.fulfill({
      json: {
        publication: {
          status: 'updated',
          calculation_id: 'qa-compatibility',
          calculated_at: null,
          batch_key: 'QA',
        },
        items: [],
        total: 0,
        policies: [],
        candidates: [],
        proposals: [],
        counts: {},
        states: {},
      },
    }),
  );
  await page.route('**/preventivos/panel?**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    await route.fulfill({
      json: {
        items: [],
        total: 0,
        fleet_total: 0,
        alert_total: 0,
        offset: 0,
        limit: 25,
        families: [],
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
    });
  });
  await page.route('**/ficha/**', async (route) => {
    if (route.request().isNavigationRequest()) return route.continue();
    if (route.request().method() !== 'GET') {
      writes.push(route.request().url());
      return route.fulfill({ status: 405, json: { detail: 'La Ficha es de consulta.' } });
    }
    const path = new URL(route.request().url()).pathname;
    if (path === '/ficha/catalogo-tecnico') {
      return route.fulfill({ json: { attributes: [], values: [], aliases: [] } });
    }
    if (path === '/ficha/componentes') {
      return route.fulfill({
        json: {
          items: [
            {
              component: 'ACEITE MOTOR',
              system: 'MOTOR',
              vehicle_count: 2,
              attention_count: 1,
              planned_vehicle_count: 2,
              state_counts: { Proximo: 1, Vigente: 1 },
              families: ['FAMILIA QA'],
              frequency_min_km: 10000,
              frequency_max_km: 10000,
            },
            {
              component: 'FILTRO DE AIRE',
              system: 'MOTOR',
              vehicle_count: 2,
              attention_count: 1,
              planned_vehicle_count: 2,
              state_counts: { Vencido: 1, Vigente: 1 },
              families: ['FAMILIA QA'],
              frequency_min_km: 20000,
              frequency_max_km: 20000,
            },
          ],
          total: 2,
          offset: 0,
          limit: 25,
          systems: ['MOTOR'],
          batch_key: 'QA',
          calculated_at: '2026-09-03T15:00:00Z',
          calculation_id: '00000000-0000-0000-0000-000000000001',
        },
      });
    }
    if (path === '/ficha/componentes/comparacion') {
      const params = new URL(route.request().url()).searchParams;
      const selectedComponents =
        params.get('scope') === 'preventive_plan'
          ? ['ACEITE MOTOR', 'FILTRO DE AIRE']
          : params.getAll('component');
      return route.fulfill({
        json: {
          rules_version: 'critical-component-comparison-v1',
          selection_count: selectedComponents.length,
          included_states: ['vencido'],
          sort: 'priority',
          items: [
            {
              padron: 'QA-001',
              plate: 'TEST-001',
              family: 'FAMILIA QA',
              operational_status: 'OPERATIVO',
              current_odometer_km: 13800,
              last_reading_date: '2026-09-02',
              cutoff_date: '2026-09-03',
              matched_count: selectedComponents.length,
              overdue_count: selectedComponents.length,
              upcoming_count: 0,
              review_count: 0,
              worst_percent: 150,
              worst_excess_percent: 50,
              worst_overdue_km: 5000,
              components: selectedComponents.map((component, index) => ({
                component,
                system: 'MOTOR',
                state: 'Vencido',
                planned: true,
                catalog_codes: [`QA-${index}.N`],
                plan_codes: [`QA-${index}.N`],
                last_codes: [`QA-${index}.N`],
                excess_percent: index ? 20 : 50,
                overdue_km: index ? 2000 : 5000,
                progress: {
                  frequency_km: index ? 20000 : 10000,
                  frequency_source: 'Plan de la familia',
                  frequency_source_rows: [12 + index],
                  distance_km: index ? 24000 : 15000,
                  percent: index ? 120 : 150,
                  bar_percent: 100,
                  remaining_km: index ? -2000 : -5000,
                  over_plan: true,
                  distance_label: 'Km desde el último cambio',
                  reason: '',
                  evidence: {
                    date: '2026-08-15',
                    work_order: 'OT-QA-15',
                    odometer_km: 4300,
                    quantity: 1,
                    unit: 'UN',
                    codes: [`QA-${index}.N`],
                    condition: 'NUEVO',
                    resolution: 'direct',
                    kind: 'erp_evidence',
                  },
                },
              })),
            },
          ],
          total: 1,
          offset: 0,
          limit: 25,
          families: ['FAMILIA QA'],
          operational_statuses: ['OPERATIVO'],
          state_options: [
            { value: 'vencido', label: 'Vencido' },
            { value: 'proximo', label: 'Próximo' },
            { value: 'revisar', label: 'Revisar' },
          ],
          sort_options: [
            { value: 'priority', label: 'Más componentes vencidos' },
            { value: 'percent_desc', label: 'Mayor desfase porcentual' },
            { value: 'overdue_km_desc', label: 'Mayor exceso en kilómetros' },
            { value: 'padron_asc', label: 'Padrón: A a Z' },
          ],
          batch_key: 'QA',
          calculated_at: '2026-09-03T15:00:00Z',
          calculation_id: '00000000-0000-0000-0000-000000000001',
        },
      });
    }
    if (path === '/ficha/componentes/detalle') {
      const selectedCode = new URL(route.request().url()).searchParams.get('code') || null;
      const codeUsage = selectedCode
        ? {
            code: selectedCode,
            status:
              selectedCode === 'QA-ACEITE.N'
                ? 'en_uso'
                : selectedCode === 'OLD.N'
                  ? 'reemplazado'
                  : 'sin_registro',
            distance_km:
              selectedCode === 'QA-ACEITE.N' ? 9500 : selectedCode === 'OLD.N' ? 4000 : null,
            start:
              selectedCode === 'NEVER.N'
                ? null
                : {
                    date: '2026-08-15',
                    work_order: 'OT-CODE',
                    odometer_km: 4300,
                    codes: [selectedCode],
                    kind: 'erp_evidence',
                    source_rows: [12],
                    maintenance_record_ids: [],
                  },
            end:
              selectedCode === 'OLD.N'
                ? {
                    date: '2026-08-25',
                    work_order: 'OT-REPLACEMENT',
                    odometer_km: 8300,
                    codes: ['QA-ACEITE.N'],
                    kind: 'erp_evidence',
                    source_rows: [15],
                    maintenance_record_ids: [],
                  }
                : null,
            issues: [],
          }
        : null;
      return route.fulfill({
        json: {
          rules_version: 'component-fleet-sheet-v1',
          component: 'ACEITE MOTOR',
          system: 'MOTOR',
          vehicle_count: 2,
          attention_count: 1,
          state_counts: { Proximo: 1, Vigente: 1 },
          families: ['FAMILIA QA'],
          code_options: ['QA-ACEITE.N', 'OLD.N', 'NEVER.N'],
          code_descriptions: {
            'QA-ACEITE.N': 'Aceite ERP actual',
            'OLD.N': 'Aceite ERP anterior',
            'NEVER.N': 'Aceite ERP sin cambios',
          },
          code_usage_available: true,
          selected_code: selectedCode,
          items: [
            {
              padron: 'QA-001',
              plate: 'TEST-001',
              family: 'FAMILIA QA',
              operational_status: 'OPERATIVO',
              current_odometer_km: 13800,
              last_reading_date: '2026-09-02',
              cutoff_date: '2026-09-03',
              state: 'Proximo',
              code_usage: codeUsage,
              planned: true,
              catalog_codes: ['QA-ACEITE.N'],
              plan_codes: ['QA-ACEITE.N'],
              last_codes: ['QA-ACEITE.N'],
              progress: {
                frequency_km: 10000,
                frequency_source: 'Plan de la familia',
                frequency_source_rows: [12],
                distance_km: 9500,
                percent: 95,
                bar_percent: 95,
                remaining_km: 500,
                over_plan: false,
                distance_label: 'Km desde el último cambio',
                reason: '',
                evidence: {
                  date: '2026-08-15',
                  work_order: 'OT-QA-15',
                  odometer_km: 4300,
                  quantity: 5,
                  unit: 'GL',
                  codes: ['QA-ACEITE.N'],
                  condition: 'NUEVO',
                  resolution: 'direct',
                  kind: 'erp_evidence',
                },
              },
            },
          ],
          total: 1,
          offset: 0,
          limit: 25,
          batch_key: 'QA',
          calculated_at: '2026-09-03T15:00:00Z',
          calculation_id: '00000000-0000-0000-0000-000000000001',
        },
      });
    }
    if (path === '/ficha/padrones/QA-001') {
      return route.fulfill({
        json: {
          vehicle,
          preventive_status: null,
          component_sheet: {
            rules_version: 'vehicle-sheet-v1',
            cutoff_date: '2026-09-03',
            current_odometer_km: 13800,
            last_reading_date: '2026-09-02',
            upcoming_threshold: 0.1,
            state_counts: { Proximo: 1, Vigente: 1 },
            components: [
              {
                component: 'ACEITE MOTOR',
                system: 'MOTOR',
                state: withoutChange ? 'Sin registro' : 'Proximo',
                planned: true,
                catalog_codes: ['QA-ACEITE.N'],
                plan_codes: ['QA-ACEITE.N'],
                last_codes: ['QA-ACEITE.N'],
                progress: {
                  frequency_km: 10000,
                  frequency_source: 'Plan de la familia',
                  frequency_source_rows: [12],
                  distance_km: 9500,
                  percent: 95,
                  bar_percent: 95,
                  remaining_km: 500,
                  over_plan: false,
                  distance_label: 'Km desde el último cambio',
                  reason: '',
                  evidence: withoutChange
                    ? null
                    : {
                        date: '2026-08-15',
                        work_order: 'OT-QA-15',
                        odometer_km: 4300,
                        quantity: 5,
                        unit: 'GL',
                        codes: ['QA-ACEITE.N'],
                        condition: 'NUEVO',
                        resolution: 'direct',
                        kind: 'erp_evidence',
                      },
                },
              },
              {
                component: 'FILTRO DE AIRE',
                system: 'MOTOR',
                state: 'Vigente',
                planned: false,
                catalog_codes: ['QA-FILTRO.N'],
                plan_codes: [],
                last_codes: ['QA-FILTRO.N'],
                progress: {
                  frequency_km: 20000,
                  frequency_source: 'Plan de la familia',
                  frequency_source_rows: [18],
                  distance_km: 2000,
                  percent: 10,
                  bar_percent: 10,
                  remaining_km: 18000,
                  over_plan: false,
                  distance_label: 'Km desde el último cambio',
                  reason: '',
                  evidence: {
                    date: '2026-08-25',
                    work_order: 'OT-QA-25',
                    odometer_km: 11800,
                    quantity: 1,
                    unit: 'UN',
                    codes: ['QA-FILTRO.N'],
                    condition: 'NUEVO',
                    resolution: 'direct',
                    kind: 'erp_evidence',
                  },
                },
              },
            ],
          },
          batch_key: 'QA',
          calculation_id: '00000000-0000-0000-0000-000000000001',
          calculated_at: '2026-09-03T15:00:00Z',
        },
      });
    }
    return route.fulfill({
      json: {
        items: [vehicle],
        total: 1,
        offset: 0,
        limit: 25,
        families: ['FAMILIA QA'],
        operational_statuses: ['OPERATIVO'],
        batch_key: 'QA',
        calculated_at: '2026-09-03T15:00:00Z',
        calculation_id: '00000000-0000-0000-0000-000000000001',
      },
    });
  });
  return writes;
}

// The former system-card/modal presentation has been retired. The canonical
// evidence, bus, history, critical and liquid journeys are tested below.
test('fleet list remains keyboard accessible and its sidebar stays collapsed across reload', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/ficha/vehiculos?lista=1&layout=classic');
  await expect(page).toHaveURL(/\/app\/flota\/vehiculos/);
  await expect(page.getByRole('heading', { name: 'Vehículos', level: 1 })).toBeVisible();
  const sidebar = page.getByRole('navigation', { name: 'Áreas de Allin' });
  await expect(sidebar).toBeVisible();
  await page.getByRole('button', { name: 'Ocultar navegación', exact: true }).press('Enter');
  await expect(sidebar).toBeHidden();
  await page.reload();
  await expect(sidebar).toBeHidden();
  await page.getByRole('button', { name: 'Abrir navegación', exact: true }).press('Enter');
  await expect(sidebar).toBeVisible();
  await expect(page.getByRole('button', { name: 'Cambiar módulo' })).toHaveCount(0);
  expect(writes).toEqual([]);
});

test('unknown location retains the new navigation and returns home', async ({ page }) => {
  await fixture(page);
  await page.goto('/app/ficha/no-existe');
  await expect(page.getByText('Página no encontrada')).toBeVisible();
  await page.getByRole('link', { name: 'Volver a Inicio' }).click();
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
});

const partsRun = '00000000-0000-0000-0000-000000000001';
const partsNextRun = '00000000-0000-0000-0000-000000000002';
async function partsFixture(
  page: Page,
  options: {
    noFrequency?: boolean;
    evidenceMode?: 'overdue' | 'missing' | 'multiple' | 'manual';
  } = {},
) {
  const writes = await fixture(page);
  const calls: string[] = [];
  let latest = partsRun;
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        publications: {
          preventive_status: { status: 'updated', calculation_id: latest },
          component_compatibility: { status: 'updated', calculation_id: 'qa-compatibility' },
          operational_alerts: { status: 'updated', calculation_id: 'qa-alerts' },
        },
        revisions: {},
        import: null,
        active: false,
      },
    }),
  );
  await page.route('**/ficha/componentes?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    calls.push(route.request().url());
    expect(params.get('search_codes')).toBe('true');
    const needle = params.get('query') ?? '';
    const offset = Number(params.get('offset') ?? 0);
    const rows = Array.from({ length: 52 }, (_, index) => ({
      component: index === 0 ? 'ACEITE MOTOR' : `COMPONENTE QA ${String(index).padStart(2, '0')}`,
      system: index === 51 ? '' : 'MOTOR',
      vehicle_count: 26,
      attention_count: 1,
      planned_vehicle_count: 26,
      state_counts: { Proximo: 1, Vigente: 25 },
      families: ['FAMILIA QA', 'OTRA FAMILIA'],
      frequency_min_km: options.noFrequency ? null : 10000,
      frequency_max_km: options.noFrequency ? null : 10000,
      matched_codes: needle === 'QA-*' ? ['QA-ACEITE.N'] : [],
    }));
    const filtered = needle === 'QA-*' ? rows.slice(0, 1) : needle === 'missing' ? [] : rows;
    return route.fulfill({
      json: {
        items: filtered.slice(offset, offset + 25),
        total: filtered.length,
        offset,
        limit: 25,
        systems: ['MOTOR'],
        batch_key: 'QA',
        calculation_id: params.get('calculation_id') || partsRun,
        calculated_at: '2026-09-03T15:00:00Z',
        code_search_available: true,
      },
    });
  });
  await page.route('**/ficha/componentes/detalle?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    calls.push(route.request().url());
    const run = params.get('calculation_id') || partsRun,
      code = params.get('code');
    const rows = Array.from({ length: 26 }, (_, index) => ({
      padron: `QA-${String(index + 1).padStart(3, '0')}`,
      plate: `TEST-${index + 1}`,
      family: index === 25 ? 'OTRA FAMILIA' : 'FAMILIA QA',
      operational_status: 'OPERATIVO',
      current_odometer_km: 13800,
      last_reading_date: '2026-09-02',
      cutoff_date: '2026-09-03',
      state: options.evidenceMode === 'overdue' ? 'Vencido' : index === 0 ? 'Proximo' : 'Vigente',
      planned: true,
      catalog_codes: ['QA-ACEITE.N', 'OLD.N'],
      plan_codes: [],
      last_codes: ['QA-ACEITE.N'],
      progress: {
        frequency_km: options.noFrequency ? null : 10000,
        frequency_source: 'General del componente',
        frequency_source_rows: [],
        distance_km:
          options.evidenceMode === 'missing'
            ? null
            : options.evidenceMode === 'overdue'
              ? 13500
              : 9500,
        percent: options.noFrequency ? null : run === partsNextRun ? 60 : 95,
        bar_percent: options.noFrequency ? null : run === partsNextRun ? 60 : 95,
        remaining_km:
          options.noFrequency || options.evidenceMode === 'missing'
            ? null
            : options.evidenceMode === 'overdue'
              ? -3500
              : 500,
        over_plan: options.evidenceMode === 'overdue',
        distance_label: 'Km desde el último cambio',
        reason: options.noFrequency ? 'Sin frecuencia definida' : '',
        evidence:
          options.evidenceMode === 'missing'
            ? null
            : {
                date: '2026-08-15',
                work_order: 'OT-QA-15',
                odometer_km: 4300,
                quantity: 1,
                unit: 'UN',
                codes:
                  options.evidenceMode === 'multiple'
                    ? ['QA-ACEITE.N', 'NO-DESCRIPTION.N']
                    : ['QA-ACEITE.N'],
                condition: 'NUEVO',
                resolution: 'direct',
                kind: options.evidenceMode === 'manual' ? 'manual_intervention' : 'erp_evidence',
              },
      },
      code_usage: code
        ? {
            code,
            status: code === 'OLD.N' ? 'reemplazado' : 'en_uso',
            distance_km: code === 'OLD.N' ? 4000 : 9500,
            start: {
              date: '2026-08-01',
              work_order: 'OT-OLD',
              odometer_km: 300,
              codes: [code],
              kind: 'erp_evidence',
              source_rows: [1],
              maintenance_record_ids: [],
            },
            end:
              code === 'OLD.N'
                ? {
                    date: '2026-08-15',
                    work_order: 'OT-NEW',
                    odometer_km: 4300,
                    codes: ['QA-ACEITE.N'],
                    kind: 'erp_evidence',
                    source_rows: [2],
                    maintenance_record_ids: [],
                  }
                : null,
            issues: [],
          }
        : null,
    }));
    const families = params.getAll('family'),
      states = params.getAll('state');
    const filtered = rows.filter(
      (row) =>
        (!families.length || families.includes(row.family)) &&
        (!states.length || states.includes(row.state)),
    );
    const offset = Number(params.get('offset') ?? 0);
    return route.fulfill({
      json: {
        component: params.get('component'),
        system: params.get('system'),
        rules_version: 'qa',
        vehicle_count: 26,
        attention_count: 1,
        state_counts: { Proximo: 1, Vigente: 25 },
        families: ['FAMILIA QA', 'OTRA FAMILIA'],
        code_options: ['QA-ACEITE.N', 'OLD.N'],
        code_descriptions: { 'QA-ACEITE.N': 'ACEITE ERP', 'OLD.N': 'ACEITE ANTERIOR' },
        code_usage_available: true,
        selected_code: code,
        items: filtered.slice(offset, offset + 25),
        total: filtered.length,
        offset,
        limit: 25,
        batch_key: 'QA',
        calculation_id: run,
        calculated_at: '2026-09-03T15:00:00Z',
      },
    });
  });
  await page.route('**/ficha/padrones/*/salidas-bajo-minimo?*', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        offset: 0,
        limit: 10,
        available: true,
        batch_key: 'QA',
        calculation_id: partsRun,
        calculated_at: null,
      },
    }),
  );
  await page.route('**/ficha/padrones/*/ultimas-salidas?*', (route) =>
    route.fulfill({
      json: {
        items: [],
        batch_key: 'QA',
        calculation_id: partsRun,
        source_calculation_id: partsRun,
        calculated_at: null,
      },
    }),
  );
  return {
    writes,
    calls,
    newPublication: () => {
      latest = partsNextRun;
    },
  };
}

test('Estado de piezas preserves both pages and filters across evidence, bus, catalog and reload', async ({
  page,
}) => {
  const { writes, calls } = await partsFixture(page);
  await page.goto('/app/flota/estado-piezas?query=all&system=MOTOR&offset=25');
  const pager = page.getByRole('navigation', { name: 'Paginación de Estado de piezas' });
  await expect(pager).toContainText('26–50 de 52');
  await page.getByRole('button', { name: 'COMPONENTE QA 25', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'COMPONENTE QA 25', exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get('listOffset')).toBe('25');
  const detailPager = page.getByRole('navigation', { name: 'Paginación de Estado de piezas' });
  await detailPager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(detailPager).toContainText('26–26 de 26');
  await expect(page.getByRole('table', { name: 'Estado del componente por bus' })).toContainText(
    'QA-026',
  );
  await page.reload();
  await expect(detailPager).toContainText('26–26 de 26');
  await page.getByRole('button', { name: 'Abrir detalle del padrón QA-026', exact: true }).click();
  const modal = page.getByRole('dialog', { name: 'COMPONENTE QA 25', exact: true });
  await expect(modal).toContainText('OT-QA-15');
  await expect(
    modal.getByRole('button', { name: 'Registrar reparación o reemplazo', exact: true }),
  ).toHaveCount(0);
  await modal.getByRole('button', { name: 'Cerrar', exact: true }).click();
  await expect(detailPager).toContainText('26–26 de 26');
  expect(new URL(page.url()).searchParams.get('offset')).toBe('25');
  const origin = new URL(page.url()).pathname + new URL(page.url()).search;
  await page.getByRole('link', { name: 'Configurar componente', exact: true }).first().click();
  await expect(page).toHaveURL(/catalogo\/componentes\/detalle/);
  await page.getByRole('link', { name: 'Volver a Estado de piezas', exact: true }).click();
  expect(new URL(page.url()).pathname + new URL(page.url()).search).toBe(origin);
  await page.getByRole('link', { name: 'Volver a Estado de piezas', exact: true }).click();
  await expect(pager).toContainText('26–50 de 52');
  expect(writes).toHaveLength(0);
  expect(calls.some((value) => value.includes('calculation_id=' + partsRun))).toBe(true);
});

test('Estado de piezas searches code patterns and separates replaced code use from component life', async ({
  page,
}) => {
  await partsFixture(page);
  await page.goto('/app/flota/estado-piezas');
  await page.getByRole('textbox', { name: 'Buscar componente o código', exact: true }).fill('QA-*');
  await expect(page.getByRole('list', { name: 'Componentes de Estado de piezas' })).toContainText(
    'Códigos coincidentes: QA-ACEITE.N',
  );
  await page.getByRole('button', { name: 'ACEITE MOTOR', exact: true }).click();
  await expect(page).toHaveURL(/code=QA-ACEITE.N/);
  await page.getByRole('button', { name: 'Código consultado', exact: true }).click();
  await page
    .getByRole('searchbox', { name: 'Buscar opciones de Código consultado', exact: true })
    .fill('OLD*');
  await page.getByRole('checkbox', { name: 'OLD.N · ACEITE ANTERIOR', exact: true }).check();
  await page.getByRole('button', { name: 'Código consultado', exact: true }).click();
  const row = page.getByRole('row').filter({
    has: page.getByRole('button', { name: 'Abrir detalle del padrón QA-001', exact: true }),
  });
  await expect(row).toContainText('ACEITE ANTERIOR');
  await expect(row).toContainText('Reemplazado');
  await expect(row).not.toContainText('OLD.N');
  await expect(row).toContainText('4,000 km de duración final');
  await expect(row).toContainText('95 %');
  await row.getByRole('cell').nth(4).click();
  await expect(page.getByRole('dialog', { name: 'ACEITE ANTERIOR', exact: true })).toContainText(
    'OT-NEW',
  );
});

test('Estado de piezas retains its publication until the user updates and handles missing frequencies', async ({
  page,
}) => {
  const { newPublication } = await partsFixture(page, { noFrequency: true });
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&partsCalculation=' +
      partsRun,
  );
  const table = page.getByRole('table', { name: 'Estado del componente por bus' });
  await expect(table.getByText('Sin frecuencia definida', { exact: true }).first()).toBeVisible();
  await expect(table).not.toContainText('0 %');
  newPublication();
  await page.getByRole('button', { name: 'Actualizar datos', exact: true }).click();
  await expect(page).toHaveURL(new RegExp('partsCalculation=' + partsNextRun));
});

test('Estado de piezas supports mobile filters, empty results and safe contextual returns', async ({
  page,
}) => {
  await partsFixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/flota/estado-piezas');
  await page.getByRole('button', { name: 'Filtros', exact: true }).click();
  await page.getByRole('button', { name: 'Sistema', exact: true }).click();
  await page.getByRole('checkbox', { name: 'MOTOR', exact: true }).check();
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await page
    .getByRole('textbox', { name: 'Buscar componente o código', exact: true })
    .fill('missing');
  await expect(page.getByText('No encontramos componentes', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.goto(
    '/app/flota/vehiculos/QA-001?partsReturn=' + encodeURIComponent('https://example.com/'),
  );
  await expect(
    page.getByRole('link', { name: 'Volver a Estado de piezas', exact: true }),
  ).toHaveCount(0);
});

test('Estado de piezas keeps the visible snapshot when a new publication arrives', async ({
  page,
}) => {
  const { newPublication } = await partsFixture(page);
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&partsCalculation=' +
      partsRun,
  );
  const table = page.getByRole('table', { name: 'Estado del componente por bus' });
  await expect(table.getByText('95 %', { exact: true }).first()).toBeVisible();
  newPublication();
  await page.evaluate(() => window.dispatchEvent(new Event('allin:operation')));
  await expect(
    page.getByText('Hay nuevos resultados publicados. Actualiza para consultarlos.', {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await page.getByRole('checkbox', { name: 'OTRA FAMILIA', exact: true }).check();
  await page.getByRole('button', { name: 'Familia', exact: true }).click();
  await expect(table).toContainText('QA-026');
  await expect(table.getByText('95 %', { exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get('partsCalculation')).toBe(partsRun);
  await page.getByRole('button', { name: 'Actualizar resultados', exact: true }).click();
  await expect(table.getByText('60 %', { exact: true })).toBeVisible();
});

test('Estado de piezas links the canonical bus and restores its exact component context after reload', async ({
  page,
}) => {
  await partsFixture(page);
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&family=FAMILIA+QA&state=Proximo&partsCalculation=' +
      partsRun,
  );
  await page.getByRole('button', { name: 'Abrir detalle del padrón QA-001', exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('link', { name: 'Abrir ficha del bus', exact: true })
    .click();
  await expect(page.getByRole('heading', { name: 'Padrón QA-001', exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole('link', { name: 'Volver a Estado de piezas', exact: true }).click();
  const url = new URL(page.url());
  expect(url.searchParams.getAll('family')).toEqual(['FAMILIA QA']);
  expect(url.searchParams.getAll('state')).toEqual(['Proximo']);
  await expect(page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('table', { name: 'Estado del componente por bus' })).toContainText(
    'QA-001',
  );
});

test('Estado de piezas recovers a failed read without sending writes', async ({ page }) => {
  const { writes } = await partsFixture(page);
  let fail = true;
  await page.route('**/ficha/componentes?*', (route) =>
    fail
      ? route.fulfill({ status: 503, json: { detail: 'Publicación temporalmente no disponible' } })
      : route.fallback(),
  );
  await page.goto('/app/flota/estado-piezas');
  await expect(
    page.getByText('Publicación temporalmente no disponible', { exact: true }),
  ).toBeVisible();
  fail = false;
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.getByRole('list', { name: 'Componentes de Estado de piezas' })).toContainText(
    'ACEITE MOTOR',
  );
  expect(writes).toHaveLength(0);
});

test('Estado de piezas keeps failed evidence links recoverable without opening a modal', async ({
  page,
}) => {
  await partsFixture(page);
  await page.route('**/ficha/componentes/detalle?*', (route) =>
    route.fulfill({ status: 503, json: { detail: 'Error de lectura de prueba' } }),
  );
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE+MOTOR&entity_system=MOTOR&pieceVehicle=QA-001',
  );
  await expect(page.getByText('Error de lectura de prueba')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Reintentar', exact: true })).toBeEnabled();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('Estado de piezas can return to the list from a detail URL without a component', async ({
  page,
}) => {
  const { calls } = await partsFixture(page);
  await page.goto('/app/flota/estado-piezas/detalle?entity_system=MOTOR');
  await expect(page.getByText('Selecciona un componente para ver sus buses.')).toBeVisible({
    timeout: 3000,
  });
  expect(calls.some((value) => new URL(value).pathname === '/api/ficha/componentes/detalle')).toBe(
    false,
  );
  await page.getByRole('link', { name: 'Volver a Estado de piezas', exact: true }).click();
  await expect(page.getByRole('list', { name: 'Componentes de Estado de piezas' })).toBeVisible();
});

test('Estado de piezas can recover an out-of-range direct page', async ({ page }) => {
  await partsFixture(page);
  await page.goto('/app/flota/estado-piezas?offset=999&partsCalculation=' + partsRun);
  await expect(page.getByText('Esta página no tiene resultados', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Volver a la primera página', exact: true }).click();
  await expect(
    page.getByRole('navigation', { name: 'Paginación de Estado de piezas' }),
  ).toContainText('1–25 de 52');
});

test('Estado de piezas evidence prioritizes the description and excess without duplicate metrics', async ({
  page,
}) => {
  const { writes } = await partsFixture(page, { evidenceMode: 'overdue' });
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&partsCalculation=' +
      partsRun,
  );
  const row = page
    .getByRole('table', { name: 'Estado del componente por bus' })
    .locator('tbody tr')
    .first();
  await expect(row.getByRole('cell').last()).toContainText('3,500 km');
  await expect(row.getByRole('cell').last()).toContainText('de exceso');
  await expect(row.getByRole('cell').last()).not.toContainText('-3,500');
  await row.click();
  const modal = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
  await expect(modal.getByText('Exceso de recorrido', { exact: true })).toBeVisible();
  await expect(modal.getByText('3,500 km', { exact: true })).toBeVisible();
  await expect(modal.getByText('ACEITE ERP', { exact: true })).toBeVisible();
  await expect(modal.getByText('Código ERP · QA-ACEITE.N', { exact: true })).toHaveCount(1);
  await expect(modal).not.toContainText('%');
  await expect(modal.getByText(/Salidas por debajo del mínimo/)).toHaveCount(0);
  const hierarchy = await modal.locator('.part-record-products').evaluate((node) => {
    const description = node.querySelector('strong')!,
      code = node.querySelector('small')!;
    return (
      parseFloat(getComputedStyle(description).fontSize) >
      parseFloat(getComputedStyle(code).fontSize)
    );
  });
  expect(hierarchy).toBe(true);
  await page.keyboard.press('Escape');
  await expect(modal).toBeHidden();
  expect(writes).toEqual([]);
});

test('Estado de piezas opens every cell in the row, shows product descriptions and restores keyboard focus', async ({
  page,
}) => {
  const { writes } = await partsFixture(page);
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&partsCalculation=' +
      partsRun,
  );
  const table = page.getByRole('table', { name: 'Estado del componente por bus' });
  const row = table.locator('tbody tr').first();
  const trigger = row.getByRole('button', { name: 'Abrir detalle del padrón QA-001', exact: true });
  await expect(row.getByText('ACEITE ERP', { exact: true })).toBeVisible();
  await expect(row).not.toContainText('QA-ACEITE.N');
  await expect(row).not.toContainText('TEST-1');
  await expect(row).toContainText('Frecuencia: 10,000 km');
  await expect(row.getByRole('cell').last()).toContainText('500 km');
  await expect(row.getByRole('cell').last()).toContainText('restantes');
  await expect(table.getByText('Ver evidencia', { exact: true })).toHaveCount(0);
  await expect(row.getByRole('cell')).toHaveCount(5);
  const modal = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
  for (let cell = 0; cell < 5; cell++) {
    await row.getByRole('cell').nth(cell).click();
    await expect(modal).toBeVisible();
    expect(new URL(page.url()).searchParams.get('pieceVehicle')).toBe('QA-001');
    await page.keyboard.press('Escape');
    await expect(modal).toBeHidden();
    await expect(trigger).toBeFocused();
  }
  await trigger.press('Enter');
  await expect(modal).toBeVisible();
  await page.keyboard.press('Escape');
  await trigger.press('Space');
  await expect(modal).toBeVisible();
  await page.reload();
  await expect(modal).toBeVisible();
  expect(writes).toEqual([]);
});

for (const mode of ['missing', 'multiple', 'manual'] as const) {
  test(`Estado de piezas evidence preserves ${mode} records and missing descriptions on mobile`, async ({
    page,
  }) => {
    await partsFixture(page, { evidenceMode: mode, noFrequency: mode === 'multiple' });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(
      '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&pieceVehicle=QA-001&partsCalculation=' +
        partsRun,
    );
    const modal = page.getByRole('dialog', { name: 'ACEITE MOTOR', exact: true });
    await expect(modal).toBeVisible();
    if (mode === 'missing') {
      await expect(modal.getByText('Sin cambio registrado', { exact: true })).toBeVisible();
      await expect(modal.getByText('Sin recorrido calculado', { exact: true })).toBeVisible();
      await expect(modal.getByText('Producto registrado', { exact: true })).toHaveCount(0);
    } else if (mode === 'multiple') {
      await expect(modal.getByText('Sin frecuencia definida', { exact: true })).toHaveCount(1);
      await expect(modal.getByText('ACEITE ERP', { exact: true })).toBeVisible();
      await expect(modal.getByText('Descripción no disponible', { exact: true })).toBeVisible();
      await expect(modal.getByText('Código ERP · NO-DESCRIPTION.N', { exact: true })).toBeVisible();
    } else {
      await expect(
        modal.getByRole('heading', { name: 'Intervención registrada', exact: true }),
      ).toBeVisible();
    }
    expect(await modal.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
    await modal.getByRole('link', { name: 'Abrir ficha del bus', exact: true }).focus();
    await expect(
      modal.getByRole('link', { name: 'Abrir ficha del bus', exact: true }),
    ).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(modal).toBeHidden();
  });
}

test('Estado de piezas shows the latest five component outputs including other codes when a code is selected', async ({
  page,
}) => {
  const { writes } = await partsFixture(page);
  await page.route('**/ficha/padrones/*/ultimas-salidas?*', (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect(params.get('component')).toBe('ACEITE MOTOR');
    expect(params.get('system')).toBe('MOTOR');
    expect(params.get('calculation_id')).toBe(partsRun);
    expect(params.has('code')).toBe(false);
    return route.fulfill({
      json: {
        items: Array.from({ length: 5 }, (_, index) => ({
          id: index,
          date: `2026-09-0${5 - index}`,
          work_order: 'OT-' + index,
          code: index ? 'OTHER.N' : 'QA-ACEITE.N',
          description: index ? 'OTRO PRODUCTO ' + index : 'PRODUCTO ACTUAL',
          quantity: 1.25,
          unit: 'GL',
        })),
        batch_key: 'QA',
        calculation_id: partsRun,
        source_calculation_id: partsRun,
        calculated_at: null,
      },
    });
  });
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&code=QA-ACEITE.N&pieceVehicle=QA-001&partsCalculation=' +
      partsRun,
  );
  const recent = page.getByRole('region', { name: 'Últimas salidas del componente' });
  await expect(recent.getByRole('listitem')).toHaveCount(5);
  await expect(recent.getByRole('listitem').first()).toContainText('PRODUCTO ACTUAL');
  await expect(recent.getByRole('listitem').last()).toContainText('OTRO PRODUCTO 4');
  await expect(recent).toContainText('1.25 GL');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.getByRole('dialog').evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true);
  expect(writes).toEqual([]);
});

test('Estado de piezas recent outputs can retry failed reads and hide a successful empty list', async ({
  page,
}) => {
  await partsFixture(page);
  let fail = true;
  await page.route('**/ficha/padrones/*/ultimas-salidas?*', (route) =>
    fail
      ? route.fulfill({
          status: 503,
          json: { detail: 'No se pudieron consultar las últimas salidas' },
        })
      : route.fulfill({
          json: {
            items: [],
            batch_key: 'QA',
            calculation_id: partsRun,
            source_calculation_id: partsRun,
            calculated_at: null,
          },
        }),
  );
  await page.goto(
    '/app/flota/estado-piezas/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR&pieceVehicle=QA-001&partsCalculation=' +
      partsRun,
  );
  const recent = page.getByRole('region', { name: 'Últimas salidas del componente' });
  await expect(recent).toContainText('No se pudieron consultar las últimas salidas');
  fail = false;
  await recent.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(recent).toHaveCount(0);
});

async function fleetBusFixture(page: Page) {
  const base = await partsFixture(page);
  await page.route(
    (url) => ['/ficha/padrones/QA-001', '/ficha/padrones/QA-002'].includes(url.pathname),
    (route) => {
      const url = new URL(route.request().url()),
        run = url.searchParams.get('calculation_id') || partsRun;
      const updated = run === partsNextRun;
      const components = Array.from({ length: 52 }, (_, i) => ({
        component: `PIEZA QA ${i + 1}`,
        system: i === 51 ? '' : 'MOTOR',
        state: updated ? 'Vigente' : i < 26 ? 'Vencido' : 'Vigente',
        planned: false,
        catalog_codes: [`QA-${i + 1}.N`],
        plan_codes: [],
        last_codes: [`QA-${i + 1}.N`],
        progress: {
          frequency_km: 10000,
          frequency_source: 'Frecuencia del componente',
          frequency_source_rows: [],
          distance_km: updated ? 6000 : i < 26 ? 11000 : 9500,
          percent: updated ? 60 : i < 26 ? 110 : 95,
          bar_percent: 100,
          remaining_km: updated ? 4000 : i < 26 ? -1000 : 500,
          over_plan: !updated && i < 26,
          distance_label: 'Km desde cambio',
          reason: '',
          evidence: {
            date: '2026-08-15',
            work_order: 'OT-BUS',
            odometer_km: 4300,
            quantity: 1,
            unit: 'UN',
            codes: [`QA-${i + 1}.N`],
            condition: 'NUEVO',
            resolution: 'direct',
            kind: 'erp_evidence',
          },
        },
      }));
      return route.fulfill({
        json: {
          vehicle: {
            ...vehicle,
            padron: url.pathname.split('/').at(-1),
            component_attention_count: updated ? 0 : 26,
          },
          preventive_status: null,
          component_sheet: {
            rules_version: 'QA',
            cutoff_date: '2026-09-03',
            current_odometer_km: 15300,
            last_reading_date: '2026-09-02',
            upcoming_threshold: 0.1,
            state_counts: updated ? { Vigente: 52 } : { Vencido: 26, Vigente: 26 },
            components,
          },
          code_descriptions: Object.fromEntries(
            components.map((item, i) => [item.catalog_codes[0], `PRODUCTO QA ${i + 1}`]),
          ),
          batch_key: 'QA',
          calculation_id: run,
          calculated_at: '2026-09-03T15:00:00Z',
        },
      });
    },
  );
  await page.route('**/ficha/padrones/*/salidas?*', (route) => {
    const params = new URL(route.request().url()).searchParams,
      offset = Number(params.get('offset') || 0);
    expect(params.get('calculation_id')).toBeTruthy();
    const rows = Array.from({ length: 26 }, (_, i) => ({
      id: i + 1,
      date: '2026-09-01',
      work_order: `OT-HIST-${i}`,
      code: 'OTHER.N',
      description: `PRODUCTO HISTÓRICO ${i + 1}`,
      component: 'PIEZA QA 1',
      system: 'MOTOR',
      quantity: 1.25,
      unit: 'GL',
      odometer_km: 9000,
    }));
    const filtered =
      params.get('query') === 'missing'
        ? []
        : params.get('query') === 'HIST*26'
          ? [rows[25]]
          : rows;
    return route.fulfill({
      json: {
        items: filtered.slice(offset, offset + 25),
        total: filtered.length,
        offset,
        limit: 25,
        calculation_id: params.get('calculation_id'),
        source_calculation_id: partsRun,
        batch_key: 'QA',
        calculated_at: null,
      },
    });
  });
  await page.route(
    (url) => url.pathname === '/ficha/intervenciones',
    (route) => {
      expect(new URL(route.request().url()).searchParams.get('padron')).toBe('QA-001');
      return route.fulfill({
        json: {
          items: [true, false].map((active, i) => ({
            id: `work-${i}`,
            component: `TRABAJO QA ${i}`,
            system: 'MOTOR',
            code: '',
            condition: 'repair',
            quantity: 2,
            life_km: 5000,
            notes: 'OBSERVACIÓN QA',
            campaign_name: 'CAMPAÑA QA',
            campaign_id: active ? 'campaign-qa' : null,
            padron: 'QA-001',
            performed_on: '2026-09-02',
            odometer_km: 14000,
            is_active: active,
            version: 1,
          })),
          has_more: false,
        },
      });
    },
  );
  return base;
}

test('Flota replaces a pending vehicle read with a retryable error and then the Ficha', async ({
  page,
}) => {
  await fixture(page);
  const pending = deferResponse();
  let available = false;
  await page.route(/\/ficha\/padrones\/QA-001(?:\?.*)?$/, async (route) => {
    await pending.promise;
    if (available) return route.fallback();
    return route.fulfill({ status: 503, json: { detail: 'La Ficha está temporalmente ocupada.' } });
  });

  await page.goto('/app/flota/vehiculos/QA-001');
  const ficha = page.getByRole('region', { name: 'Ficha del padrón QA-001' });
  const loading = ficha.getByText('Cargando ficha del bus…', { exact: true });
  try {
    await expect(loading).toBeVisible();
  } finally {
    pending.resolve();
  }
  const error = ficha.getByRole('alert');
  await expect(error).toContainText('La Ficha está temporalmente ocupada.');
  await expect(loading).toHaveCount(0);

  available = true;
  await error.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(ficha.getByText('TEST-001 · FAMILIA QA', { exact: true })).toBeVisible();
  await expect(error).toHaveCount(0);
});

test('Flota vehicle summary filters and paginates descriptions and restores its evidence after reload', async ({
  page,
}) => {
  const { writes } = await fleetBusFixture(page);
  await page.goto('/app/flota/vehiculos/QA-001');
  await expect(page.getByRole('heading', { name: 'Padrón QA-001', exact: true })).toBeVisible();
  await expect(page.getByRole('group', { name: 'Resumen del padrón', exact: true })).toContainText(
    'MP2',
  );
  await expect(page.getByRole('group', { name: 'Resumen del padrón', exact: true })).toContainText(
    'Datos al',
  );
  await expect(page.locator('.fleet-bus-heading')).toContainText('ALLIN TEST · 2024 · DIESEL');
  await expect(page.getByRole('tab', { name: 'Resumen', exact: true })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  const pager = page.getByRole('navigation', { name: 'Paginación de la ficha del bus' });
  await expect(
    page.getByRole('button', { name: 'Abrir sistema MOTOR', exact: true }),
  ).toContainText('51 componentes');
  const noSystem = page.getByRole('button', { name: 'Abrir sistema Sin sistema', exact: true });
  await expect(noSystem).toContainText('1 componente');
  await noSystem.focus();
  await page.keyboard.press('Enter');
  await expect(pager).toContainText('1–1 de 1');
  await expect(page.getByRole('table', { name: 'Componentes del bus' })).toContainText(
    'PIEZA QA 52',
  );
  await expect(page.getByRole('table', { name: 'Componentes del bus' })).toContainText('Vigente');
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Sin sistema', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Todos los sistemas', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Por atender en toda la ficha', exact: true }),
  ).toBeVisible();
  await expect(pager).toContainText('1–25 de 26');
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pager).toContainText('26–26 de 26');
  await page.reload();
  await expect(pager).toContainText('26–26 de 26');
  await page.getByRole('checkbox', { name: 'Mostrar todos los componentes' }).check();
  await page
    .getByRole('textbox', { name: 'Buscar componente o producto del bus' })
    .fill('PRODUCTO*52');
  await expect(pager).toContainText('1–1 de 1');
  const row = page.getByRole('table', { name: 'Componentes del bus' }).locator('tbody tr').first();
  await expect(row).toContainText('PIEZA QA 52');
  await expect(row).not.toContainText('PRODUCTO QA 52');
  await row.getByRole('cell').last().click();
  const modal = page.getByRole('dialog', { name: 'PIEZA QA 52', exact: true });
  await expect(modal).toContainText('PRODUCTO QA 52');
  await page.reload();
  await expect(modal).toBeVisible();
  await page.keyboard.press('Escape');
  expect(new URL(page.url()).searchParams.get('busQuery')).toBe('PRODUCTO*52');
  expect(writes).toEqual([]);
});

test('Flota component opens the shared work form with its bus and exact component and keeps the evidence after closing', async ({
  page,
}) => {
  const { writes } = await fleetBusFixture(page);
  await page.route('**/ficha/intervenciones/opciones', (route) =>
    route.fulfill({
      json: {
        vehicles: [
          { padron: 'QA-001', family: 'FAMILIA QA' },
          { padron: 'QA-002', family: 'FAMILIA QA' },
        ],
        components: [
          { component: 'PIEZA QA 1', system: 'MOTOR', codes: [] },
          {
            component: 'PIEZA QA 52',
            system: '',
            codes: ['QA-52.N'],
            products: [{ code: 'QA-52.N', description: 'PRODUCTO QA 52' }],
          },
        ],
      },
    }),
  );
  await page.route('**/ficha/intervenciones/kilometraje?**', (route) => {
    expect(new URL(route.request().url()).searchParams.get('padron')).toBe('QA-002');
    return route.fulfill({ json: { odometer_km: 15300, reading_date: '2026-09-02' } });
  });
  await page.route('**/ficha/intervenciones/frecuencias?**', (route) => {
    const params = new URL(route.request().url()).searchParams;
    expect(params.getAll('padron')).toEqual(['QA-002']);
    expect(params.get('component')).toBe('PIEZA QA 52');
    expect(params.get('system')).toBe('');
    expect(params.get('code')).toBe('');
    return route.fulfill({
      json: { items: [{ padron: 'QA-002', new_km: 10000, repair_km: 5000 }] },
    });
  });
  await page.goto('/app/flota/vehiculos/QA-002?busAll=1&busQuery=PRODUCTO*52');
  await page
    .getByRole('table', { name: 'Componentes del bus' })
    .locator('tbody tr')
    .first()
    .click();
  const evidence = page.getByRole('dialog', { name: 'PIEZA QA 52', exact: true });
  await evidence.getByRole('button', { name: 'Registrar trabajo', exact: true }).click();
  const form = page.getByRole('dialog', { name: 'Registrar trabajo', exact: true });
  await expect(form.getByRole('combobox', { name: 'Padrón', exact: true })).toContainText('QA-002');
  await expect(
    form.getByRole('combobox', { name: 'Componente controlado', exact: true }),
  ).toContainText('PIEZA QA 52');
  await expect(
    form.getByRole('combobox', { name: 'Componente controlado', exact: true }),
  ).toContainText('Sistema por definir');
  await expect(form.getByLabel('Kilometraje al intervenir')).toHaveValue('15300');
  await expect(form.getByText('5,000 km', { exact: true })).toBeVisible();
  await form.getByRole('button', { name: 'Cancelar', exact: true }).click();
  await expect(form).toHaveCount(0);
  await expect(evidence).toBeVisible();
  await expect(
    evidence.getByRole('button', { name: 'Registrar trabajo', exact: true }),
  ).toBeFocused();
  expect(new URL(page.url()).searchParams.get('busQuery')).toBe('PRODUCTO*52');
  expect(new URL(page.url()).searchParams.get('busPiece')).toBe('PIEZA QA 52');
  expect(writes).toEqual([]);
});

test('Flota vehicle history separates published outputs and current interventions with paging and evidence', async ({
  page,
}) => {
  const { writes } = await fleetBusFixture(page);
  await page.route('**/analisis/sedes?**', (route) =>
    route.fulfill({ json: { sites: [{ value: 'CENTRAL', label: 'CENTRAL' }] } }),
  );
  await page.goto('/app/flota/vehiculos/QA-001?vehicleSection=history');
  const pager = page.getByRole('navigation', { name: 'Paginación de la ficha del bus' });
  await expect(pager).toContainText('1–25 de 26');
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pager).toContainText('26–26 de 26');
  await page.getByRole('button', { name: 'PRODUCTO HISTÓRICO 26', exact: true }).click();
  const modal = page.getByRole('dialog', { name: 'PRODUCTO HISTÓRICO 26', exact: true });
  await expect(modal).toContainText('OT-HIST-25');
  await page.reload();
  await expect(modal).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('textbox', { name: 'Buscar en las salidas del bus' }).fill('HIST*26');
  await expect(pager).toContainText('1–1 de 1');
  const siteRead = page.waitForRequest((request) => {
    const url = new URL(request.url());
    return url.pathname.endsWith('/QA-001/salidas') && url.searchParams.get('site') === 'CENTRAL';
  });
  await page.getByRole('button', { name: 'Sede de la salida', exact: true }).click();
  await page.getByRole('checkbox', { name: 'CENTRAL', exact: true }).click();
  expect(new URL((await siteRead).url()).searchParams.get('query')).toBe('HIST*26');
  await page.keyboard.press('Escape');
  await page.getByRole('tab', { name: 'Trabajos', exact: true }).click();
  await expect(pager).toContainText('Página 1');
  await expect(pager.getByRole('button', { name: 'Siguiente', exact: true })).toBeDisabled();
  await expect(page.getByRole('table', { name: 'Historial del bus' })).toContainText('Anulada');
  await page.getByRole('button', { name: 'TRABAJO QA 0', exact: true }).click();
  const work = page.getByRole('dialog', { name: 'TRABAJO QA 0', exact: true });
  await expect(work).toContainText('OBSERVACIÓN QA');
  const link = await work
    .getByRole('link', { name: 'Abrir campaña', exact: true })
    .getAttribute('href');
  const campaign = new URL(link!, page.url());
  expect(campaign.searchParams.get('campaign')).toBe('campaign-qa');
  expect(campaign.searchParams.get('vehicleReturn')).toContain('busWork=work-0');
  await page.keyboard.press('Escape');
  expect(writes).toEqual([]);
});

test('Flota vehicle history discards an uncommitted output search when reading a work', async ({
  page,
}) => {
  await fleetBusFixture(page);
  await page.goto('/app/flota/vehiculos/QA-001?vehicleSection=history');
  await expect(
    page.getByRole('button', { name: 'PRODUCTO HISTÓRICO 1', exact: true }),
  ).toBeVisible();
  const now = new Date();
  await page.clock.install({ time: now });
  await page.clock.pauseAt(new Date(now.getTime() + 1_000));
  await page.getByRole('textbox', { name: 'Buscar en las salidas del bus' }).fill('HIST*26');
  const response = page.waitForResponse((reply) => {
    const url = new URL(reply.url());
    return url.pathname === '/ficha/intervenciones' && url.searchParams.get('padron') === 'QA-001';
  });
  await page.getByRole('tab', { name: 'Trabajos', exact: true }).click();
  await (await response).finished();
  await page.clock.runFor(100);
  await page.getByRole('button', { name: 'TRABAJO QA 0', exact: true }).click();
  const record = page.getByRole('dialog', { name: 'TRABAJO QA 0', exact: true });
  await expect(record).toBeVisible();
  await page.clock.runFor(300);
  await expect(record).toBeVisible();
  await expect(page).not.toHaveURL(/[?&]busHistoryQuery=/);
  await page.clock.resume();
  await page.keyboard.press('Escape');
  await page.getByRole('tab', { name: 'Salidas ERP', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Buscar en las salidas del bus' })).toHaveValue(
    '',
  );
});

test('Flota vehicle never shows old output rows under a newly selected publication', async ({
  page,
}) => {
  const { newPublication } = await fleetBusFixture(page);
  const response = deferResponse();
  const nextOutputs = (url: URL) =>
    url.pathname === '/ficha/padrones/QA-001/salidas' &&
    url.searchParams.get('calculation_id') === partsNextRun;
  await page.route(nextOutputs, async (route) => {
    await response.promise;
    await route.fulfill({ json: { items: [], total: 0, offset: 0, limit: 25 } });
  });
  await page.goto('/app/flota/vehiculos/QA-001?vehicleSection=history');
  const oldRow = page.getByRole('button', { name: 'PRODUCTO HISTÓRICO 1', exact: true });
  await expect(oldRow).toBeVisible();
  newPublication();
  await page.evaluate(() => window.dispatchEvent(new Event('allin:operation')));
  const requested = page.waitForRequest((request) => nextOutputs(new URL(request.url())));
  await page.getByRole('button', { name: 'Actualizar resultados', exact: true }).click();
  await requested;
  await expect(page).toHaveURL(new RegExp('vehicleCalculation=' + partsNextRun));
  await expect(page.getByText('Consultando historial…')).toBeVisible();
  await expect(oldRow).toHaveCount(0);
  response.resolve();
  await expect(page.getByText('No hay registros con esta selección')).toBeVisible();
});

test('Flota vehicle keeps its snapshot until refresh and preserves the bus return from Catalog', async ({
  page,
}) => {
  const { newPublication, writes } = await fleetBusFixture(page);
  await page.goto('/app/flota/vehiculos/QA-001');
  await page.getByRole('button', { name: 'Abrir PIEZA QA 1 · MOTOR', exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('link', { name: 'Configurar componente', exact: true })
    .click();
  await page.reload();
  await page.getByRole('link', { name: 'Volver a la ficha del bus', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'PIEZA QA 1', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  newPublication();
  await page.evaluate(() => window.dispatchEvent(new Event('allin:operation')));
  await expect(page.getByText('Hay nuevos resultados publicados.', { exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get('vehicleCalculation')).toBe(partsRun);
  await page.getByRole('button', { name: 'Actualizar resultados', exact: true }).click();
  await expect(page).toHaveURL(new RegExp('vehicleCalculation=' + partsNextRun));
  await expect(page.getByText('Sin componentes por atender', { exact: true })).toBeVisible();
  expect(writes).toEqual([]);
});

test('Flota vehicle handles mobile, empty history, exact vehicle switching and unsafe returns', async ({
  page,
}) => {
  await fleetBusFixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/flota/vehiculos/QA-001?vehicleSection=history&busHistoryQuery=missing');
  await expect(
    page.getByText('No hay registros con esta selección', { exact: true }),
  ).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect(page.getByRole('textbox', { name: 'Padrón', exact: true })).toHaveCount(0);
  await page.getByText('Cambiar padrón', { exact: true }).click();
  await page.getByRole('textbox', { name: 'Padrón', exact: true }).fill('QA-002');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('textbox', { name: 'Padrón', exact: true })).toHaveCount(0);
  await page.getByText('Cambiar padrón', { exact: true }).click();
  await page.getByRole('button', { name: 'Abrir ficha', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Padrón QA-002', exact: true })).toBeVisible();
  await expect(page.getByRole('dialog', { name: 'Cambios sin guardar', exact: true })).toHaveCount(
    0,
  );
  expect(new URL(page.url()).searchParams.has('busHistoryQuery')).toBe(false);
  await page.goto(
    '/app/catalogo/componentes?vehicleReturn=' + encodeURIComponent('https://example.com'),
  );
  await expect(
    page.getByRole('link', { name: 'Volver a la ficha del bus', exact: true }),
  ).toHaveCount(0);
});

async function criticalFixture(page: Page) {
  const writes = await fixture(page);
  let latest = partsRun,
    fail = false;
  await page.route('**/preventivos/publicaciones/estado', (route) =>
    route.fulfill({
      json: {
        batch_key: 'QA',
        active: false,
        revisions: {},
        import: null,
        publications: {
          preventive_status: { status: 'updated', calculation_id: latest },
          component_compatibility: { status: 'updated', calculation_id: 'qa-compatibility' },
          operational_alerts: { status: 'updated', calculation_id: 'qa-alerts' },
        },
      },
    }),
  );
  await page.route('**/ficha/componentes?*', (route) => {
    const params = new URL(route.request().url()).searchParams,
      offset = Number(params.get('offset') || 0);
    const rows = Array.from({ length: 52 }, (_, i) => ({
      component: i < 2 ? 'FILTRO' : `COMPONENTE ${i}`,
      system: i === 1 ? 'CABINA' : i === 51 ? '' : 'MOTOR',
      vehicle_count: 26,
      attention_count: 26,
      planned_vehicle_count: 26,
      state_counts: { Vencido: 26 },
      families: ['A', 'B'],
      frequency_min_km: 10000,
      frequency_max_km: 10000,
    }));
    const filtered = params.get('query') === 'COMP*51' ? rows.slice(51) : rows;
    return route.fulfill({
      json: {
        items: filtered.slice(offset, offset + 25),
        total: filtered.length,
        offset,
        limit: 25,
        systems: ['MOTOR', 'CABINA'],
        batch_key: 'QA',
        calculated_at: null,
        calculation_id: params.get('calculation_id') || partsRun,
      },
    });
  });
  await page.route('**/ficha/componentes/comparacion?*', (route) => {
    if (fail) return route.fulfill({ status: 503, json: { detail: 'Comparación no disponible' } });
    const params = new URL(route.request().url()).searchParams;
    expect(params.get('calculation_id')).toBeTruthy();
    const components =
      params.get('scope') === 'preventive_plan' ? ['FILTRO', 'FILTRO'] : params.getAll('component');
    const systems =
      params.get('scope') === 'preventive_plan' ? ['MOTOR', 'CABINA'] : params.getAll('system');
    expect(components.length).toBeLessThanOrEqual(20);
    expect(systems).toHaveLength(components.length);
    const rows = Array.from({ length: 26 }, (_, i) => ({
      padron: `QA-${String(i + 1).padStart(3, '0')}`,
      plate: 'PLACA NO VISIBLE',
      family: i === 25 ? 'B' : 'A',
      operational_status: 'OPERATIVO',
      current_odometer_km: 20000,
      last_reading_date: '2026-11-01',
      cutoff_date: '2026-11-01',
      matched_count: components.length,
      overdue_count: components.length,
      upcoming_count: 0,
      review_count: 0,
      worst_percent: 150,
      worst_excess_percent: 50,
      worst_overdue_km: 5000,
      components: components.map((component, index) => ({
        component,
        system: systems[index],
        state: 'Vencido',
        planned: true,
        catalog_codes: ['PRODUCT.N'],
        plan_codes: [],
        last_codes: ['PRODUCT.N'],
        excess_percent: 50,
        overdue_km: 5000,
        progress: {
          frequency_km: 10000,
          frequency_source: 'Frecuencia del componente',
          frequency_source_rows: [],
          distance_km: 15000,
          percent: 150,
          bar_percent: 100,
          remaining_km: -5000,
          over_plan: true,
          distance_label: 'Km desde cambio',
          reason: '',
          evidence: {
            date: '2026-10-01',
            work_order: 'QA-OT',
            odometer_km: 5000,
            quantity: 1,
            unit: 'UN',
            codes: ['PRODUCT.N'],
            condition: 'NUEVO',
            resolution: 'direct',
            kind: 'erp_evidence',
          },
        },
      })),
    }));
    const filtered = params.getAll('states').every((state) => state === 'revisar')
      ? []
      : params.getAll('family').includes('B')
        ? rows.slice(25)
        : rows;
    const offset = Number(params.get('offset') || 0);
    return route.fulfill({
      json: {
        rules_version: 'QA',
        selection_count: components.length,
        included_states: params.getAll('states'),
        sort: params.get('sort'),
        items: filtered.slice(offset, offset + 25),
        total: filtered.length,
        offset,
        limit: 25,
        families: ['A', 'B'],
        operational_statuses: ['OPERATIVO'],
        state_options: [],
        sort_options: [
          { value: 'priority', label: 'Más componentes vencidos' },
          { value: 'percent_desc', label: 'Mayor desfase porcentual' },
        ],
        batch_key: 'QA',
        calculated_at: null,
        calculation_id: params.get('calculation_id'),
        code_descriptions: { 'PRODUCT.N': 'PRODUCTO RECONOCIBLE' },
      },
    });
  });
  await page.route('**/ficha/padrones/*/ultimas-salidas?*', (route) =>
    route.fulfill({
      json: {
        items: [],
        batch_key: 'QA',
        calculation_id: partsRun,
        source_calculation_id: partsRun,
        calculated_at: null,
      },
    }),
  );
  return {
    writes,
    newPublication: () => {
      latest = partsNextRun;
    },
    fail: () => {
      fail = true;
    },
    recover: () => {
      fail = false;
    },
  };
}

test('Flota critical picker paginates all components, preserves identities and searches with wildcard', async ({
  page,
}) => {
  const { writes } = await criticalFixture(page);
  await page.goto('/app/flota/estado-piezas/criticos');
  await expect(page.getByRole('dialog', { name: 'Seleccionar componentes críticos' })).toHaveCount(
    0,
  );
  const choose = page.getByRole('button', { name: 'Elegir componentes', exact: true });
  await choose.press('ArrowDown');
  await expect(page.getByRole('textbox', { name: 'Buscar componente crítico' })).toBeFocused();
  const options = page.getByRole('group', { name: 'Elegir componentes críticos', exact: true });
  await options.getByRole('checkbox', { name: 'FILTRO · MOTOR', exact: true }).check();
  await options.getByRole('checkbox', { name: 'FILTRO · CABINA', exact: true }).check();
  const pickerPager = page.getByRole('navigation', { name: 'Paginación de componentes críticos' });
  await expect(pickerPager).toContainText('1–25 de 52');
  await pickerPager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pickerPager).toContainText('26–50 de 52');
  await pickerPager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await options.getByRole('checkbox', { name: 'COMPONENTE 51 · Sin sistema', exact: true }).check();
  await page.getByRole('textbox', { name: 'Buscar componente crítico' }).fill('COMP*51');
  await expect(pickerPager).toContainText('1–1 de 1');
  await expect(
    options.getByRole('checkbox', { name: 'COMPONENTE 51 · Sin sistema', exact: true }),
  ).toBeChecked();
  await page.getByRole('button', { name: 'Sistema de componentes críticos', exact: true }).click();
  await page.getByRole('checkbox', { name: 'CABINA', exact: true }).check();
  await expect(page).toHaveURL(/[?&]system=CABINA(?:&|$)/);
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Limpiar búsqueda', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Buscar componente crítico' })).toHaveValue('');
  await expect(page).not.toHaveURL(/[?&](query|system|criticalPickerOffset)=/);
  await page.getByRole('button', { name: 'Listo', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Elegir componentes', exact: true })).toBeFocused();
  const pager = page.getByRole('navigation', { name: 'Paginación de la comparación' });
  await expect(pager).toContainText('1–25 de 26');
  await expect(pager.getByRole('button', { name: 'Anterior', exact: true })).toBeDisabled();
  await expect(page.locator('.critical-pieces')).toHaveCount(0);
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pager).toContainText('26–26 de 26');
  await expect(pager.getByRole('button', { name: 'Siguiente', exact: true })).toBeDisabled();
  await pager.getByRole('button', { name: 'Anterior', exact: true }).click();
  await expect(pager).toContainText('1–25 de 26');
  await pager.getByRole('button', { name: 'Siguiente', exact: true }).click();
  await expect(pager).toContainText('26–26 de 26');
  await page.reload();
  await expect(pager).toContainText('26–26 de 26');
  await page.getByRole('button', { name: 'Padrón QA-026', exact: true }).click();
  await expect(page.locator('.critical-pieces')).toHaveCount(1);
  const pieces = page.getByRole('table', { name: 'Componentes del padrón QA-026' });
  await expect(pieces).toContainText('PRODUCTO RECONOCIBLE');
  await expect(pieces).not.toContainText('PRODUCT.N');
  await expect(page.getByRole('table', { name: 'Comparación de buses' })).not.toContainText(
    'PLACA NO VISIBLE',
  );
  const piece = pieces.getByRole('row').filter({
    has: page.getByRole('button', {
      name: 'Abrir FILTRO · CABINA del padrón QA-026',
      exact: true,
    }),
  });
  await piece.getByRole('cell').last().click();
  await expect(page.getByRole('dialog', { name: 'FILTRO', exact: true })).toContainText(
    'PRODUCTO RECONOCIBLE',
  );
  await page.reload();
  await expect(page.getByRole('dialog', { name: 'FILTRO', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(writes).toEqual([]);
});

test('Flota critical comparison preserves snapshot and contextual return, retries and retains manual selection with plans', async ({
  page,
}) => {
  const fixture = await criticalFixture(page);
  await page.goto('/app/flota/estado-piezas/criticos');
  await page.getByRole('button', { name: 'Elegir componentes', exact: true }).click();
  await page.getByRole('checkbox', { name: 'FILTRO · MOTOR', exact: true }).check();
  await page.getByRole('button', { name: 'Listo', exact: true }).click();
  await page.getByRole('button', { name: 'Padrón QA-001', exact: true }).click();
  await page
    .getByRole('button', { name: 'Abrir FILTRO · MOTOR del padrón QA-001', exact: true })
    .focus();
  await page.keyboard.press('Enter');
  await page
    .getByRole('dialog')
    .getByRole('link', { name: 'Configurar componente', exact: true })
    .click();
  await page.reload();
  await page.getByRole('link', { name: 'Volver a Estado de piezas', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'FILTRO', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  fixture.newPublication();
  await page.evaluate(() => window.dispatchEvent(new Event('allin:operation')));
  await expect(page.getByText('Hay nuevos resultados publicados.', { exact: true })).toBeVisible();
  expect(new URL(page.url()).searchParams.get('criticalCalculation')).toBe(partsRun);
  await page.getByRole('button', { name: 'Actualizar resultados', exact: true }).click();
  await expect(page).toHaveURL(new RegExp('criticalCalculation=' + partsNextRun));
  fixture.fail();
  await page.getByRole('button', { name: 'Próximos', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Comparación no disponible');
  fixture.recover();
  await page.getByRole('button', { name: 'Reintentar', exact: true }).click();
  await expect(page.getByRole('table', { name: 'Comparación de buses' })).toBeVisible();
  const planned = page.getByRole('combobox', {
    name: 'Origen de componentes',
    exact: true,
  });
  await planned.selectOption('preventive_plan');
  await page.reload();
  await expect(planned).toHaveValue('preventive_plan');
  await expect(
    page.getByRole('button', { name: 'Elegir componentes', exact: true }),
  ).toBeDisabled();
  await planned.selectOption('manual');
  await page.getByRole('button', { name: 'Elegir componentes', exact: true }).click();
  await expect(page.getByRole('checkbox', { name: 'FILTRO · MOTOR', exact: true })).toBeChecked();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Seleccionar componentes críticos' })).toHaveCount(
    0,
  );
  await expect(page.getByRole('button', { name: 'Elegir componentes', exact: true })).toBeFocused();
  expect(fixture.writes).toEqual([]);
});

test('Flota critical manual limit, empty filters and multi-family reset remain usable', async ({
  page,
}) => {
  await criticalFixture(page);
  await page.goto('/app/flota/estado-piezas/criticos');
  await page.getByRole('button', { name: 'Elegir componentes', exact: true }).click();
  const options = page.getByRole('group', { name: 'Elegir componentes críticos', exact: true });
  await expect(options.getByRole('checkbox')).toHaveCount(25);
  for (let i = 0; i < 20; i++) await options.getByRole('checkbox').nth(i).check();
  await expect(options.getByRole('checkbox').nth(20)).toBeDisabled();
  await page.getByRole('button', { name: 'Listo', exact: true }).click();
  await page.getByRole('button', { name: 'Familia de la comparación', exact: true }).click();
  await page
    .getByRole('group', { name: 'Opciones de Familia' })
    .getByRole('checkbox', { name: 'B', exact: true })
    .check();
  await page.keyboard.press('Escape');
  await expect(
    page.getByRole('navigation', { name: 'Paginación de la comparación' }),
  ).toContainText('1–1 de 1');
  await page.getByRole('button', { name: 'Por revisar', exact: true }).click();
  await page.getByRole('button', { name: 'Vencidos', exact: true }).click();
  await expect(page.getByText('No hay buses con esta selección', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Por revisar', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Por revisar', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.getByRole('button', { name: 'Limpiar filtros', exact: true }).click();
  await expect(
    page.getByRole('navigation', { name: 'Paginación de la comparación' }),
  ).toContainText('1–25 de 26');
});

test('Flota critical does not display a previous cohort while a different family loads', async ({
  page,
}) => {
  await criticalFixture(page);
  const started = deferResponse(),
    finish = deferResponse();
  await page.route('**/ficha/componentes/comparacion?*', async (route) => {
    if (new URL(route.request().url()).searchParams.get('family') === 'B') {
      started.resolve();
      await finish.promise;
    }
    await route.fallback();
  });
  const selection = JSON.stringify({ component: 'FILTRO', system: 'MOTOR' });
  const query = new URLSearchParams({ criticalCalculation: partsRun, critical: selection });
  await page.goto('/app/flota/estado-piezas/criticos?' + query);
  const initial = page.getByRole('button', { name: 'Padrón QA-001', exact: true });
  await expect(initial).toBeVisible();
  try {
    await page.getByRole('button', { name: 'Familia de la comparación', exact: true }).click();
    const families = page.getByRole('group', { name: 'Opciones de Familia' });
    await families.getByRole('checkbox', { name: 'B', exact: true }).check();
    await started.promise;
    await expect(initial).toHaveCount(0);
    await expect(families.getByRole('checkbox', { name: 'A', exact: true })).toBeVisible();
  } finally {
    finish.resolve();
  }
  await expect(page.getByRole('button', { name: 'Padrón QA-026', exact: true })).toBeVisible();
});
