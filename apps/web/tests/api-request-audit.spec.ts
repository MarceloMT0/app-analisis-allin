import { expect, test } from '@playwright/test';
import { ApiError, api, appApi, date, number } from '../src/api';

const originalFetch = globalThis.fetch;
const originalTimeout = AbortSignal.timeout;
const originalAny = AbortSignal.any;
const originalWindow = Object.getOwnPropertyDescriptor(globalThis, 'window');

test.afterEach(() => {
  globalThis.fetch = originalFetch;
  AbortSignal.timeout = originalTimeout;
  AbortSignal.any = originalAny;
  if (originalWindow) Object.defineProperty(globalThis, 'window', originalWindow);
  else Reflect.deleteProperty(globalThis, 'window');
});

test('API request accepts all HeadersInit forms and honors case-insensitive overrides', async () => {
  const requests: Headers[] = [];
  globalThis.fetch = async (_path, options) => {
    requests.push(new Headers(options?.headers));
    return Response.json({ available: true });
  };
  const variants: HeadersInit[] = [
    { 'content-type': 'text/plain', 'x-request': 'one' },
    new Headers({ 'content-type': 'text/plain', 'x-request': 'two' }),
    [
      ['content-type', 'text/plain'],
      ['x-request', 'three'],
    ],
  ];
  for (const headers of variants) {
    await expect(appApi('/synthetic', { headers })).resolves.toEqual({ available: true });
  }
  expect(requests.map((headers) => headers.get('content-type'))).toEqual([
    'text/plain',
    'text/plain',
    'text/plain',
  ]);
  expect(requests.map((headers) => headers.get('x-request'))).toEqual(['one', 'two', 'three']);
});

test('API failures report server details and preserve uncertain writes', async () => {
  const events = new EventTarget();
  Object.defineProperty(globalThis, 'window', { value: events, configurable: true });
  const operations: Event[] = [];
  events.addEventListener('allin:operation', (event) => operations.push(event));
  const replies = [
    Response.json({ detail: 'Error específico' }, { status: 409 }),
    Response.json(
      { detail: [{ msg: 'Falta un código' }, null, { msg: 'Falta la unidad' }] },
      { status: 422 },
    ),
    Response.json(null, { status: 502 }),
    new Response('servidor no disponible', { status: 500 }),
    Response.json({ saved: true }),
  ];
  globalThis.fetch = async () => {
    const reply = replies.shift();
    if (!reply) throw new Error('Lectura inesperada');
    return reply;
  };
  const options = { method: 'POST' };
  await expect(appApi('/synthetic', options)).rejects.toMatchObject({
    message: 'Error específico',
    uncertain: false,
  });
  await expect(appApi('/synthetic', options)).rejects.toMatchObject({
    message: 'Falta un código · Falta la unidad',
    uncertain: false,
  });
  await expect(appApi('/synthetic')).rejects.toMatchObject({
    message: 'El servidor no pudo completar la solicitud.',
    uncertain: false,
  });
  await expect(appApi('/synthetic', options)).rejects.toMatchObject({
    message: 'El servidor no pudo completar la solicitud.',
    uncertain: true,
  });
  expect(operations).toHaveLength(0);
  await expect(appApi('/synthetic', options)).resolves.toEqual({ saved: true });
  expect(operations).toHaveLength(1);
  expect(replies).toHaveLength(0);
});

test('API does not retry writes and distinguishes canceling a read from timing out', async () => {
  const caller = new AbortController();
  const timeout = new AbortController();
  const timeoutReason = new DOMException('timeout', 'TimeoutError');
  AbortSignal.timeout = () => timeout.signal;
  Object.defineProperty(AbortSignal, 'any', { value: undefined, configurable: true });
  const signals: AbortSignal[] = [];
  globalThis.fetch = (_path, options) => {
    const signal = options?.signal;
    if (!signal) throw new Error('Falta la señal de cancelación');
    signals.push(signal);
    if (signal.aborted) return Promise.reject(signal.reason);
    return new Promise((_resolve, reject) => {
      signal.addEventListener('abort', () => reject(signal.reason), { once: true });
    });
  };
  const reason = new Error('Consulta cancelada');
  const canceled = appApi('/synthetic', { signal: caller.signal });
  caller.abort(reason);
  await expect(canceled).rejects.toBe(reason);
  expect(signals[0]).not.toBe(caller.signal);
  const expired = appApi('/synthetic', { signal: new AbortController().signal });
  timeout.abort(timeoutReason);
  await expect(expired).rejects.toMatchObject({
    message: 'La consulta tardó más de lo esperado. Vuelve a intentarlo.',
    uncertain: false,
  });
  await expect(appApi('/synthetic', { method: 'POST' })).rejects.toMatchObject({
    name: 'Error',
    uncertain: true,
  });
  expect(signals).toHaveLength(3);
});

for (const failure of [
  new TypeError('disconnected'),
  new DOMException('disconnected', 'NetworkError'),
]) {
  test(`a disconnected GET returns a definite connection error for ${failure.name}`, async () => {
    globalThis.fetch = async () => {
      throw failure;
    };
    const request = appApi('/synthetic');
    await expect(request).rejects.toBeInstanceOf(ApiError);
    await expect(request).rejects.toMatchObject({
      message:
        'No se pudo conectar con Allin. Comprueba que la aplicación esté encendida y vuelve a intentar.',
      uncertain: false,
    });
  });
}

for (const fallback of [false, true]) {
  test(`API propagates an already canceled read, fallback ${fallback}`, async () => {
    if (fallback)
      Object.defineProperty(AbortSignal, 'any', { value: undefined, configurable: true });
    const caller = new AbortController();
    const reason = new Error('La consulta ya fue cancelada');
    caller.abort(reason);
    globalThis.fetch = async (_path, options) => {
      const actual = options?.signal;
      expect(actual?.aborted).toBe(true);
      throw actual?.reason;
    };
    await expect(appApi('/synthetic', { signal: caller.signal, method: 'GET' })).rejects.toBe(
      reason,
    );
  });
}

test('API recognizes a preexpired timeout on platforms without AbortSignal.any', async () => {
  Object.defineProperty(AbortSignal, 'any', { value: undefined, configurable: true });
  const timeout = new AbortController();
  timeout.abort(new DOMException('timeout', 'TimeoutError'));
  AbortSignal.timeout = () => timeout.signal;
  globalThis.fetch = async (_path, options) => {
    const actual = options?.signal;
    if (!actual?.aborted) throw new Error('Se perdió el timeout');
    throw actual.reason;
  };
  await expect(
    appApi('/synthetic', { signal: new AbortController().signal }),
  ).rejects.toMatchObject({
    message: 'La consulta tardó más de lo esperado. Vuelve a intentarlo.',
    uncertain: false,
  });
});

test('preventive API path and display formats preserve empty values and calendar dates', async () => {
  globalThis.fetch = async (path) => Response.json({ path });
  await expect(api('/synthetic')).resolves.toEqual({ path: '/preventivos/synthetic' });
  expect(number(null)).toBe('—');
  expect(number(0)).toBe('0');
  expect(date('')).toBe('—');
  expect(date('2026-11-25')).toBe(
    new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium' }).format(new Date(2026, 10, 25)),
  );
  expect(date('2026-11-25T19:00:00Z', true)).toBe(
    new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeStyle: 'short' }).format(
      new Date('2026-11-25T19:00:00Z'),
    ),
  );
});
