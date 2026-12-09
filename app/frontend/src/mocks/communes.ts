// Jeu de données fictif mais plausible pour le mode maquette (VITE_MOCK=1).
// Coordonnées et codes INSEE réels ; prix, loyers et indicateurs inventés à partir d'ordres de grandeur 2025.

export interface CommuneBase {
  code: string;
  nom: string;
  dep: string;
  lat: number;
  lon: number;
  population: number;
  /** Prix médian au m² (appartements, maisons). null = pas assez de ventes. */
  prixApp: number | null;
  loyerApp: number | null;
  prixMaison: number | null;
  loyerMaison: number | null;
  ventesApp: number;
  ventesMaison: number;
  gareKm: number | null;
  gare: string | null;
  nbGares: number;
  risques: string[];
  pauvrete: number;
  niveauVie: number;
  locataires: number;
  passoires: number;
}

type Ligne = [
  string, string, string, number, number, number,
  number | null, number | null, number | null, number | null,
  number, number,
  number | null, string | null, number,
  string[],
  number, number, number, number,
];

const LIGNES: Ligne[] = [
  ['75111', 'Paris 11e Arrondissement', '75', 48.859, 2.38, 142583, 10050, 31.2, null, null, 1650, 4, 0.3, 'Voltaire', 10, ['Inondation'], 15.2, 31400, 71, 22],
  ['75118', 'Paris 18e Arrondissement', '75', 48.8925, 2.3484, 192468, 9250, 29.6, null, null, 2100, 6, 0.3, 'Marcadet-Poissonniers', 11, ['Mouvement de terrain'], 23.5, 22800, 72, 27],
  ['92012', 'Boulogne-Billancourt', '92', 48.8352, 2.241, 121334, 8950, 27.1, 11200, 26.0, 1450, 60, 0.5, 'Boulogne Jean Jaurès', 5, ['Inondation'], 9.5, 38900, 55, 16],
  ['94080', 'Vincennes', '94', 48.8474, 2.4392, 49800, 8700, 27.4, 10800, 24.5, 620, 15, 0.4, 'Vincennes', 4, [], 8.8, 36200, 57, 20],
  ['78646', 'Versailles', '78', 48.8049, 2.1204, 83918, 7550, 23.2, 8900, 21.0, 980, 120, 0.6, 'Versailles Chantiers', 4, ['Mouvement de terrain'], 9.0, 35100, 50, 21],
  ['78551', 'Saint-Germain-en-Laye', '78', 48.8989, 2.0938, 46000, 7300, 22.6, 8100, 20.2, 520, 140, 0.4, 'Saint-Germain-en-Laye', 2, [], 7.5, 37500, 45, 19],
  ['93048', 'Montreuil', '93', 48.8638, 2.4485, 111367, 6300, 23.1, 6600, 20.4, 1250, 160, 0.5, 'Croix de Chavaux', 5, ['Mouvement de terrain'], 24.5, 20800, 62, 21],
  ['93055', 'Pantin', '93', 48.8944, 2.4095, 60000, 6150, 22.4, 6300, 19.8, 640, 40, 0.4, 'Église de Pantin', 5, ['Inondation'], 26.0, 19600, 66, 19],
  ['94041', 'Ivry-sur-Seine', '94', 48.8131, 2.385, 64500, 5650, 21.8, 5900, 19.0, 780, 35, 0.6, "Mairie d'Ivry", 4, ['Inondation'], 22.4, 19500, 65, 17],
  ['92025', 'Colombes', '92', 48.9226, 2.2522, 86400, 5550, 21.4, 6400, 19.1, 930, 170, 0.7, 'Colombes', 3, ['Inondation'], 15.6, 24100, 52, 18],
  ['92050', 'Nanterre', '92', 48.8924, 2.2071, 96800, 5150, 21.3, 5900, 18.6, 870, 70, 0.6, 'Nanterre Ville', 4, ['Inondation'], 21.9, 20900, 64, 15],
  ['91377', 'Massy', '91', 48.7309, 2.2713, 51000, 4600, 19.6, 5100, 17.2, 560, 90, 0.8, 'Massy Palaiseau', 3, [], 13.0, 24600, 50, 14],
  ['93066', 'Saint-Denis', '93', 48.9362, 2.3574, 113942, 4120, 20.97, 4300, 17.9, 642, 80, 0.4, 'Saint-Denis', 6, ['Inondation', 'Mouvement de terrain'], 37.0, 16180, 72, 18.2],
  ['93001', 'Aubervilliers', '93', 48.9146, 2.3821, 88000, 4000, 20.5, 4150, 17.5, 520, 40, 0.5, 'Aubervilliers Pantin Quatre Chemins', 4, ['Inondation'], 41.0, 14900, 74, 23],
  ['94081', 'Vitry-sur-Seine', '94', 48.7875, 2.3928, 95500, 4300, 19.8, 4600, 17.0, 690, 150, 0.9, 'Vitry-sur-Seine', 3, ['Inondation'], 24.0, 18900, 58, 16],
  ['94028', 'Créteil', '94', 48.7904, 2.4556, 92900, 4100, 18.9, 4700, 16.8, 760, 110, 0.6, 'Créteil Préfecture', 4, ['Inondation'], 22.0, 19800, 57, 13],
  ['94017', 'Champigny-sur-Marne', '94', 48.8172, 2.5156, 77400, 3900, 18.2, 4500, 16.4, 590, 230, 1.1, 'Champigny', 2, ['Inondation', 'Mouvement de terrain'], 20.5, 19500, 52, 15],
  ['93008', 'Bobigny', '93', 48.9077, 2.4397, 53600, 3350, 18.5, 3800, 16.2, 300, 70, 0.5, 'Bobigny Pablo Picasso', 3, [], 38.0, 14800, 73, 14],
  ['93005', 'Aulnay-sous-Bois', '93', 48.9386, 2.4975, 86600, 3100, 17.3, 3900, 15.4, 610, 330, 0.8, 'Aulnay-sous-Bois', 2, ['Mouvement de terrain'], 25.0, 18200, 48, 17],
  ['95018', 'Argenteuil', '95', 48.9472, 2.2467, 110400, 3300, 17.6, 3700, 15.3, 850, 340, 0.7, 'Argenteuil', 3, ['Inondation', 'Mouvement de terrain'], 24.0, 18800, 50, 19],
  ['95127', 'Cergy', '95', 49.0364, 2.0761, 66300, 3500, 17.5, 3600, 14.6, 610, 160, 0.6, 'Cergy Préfecture', 3, [], 20.0, 19400, 60, 9],
  ['95585', 'Sarcelles', '95', 48.9973, 2.3797, 58600, 2500, 16.0, 3000, 14.0, 420, 120, 1.2, 'Garges Sarcelles', 1, [], 32.0, 15500, 58, 20],
  ['91228', 'Évry-Courcouronnes', '91', 48.6291, 2.441, 66700, 2450, 15.6, 2900, 13.4, 480, 140, 0.7, 'Évry Courcouronnes Centre', 3, ['Inondation'], 30.0, 16200, 61, 16],
  ['91174', 'Corbeil-Essonnes', '91', 48.6139, 2.4823, 51000, 2300, 14.9, 2800, 13.1, 390, 190, 0.6, 'Corbeil-Essonnes', 2, ['Inondation', 'Mouvement de terrain'], 27.5, 17000, 52, 24],
  ['78361', 'Mantes-la-Jolie', '78', 48.9908, 1.7172, 44300, 2100, 14.6, 2500, 12.8, 310, 130, 0.9, 'Mantes-la-Jolie', 1, ['Inondation'], 35.0, 14700, 62, 26],
  ['77284', 'Meaux', '77', 48.9601, 2.8788, 56000, 2800, 15.4, 2900, 13.0, 420, 180, 0.7, 'Meaux', 1, ['Inondation'], 23.0, 18200, 55, 22],
  ['77288', 'Melun', '77', 48.5421, 2.6554, 41000, 2700, 15.0, 3000, 13.2, 380, 140, 0.5, 'Melun', 1, ['Inondation'], 26.0, 17500, 60, 21],
  ['77108', 'Chelles', '77', 48.8811, 2.5942, 55000, 3500, 16.5, 3600, 14.3, 470, 260, 0.8, 'Chelles Gournay', 1, ['Inondation', 'Mouvement de terrain'], 14.0, 21600, 45, 16],
  ['77186', 'Fontainebleau', '77', 48.4047, 2.7016, 15000, 4800, 17.5, 5200, 15.0, 210, 90, 1.3, 'Fontainebleau Avon', 1, ['Feu de forêt'], 10.5, 26800, 52, 28],
  ['77022', 'Barbizon', '77', 48.4455, 2.6036, 1100, 5600, null, 5100, null, 6, 18, 6.5, null, 0, ['Feu de forêt'], 6.0, 33000, 25, 30],
];

export const COMMUNES_BASE: CommuneBase[] = LIGNES.map((l) => ({
  code: l[0],
  nom: l[1],
  dep: l[2],
  lat: l[3],
  lon: l[4],
  population: l[5],
  prixApp: l[6],
  loyerApp: l[7],
  prixMaison: l[8],
  loyerMaison: l[9],
  ventesApp: l[10],
  ventesMaison: l[11],
  gareKm: l[12],
  gare: l[13],
  nbGares: l[14],
  risques: l[15],
  pauvrete: l[16],
  niveauVie: l[17],
  locataires: l[18],
  passoires: l[19],
}));
