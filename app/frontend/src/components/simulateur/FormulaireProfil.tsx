import { useState, type Dispatch, type FormEvent, type ReactNode, type SetStateAction } from 'react';
import type { ProfilInvestisseur } from '../../api/types';
import { DEPARTEMENTS, DUREES, OBJECTIFS, PROFIL_DEFAUT, RISQUES, TYPES_LOCAL } from '../../lib/constants';
import { Segmente } from '../ui';

type CleNombre = 'apport' | 'budget_max' | 'revenus_mensuels' | 'charges_mensuelles' | 'taux_credit_pct' | 'surface_cible_m2';

const BORNES: Record<CleNombre, { min: number; max: number; libelle: string }> = {
  apport: { min: 0, max: 5_000_000, libelle: 'L’apport' },
  budget_max: { min: 10_000, max: 10_000_000, libelle: 'Le budget maximum' },
  revenus_mensuels: { min: 0, max: 1_000_000, libelle: 'Les revenus mensuels' },
  charges_mensuelles: { min: 0, max: 1_000_000, libelle: 'Les charges mensuelles' },
  taux_credit_pct: { min: 0, max: 15, libelle: 'Le taux du crédit' },
  surface_cible_m2: { min: 9, max: 500, libelle: 'La surface cible' },
};

function valider(p: ProfilInvestisseur): string | null {
  for (const [cle, b] of Object.entries(BORNES) as [CleNombre, (typeof BORNES)[CleNombre]][]) {
    const v = p[cle];
    if (!Number.isFinite(v)) return `${b.libelle} est à renseigner.`;
    if (v < b.min || v > b.max) return `${b.libelle} doit être compris entre ${b.min.toLocaleString('fr-FR')} et ${b.max.toLocaleString('fr-FR')}.`;
  }
  return null;
}

function Champ({ id, label, aide, children }: { id: string; label: string; aide?: string; children: ReactNode }) {
  return (
    <div className="champ">
      <label className="champ__label" htmlFor={id}>
        {label}
      </label>
      {children}
      {aide && <p className="champ__aide">{aide}</p>}
    </div>
  );
}

function ChampNombre({
  id,
  label,
  aide,
  unite,
  value,
  onChange,
  step,
  min,
}: {
  id: string;
  label: string;
  aide?: string;
  unite: string;
  value: number;
  onChange: (v: number) => void;
  step: number;
  min?: number;
}) {
  return (
    <Champ id={id} label={label} aide={aide}>
      <div className="saisie">
        <input
          id={id}
          type="number"
          inputMode="decimal"
          className="saisie__input num"
          value={Number.isFinite(value) ? value : ''}
          step={step}
          min={min}
          onChange={(e) => onChange(e.target.value === '' ? NaN : Number(e.target.value))}
        />
        <span className="saisie__unite" aria-hidden="true">
          {unite}
        </span>
      </div>
    </Champ>
  );
}

