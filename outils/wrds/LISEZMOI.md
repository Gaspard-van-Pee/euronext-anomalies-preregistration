# Extraction de la couverture analyste I/B/E/S (WRDS)

Script : `extraction_couverture_ibes.py`, version 1.3 du 16 décembre 2026.

## Ce que fait le script

Il se connecte à WRDS avec votre compte, lit dans le fichier detail d'I/B/E/S International les estimations de BPA à un an (FY1) des sociétés belges, françaises, néerlandaises, portugaises et luxembourgeoises, et calcule, pour chaque société et chaque mois de juin 2008 à décembre 2025, le nombre de courtiers distincts qui la suivent. Il n'enregistre que ces comptages et les identifiants des sociétés. Aucune estimation, aucun code de courtier ni d'analyste n'est écrit sur votre disque. Si le contenu de la base ne correspond pas à ce qui est attendu, le script s'arrête avant toute extraction et écrit un court diagnostic.

## Installation, une seule fois

Python 3.8 ou plus récent, puis, dans un terminal :

```
pip install wrds pandas numpy
```

Vérification, sans connexion à WRDS :

```
python extraction_couverture_ibes.py --test
```

Le message « Test réussi » doit s'afficher.

## Lancement

```
python extraction_couverture_ibes.py
```

Saisissez votre identifiant et votre mot de passe WRDS, puis validez la connexion sur votre téléphone. Si la bibliothèque propose de créer un fichier `.pgpass`, vous pouvez répondre non. L'extraction peut durer de quelques minutes à une demi-heure ; l'avancement s'affiche lot par lot.

## Fichiers à renvoyer

Le dossier `sortie_ibes` contient trois fichiers :

- `couverture_par_societe_mois.csv` : comptages par société et par mois ;
- `societes.csv` : identifiants I/B/E/S des sociétés retenues (ticker, cusip ou sedol, nom) ;
- `journal_extraction.txt` : déroulement, contrôles et empreintes des fichiers.

En cas d'arrêt, seul `diagnostic_ibes.txt` est produit : il suffit de le renvoyer.
