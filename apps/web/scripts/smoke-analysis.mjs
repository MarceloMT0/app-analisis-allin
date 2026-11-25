import { openView } from './smoke-navigation.mjs';
import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live display check only. The browser rejects every write method.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );

  const response = await page.request.get(
    'http://127.0.0.1:8002/analisis/general?ranking_dimension=component',
  );
  expect(response.ok()).toBeTruthy();
  const analysis = await response.json();
  expect(analysis.kpis.outputs).toBeGreaterThan(0);
  expect(analysis.evolution.length).toBeGreaterThan(0);
  expect(analysis.ranking.length).toBeGreaterThan(0);

  await page.goto('http://127.0.0.1:8002/app/analisis/resumen');
  await expect(page.getByRole('heading', { name: 'Resumen de salidas', level: 1 })).toBeVisible();
  await expect(page.getByText('Salidas clasificadas', { exact: true })).toBeVisible();
  await expect(page.locator('.analysis-column').first()).toBeVisible();
  await expect(page.locator('.analysis-ranking li').first()).toBeVisible();
  await page.screenshot({ path: 'test-results/local-analysis-general.png', fullPage: true });

  await page.getByRole('button', { name: 'Línea' }).click();
  await expect(page.getByRole('button', { name: 'Línea' })).toHaveAttribute('aria-pressed', 'true');
  await expect(
    page.getByRole('img', { name: 'Número de salidas clasificadas por mes' }),
  ).toBeVisible();
  await page.screenshot({ path: 'test-results/local-analysis-general-line.png', fullPage: true });

  await openView(page, 'Datos', 'Salidas ERP');
  await page
    .getByRole('navigation', { name: 'Consultas de salidas', exact: true })
    .getByRole('link', { name: 'Por componente', exact: true })
    .click();
  await expect(
    page.getByRole('heading', { name: 'Selecciona qué componente quieres analizar' }),
  ).toBeVisible();
  const componentSelect = page.getByLabel('Componente controlado');
  await componentSelect.selectOption({ index: 1 });
  await expect(page.getByText('Salidas recientes', { exact: true })).toBeVisible();
  await expect(
    page.getByRole('img', { name: 'Número de salidas del componente por mes' }),
  ).toBeVisible();
  await expect(
    page.getByRole('table', { name: 'Salidas recientes del componente' }).getByRole('row').nth(1),
  ).toBeVisible();
  await page.screenshot({ path: 'test-results/local-analysis-component.png', fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-analysis-general-mobile.png', fullPage: true });
  expect(errors).toEqual([]);
  console.log(
    'Analysis live: bars, line, real KPIs, evolution and ranking passed read-only desktop/mobile.',
  );
} finally {
  await browser.close();
}
