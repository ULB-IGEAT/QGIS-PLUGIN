# IGEAT-ULB 1.0

Première version du modèle gravitaire d’accessibilité pour QGIS 3.40 à 3.99.
Le calcul s’effectue localement en Python avec NumPy, sans installation de R.

- Sélection des couches ponctuelles d’offre et de demande et de leurs champs de pondération.
- Chargement des données d’exemple de GravitR sur les crèches bruxelloises.
- Calcul par ajustements de Furness avec distances euclidiennes ou matrice externe.
- Création d’un groupe de résultats par analyse. L’offre apparaît au-dessus de la demande en cercles rouges proportionnels de 5 mm de diamètre maximum.
- Cercles de demande proportionnels, avec une légende Viridis inversée allant du jaune pour les courtes distances moyennes au mauve pour les longues.
- Création de la table des flux uniquement sur demande.

Pour installer l’extension, sélectionner `igeat-ulb-1.0.zip` dans le gestionnaire d’extensions de QGIS, sous « Installer depuis un ZIP ».

Tests effectués sous Linux avec QGIS 3.40.6 en mode hors écran. Windows et macOS restent à vérifier.
