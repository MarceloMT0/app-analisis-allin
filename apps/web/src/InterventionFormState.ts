import { useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, appApi } from './api';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import {
  blankVehicle,
  blankWork,
  indexInterventionOptions,
  interventionPath,
  interventionProductAvailable,
  interventionScopeKey,
  odometerKey,
  type Campaign,
  type IndexedOptions,
  type Initial,
  type InterventionOptions,
  type OdometerReference,
  type RecordRow,
  type Vehicle,
  type Work,
} from './InterventionModel';

type SavePayload = {
  name: string;
  notes: string;
  items: Work[];
  vehicles: Vehicle[];
  requestId: string;
};
type DraftOptions = {
  initial: Initial;
  campaign?: Campaign;
  editCampaign: boolean;
  onClose: () => void;
};

function patchRow<T>(rows: T[], index: number, values: Partial<T>) {
  return rows.map((row, i) => (i === index ? { ...row, ...values } : row));
}

function draftWorks(campaign: Campaign | undefined, initial: Initial) {
  if (campaign) return campaign.items.map((item) => ({ ...item, quantity: item.quantity ?? 1 }));
  return [{ ...blankWork(), component: initial.component ?? '', system: initial.system ?? '' }];
}

export function useInterventionDraft({ initial, campaign, editCampaign, onClose }: DraftOptions) {
  const [requestId] = useState(() => crypto.randomUUID());
  const [name, setName] = useState(campaign?.name ?? '');
  const [notes, setNotes] = useState(editCampaign ? (campaign?.notes ?? '') : '');
  const [items, setItems] = useState(() => draftWorks(campaign, initial));
  const [vehicles, setVehicles] = useState(() => [blankVehicle(initial.padron)]);
  const contents = useMemo(
    () => JSON.stringify({ name, notes, items, vehicles }),
    [name, notes, items, vehicles],
  );
  const original = useRef(contents);
  const releaseDraft = useDraft(contents !== original.current);
  const padrones = useMemo(
    () => [...new Set(vehicles.map((vehicle) => vehicle.padron).filter(Boolean))].sort(),
    [vehicles],
  );
  return {
    requestId,
    name,
    setName,
    notes,
    setNotes,
    items,
    vehicles,
    padrones,
    releaseDraft,
    close: () =>
      requestNavigation(() => {
        releaseDraft();
        onClose();
      }),
    updateItem: (index: number, values: Partial<Work>) =>
      setItems((all) => patchRow(all, index, values)),
    removeItem: (index: number) => setItems((all) => all.filter((_, i) => i !== index)),
    addItem: () => setItems((all) => [...all, blankWork()]),
    updateVehicle: (index: number, values: Partial<Vehicle>) =>
      setVehicles((all) => patchRow(all, index, values)),
    removeVehicle: (index: number) => setVehicles((all) => all.filter((_, i) => i !== index)),
    addVehicle: () => setVehicles((all) => [...all, blankVehicle()]),
  };
}
export type InterventionDraft = ReturnType<typeof useInterventionDraft>;

export function useInterventionOptions() {
  const options = useQuery({
    queryKey: ['intervention-options'],
    queryFn: ({ signal }) =>
      appApi<InterventionOptions>(interventionPath + '/opciones', { signal }),
  });
  const index = useMemo(() => indexInterventionOptions(options.data), [options.data]);
  return { options, index };
}

export function interventionSubjects(
  items: Work[],
  vehicles: Vehicle[],
  index: IndexedOptions,
  loaded: boolean,
  editCampaign: boolean,
) {
  if (!loaded || items.some((item) => !index.scopes.has(interventionScopeKey(item))))
    throw new Error('Selecciona un componente del catálogo para cada trabajo.');
  if (!editCampaign && vehicles.some((vehicle) => !index.padrons.has(vehicle.padron)))
    throw new Error('Selecciona un padrón de la lista para cada bus.');
}

export function interventionRegistration(
  draft: SavePayload,
  campaign: Campaign | undefined,
  readKm: (vehicle: Vehicle) => number | null | undefined,
) {
  return {
    request_id: draft.requestId,
    campaign_id: campaign?.id,
    campaign_version: campaign?.version,
    items: draft.items,
    notes: draft.notes,
    vehicles: draft.vehicles.map((vehicle) => {
      const km = vehicle.odometer_km ?? readKm(vehicle);
      if (km === '' || km == null) throw new Error('Indica el kilometraje de cada padrón.');
      return { ...vehicle, odometer_km: Number(km) };
    }),
  };
}

function sendCampaign(draft: SavePayload, campaign: Campaign | undefined) {
  const path = interventionPath + '/campanas' + (campaign ? '/' + campaign.id : '');
  return appApi<Campaign>(path, {
    method: campaign ? 'PUT' : 'POST',
    body: JSON.stringify({
      name: draft.name,
      notes: draft.notes,
      items: draft.items,
      expected_version: campaign?.version,
    }),
  });
}

export function useInterventionSubmission({
  draft,
  campaign,
  editCampaign,
  onClose,
  onSaved,
  loaded,
  index,
}: {
  draft: InterventionDraft;
  campaign?: Campaign;
  editCampaign: boolean;
  onClose: () => void;
  onSaved?: (campaign?: Campaign) => void;
  loaded: boolean;
  index: IndexedOptions;
}) {
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (): Promise<Campaign | { items: RecordRow[] }> => {
      interventionSubjects(draft.items, draft.vehicles, index, loaded, editCampaign);
      if (editCampaign) return sendCampaign(draft, campaign);
      const body = interventionRegistration(
        draft,
        campaign,
        (vehicle) => client.getQueryData<OdometerReference>(odometerKey(vehicle))?.odometer_km,
      );
      return appApi<{ items: RecordRow[] }>(interventionPath, {
        method: 'POST',
        body: JSON.stringify(body),
      });
    },
    retry: false,
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: ['interventions'] });
      await client.invalidateQueries({ queryKey: ['publication-state'] });
      draft.releaseDraft();
      onClose();
      onSaved?.('id' in result ? result : undefined);
    },
  });
  return {
    save,
    saving: save.isPending,
    uncertain: save.error instanceof ApiError && save.error.uncertain,
    invalidProduct:
      loaded && draft.items.some((item) => !interventionProductAvailable(item, index)),
  };
}
