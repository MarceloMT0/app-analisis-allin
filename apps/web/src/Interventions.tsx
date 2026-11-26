import { useEffect, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ApiError, appApi, date, number } from './api';
import { useDraft } from './NavigationGuard';
import { requestNavigation } from './navigationBlocker';
import { ErrorBox, Modal } from './ui';
import { InterventionVehiclePanel, InterventionWorkPanel } from './InterventionFormPanels';
import {
  useInterventionDraft,
  useInterventionOptions,
  useInterventionSubmission,
} from './InterventionFormState';
import {
  interventionPath,
  type Campaign,
  type Initial,
  type RecordRow,
  type Vehicle,
} from './InterventionModel';
import './styles/Interventions.css';

export type { Campaign, RecordRow } from './InterventionModel';

type FormProps = {
  initial?: Initial;
  campaign?: Campaign;
  editCampaign?: boolean;
  workPresentation?: boolean;
  onSaved?: (campaign?: Campaign) => void;
  onClose: () => void;
};

function interventionTitle(
  edit: boolean,
  campaign: Campaign | undefined,
  workPresentation: boolean,
) {
  if (edit) return campaign ? 'Editar campaña' : 'Nueva campaña';
  if (campaign) return 'Registrar en campaña';
  return workPresentation ? 'Registrar trabajo' : 'Registrar intervención';
}

function interventionAction(edit: boolean, campaign: boolean, count: number) {
  if (edit) return 'Guardar campaña';
  if (!campaign) return 'Registrar trabajo';
  return count === 1 ? 'Registrar padrón' : 'Registrar padrones';
}

function useInterventionPresentation(registration: boolean) {
  const [adjusting, setAdjusting] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (adjusting) heading.current?.focus();
  }, [adjusting]);
  return { compact: registration && !adjusting, heading, adjust: () => setAdjusting(true) };
}

function InterventionTemplate({
  invalid,
  count,
  adjust,
}: {
  invalid: boolean;
  count: number;
  adjust: () => void;
}) {
  return (
    <div className="intervention-quick-template">
      {invalid ? (
        <p className="notice error" role="alert">
          Hay un producto retirado en la campaña. Ajusta los trabajos para continuar.
        </p>
      ) : (
        <p>
          {count === 1
            ? 'Se aplicará el trabajo de la campaña.'
            : `Se aplicarán los ${number(count)} trabajos de la campaña.`}
        </p>
      )}
      <button type="button" className="text-button" onClick={adjust}>
        Ajustar trabajos
      </button>
    </div>
  );
}

function InterventionFormFeedback({
  options,
  error,
}: {
  options: ReturnType<typeof useInterventionOptions>['options'];
  error: Error | null;
}) {
  return (
    <>
      {options.error && (
        <div className="intervention-form-notice">
          <ErrorBox error={options.error} retry={() => void options.refetch()} />
        </div>
      )}
      {error && (
        <div className="intervention-form-notice">
          <ErrorBox error={error} />
        </div>
      )}
    </>
  );
}

function InterventionFooter({
  saving,
  blocked,
  close,
  label,
}: {
  saving: boolean;
  blocked: boolean;
  close: () => void;
  label: string;
}) {
  return (
    <footer className="form-actions intervention-editor-footer">
      <button type="button" className="button secondary" onClick={close} disabled={saving}>
        Cancelar
      </button>
      <button className="button primary" disabled={blocked}>
        {saving ? 'Guardando…' : label}
      </button>
    </footer>
  );
}

function interventionBlocked(
  locked: boolean,
  invalidProduct: boolean,
  uncertain: boolean,
  compact: boolean,
  vehicles: Vehicle[],
) {
  return (
    locked ||
    invalidProduct ||
    uncertain ||
    (compact && vehicles.some((vehicle) => !vehicle.padron))
  );
}

export function InterventionForm({
  initial = {},
  campaign,
  editCampaign = false,
  workPresentation = false,
  onSaved,
  onClose,
}: FormProps) {
  const registrationCampaign = editCampaign ? undefined : campaign;
  const registeringCampaign = Boolean(registrationCampaign);
  const presentation = useInterventionPresentation(registeringCampaign);
  const { compact, heading, adjust } = presentation;
  const draft = useInterventionDraft({ initial, campaign, editCampaign, onClose });
  const { options, index } = useInterventionOptions();
  const loaded = Boolean(options.data);
  const submission = useInterventionSubmission({
    draft,
    campaign,
    editCampaign,
    onClose,
    onSaved,
    loaded,
    index,
  });
  const { save, saving, invalidProduct, uncertain } = submission;
  const locked = saving || !loaded;
  const blocked = interventionBlocked(locked, invalidProduct, uncertain, compact, draft.vehicles);
  return (
    <Modal
      open
      description={registrationCampaign?.name ?? ''}
      wide={!compact}
      layer={2}
      className={compact ? 'intervention-editor intervention-editor-quick' : 'intervention-editor'}
      title={interventionTitle(editCampaign, campaign, workPresentation)}
      onClose={draft.close}
      busy={saving}
    >
      <form
        className="form intervention-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (!blocked) save.mutate();
        }}
      >
        <InterventionFormFeedback options={options} error={save.error} />
        <fieldset className="intervention-editor-layout" disabled={locked}>
          <InterventionVehiclePanel
            draft={draft}
            options={index.vehicleOptions}
            editCampaign={editCampaign}
            compact={compact}
          />
          {compact ? (
            <InterventionTemplate
              invalid={invalidProduct}
              count={draft.items.length}
              adjust={adjust}
            />
          ) : (
            <InterventionWorkPanel
              draft={draft}
              index={index}
              heading={heading}
              registeringCampaign={registeringCampaign}
              canAdd={!campaign || editCampaign}
            />
          )}
        </fieldset>
        <InterventionFooter
          saving={saving}
          blocked={blocked}
          close={draft.close}
          label={interventionAction(editCampaign, registeringCampaign, draft.vehicles.length)}
        />
      </form>
    </Modal>
  );
}

export function InterventionAnnul({ record, onClose }: { record: RecordRow; onClose: () => void }) {
  const client = useQueryClient();
  const [reason, setReason] = useState('');
  const releaseDraft = useDraft(Boolean(reason));
  const close = () =>
    requestNavigation(() => {
      releaseDraft();
      onClose();
    });
  const annul = useMutation({
    mutationFn: () =>
      appApi(interventionPath + '/' + record.id + '/anular', {
        method: 'POST',
        body: JSON.stringify({ expected_version: record.version, reason }),
      }),
    retry: false,
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['interventions'] });
      await client.invalidateQueries({ queryKey: ['publication-state'] });
      releaseDraft();
      onClose();
    },
  });
  const blocked = annul.isPending || (annul.error instanceof ApiError && annul.error.uncertain);
  return (
    <Modal
      open
      title="Anular trabajo"
      description=""
      onClose={close}
      busy={annul.isPending}
      layer={3}
    >
      <form
        className="form"
        onSubmit={(event) => {
          event.preventDefault();
          if (!blocked) annul.mutate();
        }}
      >
        <p>
          {record.component} · Padrón {record.padron} · {date(record.performed_on)}
        </p>
        {annul.error && <ErrorBox error={annul.error} />}
        <label>
          Motivo
          <textarea
            required
            minLength={3}
            maxLength={2000}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </label>
        <div className="form-actions">
          <button
            type="button"
            className="button secondary"
            onClick={close}
            disabled={annul.isPending}
          >
            Cancelar
          </button>
          <button className="button primary" disabled={blocked}>
            {annul.isPending ? 'Anulando…' : 'Anular y actualizar vencimiento'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
