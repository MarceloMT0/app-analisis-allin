import type { WorkspaceInbox } from './componentWorkspaceApi';

export function visibleWorkspaceInbox(
  current: WorkspaceInbox | undefined,
  configuration: WorkspaceInbox | undefined,
  useConfiguration: boolean,
) {
  if (current?.batch_key === configuration?.batch_key) return current;
  return useConfiguration ? configuration : undefined;
}
