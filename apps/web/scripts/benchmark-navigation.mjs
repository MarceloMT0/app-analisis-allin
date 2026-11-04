// Repeated read-only production journeys. Timings are local lab observations.
import { chromium } from '@playwright/test';
import fs from 'node:fs/promises';
import path from 'node:path';
import { performance } from 'node:perf_hooks';

const base = process.env.ALLIN_BASE_URL || 'http://127.0.0.1:8002';
if (!['localhost', '127.0.0.1'].includes(new URL(base).hostname)) throw new Error('Localhost only');
const output = path.resolve('../../data/local/performance-optimization-20261022/journeys.json');
await fs.mkdir(path.dirname(output), { recursive: true });
const browser = await chromium.launch();
const results = [];
try {
  for (const [label, route, selector, count] of [
    ['home', '/app', '.home-module-card', 20],
    [
      'workspace',
      '/app/componentes/controlados?edit_component=ACEITE%20MOTOR',
      '.cw-scope .cw-tile',
      100,
    ],
    ['ficha-components', '/app/ficha/componentes', '.ficha-component-card', 20],
    ['analysis', '/app/analisis/resumen', '.analysis-view, .analysis-workspace, table', 20],
    ['preventive', '/app/preventivos/vehiculos', 'table', 20],
    ['projection', '/app/proyeccion/preventiva', '.projection-vehicles details', 100],
  ]) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.route('**/*', (routing) =>
      routing.request().method() === 'GET' ? routing.continue() : routing.abort(),
    );
    await page.addInitScript(() => {
      window.__allinLongTasks = [];
      new PerformanceObserver((list) => {
        window.__allinLongTasks.push(...list.getEntries().map((entry) => entry.duration));
      }).observe({ type: 'longtask', buffered: true });
    });
    const samples = [];
    // First visit has a fresh context; repeated journeys warm server caches.
    // Routing blocks writes and disables the browser HTTP cache in Playwright.
    for (let index = 0; index <= count; index++) {
      const start = performance.now();
      await page.goto(base + route, { waitUntil: 'domcontentloaded' });
      await page.locator(selector).first().waitFor({ timeout: 15000 });
      const usableMs = performance.now() - start;
      await page.waitForLoadState('networkidle', { timeout: 20000 });
      const sample = await page.evaluate(() => ({
        domElements: document.querySelectorAll('*').length,
        longTasksMs: window.__allinLongTasks,
        transferBytes: performance
          .getEntriesByType('resource')
          .reduce((n, r) => n + r.transferSize, 0),
      }));
      samples.push({ firstVisit: index === 0, usableMs, ...sample });
    }
    if (errors.length) throw new Error(`${label}: ${errors.join('; ')}`);
    const times = samples
      .slice(1)
      .map((sample) => sample.usableMs)
      .sort((a, b) => a - b);
    const result = {
      label,
      samples,
      medianMs:
        (times[Math.floor((times.length - 1) / 2)] + times[Math.floor(times.length / 2)]) / 2,
      ...(count >= 100 ? { p95Ms: times[Math.ceil(times.length * 0.95) - 1] } : {}),
      samplesWithLongTasks: samples.slice(1).filter((sample) => sample.longTasksMs.length).length,
      maxLongTaskMs: Math.max(0, ...samples.flatMap((sample) => sample.longTasksMs)),
    };
    results.push(result);
    await fs.writeFile(output, JSON.stringify(results, null, 2));
    console.log(
      label,
      count,
      'samples',
      Math.round(result.medianMs),
      'ms',
      result.samplesWithLongTasks,
      'with long tasks',
    );
    await context.close();
  }
} finally {
  await browser.close();
}
