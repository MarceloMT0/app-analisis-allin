import type { AlertStatus } from './api';
import { queryParams } from './queryFilters';

type AlertFilters = {
  calculation: string;
  view: string;
  kind: string;
  subject: string;
  search: string;
  target: string;
  offset: number;
};

const attentionViews: Record<AlertStatus, 'active' | 'attended'> = {
  pending: 'active',
  reviewed: 'active',
  in_progress: 'active',
  resolved: 'attended',
  dismissed: 'attended',
};

function attentionView(view: string) {
  return Object.hasOwn(attentionViews, view) ? attentionViews[view as AlertStatus] : null;
}

export const alertPageSize = 25;

export function operationalAlertRequest(filters: AlertFilters) {
  const attention = attentionView(filters.view);
  return queryParams({
    calculation_id: filters.calculation,
    view: attention || filters.view,
    offset: String(filters.offset),
    limit: String(alertPageSize),
    attention: attention ? filters.view : '',
    kind: filters.kind,
    subject_id: filters.subject,
    query: filters.search,
    target: filters.target,
  }).toString();
}
