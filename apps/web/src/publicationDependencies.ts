import type { Publication } from './technicalApi';

export interface PublicationState {
  batch_key: string;
  publications: Record<string, Publication>;
  revisions: Record<string, number>;
  import: { id: string; status: string } | null;
  active: boolean;
}

const revisionReaders = [
  [['plan'], ['component-family-plans', 'controlled-component-detail', 'component-plan']],
  [['maintenance'], ['vehicle', 'ficha', 'panel']],
  [
    ['alerts'],
    ['alerts', 'operational-alerts', 'operational-alert-detail', 'operational-alert-summary'],
  ],
  [['alert_policy'], ['operational-alert-settings']],
  [['consumption'], ['controlled-component-detail']],
  [['minimum_quantity'], ['component-minimum-quantities']],
  [['tracking'], ['component-workspace-configuration', 'components-history']],
  [
    ['catalog', 'frequency'],
    [
      'controlled-components',
      'controlled-component-detail',
      'component-workspace-configuration',
      'components',
      'component-family-plans',
    ],
  ],
  [['catalog'], ['component-plan']],
  [['catalog', 'keywords', 'compatibility'], ['component-workspace']],
  [['catalog', 'compatibility'], ['component-minimum-quantities']],
  [
    ['compatibility', 'technical'],
    ['compatibility', 'compatibility-proposals', 'technical-profile', 'technical-catalog'],
  ],
] as const;

const publicationReaders = {
  operational_alerts: ['operational-alert-summary'],
  preventive_status: [
    'panel',
    'alerts',
    'batches',
    'ficha',
    'liquid-options',
    'analysis',
    'historical-life',
    'historical-intervals',
    'analysis-component',
    'analysis-general',
    'analysis-repeated',
    'component-workspace-configuration',
    'component-recent-outputs',
    'intervention-references',
  ],
  component_compatibility: ['compatibility', 'technical-profile'],
};

function publicationChanged(before: Publication | undefined, next: Publication | undefined) {
  return before?.calculation_id !== next?.calculation_id || before?.status !== next?.status;
}

function importChanged(before: PublicationState['import'], next: PublicationState['import']) {
  return before?.id !== next?.id || before?.status !== next?.status;
}

export function affectedPublicationQueries(before: PublicationState, next: PublicationState) {
  const affected = new Set<string>();
  const batchChanged = before.batch_key !== next.batch_key;
  for (const [revisions, readers] of revisionReaders) {
    if (batchChanged || revisions.some((key) => before.revisions[key] !== next.revisions[key]))
      readers.forEach((key) => affected.add(key));
  }
  for (const [kind, readers] of Object.entries(publicationReaders)) {
    if (batchChanged || publicationChanged(before.publications[kind], next.publications[kind]))
      readers.forEach((key) => affected.add(key));
  }
  if (importChanged(before.import, next.import)) affected.add('excel-imports');
  return affected;
}
