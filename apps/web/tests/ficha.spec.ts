import { openNavigation, openView } from './navigationHelpers';
import { expect, test, type Page } from './officeFixture';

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

test('entra directamente a la ficha y conserva el ultimo bus consultado', async ({ page }) => {
  await fixture(page);
  await page.goto('/app/ficha/vehiculos');
  await expect(page.getByRole('heading', { name: 'Padrón QA-001', level: 1 })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Vehículos', exact: true })).toBeHidden();
  await expect(page.getByLabel('Padrón', { exact: true })).toHaveValue('QA-001');
  await page.getByLabel('Padrón', { exact: true }).fill(' QA-001 ');
  await page.getByRole('button', { name: 'Abrir ficha', exact: true }).click();
  await expect(page).toHaveURL(/\/vehiculos\/QA-001$/);
  await page.goto('/app');
  await page.getByRole('link', { name: 'Ficha', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Padrón QA-001', level: 1 })).toBeVisible();
});

test('abre la ficha completa desde cualquier parte de la fila y consulta el componente', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Ficha', exact: true }).click();
  await page.getByRole('button', { name: 'Ver lista de vehículos' }).click();

  await expect(
    page.getByRole('heading', { name: 'Vehículos', exact: true, level: 1 }),
  ).toBeVisible();
  await expect(page.getByText('QA-001', { exact: true })).toBeVisible();
  await page.getByRole('row').filter({ hasText: 'QA-001' }).click();

  await expect(page.getByRole('heading', { name: 'Padrón QA-001' })).toBeVisible();
  await expect(page.getByText('13,800 km')).toBeVisible();
  const motor = page.getByRole('button', { name: 'Abrir sistema MOTOR' });
  await expect(motor.getByText('2 componentes', { exact: true })).toBeVisible();
  await expect(page.getByText('ACEITE MOTOR', { exact: true })).toBeVisible();
  await expect(page.getByText('FILTRO DE AIRE', { exact: true })).toBeHidden();
  await motor.click();
  await expect(page.getByText('FILTRO DE AIRE', { exact: true })).toBeVisible();
  await expect(page).toHaveURL(/focusedSystem=MOTOR/);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'MOTOR', exact: true })).toBeVisible();
  await page.getByText('ACEITE MOTOR', { exact: true }).click();

  await expect(page.getByRole('dialog')).toContainText('OT-QA-15');
  await expect(page.getByRole('dialog')).toContainText('95 %');
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar', exact: true }).click();
  await page.getByRole('button', { name: 'Todos los sistemas', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Abrir sistema MOTOR' })).toBeVisible();
  await expect(page.getByText('FILTRO DE AIRE', { exact: true })).toBeHidden();
  expect(writes).toEqual([]);
});

test('filtra los componentes de la ficha y se adapta a una pantalla móvil', async ({ page }) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('link', { name: 'Ficha', exact: true }).click();
  await page.getByRole('button', { name: 'Ver lista de vehículos' }).click();
  await page.getByRole('row').filter({ hasText: 'QA-001' }).click();

  await page.getByLabel('Buscar componente en la ficha').fill('filtro');
  await expect(page.getByText('FILTRO DE AIRE', { exact: true })).toBeVisible();
  await expect(page.getByText('ACEITE MOTOR', { exact: true })).toBeHidden();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
  ).toBeTruthy();
});

test('consulta un componente en toda la flota y abre el último registro del padrón', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Ficha', exact: true }).click();
  await page.getByRole('button', { name: 'Ver lista de vehículos' }).click();
  await openView(page, 'Componentes en flota');

  await expect(page.getByText('Estado de un componente en toda la flota')).toBeVisible();
  await expect(page.getByText('ACEITE MOTOR', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: /ACEITE MOTOR/ }).click();

  await expect(page.getByRole('heading', { name: 'ACEITE MOTOR', level: 1 })).toBeVisible();
  await expect(page.getByText('Padrón QA-001')).toBeVisible();
  await page.getByRole('button', { name: /Padrón QA-001/ }).click();
  await expect(page.getByRole('dialog')).toContainText('OT-QA-15');
  await expect(page.getByRole('dialog')).toContainText('95 %');
  expect(writes).toEqual([]);
});