export function FormulaireProfil({
  profil,
  onChange,
  onSubmit,
  chargement,
  modifie,
}: {
  profil: ProfilInvestisseur;
  onChange: Dispatch<SetStateAction<ProfilInvestisseur>>;
  onSubmit: (p: ProfilInvestisseur) => void;
  chargement: boolean;
  modifie: boolean;
}) {
  const [erreur, setErreur] = useState<string | null>(null);
  const set = <K extends keyof ProfilInvestisseur>(k: K, v: ProfilInvestisseur[K]) => {
    setErreur(null);
    // Mise à jour fonctionnelle : plusieurs changements rapprochés ne s'écrasent pas.
    onChange((p) => ({ ...p, [k]: v }));
  };

  const basculerDep = (code: string) => {
    setErreur(null);
    onChange((p) => ({
      ...p,
      departements: p.departements.includes(code) ? p.departements.filter((d) => d !== code) : [...p.departements, code].sort(),
    }));
  };

  const soumettre = (e: FormEvent) => {
    e.preventDefault();
    const msg = valider(profil);
    setErreur(msg);
    if (!msg) onSubmit(profil);
  };

  const objectif = OBJECTIFS.find((o) => o.value === profil.objectif);

  return (
    <form className="formulaire" onSubmit={soumettre} noValidate aria-labelledby="titre-profil">
      <div className="formulaire__tete">
        <h2 id="titre-profil" className="formulaire__titre">
          Votre profil
        </h2>
        <button
          type="button"
          className="lien-discret"
          onClick={() => {
            setErreur(null);
            onChange(PROFIL_DEFAUT);
          }}
        >
          Valeurs par défaut
        </button>
      </div>

      <fieldset className="groupe">
        <legend className="groupe__titre">Financement</legend>
        <div className="grille-2">
          <ChampNombre id="apport" label="Apport" unite="€" step={1000} min={0} value={profil.apport} onChange={(v) => set('apport', v)} />
          <ChampNombre id="budget" label="Budget maximum" unite="€" step={5000} min={0} value={profil.budget_max} onChange={(v) => set('budget_max', v)} />
          <ChampNombre id="revenus" label="Revenus nets" unite="€/mois" step={100} min={0} value={profil.revenus_mensuels} onChange={(v) => set('revenus_mensuels', v)} />
          <ChampNombre
            id="charges"
            label="Charges"
            unite="€/mois"
            step={50}
            min={0}
            value={profil.charges_mensuelles}
            onChange={(v) => set('charges_mensuelles', v)}
          />
        </div>
        <p className="champ__aide">Charges : crédits en cours, loyer de la résidence principale, pensions.</p>
        <div className="grille-2 grille-2--bas">
          <div className="champ">
            <span className="champ__label" id="lbl-duree">
              Durée du crédit (ans)
            </span>
            <Segmente
              name="duree"
              label="Durée du crédit"
              taille="s"
              value={profil.duree_credit_ans}
              onChange={(v) => set('duree_credit_ans', v)}
              options={DUREES.map((d) => ({ value: d, label: String(d), aide: `${d} ans` }))}
            />
          </div>
          <ChampNombre id="taux" label="Taux du crédit" unite="%" step={0.05} min={0} value={profil.taux_credit_pct} onChange={(v) => set('taux_credit_pct', v)} />
        </div>
      </fieldset>

      <fieldset className="groupe">
        <legend className="groupe__titre">Bien recherché</legend>
        <div className="champ">
          <span className="champ__label">Type de bien</span>
          <Segmente
            name="type"
            label="Type de bien"
            taille="s"
            value={profil.type_local}
            onChange={(v) => set('type_local', v)}
            options={TYPES_LOCAL.map((t) => ({ value: t, label: t }))}
          />
        </div>
        <div className="grille-2 grille-2--bas">
          <ChampNombre id="surface" label="Surface cible" unite="m²" step={1} min={9} value={profil.surface_cible_m2} onChange={(v) => set('surface_cible_m2', v)} />
        </div>
        <label className="interrupteur">
          <input type="checkbox" checked={profil.travaux_acceptes} onChange={(e) => set('travaux_acceptes', e.target.checked)} />
          <span className="interrupteur__piste" aria-hidden="true" />
          <span>
            <span className="interrupteur__label">Travaux acceptés</span>
            <span className="champ__aide">Le coût de rénovation des passoires thermiques est ajouté au budget.</span>
          </span>
        </label>
      </fieldset>

      <fieldset className="groupe">
        <legend className="groupe__titre">Stratégie</legend>
        <div className="champ">
          <span className="champ__label">Objectif</span>
          <Segmente name="objectif" label="Objectif" value={profil.objectif} onChange={(v) => set('objectif', v)} options={OBJECTIFS} />
          {objectif && <p className="champ__aide">{objectif.aide}.</p>}
        </div>
        <div className="champ">
          <span className="champ__label">Risque accepté</span>
          <Segmente name="risque" label="Risque accepté" taille="s" value={profil.risque} onChange={(v) => set('risque', v)} options={RISQUES} />
        </div>
        <div className="champ">
          <span className="champ__label" id="lbl-deps">
            Départements
          </span>
          <div className="puces-dep" role="group" aria-labelledby="lbl-deps">
            <button
              type="button"
              className={profil.departements.length === 0 ? 'puce-dep is-actif' : 'puce-dep'}
              aria-pressed={profil.departements.length === 0}
              onClick={() => set('departements', [])}
            >
              Toute l’IDF
            </button>
            {DEPARTEMENTS.map((d) => {
              const actif = profil.departements.includes(d.code);
              return (
                <button
                  key={d.code}
                  type="button"
                  className={actif ? 'puce-dep is-actif num' : 'puce-dep num'}
                  aria-pressed={actif}
                  title={d.nom}
                  aria-label={`${d.code} ${d.nom}`}
                  onClick={() => basculerDep(d.code)}
                >
                  {d.code}
                </button>
              );
            })}
          </div>
        </div>
      </fieldset>

      {erreur && (
        <p className="formulaire__erreur" role="alert">
          {erreur}
        </p>
      )}
      <button type="submit" className="btn btn--primaire btn--large" disabled={chargement}>
        {chargement ? 'Calcul en cours…' : 'Lancer la simulation'}
      </button>
      {modifie && !chargement && <p className="formulaire__note">Profil modifié depuis le dernier classement.</p>}
    </form>
  );
}
