// Read-only production-browser measurements. All screenshots/evidence remain private.
import { chromium } from '@playwright/test';
import fs from 'node:fs/promises';
import path from 'node:path';
import { performance } from 'node:perf_hooks';

const base = process.env.ALLIN_BASE_URL || 'http://127.0.0.1:8002';
if (!['localhost', '127.0.0.1'].includes(new URL(base).hostname)) throw new Error('Localhost only');
const output = path.resolve('../../data/local/performance-optimization-20261022');
await fs.mkdir(output, { recursive: true });
const browser = await chromium.launch({ headless: true });
const results = [];
try {
  for (const [label, route, ready] of [
    ['home', '/app', '.home-module-card'],
    ['components', '/app/componentes/controlados', '.component-workspace, .components-view, table'],
    [
      'workspace',
      '/app/componentes/controlados?edit_component=ACEITE%20MOTOR',
      '.cw-scope .cw-tile',
    ],
    ['ficha', '/app/ficha/vehiculos?lista=1', '.ficha-vehicles-table'],
    ['ficha-components', '/app/ficha/componentes', '.ficha-component-card'],
    ['analysis', '/app/analisis/resumen', '.analysis-view, .analysis-workspace, table'],
    [
      'historical',
      '/app/analisis/vida-historica?component=ACEITE%20MOTOR&system=MOTOR',
      '.historical-life-view',
    ],
    ['preventive', '/app/preventivos/vehiculos', 'table'],
    ['projection', '/app/proyeccion/preventiva', '.projection-vehicles details'],
  ]) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await context.newPage();
    const errors = [],
      requests = [];
    await page.route('**/*', (routing) =>
      routing.request().method() === 'GET' ? routing.continue() : routing.abort(),
    );
    page.on('pageerror', (error) => errors.push(error.message));
    page.on('request', (request) =>
      requests.push({ method: request.method(), path: new URL(request.url()).pathname }),
    );
    await page.addInitScript(() => {
      window.__allinLongTasks = [];
      new PerformanceObserver((list) => {
        window.__allinLongTasks.push(
          ...list.getEntries().map((e) => ({ start: e.startTime, ms: e.duration })),
        );
      }).observe({ type: 'longtask', buffered: true });
    });
    const start = performance.now();
    await page.goto(base + route, { waitUntil: 'domcontentloaded' });
    // Prefer actual loaded content; record a missing selector as evidence instead of hiding it.
    let selectorReady = true;
    try {
      await page.locator(ready).first().waitFor({ timeout: 15000 });
    } catch {
      selectorReady = false;
    }
    const contentReadyMs = performance.now() - start;
    await page.waitForLoadState('networkidle', { timeout: 30000 });
    const networkIdleMs = performance.now() - start;
    const initial = await page.evaluate(() => ({
      domElements: document.querySelectorAll('*').length,
      longTasks: window.__allinLongTasks,
      transferBytes: performance
        .getEntriesByType('resource')
        .reduce((n, entry) => n + entry.transferSize, 0),
      horizontalOverflow: document.documentElement.scrollWidth > innerWidth,
      resources: performance.getEntriesByType('resource').map((entry) => ({
        path: new URL(entry.name).pathname,
        bytes: entry.transferSize,
        start: entry.startTime,
        ms: entry.duration,
      })),
    }));
    const result = {
      label,
      contentReadyMs,
      networkIdleMs,
      selectorReady,
      ...initial,
      errors,
      requests,
    };
    if (label === 'projection') {
      result.detailRequestsBeforeOpen = requests.filter((r) =>
        /\/vehiculos\/[^/]+$/.test(r.path),
      ).length;
      await Promise.all([
        page.waitForResponse(
          (response) =>
            /\/proyeccion\/preventiva\/vehiculos\/[^/]+$/.test(new URL(response.url()).pathname) &&
            response.status() === 200,
        ),
        page.locator('.projection-vehicles details summary').first().click(),
      ]);
      const lines = page.locator('.projection-vehicles details > ul');
      await lines.waitFor({ state: 'visible' });
      await page.waitForLoadState('networkidle');
      result.detailRequestsAfterOpen = requests.filter((r) =>
        /\/vehiculos\/[^/]+$/.test(r.path),
      ).length;
      result.expandedDomElements = await page.locator('*').count();
      await page.locator('.projection-vehicles details summary').first().click();
      await lines.waitFor({ state: 'detached' });
      result.closedDomElements = await page.locator('*').count();
      await page.locator('.projection-vehicles details summary').first().click();
      await lines.waitFor({ state: 'visible' });
      result.detailRequestsAfterReopen = requests.filter((r) =>
        /\/vehiculos\/[^/]+$/.test(r.path),
      ).length;
      if (
        result.detailRequestsBeforeOpen !== 0 ||
        result.detailRequestsAfterOpen !== 1 ||
        result.detailRequestsAfterReopen !== 1
      ) {
        throw new Error(
          'Projection must fetch detail on opening, unmount on closing and reuse it on reopening.',
        );
      }
    }
    await page.screenshot({ path: path.join(output, `${label}-desktop.png`), fullPage: true });
    if (['home', 'workspace', 'projection'].includes(label)) {
      await page.setViewportSize({ width: 390, height: 844 });
      result.mobileOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth,
      );
      await page.screenshot({ path: path.join(output, `${label}-mobile.png`), fullPage: true });
    }
    results.push(result);
    await fs.writeFile(path.join(output, 'browser.json'), JSON.stringify(results, null, 2));
    console.log(
      label,
      Math.round(contentReadyMs),
      'ms',
      initial.domElements,
      'elements',
      initial.longTasks.length,
      'long tasks',
    );
    await context.close();
  }
} finally {
  await browser.close();
}