test('filtra por código conservando tarjetas, último uso y regreso a Todos', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto(
    '/app/ficha/componentes/detalle?entity_component=ACEITE+MOTOR&entity_system=MOTOR',
  );
  const code = page.getByLabel('Código de la ficha del componente');
  const card = page.locator('.ficha-component-vehicle-card').first();
  await expect(code).toHaveValue('');
  await expect(code.locator('option[value="OLD.N"]')).toHaveText('OLD.N · Aceite ERP anterior');
  await expect(card).toContainText('Próximo');
  await code.selectOption('OLD.N');
  await expect(card).toContainText('Duración final');
  await expect(card).toContainText('4,000 km');
  await expect(card).toContainText('Reemplazado');
  await expect(page.getByText('Aceite ERP anterior', { exact: true })).toBeVisible();
  await expect(page).toHaveURL(/code=OLD.N/);
  await card.click();
  await expect(page.getByRole('dialog')).toContainText('OT-REPLACEMENT');
  await expect(page.getByRole('dialog')).toContainText('Aceite ERP anterior');
  await expect(page.getByRole('dialog')).toContainText('QA-ACEITE.N');
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar' }).click();
  await page.reload();
  await expect(code).toHaveValue('OLD.N');
  await expect(card).toContainText('4,000 km');
  await code.selectOption('QA-ACEITE.N');
  await expect(card).toContainText('Km acumulados');
  await expect(card).toContainText('9,500 km');
  await expect(card).toContainText('En uso');
  await code.selectOption('NEVER.N');
  await expect(card).toContainText('Sin cambio registrado');
  await expect(card).not.toContainText('9,500');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(code).toHaveValue('');
  await expect(card).toContainText('Último registro');
  await expect(card).not.toContainText('Duración final');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: /^Filtros/ }).click();
  await expect(code).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(writes).toEqual([]);
});

test('compara varios componentes críticos y desglosa el desfase por padrón', async ({ page }) => {
  const writes = await fixture(page);
  await page.goto('/');
  await page.getByRole('link', { name: 'Ficha', exact: true }).click();
  await page.getByRole('button', { name: 'Ver lista de vehículos' }).click();
  await openView(page, 'Componentes en flota');
  await openView(page, 'Componentes críticos');

  await page.getByRole('checkbox', { name: /ACEITE MOTOR/ }).click();
  await page.getByRole('checkbox', { name: /FILTRO DE AIRE/ }).click();
  await expect(page.getByText('2 seleccionados')).toBeVisible();

  const vehicleRow = page.getByRole('button', { name: /Padrón QA-001/ });
  await expect(vehicleRow).toContainText('componentes vencidos');
  await expect(vehicleRow).toContainText('+50 %');
  await vehicleRow.click();
  const ranking = page.getByLabel('Ranking de padrones');
  await expect(ranking.getByText('ACEITE MOTOR', { exact: true })).toBeVisible();
  await expect(ranking.getByText('FILTRO DE AIRE', { exact: true })).toBeVisible();
  expect(writes).toEqual([]);
});

