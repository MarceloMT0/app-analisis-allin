import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live display check only. No MP, action, import or source data is changed.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );
  const panel = await (
    await page.request.get('http://127.0.0.1:8000/preventivos/panel?limit=100')
  ).json();
  let selected;
  let selectedDetail;
  for (const vehicle of panel.items) {
    if (!/^MP\d+$/.test(vehicle.next_maintenance_type || '')) continue;
    const detail = await (
      await page.request.get(
        `http://127.0.0.1:8000/preventivos/padrones/${encodeURIComponent(vehicle.padron)}`,
      )
    ).json();
    if (detail.next_maintenance_package?.changes.some((item) => item.progress?.percent != null)) {
      selected = vehicle;
      selectedDetail = detail.next_maintenance_package;
      break;
    }
  }
  expect(selected).toBeTruthy();
  await page.goto('http://127.0.0.1:8000/app/preventivos/vehiculos');
  await page.getByLabel('Buscar por padrón o placa').fill(selected.padron);
  await page.getByRole('button', { name: `Ver padrón ${selected.padron}`, exact: true }).click();
  const heading = page.getByRole('heading', { name: 'Detalle del próximo MP' });
  await heading.scrollIntoViewIfNeeded();
  await expect(
    page.getByRole('region', { name: 'Repuestos del próximo MP', exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: 'test-results/local-next-mp.png' });
  expect(selectedDetail.progress_version).toBe('component-progress-v2');
  const section = page.locator('.maintenance-package');
  await expect(section).not.toContainText('Origen del plan');
  const partIndex = selectedDetail.changes.findIndex((item) => item.progress?.percent != null);
  const item = selectedDetail.changes[partIndex];
  await page
    .getByRole('region', { name: 'Repuestos del próximo MP', exact: true })
    .getByRole('button')
    .nth(partIndex)
    .click();
  const part = page.getByRole('dialog').last();
  await expect(part).toContainText('Último cambio registrado');
  if (item.progress.evidence.work_order) {
    await expect(part).toContainText(item.progress.evidence.work_order);
  }
  await expect(part).toContainText('no desgaste físico medido');
  await page.screenshot({ path: 'test-results/local-part-detail.png' });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-part-detail-mobile.png' });
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(1);
  await heading.scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/local-next-mp-mobile.png' });
  await page.getByRole('tab', { name: /Inspecciones y otros trabajos/ }).click();
  const inspections = page.getByRole('tabpanel', { name: /Inspecciones y otros trabajos/ });
  await expect(inspections).toBeVisible();
  if (selectedDetail.inspection_groups.length) {
    await inspections.locator('summary').first().click();
    await expect(
      inspections.getByText('Piezas relacionadas', { exact: true }).first(),
    ).toBeVisible();
  }
  await page.screenshot({ path: 'test-results/local-inspections-mobile.png' });
  expect(errors).toEqual([]);
  console.log('Next MP live: persisted package, desktop/mobile and read-only display passed.');
} finally {
  await browser.close();
}
