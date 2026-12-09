import { useEffect, type ReactNode } from 'react';
import { MapContainer, TileLayer, ZoomControl, useMap } from 'react-leaflet';
import L from 'leaflet';
import { CENTRE_IDF, TUILES } from '../lib/constants';

/** Fond de carte OpenStreetMap (sans clé d'API). La molette ne zoome que si `molette` est vrai,
 *  pour ne pas piéger le défilement de la page sur les cartes intégrées. */
export function CarteBase({
  children,
  className,
  zoom = 9,
  centre = CENTRE_IDF,
  interactive = true,
  preferCanvas = false,
  positionZoom = 'topleft',
  molette = false,
}: {
  children?: ReactNode;
  className?: string;
  zoom?: number;
  centre?: [number, number];
  interactive?: boolean;
  preferCanvas?: boolean;
  positionZoom?: L.ControlPosition;
  molette?: boolean;
}) {
  return (
    <MapContainer
      center={centre}
      zoom={zoom}
      minZoom={8}
      maxZoom={17}
      className={['carte', TUILES.attenuer ? 'carte--attenuee' : '', className ?? ''].filter(Boolean).join(' ')}
      scrollWheelZoom={interactive && molette}
      dragging={interactive}
      doubleClickZoom={interactive}
      zoomControl={false}
      keyboard={interactive}
      touchZoom={interactive}
      boxZoom={interactive}
      preferCanvas={preferCanvas}
      attributionControl
    >
      <TileLayer url={TUILES.url} attribution={TUILES.attribution} subdomains={TUILES.subdomains} maxZoom={19} detectRetina={false} />
      {interactive && <ZoomControl position={positionZoom} zoomInTitle="Zoom avant" zoomOutTitle="Zoom arrière" />}
      {children}
    </MapContainer>
  );
}

/** Ajuste le cadrage sur un ensemble de points quand la liste change. */
export function Cadrage({
  points,
  maxZoom = 12,
  padding = 36,
  margeGauche = 0,
}: {
  points: [number, number][];
  maxZoom?: number;
  padding?: number;
  /** Place réservée à gauche (panneau flottant) pour que les points ne passent pas dessous. */
  margeGauche?: number;
}) {
  const map = useMap();
  const cle = points.map((p) => p.join(',')).join(';');
  useEffect(() => {
    if (points.length === 0) return;
    if (points.length === 1) {
      map.setView(points[0], maxZoom, { animate: false });
      return;
    }
    map.fitBounds(L.latLngBounds(points), { paddingTopLeft: [padding + margeGauche, padding], paddingBottomRight: [padding, padding], maxZoom, animate: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle, map]);
  return null;
}

/** Centre la carte sur un point (sélection d'une commune). */
export function VolerVers({ cible, zoom = 12 }: { cible: [number, number] | null; zoom?: number }) {
  const map = useMap();
  const cle = cible ? cible.join(',') : '';
  useEffect(() => {
    if (!cible) return;
    map.flyTo(cible, Math.max(map.getZoom(), zoom), { duration: 0.6 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle, map]);
  return null;
}

/** Recalcule la taille de la carte quand son conteneur change (panneau latéral, etc.). */
export function SuiviTaille({ dep }: { dep: unknown }) {
  const map = useMap();
  useEffect(() => {
    const t = setTimeout(() => map.invalidateSize(), 220);
    return () => clearTimeout(t);
  }, [dep, map]);
  return null;
}
