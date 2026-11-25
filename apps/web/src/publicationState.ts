import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { appApi } from './api';
import type { Publication } from './technicalApi';

export interface PublicationState {
  batch_key: string;
  publications: Record<string, Publication>;
  revisions: Record<string, number>;
  import: { id: string; status: string } | null;
  active: boolean;
}

/** Only the application observer polls; consumers share its cached result. */
export function usePublicationState(poll = false) {
  const [visible, setVisible] = useState(!document.hidden);
  useEffect(() => {
    if (!poll) return;
    const changed = () => setVisible(!document.hidden);
    document.addEventListener('visibilitychange', changed);
    return () => document.removeEventListener('visibilitychange', changed);
  }, [poll]);
  return useQuery({
    queryKey: ['publication-state'],
    queryFn: ({ signal }) =>
      appApi<PublicationState>('/preventivos/publicaciones/estado', { signal }),
    enabled: !poll || visible,
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchInterval:
      poll && visible
        ? (query) => (query.state.error ? false : query.state.data?.active ? 3000 : 30000)
        : false,
  });
}

export function usePublicationObserver() {
  const client = useQueryClient();
  const status = usePublicationState(true);
  const previous = useRef<PublicationState | undefined>(undefined);
  useEffect(() => {
    const operation = () => void client.invalidateQueries({ queryKey: ['publication-state'] });
    window.addEventListener('allin:operation', operation);
    return () => window.removeEventListener('allin:operation', operation);
  }, [client]);
  useEffect(() => {
    const next = status.data,
      before = previous.current;
    if (!next) return;
    previous.current = next;
    if (!before) return;
    const batchChanged = before.batch_key !== next.batch_key;
    const affected = new Set<string>();
    const changed = (name: string) =>
      batchChanged || before.revisions[name] !== next.revisions[name];
    if (changed('plan'))
      ['component-family-plans', 'controlled-component-detail', 'component-plan'].forEach((k) =>
        affected.add(k),
      );
    if (changed('maintenance')) ['vehicle', 'ficha', 'panel'].forEach((k) => affected.add(k));
    if (changed('alerts'))
      [
        'alerts',
        'operational-alerts',
        'operational-alert-detail',
        'operational-alert-summary',
      ].forEach((k) => affected.add(k));
    if (changed('alert_policy')) affected.add('operational-alert-settings');
    if (
      batchChanged ||
      before.publications.operational_alerts?.calculation_id !==
        next.publications.operational_alerts?.calculation_id ||
      before.publications.operational_alerts?.status !==
        next.publications.operational_alerts?.status
    )
      affected.add('operational-alert-summary');
    if (changed('consumption')) affected.add('controlled-component-detail');
    if (changed('minimum_quantity')) affected.add('component-minimum-quantities');
    if (changed('tracking')) {
      affected.add('component-workspace-configuration');
      affected.add('components-history');
    }
    if (changed('catalog') || changed('frequency')) {
      [
        'controlled-components',
        'controlled-component-detail',
        'component-workspace-configuration',
        'components',
        'component-family-plans',
      ].forEach((k) => affected.add(k));
    }
    if (changed('catalog')) affected.add('component-plan');
    if (changed('catalog') || changed('keywords') || changed('compatibility'))
      affected.add('component-workspace');
    if (changed('catalog') || changed('compatibility'))
      affected.add('component-minimum-quantities');
    if (changed('compatibility') || changed('technical')) {
      [
        'compatibility',
        'compatibility-proposals',
        'technical-profile',
        'technical-catalog',
      ].forEach((k) => affected.add(k));
    }
    for (const type of ['preventive_status', 'component_compatibility']) {
      const old = before.publications[type],
        current = next.publications[type];
      if (
        batchChanged ||
        old?.calculation_id !== current?.calculation_id ||
        old?.status !== current?.status
      ) {
        (type === 'preventive_status'
          ? [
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
            ]
          : ['compatibility', 'technical-profile']
        ).forEach((k) => affected.add(k));
      }
    }
    if (JSON.stringify(before.import) !== JSON.stringify(next.import))
      affected.add('excel-imports');
    affected.forEach((key) => void client.invalidateQueries({ queryKey: [key] }));
  }, [client, status.data]);
  return status;
}
