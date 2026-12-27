# IGEAT-ULB — Modèle gravitaire d'accessibilité

Extension **IGEAT-ULB 1.0** pour **QGIS 3.40 ou ultérieur (branche 3.x)**.
Portage natif du package R **gravitr 0.9** de Hugo Perilleux et Pierre Marissal
(IGEAT, Université libre de Bruxelles).

## Installation

1. Dans QGIS : **Extensions → Installer/Gérer les extensions → Installer depuis un ZIP**.
2. Sélectionner l'archive `igeat-ulb-1.0.zip` sans la décompresser.
3. Activer **IGEAT-ULB** si nécessaire. Le sous-menu **Extensions → IGEAT-ULB** est identifié par le logo institutionnel et contient un seul outil,
   **Modèle gravitaire d’accessibilité**, identifié par le logo GravitR et également accessible depuis la barre d'outils.
4. Si nécessaire, activer aussi l'extension intégrée **Processing / Traitement**.

Le plugin ne nécessite pas R. Il utilise PyQGIS, Qt et NumPy (habituellement
fourni avec QGIS). Il ne télécharge pas de données et n'envoie aucune donnée à
un service externe.

## Premier essai avec les données originales

Ouvrir **Extensions → IGEAT-ULB → Modèle gravitaire d’accessibilité**, puis
cliquer sur le grand bouton **Charger les données d’exemple — Crèches
bruxelloises** en haut de la fenêtre. Le plugin ajoute trois couches au
projet et remplit le formulaire existant :

- `supply` : 824 points d'offre (capacité déjà mise à l'échelle dans le R d'origine).
- `demand` : 699 points de demande.
- `ratio_map` : 724 secteurs statistiques et les ratios locaux.

Les données proviennent directement de `data/supply.rda`, `data/demand.rda`
et `data/ratio_map.rda` dans le dépôt gravitr. Elles sont intégrées dans
`data/examples.gpkg` (Belgian Lambert 72, EPSG:31370).
Les valeurs, coordonnées et identifiants des deux couches de points ont été
vérifiés à l'identique avec les objets R sérialisés. Les 824 lignes d'offre
ont 631 identifiants `id` distincts ; les lignes ne sont donc pas agrégées :
un champ technique `example_id` unique est ajouté et présélectionné pour l'offre.
Le champ d'origine `id` est conservé. Pour la demande, le champ `id` unique est
présélectionné afin de permettre une jointure aux secteurs.
Les valeurs R manquantes de la carte des ratios sont converties en NULL et
la date R est convertie en date ISO. Les couches sont chargées en lecture seule.

Dans les conditions par défaut (400 m, puissance 2, delta 0,001, 100 itérations,
amélioration minimale 0,0001), le test sous QGIS 3.40.6 a donné :
offre et demande totales de 47 896,28, 26 itérations, erreur de marge d'offre
0,000661884590615, convergence atteinte.

La couche d'offre d'exemple n'est **pas** le nombre brut de places : le script
d'origine calcule `sum(demand$demand) * PLACES / sum(PLACES)`. Cette normalisation
est déjà inscrite dans le fichier R et n'est pas appliquée une seconde fois.

## Utilisation avec d'autres données

Ouvrir **Extensions → IGEAT-ULB → Modèle gravitaire d'accessibilité**. Sélectionner des
couches de points simples et des champs numériques pour les quantités d'offre
et de demande. Choisir un SCR projeté **en mètres** adapté à votre région ;
Lambert 72 est la valeur par défaut. Les coordonnées sont transformées pour le
calcul, mais les géométries et SCR d'origine sont conservés dans les sorties.

Paramètres correspondant à R :

| Paramètre | Valeur par défaut |
| --- | ---: |
| distance minimale (m) | 400 |
| puissance de la distance | 2 |
| nombre maximal d'itérations | 100 |
| delta | 0,001 |
| amélioration relative minimale | 0,0001 |

Les trois derniers sont dans les paramètres avancés. Dans le menu des
traitements, chercher **IGEAT-ULB → Accessibilité spatiale**. L'identifiant
pour l'automatisation est `igeat_ulb:allocation`.

