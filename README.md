# Projet de BDD spécialisée

## Jeu de données

Nous utilisons des jeux de données de l'île-de-France Mobilités (IDFM) pour ce projet. Voici les deux API principales que nous exploitons :
- [API des Arrêts et lignes associées](https://data.iledefrance-mobilites.fr/api/explore/v2.1/catalog/datasets/arrets-lignes/exports/csv?lang=fr&timezone=Europe%2FBerlin&use_labels=true&delimiter=%3B) : Cette API fournit des informations détaillées sur les arrêts de transport en commun et les lignes associées en Île-de-France.
- [API des Tracés des lignes de transport en commun d'Île-de-France](https://data.iledefrance-mobilites.fr/api/explore/v2.1/catalog/datasets/traces-des-lignes-de-transport-en-commun-idfm/exports/csv?lang=fr&timezone=Europe%2FBerlin&use_labels=true&delimiter=%3B) : Cette API offre des données sur les tracés des différentes lignes de transport en commun dans la région Île-de-France.

## Transformation des données

Les données brutes obtenues à partir des API sont au format CSV et nécessitent une transformation avant d'être intégrées dans notre base de données. Nous utilisons des scripts Python pour nettoyer, normaliser et structurer les données selon les besoins de notre modèle de données.

Pour exécuter le script de transformation, assurez-vous d'avoir installé les dépendances nécessaires listées dans le fichier `requirements.txt`. Vous pouvez installer ces dépendances en utilisant la commande suivante :

(PS : Il est recommandé d'utiliser un environnement virtuel Python pour gérer les dépendances.)

```bash
pip install -r requirements.txt
```

Une fois les dépendances installées, vous pouvez exécuter le script de transformation avec la commande suivante :

```bash
python transform_data.py
```

Après l'exécution du script, les CSV seront générés dans le répertoire `neo4j_csv/`, prêts à être importés dans Neo4j.

## Importation dans Neo4j

Déplacez les fichiers CSV générés dans le répertoire `neo4j_csv/` dans le dossier de votre instance Neo4j, à l'intérieur du répertoire `import/`. Ensuite, utilisez les commandes Cypher du fichier `neo4j_import.cypher` pour importer les données dans votre base de données Neo4j.