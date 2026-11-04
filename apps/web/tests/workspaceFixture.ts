import type { Page } from '@playwright/test';

export async function workspaceFixture(
  page: Page,
  options: {
    getDetail: () => Record<string, unknown>;
    setDetail?: (value: Record<string, unknown>) => void;
    onWrite?: (body: Record<string, unknown>) => void;
    compatibility?: boolean;
  },
) {
  let settings = {
    version: null as number | null,
    keywords: [] as string[],
    dismissed_codes: [] as string[],
    default_alternatives: [],
    default_frequency_km: null as number | null,
    variant_frequencies: {} as Record<string, number>,
    code_frequencies: {} as Record<string, number>,
  };
  await page.route('**/preventivos/componentes/mesa**', (route) => {
    const request = route.request(),
      url = new URL(request.url()),
      body = request.method() !== 'GET' ? request.postDataJSON() : null;
    if (url.pathname.endsWith('/configuracion') && request.method() !== 'GET') {
      options.onWrite?.(body);
      settings = { ...settings, version: (settings.version ?? 0) + 1 };
      if (body.action === 'keywords') settings.keywords = body.patterns;
      if (body.action === 'frequency') {
        if (body.scope === 'component') settings.default_frequency_km = body.frequency_km;
        else {
          const rules =
              body.scope === 'variant' ? settings.variant_frequencies : settings.code_frequencies,
            id = body.scope === 'variant' ? body.variant_id : body.code;
          if (body.frequency_km == null) delete rules[id];
          else rules[id] = body.frequency_km;
        }
      }
      return route.fulfill({ json: settings });
    }
    if (url.pathname.endsWith('/salidas'))
      return route.fulfill({ json: { items: [], batch_key: 'QA', calculation_id: 'run' } });
    const detail = options.getDetail();
    if (url.pathname.endsWith('/cantidades-minimas')) {
      const codes = (detail.group as { codes: string[] }).codes;
      return route.fulfill({
        json: {
          batch_key: 'QA',
          general: { quantity: 2, source: 'excel', own: false, units: ['GLN'] },
          variants: [],
          settings_version: null,
          items: codes.map((code) => ({
            code,
            description: 'Producto QA',
            quantity: 2,
            imported_quantities: [2],
            units: ['GLN'],
            source: 'excel',
            version: null,
            variant_id: null,
            is_active: true,
            inherited_quantity: 2,
            inherited_source: 'excel',
          })),
        },
      });
    }
    if (url.pathname.endsWith('/consumo')) {
      options.onWrite?.(body);
      const next = {
        ...detail,
        output_quota_policies:
          body.policy_type === 'pieces'
            ? []
            : (detail.available_families as string[]).map((family) => ({
                ...body,
                family,
                version: 1,
                effective_limit: body.quota_quantity,
                reason: '',
              })),
      };
      options.setDetail?.(next);
      return route.fulfill({ json: next });
    }
    const group = detail.group as { codes: string[] };
    const frequencies = detail.frequencies as { frequency_km: number | null }[];
    const legacy =
      (detail.independent_policy as { default_frequency_km: number } | null)
        ?.default_frequency_km ??
      frequencies[0]?.frequency_km ??
      null;
    const base = settings.default_frequency_km ?? legacy;
    const frequency_results: Record<string, object> = {
      component: {
        km: base,
        origin: settings.default_frequency_km == null ? 'existing' : 'component',
        inherited_km: legacy,
        inherited_origin: 'existing',
      },
    };
    group.codes.forEach(
      (code) =>
        (frequency_results[code] = {
          km: settings.code_frequencies[code] ?? base,
          origin:
            settings.code_frequencies[code] != null
              ? 'code'
              : settings.default_frequency_km != null
                ? 'component'
                : 'existing',
          inherited_km: base,
          inherited_origin: 'component',
        }),
    );
    return route.fulfill({
      json: {
        settings,
        frequency_results,
        legacy_frequency_km: legacy,
        legacy_code_frequencies: {},
        items: [],
        total: 0,
        counts: { all: 0, suggested: 0, discarded: 0 },
        batch_key: 'QA',
        offset: 0,
        limit: 25,
      },
    });
  });
  if (options.compatibility) {
    await page.route('**/ficha/catalogo-tecnico', (route) =>
      route.fulfill({ json: { attributes: [], values: [], aliases: [] } }),
    );
    await page.route('**/preventivos/componentes/compatibilidades**', (route) =>
      route.fulfill({
        json: {
          publication: {
            status: 'updated',
            calculated_at: null,
            calculation_id: null,
            batch_key: 'QA',
          },
          policies: [],
          variants: [],
          items: [],
          total: 0,
          counts: {},
          states: {},
          candidates: [],
          proposals: [],
        },
      }),
    );
  }
}