test('conserva la consulta al recargar y recorrer lista y detalle con el navegador', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/ficha/vehiculos?lista=1&query=QA&family=FAMILIA%20QA');
  await expect(page.getByPlaceholder('Padrón exacto…')).toHaveValue('QA');
  await page.getByRole('row').filter({ hasText: 'QA-001' }).click();
  await expect(page).toHaveURL(/\/app\/ficha\/vehiculos\/QA-001\?/);
  await expect(page.getByRole('navigation', { name: 'Ubicación' })).toContainText('QA-001');
  await expect(page).toHaveTitle('Allin · Ficha · QA-001');
  await page.goBack();
  await expect(page.getByPlaceholder('Padrón exacto…')).toHaveValue('QA');
  await page.goForward();
  await expect(page.getByRole('heading', { name: 'Padrón QA-001' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Padrón QA-001' })).toBeVisible();
  await page
    .getByRole('navigation', { name: 'Ubicación' })
    .getByRole('link', { name: 'Vehículos', exact: true })
    .click();
  await expect(page.getByPlaceholder('Padrón exacto…')).toHaveValue('QA');
  await expect(page).toHaveURL(/family=FAMILIA/);
  expect(writes).toEqual([]);
});

test('el selector de módulos funciona con teclado y las vistas recuperan sus filtros', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Ficha', exact: true })).toBeInViewport();
  await page.getByRole('link', { name: 'Ficha', exact: true }).click();
  await page.getByRole('button', { name: 'Ver lista de vehículos' }).click();
  await page.getByPlaceholder('Padrón exacto…').fill('QA');
  await openView(page, 'Componentes en flota');
  await openView(page, 'Vehículos');
  await page.getByRole('button', { name: 'Ver lista de vehículos' }).click();
  await expect(page.getByPlaceholder('Padrón exacto…')).toHaveValue('QA');
  const change = page.getByRole('button', { name: 'Cambiar módulo' });
  await openNavigation(page);
  await change.click();
  await expect(page.getByRole('dialog', { name: 'Cambiar módulo' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(change).toBeFocused();
  await change.click();
  await page.getByRole('dialog').getByRole('button', { name: 'Ir a Inicio' }).click();
  await page.getByRole('link', { name: 'Ficha', exact: true }).click();
  await page.getByRole('button', { name: 'Ver lista de vehículos' }).click();
  await expect(page.getByPlaceholder('Padrón exacto…')).toHaveValue('QA');
});

test('el detalle por componente conserva la identidad y permite abrir el análisis contextual', async ({
  page,
}) => {
  await fixture(page);
  await page.route('**/analisis/por-componente?**', (route) =>
    route.fulfill({ status: 404, json: { detail: 'Informe de prueba no disponible' } }),
  );
  await page.goto(
    '/app/ficha/componentes/detalle?entity_component=ACEITE%20MOTOR&entity_system=MOTOR',
  );
  await expect(page.getByRole('heading', { name: 'ACEITE MOTOR', level: 1 })).toBeVisible();
  await page.getByRole('button', { name: 'Consultar salidas' }).click();
  await expect(page).toHaveURL(
    /\/app\/analisis\/por-componente\?component=ACEITE\+MOTOR&system=MOTOR/,
  );
  await openNavigation(page);
  await expect(
    page.getByRole('link', { name: 'Salidas por componente', exact: true }),
  ).toHaveAttribute('aria-current', 'page');
});

test('la barra queda abierta y se pliega solo con su botón, también con teclado', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/app/ficha/vehiculos?lista=1');
  const reveal = page.getByRole('button', { name: 'Abrir navegación', exact: true });
  const navigation = page.getByRole('navigation', { name: 'Vistas de Ficha', exact: true });
  const hide = page.getByRole('button', { name: 'Ocultar navegación', exact: true });
  await expect(navigation).toBeVisible();
  await expect(hide).toHaveAttribute('aria-expanded', 'true');
  const width = await page
    .locator('.workspace')
    .evaluate((element) => element.getBoundingClientRect().width);
  await page.mouse.move(1000, 300);
  await page.locator('#main').click({ position: { x: 4, y: 4 } });
  await expect(navigation).toBeVisible();
  await hide.click();
  await expect(navigation).toBeHidden();
  await expect(reveal).toBeFocused();
  await expect(reveal).toHaveAttribute('aria-expanded', 'false');
  expect(
    await page.locator('.workspace').evaluate((element) => element.getBoundingClientRect().width),
  ).toBeGreaterThan(width + 200);
  await page.mouse.move(2, 300);
  await expect(navigation).toBeHidden();
  await reveal.focus();
  await page.keyboard.press('Enter');
  await expect(navigation).toBeVisible();
  await expect(hide).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(navigation).toBeHidden();
  await expect(reveal).toBeFocused();
  await page.keyboard.press('Enter');
  await page.getByRole('link', { name: 'AllinGroup · Ir a Inicio', exact: true }).click();
  await expect(page).toHaveURL('/app');
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
});

test('recuerda la barra plegada al navegar y recargar sin alterar la navegación móvil', async ({
  page,
}) => {
  await fixture(page);
  await page.goto('/app/ficha/vehiculos?lista=1');
  const hide = page.getByRole('button', { name: 'Ocultar navegación', exact: true });
  const reveal = page.getByRole('button', { name: 'Abrir navegación', exact: true });
  const navigation = page.getByRole('navigation', { name: 'Vistas de Ficha', exact: true });
  await hide.click();
  await page.reload();
  await expect(reveal).toBeVisible();
  await expect(navigation).toBeHidden();
  await page.goto('/app/ficha/componentes');
  await expect(reveal).toBeVisible();
  await expect(navigation).toBeHidden();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(reveal).toHaveCount(0);
  await openView(page, 'Vehículos');
  await expect(page).toHaveURL(/\/app\/ficha\/vehiculos/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(reveal).toBeVisible();
  await expect(navigation).toBeHidden();
  await reveal.click();
  await page.reload();
  await expect(hide).toBeVisible();
  await expect(navigation).toBeVisible();
});

test('la barra funciona aunque el navegador bloquee el almacenamiento local', async ({ page }) => {
  await fixture(page);
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', {
      get: () => {
        throw new Error('Storage blocked');
      },
    });
  });
  await page.goto('/app/ficha/vehiculos?lista=1');
  const navigation = page.getByRole('navigation', { name: 'Vistas de Ficha', exact: true });
  await expect(navigation).toBeVisible();
  await page.getByRole('button', { name: 'Ocultar navegación', exact: true }).click();
  await expect(navigation).toBeHidden();
  await page.getByRole('button', { name: 'Abrir navegación', exact: true }).click();
  await expect(navigation).toBeVisible();
});

