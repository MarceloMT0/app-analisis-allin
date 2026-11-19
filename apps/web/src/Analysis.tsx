import { lazy, Suspense } from 'react';
import { resolveRoute, useLocation } from './navigation';
import { DataOutputsNavigation } from './DataOutputsNavigation';
import { Empty } from './ui';
import './analysis.css';
const DataOutputs = lazy(() => import('./DataOutputs'));
const RepeatedOutputs = lazy(() => import('./RepeatedOutputs'));
const Mileage = lazy(() => import('./Mileage'));
const FleetHistorical = lazy(() => import('./FleetHistorical'));
const AnalysisComponent = lazy(() =>
  import('./AnalysisComponent').then((module) => ({ default: module.AnalysisComponentView })),
);
export function Analysis() {
  const view = resolveRoute(useLocation()).view?.[0];
  return (
    <Suspense fallback={<Empty title="Cargando consulta…" />}>
      {view === 'kilometraje' ? (
        <Mileage />
      ) : view === 'salidas-repetidas' ? (
        <RepeatedOutputs />
      ) : view === 'vida-historica' ? (
        <FleetHistorical />
      ) : view === 'por-componente' ? (
        <div className="analysis-module">
          <DataOutputsNavigation />
          <AnalysisComponent />
        </div>
      ) : (
        <DataOutputs />
      )}
    </Suspense>
  );
}
