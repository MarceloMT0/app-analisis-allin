import type { ReactNode } from 'react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { appApi } from './api';
import { FleetPageBar } from './FleetPager';
import { fleetPageCaption, fleetPageState } from './listControls';
import { scheduleDemandKey } from './scheduleDemandQuery';
import {
  demandReaderRequest,
  demandReaders,
  type DemandPage,
  type DemandReader,
  type DemandScope,
  type DemandSelection,
} from './scheduleDemandReader';
import { Empty, ErrorBox } from './ui';

export function useDemandPage<T>(scope: DemandScope, selection: DemandSelection, offset: number) {
  const request = demandReaderRequest(scope, selection, offset);
  return useQuery({
    queryKey: [...scheduleDemandKey(scope.calculationId), selection.kind, request],
    queryFn: ({ signal }) => appApi<DemandPage<T>>(request, { signal }),
    staleTime: Infinity,
  });
}

type DemandPagination = { offset: number; onPage: (offset: number) => void };

function EmptyDemandPage({
  title,
  total,
  offset,
  onPage,
}: DemandPagination & { title: string; total: number }) {
  return (
    <Empty title={total > 0 ? 'No hay resultados en esta página.' : title}>
      {offset > 0 && (
        <button type="button" className="text-button" onClick={() => onPage(0)}>
          Volver a la primera página
        </button>
      )}
    </Empty>
  );
}

function DemandPageContents<T>({
  data,
  reader,
  fetching,
  offset,
  onPage,
  children,
}: DemandPagination & {
  data: DemandPage<T>;
  reader: (typeof demandReaders)[DemandReader];
  fetching: boolean;
  children: (items: T[]) => ReactNode;
}) {
  if (!data.items.length)
    return (
      <EmptyDemandPage title={reader.empty} total={data.total} offset={offset} onPage={onPage} />
    );
  const pagination = fleetPageState(data.total, offset, reader.size, fetching);
  return (
    <>
      {children(data.items)}
      {pagination.showButtons && (
        <FleetPageBar
          label={reader.pager}
          caption={fleetPageCaption(pagination.range, String(data.total))}
          controls={pagination}
          onChange={onPage}
        />
      )}
    </>
  );
}

export function DemandResults<T>({
  query,
  kind,
  offset,
  onPage,
  children,
}: DemandPagination & {
  query: UseQueryResult<DemandPage<T>>;
  kind: DemandReader;
  children: (items: T[]) => ReactNode;
}) {
  const reader = demandReaders[kind];
  return (
    <>
      {query.error && <ErrorBox error={query.error} retry={() => void query.refetch()} />}
      {!query.data && !query.error && <p role="status">{reader.pending}</p>}
      {query.data && (
        <DemandPageContents
          reader={reader}
          data={query.data}
          fetching={query.isFetching}
          offset={offset}
          onPage={onPage}
        >
          {children}
        </DemandPageContents>
      )}
    </>
  );
}
