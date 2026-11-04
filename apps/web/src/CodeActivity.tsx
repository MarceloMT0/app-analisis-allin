import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api, type ComponentDetail, type ComponentItem } from './api';
import { ErrorBox, Modal } from './ui';

export function CodeActivityDialog({
  item,
  layer = 1,
  onClose,
  onSaved,
}: {
  item: ComponentItem;
  layer?: number;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const client = useQueryClient();
  const [reason, setReason] = useState('');
  const active = item.is_active === false;
  const title = active ? 'Reactivar código' : 'Dejar de usar código';
  const save = useMutation({
    mutationFn: () =>
      api<ComponentDetail>(`/componentes/${encodeURIComponent(item.code)}/estado`, {
        method: 'PATCH',
        body: JSON.stringify({ active, expected_version: item.activity_version ?? null, reason }),
      }),
    onSuccess: (value) => {
      client.setQueryData(['component-detail', item.code], value);
      for (const key of [
        'components',
        'controlled-component-detail',
        'controlled-components',
        'components-history',
        'component-family-plans',
        'compatibility',
      ]) {
        void client.invalidateQueries({ queryKey: [key] });
      }
      onSaved(active ? 'Código reactivado.' : 'Código marcado como inactivo.');
      onClose();
    },
  });
  return (
    <Modal
      title={title}
      description={item.code}
      open
      layer={layer}
      onClose={onClose}
      busy={save.isPending}
    >
      <form
        className="cw-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <p>
          {active
            ? 'Volverá a estar disponible en las selecciones habituales.'
            : 'Quedará marcado como fuera de uso. Su clasificación e historial se conservan.'}
        </p>
        <label>
          Motivo (opcional)
          <input value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} />
        </label>
        {save.error && <ErrorBox error={save.error} />}
        <div className="technical-actions">
          <button
            type="button"
            className="button secondary"
            disabled={save.isPending}
            onClick={onClose}
          >
            Cancelar
          </button>
          <button type="submit" className="button primary" disabled={save.isPending}>
            {save.isPending ? 'Guardando…' : active ? 'Reactivar' : 'Dejar de usar'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
