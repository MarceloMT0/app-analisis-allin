import { ArrowRight, BusFront } from 'lucide-react';
import { moduleIcons } from './Visuals';
import { modules, navigate } from './navigation';

const modulePresentation = {
  ficha: { description: 'Vehículos y componentes' },
  analisis: { description: 'Salidas y consumo' },
  preventivos: { description: 'Mantenimientos y ejecuciones' },
  componentes: { description: 'Códigos y planes' },
  proyeccion: { description: 'Próximos MP y demanda' },
};

export function ModuleHome() {
  return (
    <section className="home-launcher" aria-labelledby="home-title">
      <div className="home-welcome">
        <BusFront size={30} aria-hidden="true" />
        <div>
          <strong>Bienvenido a Allin</strong>
          <p>Tu flota, en un solo lugar.</p>
        </div>
      </div>
      <header className="home-heading">
        <h1 id="home-title">Tu espacio de trabajo</h1>
        <p>Elige un módulo para comenzar.</p>
      </header>
      <div className="home-module-grid">
        {modules.map((module) => {
          const { description } = modulePresentation[module.id];
          const Icon = moduleIcons[module.id];
          return (
            <a
              key={module.id}
              className={`home-module-card home-module-${module.id}`}
              aria-label={module.label}
              href={`/app/${module.id}/${module.views[0][0]}`}
              onClick={(event) => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                navigate(`/app/${module.id}/${module.views[0][0]}`);
              }}
            >
              <div className="home-module-art">
                <img src={`/assets/home/${module.id}.png`} alt="" width={768} height={512} />
              </div>
              <div className="home-module-body">
                <span className="home-module-icon" aria-hidden="true">
                  <Icon size={21} />
                </span>
                <h2>{module.label}</h2>
                <p>{description}</p>
                <span className="home-module-entry" aria-hidden="true">
                  Entrar{' '}
                  <span>
                    <ArrowRight size={19} />
                  </span>
                </span>
              </div>
            </a>
          );
        })}
      </div>
    </section>
  );
}
