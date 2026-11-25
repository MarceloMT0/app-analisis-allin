import { expect, test } from '@playwright/test';
import { affectedPublicationQueries, type PublicationState } from '../src/publicationDependencies';

const published = {
  status: 'updated' as const,
  calculation_id: 'run-a',
  calculated_at: null,
  batch_key: 'QA',
};
const initial: PublicationState = {
  batch_key: 'QA',
  publications: { preventive_status: published },
  revisions: { catalog: 1, frequency: 1, tracking: 1 },
  import: null,
  active: false,
};

test('catalog and frequency invalidate shared readers while retaining their distinct dependencies', () => {
  const shared = [
    'controlled-components',
    'controlled-component-detail',
    'component-workspace-configuration',
    'components',
    'component-family-plans',
  ];
  expect(
    affectedPublicationQueries(initial, {
      ...initial,
      revisions: { ...initial.revisions, frequency: 2 },
    }),
  ).toEqual(new Set(shared));
  expect(
    affectedPublicationQueries(initial, {
      ...initial,
      revisions: { ...initial.revisions, catalog: 2, frequency: 2 },
    }),
  ).toEqual(
    new Set([...shared, 'component-plan', 'component-workspace', 'component-minimum-quantities']),
  );
});

test('alert publication, import and worker activity update only their matching readers', () => {
  const before: PublicationState = {
    ...initial,
    publications: { ...initial.publications, operational_alerts: published },
    import: { id: 'job-a', status: 'validating' },
  };
  expect(affectedPublicationQueries(before, { ...before, active: true })).toEqual(new Set());

  expect(
    affectedPublicationQueries(before, {
      ...before,
      publications: {
        ...before.publications,
        operational_alerts: { ...published, status: 'failed' },
      },
      import: { id: 'job-a', status: 'completed' },
    }),
  ).toEqual(new Set(['operational-alert-summary', 'excel-imports']));
});

test('a new preventive calculation invalidates its readers and a new batch reaches every domain', () => {
  const changed = affectedPublicationQueries(initial, {
    ...initial,
    publications: { preventive_status: { ...published, calculation_id: 'run-b' } },
  });
  expect(changed).toContain('component-recent-outputs');
  expect(changed).toContain('historical-life');
  expect(changed).not.toContain('operational-alert-summary');
  expect(changed).not.toContain('technical-catalog');

  const batch = affectedPublicationQueries(initial, { ...initial, batch_key: 'next' });
  expect(batch).toContain('component-plan');
  expect(batch).toContain('historical-life');
  expect(batch).toContain('operational-alert-summary');
  expect(batch).toContain('technical-catalog');
  expect(batch).not.toContain('excel-imports');
});
