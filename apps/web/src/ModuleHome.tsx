import { ArrowRight, Bell, BusFront, Database, Layers3, Wrench } from 'lucide-react';
import { navigate } from './navigation';
import { areas } from './reorganization';

const homeAreas = [
  { id: 'flota', description: 'Vehículos y estado de piezas', icon: BusFront },
  { id: 'catalogo', description: 'Componentes y códigos', icon: Layers3 },
  { id: 'mantenimiento', description: 'Programación, trabajos y campañas', icon: Wrench },
  { id: 'datos', description: 'Salidas, kilometraje e importaciones', icon: Database },
  { id: 'alertas', description: 'Casos y seguimiento', icon: Bell },
] as const;

export function ModuleHome() {
  return (
    <section className="reorganized-home" aria-labelledby="home-title">
      <header>
        <h1 id="home-title">Tu espacio de trabajo</h1>
        <p>Tu flota, en un solo lugar.</p>
      </header>
      <div className="area-launcher">
        {homeAreas.map(({ id, description, icon: Icon }) => {
          const area = areas.find((item) => item.id === id)!;
          return (
            <a
              href={area.href}
              key={area.id}
              className={`home-area home-area-${id}`}
              aria-label={area.label}
              onClick={(event) => {
                if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                navigate(area.href);
              }}
            >
              <div className="home-area-art" aria-hidden="true">
                <img
                  src={`/assets/home/illustrated/${id}-512.webp`}
                  srcSet={`/assets/home/illustrated/${id}-256.webp 256w, /assets/home/illustrated/${id}-512.webp 512w`}
                  sizes="(max-width: 560px) 104px, (max-width: 1050px) 160px, 200px"
                  alt=""
                  width={512}
                  height={341}
                  decoding="async"
                />
              </div>
              <div className="home-area-copy">
                <Icon className="home-area-icon" size={24} aria-hidden="true" />
                <h2>{area.label}</h2>
                <p>{description}</p>
              </div>
              <ArrowRight className="home-area-arrow" size={23} aria-hidden="true" />
            </a>
          );
        })}
      </div>
    </section>
  );
}
