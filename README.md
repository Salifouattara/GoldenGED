# GoldenGED

Application de gestion documentaire et d’archivage pour Golden Consulting SARL, Abidjan. Projet de KOUDOU Jean-David Emmanuel. Python 3.11+, Django 5.2, SQLite en développement et PostgreSQL configurable pour la production.

## Démarrage local sous Windows

Depuis la racine du dépôt, dans PowerShell :

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py seed_ged
.\.venv\Scripts\python manage.py runserver
```

Ouvrir [GoldenGED en local](http://127.0.0.1:8000/). Le peuplement de démonstration peut être relancé. Il conserve les documents existants et les mots de passe modifiés.

| Compte de démonstration | Mot de passe | Fonction |
|---|---|---|
| admin | Admin@2026 | Administration |
| archiviste | Arch@2026 | Gestion documentaire |
| consultant1 | Consult@2026 | Audit |
| comptable1 | Compta@2026 | Comptabilité |

## Parcours documentaire

Importer un PDF ou une image (JPEG, PNG, WebP) depuis l’explorateur. Le cabinet peut classer les documents par service et dossier, ajouter des révisions, filtrer les résultats, partager avec un collaborateur ou un service, ou générer un lien externe temporaire. Le bouton de vérification relit chaque version depuis le stockage privé. Le scellage contrôle les empreintes avant le verrouillage. Les dates de conservation sont des échéances de gestion. Leur dépassement ne supprime aucun fichier.

Les destinataires disposant du droit de lecture peuvent prévisualiser le contenu. Comme tout affichage dans un navigateur, cette prévisualisation transmet des données au poste du lecteur. Le droit de téléchargement régit le point d’accès de téléchargement explicite.

## Exploitation

Créer une base vierge pour la production. Définir `GED_ENV=production`, une `GED_SECRET_KEY` aléatoire persistante, `GED_HOSTS` (noms d’hôtes séparés par des virgules), `GED_STORAGE` (répertoire privé persistant) ainsi que `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGHOST`, `PGPORT`. Le serveur PostgreSQL détermine les paramètres TLS du déploiement, complétés au besoin par `PGSSLMODE`.

Exécuter `python manage.py migrate`, `python manage.py createsuperuser`, `python manage.py collectstatic --noinput` puis `python manage.py check --deploy` avec les paramètres de production. Le superutilisateur peut administrer les comptes. Initialiser les services et catégories de la structure avec `python manage.py init_referentiel`. Servir `config.wsgi:application` derrière un frontal HTTPS (par exemple `waitress-serve --url-scheme=https --listen=127.0.0.1:8080 config.wsgi:application`). Configurer le frontal pour transmettre de manière fiable le protocole HTTPS à WSGI et servir uniquement `staticfiles/` sous `/static/`. Ne jamais exposer `private_media/`. La limite par fichier est de 25 Mio. Configurer également la taille des requêtes et la limitation des tentatives de connexion au frontal.

Sauvegarder ensemble la base et les fichiers privés sur un stockage distinct et tester leur restauration. Les empreintes SHA-256 vérifient l’intégrité par rapport à la base. Pour un archivage réglementaire, la politique de conservation, les habilitations de l’administrateur de base, l’horodatage et le stockage immuable doivent être validés par le cabinet.

## Vérifications

```powershell
.\.venv\Scripts\python manage.py check
.\.venv\Scripts\python manage.py test ged
```

Les données locales, fichiers importés, secrets et environnements Python sont exclus de Git.