### Modèle
La matrice est orientée **offre en lignes, demande en colonnes**.
Les distances euclidiennes sous le seuil sont remplacées par le seuil.
Le flux initial est F(i,j) = S(i) × D(j) / distance(i,j)^p.
Le modèle ajuste successivement les lignes sur l'offre et les colonnes sur
la demande. Le critère de convergence est la somme des écarts absolus entre
les sommes des lignes et l'offre cible.

Si les totaux diffèrent, les contraintes sont incompatibles. Le code R conserve
la demande comme dernière contrainte ; le plugin conserve ce comportement par
défaut et signale les écarts. L'option explicite **Mettre l'offre à l'échelle
du total de la demande** ajuste proportionnellement l'offre, sans modifier
la couche d'origine. Le journal indique le motif d'arrêt, l'erreur de marge
et la convergence. Une sortie non convergée est signalée comme telle.

Les poids négatifs, NULL ou non finis sont refusés. Les points de poids nul
sont gardés en sortie avec flux nul, distance moyenne NULL ; ils sont exclus
de l'itération (le code R n'a pas de traitement spécifique de la division par
zéro). Les points multiples ne sont pas acceptés.

### Résultats
Deux couches géographiques reprennent les attributs d'origine, enrichis de :

| Champ | Définition |
|---|---|
| gr_id | Identifiant choisi, ou FID par défaut |
| gr_target | Marge ciblée (offre éventuellement mise à l'échelle ou demande) |
| gr_flow | Somme des flux effectivement attribués |
| gr_gap | Flux moins cible |
| gr_mean_m | Somme des distances pondérées / marge cible ; convention du package R |
| gr_real_m | Somme des distances pondérées / flux effectivement attribués |

En cas de collision avec un champ existant, le nom ajouté est suffixé et
signalé dans le journal. Préférer GeoPackage pour les sorties permanentes.

La table des flux contient, pour chaque couple de points de poids positif,
`supply_id`, `demand_id`, `distance_m`, `flow`, `weighted_distance`.
La distance tient compte du seuil minimal. Par défaut, cette table non spatiale
n'est ni créée ni chargée, pour économiser du temps et de la mémoire. Avec
les couches d'exemple, elle contient 575 976 couples actifs si elle est demandée.
Pour l'activer, choisir une sortie temporaire ou un fichier.
Le journal de traitement indique le nombre de lignes et le temps de création
de cette table, séparément du calcul gravitaire.
Pour un appel Python, renseigner explicitement `OUT_FLOWS` (par exemple
`QgsProcessing.TEMPORARY_OUTPUT`) si la table est souhaitée.

**Organisation des couches.** Chaque exécution qui charge des résultats
crée un nouveau groupe « Résultats GravitR », puis « Résultats GravitR (2) »,
etc. Du haut vers le bas : offre, demande, puis table des flux si demandée. Le groupe est
séparé des données de base. Si un groupe global de résultats est configuré
dans les paramètres QGIS Processing, ce réglage est respecté.
Les couches préexistantes, leur ordre relatif et leur visibilité sont conservés.

### Cartographie automatique de la demande et de l'offre

L'extension applique un rendu QGIS à la couche de résultats de demande lorsqu'elle
est chargée dans le projet (et aux sorties temporaires du moteur). Deux variables
sont représentées simultanément :

- **Aire des cercles** proportionnelle à la demande : le diamètre en mm vaut
  `9 × sqrt(demande / demande maximale)`. Les trois classes de référence de la
  légende sont calculées à partir de la demande maximale. Le diamètre est recalculé
  pour chaque analyse ; les tailles de cartes issues de scénarios différents ne
  partagent pas nécessairement la même échelle.
- **Couleur** : distance moyenne `gr_mean_m` en mètres. Utilise la palette Viridis
  inversée de QGIS, du jaune (courte distance) au mauve (longue distance). Les bornes
  sont des quantiles approximatifs (jusqu'à cinq classes, sans séparer les
  distances identiques).
- La couche d'offre est placée au-dessus de celle de demande et utilise une
  couleur rouge uniforme. L'aire des cercles est proportionnelle à la capacité
  ciblée par le modèle (`gr_target`, éventuellement mise à l'échelle) :
  diamètre en mm = `5 × sqrt(offre / offre maximale)`. Le diamètre maximal
  plus petit permet de mieux distinguer les points de demande en dessous.
  Les échelles de taille sont indépendantes ; consulter les légendes respectives.
- Les grands symboles sont dessinés en premier au sein de chaque couche.
  Les poids de demande nulle, dont la distance moyenne est NULL, et les offres
  nulles ne sont pas cartographiés. Les légendes de taille et de couleur
  apparaissent dans le panneau Couches et peuvent être utilisées dans une mise
  en page QGIS.
- La symbologie est une propriété de la couche QGIS : enregistrer le projet
  ou exporter le style QML pour la conserver lors d'une réouverture indépendante
  d'un fichier géographique. Le plugin ne change pas la visibilité des couches
  d'entrée.

### Matrice externe
Option avancée : fournir un CSV long UTF-8 séparé par virgules, en mètres,
avec les colonnes suivantes (point décimal) :

```csv
supply_id,demand_id,distance_m
s1,d1,450
s1,d2,1100
s2,d1,600
s2,d2,900
```

Le CSV doit couvrir tous les couples actifs, sans doublon ; l'ordre des lignes
n'a pas d'importance. Les couples étrangers aux sélections actives sont ignorés.
Choisir les champs d'identifiants uniques correspondants (sinon FID QGIS).
Pour des distances réseau, les calculer séparément puis importer la matrice.
Le seuil minimal s'applique également aux distances importées.

### Limites
- Matrices denses limitées à 5 millions de couples actifs pour maîtriser la mémoire.
- Pas de calcul d'itinéraires intégré ; l'import d'une matrice est prévu.
- Testé avec QGIS 3.40.6 Linux et le moteur Python/NumPy, y compris les données
  originales et les exports temporaires. Pas de test sur Windows ou macOS.
- Le code R n'a pas été exécuté dans le cadre de cette livraison (R absent) :
  la comparaison a porté sur la lecture de son code, les valeurs des données
  sérialisées et une implémentation de référence scalaire indépendante.
- Le menu, le bouton d’exemple, les rendus, les légendes, le chargement de la table temporaire et les groupes successifs ont été testés avec les widgets QGIS dans une application Qt hors écran ;
  l'intégration complète dans une session de bureau réelle reste à vérifier.

## Sources et crédit

- Hugo Perilleux, Pierre Marissal, **gravitr 0.9**, IGEAT-ULB,
  [dépôt](https://github.com/ULB-IGEAT/gravitr), commit
  [6ec9bfc0d884ce139594f6807d17c1ea66e30479](https://github.com/ULB-IGEAT/gravitr/tree/6ec9bfc0d884ce139594f6807d17c1ea66e30479),
  daté du 24 juin 2026.
- Moteur : `R/gravity.R`, `R/distance_matrix.R`.
- Exemples : `data/*.rda`, `data-raw/prepare_data.R`.
- Logos : `man/figures/logo_ulb_igeat.png`, `man/figures/logo_old.png`,
  repris sans modification.
- Licence indiquée dans DESCRIPTION du dépôt R : CC BY-NC 4.0. Voir NOTICE.

## Développement

Le code est intégralement inclus dans l'archive. Les tests du moteur sont
exécutables par `python -m unittest igeat_ulb.tests.test_engine` depuis le
répertoire parent avec NumPy installé. Pour les tests de l'intégration QGIS
sur Debian/Linux (chemins à adapter) :
`QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m igeat_ulb.tests.test_qgis`.
Le test `QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m igeat_ulb.tests.test_gui` vérifie le menu et le bouton dans un dialogue natif QGIS.
Le script `tools/build_examples.py` reproduit le GeoPackage à partir du dépôt
R avec rdata et GDAL ; ces dépendances ne sont pas nécessaires à l'utilisation
du plugin.
