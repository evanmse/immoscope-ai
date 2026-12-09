import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ClasseDpe, Dpe, HistoriquePrix, Importance } from '../api/types';
import { DPE_COULEURS } from '../lib/constants';
import { decimal1, eurM2, isNum, nombre, pct } from '../lib/format';

/* Couleurs en dur : les attributs SVG de Recharts n'utilisent pas les variables CSS partout. */
const ENCRE_2 = '#5a6373';
const GRILLE = '#e8ebf0';
const ACCENT = '#2f3c8f';

const axe = { fill: ENCRE_2, fontSize: 12, fontFamily: 'inherit' };

interface InfoBulleProps<T> {
  active?: boolean;
  payload?: ReadonlyArray<{ payload?: T }>;
}

function InfoBulle({ titre, lignes }: { titre: string; lignes: string[] }) {
  return (
    <div className="infobulle">
      <p className="infobulle__titre">{titre}</p>
      {lignes.map((l) => (
        <p key={l} className="num">
          {l}
        </p>
      ))}
    </div>
  );
}

/* ---------- Historique des prix ---------- */

export function GraphiqueHistorique({ points }: { points: HistoriquePrix[] }) {
  const data = points
    .filter((p) => isNum(p.prix_m2_median))
    .sort((a, b) => a.annee - b.annee)
    .map((p) => ({ ...p, annee: String(p.annee) }));
  if (data.length < 2) return <p className="texte-doux">Pas assez de ventes pour tracer l’historique des prix.</p>;
  const derniere = data[data.length - 1];
  return (
    <figure className="graph" aria-label="Évolution du prix médian au m² par année">
      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={data} margin={{ top: 12, right: 20, bottom: 4, left: 4 }}>
          <CartesianGrid stroke={GRILLE} vertical={false} />
          <XAxis dataKey="annee" tick={axe} tickLine={false} axisLine={{ stroke: GRILLE }} padding={{ left: 20, right: 20 }} />
          <YAxis
            tick={axe}
            tickLine={false}
            axisLine={false}
            width={64}
            domain={[(min: number) => Math.floor((min * 0.92) / 500) * 500, (max: number) => Math.ceil((max * 1.04) / 500) * 500]}
            tickFormatter={(v: number) => `${nombre(v)} €`}
          />
          <Tooltip
            cursor={{ stroke: GRILLE, strokeWidth: 1 }}
            content={({ active, payload }: InfoBulleProps<(typeof data)[number]>) => {
              const p = active ? payload?.[0]?.payload : undefined;
              if (!p) return null;
              const partiel = p.annee === derniere.annee ? ' (année partielle)' : '';
              return <InfoBulle titre={`${p.annee}${partiel}`} lignes={[`Prix médian : ${eurM2(p.prix_m2_median)}`, `${nombre(p.nb_ventes)} ventes`]} />;
            }}
          />
          <Line
            type="monotone"
            dataKey="prix_m2_median"
            stroke={ACCENT}
            strokeWidth={2}
            dot={{ r: 4, fill: '#ffffff', stroke: ACCENT, strokeWidth: 2 }}
            activeDot={{ r: 6, fill: ACCENT, stroke: '#ffffff', strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}

/* ---------- Répartition DPE ---------- */

const CLASSES: ClasseDpe[] = ['A', 'B', 'C', 'D', 'E', 'F', 'G'];

export function GraphiqueDpe({ dpe }: { dpe: Dpe | null }) {
  const rep = dpe?.repartition;
  if (!rep) return <p className="texte-doux">Répartition des DPE indisponible.</p>;
  const data = CLASSES.map((c) => ({ classe: c, part: isNum(rep[c]) ? (rep[c] as number) : 0, connue: isNum(rep[c]) }));
  return (
    <figure className="graph" aria-label="Répartition des logements par classe DPE">
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} margin={{ top: 12, right: 8, bottom: 4, left: 4 }} barCategoryGap="18%">
          <CartesianGrid stroke={GRILLE} vertical={false} />
          <XAxis dataKey="classe" tick={{ ...axe, fontWeight: 600 }} tickLine={false} axisLine={{ stroke: GRILLE }} />
          <YAxis tick={axe} tickLine={false} axisLine={false} width={44} tickFormatter={(v: number) => `${v} %`} />
          <Tooltip
            cursor={{ fill: 'rgba(47, 60, 143, 0.06)' }}
            content={({ active, payload }: InfoBulleProps<(typeof data)[number]>) => {
              const p = active ? payload?.[0]?.payload : undefined;
              if (!p) return null;
              return <InfoBulle titre={`Classe ${p.classe}`} lignes={[p.connue ? `${pct(p.part)} des DPE` : 'Donnée manquante']} />;
            }}
          />
          <Bar dataKey="part" radius={[4, 4, 0, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell key={d.classe} fill={DPE_COULEURS[d.classe]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}

/* ---------- Importance des variables ---------- */

const LIBELLES_VARIABLES: Record<string, string> = {
  latitude: 'Latitude',
  longitude: 'Longitude',
  surface_reelle_bati: 'Surface habitable',
  prix_m2_median_commune: 'Prix médian de la commune',
  annee_mutation: 'Année de la vente',
  date_mutation: 'Date de la vente',
  nombre_pieces_principales: 'Nombre de pièces',
  niveau_vie_median: 'Niveau de vie médian',
  part_passoires_pct: 'Part de passoires (DPE)',
  distance_gare_km: 'Distance à la gare',
  code_departement: 'Département',
  type_local: 'Type de bien',
  annee_construction: 'Année de construction',
  classe_dpe: 'Classe DPE',
};

const libelleVariable = (v: string) => LIBELLES_VARIABLES[v] ?? v.replace(/_/g, ' ');

export function GraphiqueImportances({ importances }: { importances: Importance[] }) {
  const data = [...importances]
    .filter((i) => isNum(i.importance))
    .sort((a, b) => b.importance - a.importance)
    .slice(0, 12)
    .map((i) => ({ ...i, libelle: libelleVariable(i.variable), pctVal: i.importance <= 1 ? i.importance * 100 : i.importance }));
  if (!data.length) return <p className="texte-doux">Importances des variables non publiées.</p>;
  return (
    <figure className="graph" aria-label="Importance des variables du modèle">
      <ResponsiveContainer width="100%" height={Math.max(160, data.length * 30 + 24)}>
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 48, bottom: 4, left: 8 }} barCategoryGap="28%">
          <CartesianGrid stroke={GRILLE} horizontal={false} />
          <XAxis type="number" tick={axe} tickLine={false} axisLine={false} tickFormatter={(v: number) => `${v} %`} />
          <YAxis type="category" dataKey="libelle" tick={{ ...axe, fill: '#1a2130' }} tickLine={false} axisLine={false} width={196} />
          <Tooltip
            cursor={{ fill: 'rgba(47, 60, 143, 0.06)' }}
            content={({ active, payload }: InfoBulleProps<(typeof data)[number]>) => {
              const p = active ? payload?.[0]?.payload : undefined;
              if (!p) return null;
              return <InfoBulle titre={p.libelle} lignes={[`Importance : ${decimal1(p.pctVal)} %`, `Variable : ${p.variable}`]} />;
            }}
          />
          <Bar dataKey="pctVal" fill={ACCENT} radius={[0, 4, 4, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}
