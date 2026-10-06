import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live check against published data. Browser requests only permit reads.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );
  const root = 'http://127.0.0.1:8000';
  async function read(path) {
    const response = await page.request.get(`${root}${path}`);
    expect(response.ok()).toBeTruthy();
    return response.json();
  }
  const initial = await read('/analisis/vida-historica');
  expect(initial.selection_required).toBe(true);
  expect(initial.component_options.length).toBeGreaterThan(0);
  let panel;
  let params;
  for (const option of initial.component_options) {
    params = new URLSearchParams(option);
    panel = await read(`/analisis/vida-historica?${params}`);
    if (panel.summary.median_km !== null && panel.items.length) break;
  }
  expect(panel.summary.median_km).toBeGreaterThan(0);
  const evidenceParams = new URLSearchParams({
    component: panel.component,
    system: panel.system,
    calculation_id: panel.calculation_id,
  });
  for (const valid of [true, false]) {
    evidenceParams.set('valid', String(valid));
    const evidence = await read(`/analisis/vida-historica/intervalos?${evidenceParams}`);
    expect(evidence.total).toBe(
      valid ? panel.summary.valid_intervals : panel.summary.excluded_intervals,
    );
    expect(evidence.items.every((item) => item.valid === valid)).toBe(true);
  }
  await page.goto(`${root}/app/analisis/por-componente?${params}`);
  await page.getByRole('button', { name: 'Consultar vida histórica' }).click();
  await expect(page).toHaveURL(new RegExp('/app/analisis/vida-historica\\?'));
  await expect(page.getByRole('heading', { name: panel.component, exact: true })).toBeVisible();
  await expect(page.getByRole('table', { name: 'Comparación de vida histórica' })).toBeVisible();
  await expect(page.locator('.historical-bar-row').first()).toBeVisible();
  await page.mouse.move(1100, 500);
  await page.locator('#main').focus();
  await expect(page.getByRole('button', { name: 'Abrir navegación' })).toHaveAttribute(
    'aria-expanded',
    'false',
  );
  await page.screenshot({
    path: 'test-results/local-historical-life.png',
    fullPage: true,
    animations: 'disabled',
  });
  await page.getByRole('button', { name: 'Ver todos los intervalos' }).click();
  const dialog = page.getByRole('dialog');
  await expect(
    dialog.getByRole('table', { name: 'Evidencia de intervalos históricos' }),
  ).toBeVisible();
  await expect(dialog.getByRole('row').nth(1)).toBeVisible();
  await page.screenshot({
    path: 'test-results/local-historical-life-detail.png',
    animations: 'disabled',
  });
  await dialog.getByRole('combobox', { name: 'Mostrar' }).selectOption('excluded');
  if (panel.summary.excluded_intervals) await expect(dialog.getByRole('row').nth(1)).toBeVisible();
  else await expect(dialog.getByText('No hay intervalos excluidos')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
  for (const width of [900, 390]) {
    await page.setViewportSize({ width, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await page.screenshot({
      path: `test-results/local-historical-life-${width}.png`,
      fullPage: width > 390,
      animations: 'disabled',
    });
    await page.getByRole('button', { name: 'Ver todos los intervalos' }).click();
    await expect(dialog).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (width === 390)
      await page.screenshot({
        path: 'test-results/local-historical-life-detail-mobile.png',
        animations: 'disabled',
      });
    await page.keyboard.press('Escape');
  }
  expect(errors).toEqual([]);
  const oilOption = initial.component_options.find(
    (option) => option.component === 'ACEITE CORONA' && option.system === 'MOTOR',
  );
  if (oilOption) {
    const oilParams = new URLSearchParams(oilOption);
    const oil = await read(`/analisis/vida-historica?${oilParams}`);
    expect(oil.rules_version).toBe('historical-life-v5');
    expect(oil.summary.metric_kind).toBe('output_interval');
    expect(oil.summary.valid_intervals).toBeGreaterThanOrEqual(oil.minimum_intervals);
    const validIntervals = [];
    for (const valid of [true, false]) {
      const evidence = new URLSearchParams({
        ...oilOption,
        calculation_id: oil.calculation_id,
        valid: String(valid),
        limit: '100',
      });
      const expectedTotal = valid ? oil.summary.valid_intervals : oil.summary.excluded_intervals;
      for (let offset = 0; offset < expectedTotal; offset += 100) {
        evidence.set('offset', String(offset));
        const result = await read(`/analisis/vida-historica/intervalos?${evidence}`);
        expect(result.total).toBe(expectedTotal);
        for (const item of result.items) {
          expect(item.valid).toBe(valid);
          if (valid) {
            expect(item.start_km).toBeGreaterThan(0);
            expect(item.end_km).toBeGreaterThan(item.start_km);
            expect(item.distance_km).toBeGreaterThan(0);
            validIntervals.push(item);
          } else {
            expect(item.issue).toMatch(/kilometraje/i);
          }
        }
      }
    }
    expect(validIntervals.length).toBe(oil.summary.valid_intervals);
    expect(new Set(validIntervals.map((item) => item.padron)).size).toBe(
      oil.summary.affected_vehicles,
    );
    const distances = validIntervals.map((item) => item.distance_km).sort((a, b) => a - b);
    const middle = Math.floor(distances.length / 2);
    const median =
      distances.length % 2 ? distances[middle] : (distances[middle - 1] + distances[middle]) / 2;
    expect(oil.summary.median_km).toBeCloseTo(median, 3);
    expect(oil.summary.quantity_rates.length).toBeGreaterThan(0);
    for (const rate of oil.summary.quantity_rates) {
      const samples = validIntervals.filter((interval) =>
        interval.start_quantities.some(
          (quantity) => quantity.unit === rate.unit && quantity.quantity > 0 && !quantity.issue,
        ),
      );
      const totalQuantity = samples.reduce(
        (total, interval) =>
          total +
          interval.start_quantities
            .filter((quantity) => quantity.unit === rate.unit && !quantity.issue)
            .reduce((sum, quantity) => sum + quantity.quantity, 0),
        0,
      );
      const totalDistance = samples.reduce((total, interval) => total + interval.distance_km, 0);
      expect(rate.intervals).toBe(samples.length);
      expect(rate.affected_vehicles).toBe(new Set(samples.map((interval) => interval.padron)).size);
      expect(rate.total_quantity).toBeCloseTo(totalQuantity, 6);
      expect(rate.total_distance_km).toBeCloseTo(totalDistance, 3);
      if (rate.intervals >= oil.minimum_intervals)
        expect(rate.rate_per_15000_km).toBeCloseTo((totalQuantity / totalDistance) * 15000, 6);
      else expect(rate.rate_per_15000_km).toBeNull();
    }
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto(`${root}/app/analisis/vida-historica?${oilParams}`);
    await expect(
      page.getByText('Intervalo histórico entre salidas · mediana', { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Intervalo por familia', exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'Salida de líquido por recorrido', exact: true }),
    ).toBeVisible();
    await expect(page.locator('.historical-quantity-card').first()).toBeVisible();
    await page.locator('#main').focus();
    await page.mouse.move(1100, 500);
    await page.screenshot({
      path: 'test-results/local-historical-liquid.png',
      fullPage: true,
      animations: 'disabled',
    });
    await page.getByRole('button', { name: 'Ver todos los intervalos' }).click();
    await expect(dialog.getByText('Intervalo mediano', { exact: true })).toBeVisible();
    await expect(dialog.getByRole('row').nth(1)).toBeVisible();
    await expect(dialog.getByText(/Cantidad neta:/).first()).toBeVisible();
    await page.keyboard.press('Escape');
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await page.screenshot({
      path: 'test-results/local-historical-liquid-mobile.png',
      animations: 'disabled',
    });
    console.log(
      `Liquid history: median ${oil.summary.median_km} km; ${oil.summary.valid_intervals} valid intervals, ${oil.summary.affected_vehicles} vehicles, ${oil.summary.excluded_intervals} excluded.`,
    );
    console.log('Liquid quantity rates:', JSON.stringify(oil.summary.quantity_rates));
  }
  expect(errors).toEqual([]);
  console.log(
    'Historical life live: published totals, evidence, exclusions, desktop and mobile passed.',
  );
} finally {
  await browser.close();
}