test('el logo vuelve a Inicio en móvil y las vistas siguen disponibles por toque', async ({
  page,
}) => {
  await fixture(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/app/ficha/vehiculos?lista=1');
  await expect(page.getByRole('button', { name: 'Abrir navegación' })).toHaveCount(0);
  await openView(page, 'Componentes en flota');
  await expect(page).toHaveURL(/\/app\/ficha\/componentes/);
  await page.getByRole('link', { name: 'AllinGroup · Ir a Inicio', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
});

test('muestra un error de ubicación y permite volver a Inicio', async ({ page }) => {
  await page.goto('/app/ficha/no-existe');
  await expect(page.getByText('Página no encontrada')).toBeVisible();
  await page.getByRole('link', { name: 'Volver a Inicio' }).click();
  await expect(page.getByRole('heading', { name: 'Tu espacio de trabajo' })).toBeVisible();
});

test('distingue sin cambio de las salidas pequeñas y pagina solo al abrir el detalle', async ({
  page,
}) => {
  await fixture(page, true);
  const calls: URL[] = [];
  await page.route('**/salidas-bajo-minimo?**', async (route) => {
    const url = new URL(route.request().url());
    calls.push(url);
    const offset = Number(url.searchParams.get('offset'));
    return route.fulfill({
      json: {
        items: Array.from({ length: offset === 0 ? 10 : 1 }, (_, i) => ({
          date: '2026-09-02',
          work_order: `SMALL-${offset + i}`,
          code: 'QA-ACEITE.N',
          description: 'Aceite de motor',
          quantity: 0.5,
          minimum_quantity: 2,
          units: ['GLN'],
          movement_count: 1,
          source_rows: [offset + i + 2],
        })),
        total: 11,
        offset,
        limit: 10,
        available: true,
        batch_key: 'QA',
        calculation_id: url.searchParams.get('calculation_id'),
        calculated_at: '2026-09-03T15:00:00Z',
      },
    });
  });
  await page.goto('/app/ficha/vehiculos/QA-001');
  await expect(page.getByRole('heading', { name: 'Padrón QA-001' })).toBeVisible();
  expect(calls).toHaveLength(0);
  await expect(page.getByRole('button', { name: 'Abrir sistema MOTOR' })).toContainText(
    'Sin cambio registrado',
  );
  await page.getByRole('button', { name: 'Abrir sistema MOTOR' }).click();
  await page.getByText('ACEITE MOTOR', { exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.locator('.badge')).toHaveText('Sin cambio registrado');
  const section = dialog.getByRole('region', { name: 'Salidas por debajo del mínimo' });
  await expect(section.getByRole('heading')).toHaveText('Salidas por debajo del mínimo (11)');
  await expect(section.getByText('OT SMALL-0', { exact: true })).toBeVisible();
  await expect(section.getByRole('cell', { name: '0.5 GLN', exact: true }).first()).toBeVisible();
  await expect(section.getByRole('cell', { name: '2 GLN', exact: true }).first()).toBeVisible();
  await expect(section).toContainText('no cuentan como cambio ni reinician el recorrido');
  await section.getByRole('button', { name: 'Siguiente' }).click();
  await expect(section).toContainText('OT SMALL-10');
  expect(
    calls.every(
      (url) => url.searchParams.get('calculation_id') === '00000000-0000-0000-0000-000000000001',
    ),
  ).toBe(true);
  expect(calls.every((url) => url.searchParams.get('component') === 'ACEITE MOTOR')).toBe(true);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(section.getByRole('button', { name: 'Anterior' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});

test('no confunde evidencia no disponible con ausencia de salidas', async ({ page }) => {
  await fixture(page);
  await page.route('**/salidas-bajo-minimo?**', (route) =>
    route.fulfill({
      json: {
        items: [],
        total: 0,
        offset: 0,
        limit: 10,
        available: false,
        batch_key: 'QA',
        calculation_id: '00000000-0000-0000-0000-000000000001',
        calculated_at: null,
      },
    }),
  );
  await page.goto('/app/ficha/vehiculos/QA-001');
  await page.getByText('ACEITE MOTOR', { exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText(
    'El detalle de salidas no está disponible para esta publicación.',
  );
  await expect(
    page.getByText('No hay salidas por debajo del mínimo en esta publicación.'),
  ).toHaveCount(0);
});

test('idle Ficha polls only small publication state and refreshes on a new calculation', async ({
  page,
}) => {
  await fixture(page);
  await page.clock.install();
  let calculation = 'first';
  let statusCalls = 0;
  let fichaCalls = 0;
  page.on('request', (request) => {
    if (new URL(request.url()).pathname === '/ficha/componentes') fichaCalls++;
  });
  await page.route('**/preventivos/publicaciones/estado', (route) => {
    statusCalls++;
    return route.fulfill({
      json: {
        batch_key: 'QA',
        active: false,
        revisions: {},
        import: null,
        publications: {
          preventive_status: { status: 'updated', calculation_id: calculation },
          component_compatibility: { status: 'updated', calculation_id: 'compatibility' },
        },
      },
    });
  });
  await page.goto('/app/ficha/componentes');
  await expect(page.locator('.ficha-component-card').first()).toBeVisible();
  await page.waitForLoadState('networkidle');
  const initialStatusCalls = statusCalls;
  expect(initialStatusCalls).toBeGreaterThan(0);
  const initialCalls = fichaCalls;
  await page.clock.fastForward(35000);
  await expect.poll(() => statusCalls).toBe(initialStatusCalls + 1);
  expect(fichaCalls).toBe(initialCalls);
  calculation = 'second';
  await page.clock.fastForward(30000);
  await expect.poll(() => fichaCalls).toBe(initialCalls + 1);
});

test('selecciona todos los componentes de planes preventivos y conserva la selección manual', async ({
  page,
}) => {
  const writes = await fixture(page);
  await page.goto('/app/ficha/componentes-criticos');
  await page.getByRole('checkbox', { name: /ACEITE MOTOR/ }).click();
  await expect(page.getByText('1 seleccionados', { exact: true })).toBeVisible();
  const allPlans = page.getByRole('checkbox', {
    name: 'Todos los componentes de planes preventivos',
    exact: true,
  });
  const response = page.waitForResponse(
    (r) => new URL(r.url()).searchParams.get('scope') === 'preventive_plan',
  );
  await allPlans.check();
  const requestUrl = new URL((await response).url());
  expect(requestUrl.searchParams.getAll('component')).toEqual([]);
  await expect(page.getByText('2 seleccionados', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /Padrón QA-001/ })).toBeVisible();
  await expect(page.locator('.ficha-critical-plan-toggle')).toHaveCSS('flex-direction', 'row');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);
  await page.reload();
  await expect(allPlans).toBeChecked();
  await expect(page.getByText('2 seleccionados', { exact: true })).toBeVisible();
  await allPlans.uncheck();
  await expect(page.getByRole('checkbox', { name: /ACEITE MOTOR/ })).toHaveAttribute(
    'aria-checked',
    'true',
  );
  await expect(page.getByText('1 seleccionados', { exact: true })).toBeVisible();
  expect(writes).toEqual([]);
});
