import { chromium, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// Live read-only verification. No source, maintenance or alert data is modified.
await mkdir('test-results', { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', (route) =>
    ['GET', 'HEAD'].includes(route.request().method()) ? route.continue() : route.abort(),
  );
  await page.goto('http://127.0.0.1:8002/app/preventivos/vehiculos');
  const state = page.getByRole('button', { name: 'Estado', exact: true });
  const mp = page.getByRole('button', { name: 'Próximo MP', exact: true });
  const sort = page.getByLabel('Ordenar por', { exact: true });
  await sort.selectOption('priority');
  await expect(sort).toHaveValue('priority');
  await state.click();
  const group = page.getByRole('group', { name: 'Opciones de Estado' });
  await expect(group.getByRole('checkbox')).toHaveCount(6);
  await group.getByLabel('Vencido', { exact: true }).check();
  await group.getByLabel('Próximo', { exact: true }).check();
  await page.keyboard.press('Escape');
  await expect(state).toBeFocused();
  await mp.click();
  const mpGroup = page.getByRole('group', { name: 'Opciones de Próximo MP' });
  await mpGroup.getByLabel('MP1', { exact: true }).check();
  await mpGroup.getByLabel('MP2', { exact: true }).check();
  await expect(page.getByRole('status')).toHaveText(/^[\d,]+ vehículos$/);
  await expect(mpGroup.locator('input:checked')).toHaveCount(2);
  await page.screenshot({ path: 'test-results/local-filters-desktop.png' });
  await page.keyboard.press('Escape');
  await page.setViewportSize({ width: 390, height: 844 });
  await state.click();
  await expect(group.locator('input:checked')).toHaveCount(2);
  await group.getByLabel('Sin registro', { exact: true }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'test-results/local-filters-mobile.png' });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Limpiar', exact: true }).click();
  await expect(state).toContainText('Todos los estados');
  await expect(mp).toContainText('Todos los MP');
  await expect(sort).toHaveValue('padron_asc');
  expect(errors).toEqual([]);
  console.log(
    'Live multiple filters, keyboard, reset and desktop/mobile passed; all writes blocked.',
  );
} finally {
  await browser.close();
}
