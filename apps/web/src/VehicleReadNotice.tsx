import type { UseQueryResult } from '@tanstack/react-query';
import { Empty, ErrorBox } from './ui';

type VehicleRead = Pick<UseQueryResult, 'error' | 'isPending' | 'refetch'>;

export function VehicleReadNotice({
  detail,
  pendingTitle,
}: {
  detail: VehicleRead;
  pendingTitle: string;
}) {
  if (detail.isPending) return <Empty title={pendingTitle} />;
  if (detail.error) return <ErrorBox error={detail.error} retry={() => void detail.refetch()} />;
  return null;
}
