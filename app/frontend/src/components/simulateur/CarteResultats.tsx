import { useMemo } from 'react';
import { Marker, Tooltip } from 'react-leaflet';
import L from 'leaflet';
import type { Recommandation } from '../../api/types';
import { isNum, score as fmtScore } from '../../lib/format';
import { classeScore } from '../../lib/score';
import { Cadrage, CarteBase, VolerVers } from '../CarteBase';
import { LegendeScore } from '../scores';

function icone(rang: number, scoreProfil: number | null, selectionne: boolean) {
  const c = classeScore(scoreProfil);
  return L.divIcon({
    className: selectionne ? 'marqueur-rang is-sel' : 'marqueur-rang',
    html: `<span style="background:${c.fond};color:${c.texte}">${rang}</span>`,
    iconSize: selectionne ? [36, 36] : [28, 28],
    iconAnchor: selectionne ? [18, 18] : [14, 14],
  });
}

export function CarteResultats({
  resultats,
  selection,
  onSelect,
}: {
  resultats: Recommandation[];
  selection: string | null;
  onSelect: (code: string) => void;
}) {
  const points = useMemo(
    () =>
      resultats
        .filter((r) => isNum(r.latitude) && isNum(r.longitude))
        .map((r) => [r.latitude as number, r.longitude as number] as [number, number]),
    [resultats],
  );
  const sel = resultats.find((r) => r.code_insee === selection);
  const cible: [number, number] | null = sel && isNum(sel.latitude) && isNum(sel.longitude) ? [sel.latitude, sel.longitude] : null;

  return (
    <div className="carte-res">
      <CarteBase className="carte-res__map">
        <Cadrage points={points} maxZoom={11} />
        <VolerVers cible={cible} zoom={11} />
        {/* Les rangs les plus bas sont dessinés en dernier : le n° 1 reste au-dessus. */}
        {[...resultats]
          .sort((a, b) => b.rang - a.rang)
          .filter((r) => isNum(r.latitude) && isNum(r.longitude))
          .map((r) => {
            const estSel = r.code_insee === selection;
            return (
              <Marker
                key={r.code_insee}
                position={[r.latitude as number, r.longitude as number]}
                icon={icone(r.rang, r.score_profil, estSel)}
                zIndexOffset={estSel ? 1000 : -r.rang}
                keyboard
                title={`${r.rang}. ${r.nom_commune}`}
                eventHandlers={{ click: () => onSelect(r.code_insee) }}
              >
                <Tooltip direction="top" offset={[0, -14]} opacity={1}>
                  <strong>
                    {r.rang}. {r.nom_commune}
                  </strong>
                  <br />
                  Score profil {fmtScore(r.score_profil, 1)}, ImmoScore {fmtScore(r.immoscore)}
                </Tooltip>
              </Marker>
            );
          })}
      </CarteBase>
      <div className="carte-res__legende">
        <LegendeScore titre="Score profil" avecNul={false} />
      </div>
    </div>
  );
}
