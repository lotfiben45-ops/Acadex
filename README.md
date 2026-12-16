# Acadex

MVP de campus géospatial : recherche de salles et services, événements, et signalement de problèmes techniques. PostgreSQL avec PostGIS fournit le schéma spatial; SQLite reste disponible pour les tests locaux de l’API existante.

Le bouton lune/soleil dans l’en-tête permet de basculer entre le mode clair et le mode sombre. Le choix est mémorisé sur l’appareil.

Après connexion, l’accueil affiche les modules GEO et une rubrique « Clubs » après GEO-PLANNING. Sélectionner une image ouvre le menu de la rubrique. GEO-SEAT ouvre les disponibilités de démonstration. Chaque salle propose un bouton « Réserver » pour envoyer une demande à l’administration avec une date, un horaire et un motif; un compte utilisateur standard est requis. GEO-NAV affiche l’imagerie satellite Esri centrée sur l’ENSGTS; les points des salles, toilettes et bureaux proviennent du DWG et sont stockés en base. La recherche d’une adresse déplace la carte via le service de géocodage Esri. Le bouton « Me localiser en temps réel » demande l’autorisation du navigateur et suit la position tant qu’il reste actif. « Tracer l’itinéraire à pied » exige une salle cartographiée sélectionnée. Le trajet extérieur mène à l’entrée du campus près de R138; à l’intérieur du campus, GEO-NAV suit le calque `Calque1` exporté depuis `Topo/halckathon2026new.dwg` dans `Topo/halckathon2026new-route-source.dxf`. Les entités `LINE` sont converties en segments et les intersections sont ajoutées au réseau avant le calcul local du plus court chemin jusqu’à l’entrée uba19 (Bloc A) ou R127 (Bloc B), puis jusqu’à la salle. Le repère GPS actualise le guidage intérieur localement; seule la position arrondie à environ 100 m utilisée pour le trajet extérieur vers R138 est transmise automatiquement à OpenStreetMap Routing après environ 75 m de déplacement et au maximum toutes les 15 secondes. Le dernier segment entre l’entrée du bâtiment et la salle reste indicatif. « Arrêter le guidage » interrompt le partage et le suivi associé. GEO-QUEUE et GEO-FLOW indiquent les sources de données encore à intégrer.

GEO-PLANNING permet à chaque utilisateur de choisir son cycle ou sa formation et de saisir ses cours hebdomadaires (jour, horaires et salle). Les salles sont issues des points cartographiés du campus; « Voir sur la carte » ouvre le repère précis, avec bâtiment et étage. Son planning est enregistré dans son compte. Les activités à venir des clubs et les événements scientifiques peuvent être ajoutés à un créneau libre; le chevauchement avec un cours ou une autre activité est refusé.

La rubrique « Emplois du temps » se trouve après SCI-TECH et avant « À propos de l’ENSGTS ». Elle permet de choisir un cycle ou une formation, puis d’alterner entre les horaires de cours et d’examens. Les 12 cycles sont initialisés dans la table `study_cycles`. Un administrateur connecté peut associer à chaque cycle un PDF déjà présent dans le dossier du type choisi. Les PDF de cours sont sélectionnés depuis `Emploi du temp/Emploi du temps des cours` et ceux des examens depuis `Emploi du temp/Emploi du temps des examens`; le fichier n’est pas déplacé. Seuls les fichiers `.pdf` dont le contenu porte une signature PDF valide sont proposés. La base conserve le nom du fichier, puis la rubrique affiche un bouton pour ouvrir le PDF associé. Pour ajouter de nouveaux documents, placez les PDF dans le dossier correspondant avant de les associer dans l’application. Les images existantes ne sont pas converties et ne sont pas sélectionnables.

Dans « Organiser sa journée », la section **Mes cours hebdomadaires** affiche automatiquement l’emploi du temps officiel du cycle choisi. L’administrateur peut ajouter, modifier ou supprimer ses lignes pour ce cycle. L’étudiant consulte cette grille en lecture seule et peut l’ajouter à son planning personnel; ses propres cours restent séparés dans **Mon planning personnel**.

La même rubrique propose aussi une version numérique enregistrée dans `cycle_schedule_entries`. Après avoir choisi un cycle et le type cours ou examens, l’administrateur peut ajouter, modifier, supprimer et enregistrer les lignes de la grille. Les étudiants consultent cette grille et peuvent, pour les cours, l’ajouter à « Organiser sa journée » en un clic. Les doublons sont évités et l’import est refusé sans modification si un cours ou une activité personnelle chevauche un créneau officiel.

L’administrateur peut aussi choisir un PDF puis cliquer sur **Analyser le PDF avec l’IA**. Le serveur extrait le texte avec PyMuPDF, rend les premières pages pour les PDF scannés, puis transmet les données à l’API Gemini. Le modèle doit retourner une grille structurée; les lignes sont validées, les doublons supprimés et l’emploi du temps remplace la grille numérique du cycle sélectionné. Pour les emplois du temps concernés, l’IA traite dimanche à jeudi comme jours actifs et ne crée aucune ligne pour vendredi et samedi. Gemini est le fournisseur par défaut (`CAMPUS_AI_PROVIDER=gemini`); définissez `CAMPUS_GEMINI_API_KEY` et éventuellement `CAMPUS_GEMINI_MODEL` (par défaut `gemini-3.1-flash-lite`). Les clés API restent dans l’environnement et ne sont jamais ajoutées au dépôt. Une erreur Gemini n’entraîne pas de basculement automatique vers un modèle local.

La rubrique **Ressources pédagogiques**, présentée sous le libellé **Ressources étudiants**, organise les matières par cycle ou filière. L’administrateur peut ajouter une matière manuellement ou importer les matières reconnues dans l’emploi du temps numérique. Il peut aussi déposer directement un PDF officiel pour une matière sélectionnée; ce document est publié immédiatement pour tous les étudiants de la filière. Les étudiants peuvent également envoyer un cours, un résumé ou un sujet au format PDF, JPG, PNG ou WEBP, avec une taille maximale de 10 Mo. Chaque document est classé dans sa liste dédiée — **Cours**, **Résumés** ou **Sujets** — et reste en attente jusqu’à l’approbation d’un administrateur. Après validation, il devient accessible à tous les étudiants qui consultent cette filière et cette matière.

La rubrique **Mon assistant IA** utilise l’API Gemini, sans basculement vers Ollama. Elle permet à un étudiant de choisir un cours approuvé, ou d’importer un PDF ou une image privé pour la session. La langue peut être française, anglaise ou arabe. L’assistant peut traduire le contenu, produire un résumé, créer un schéma de révision ou générer un quiz à choix multiples, ouvert ou mixte. Après le quiz, l’IA corrige les réponses, indique les points faibles et propose un plan de révision. La clé reste côté serveur; les fichiers importés sont envoyés à Gemini pour l’analyse, mais ne sont pas enregistrés dans la base ni conservés après.

Après un quiz faible, **Chercher un étudiant qui maîtrise ce cours** affiche les étudiants ayant indiqué une maîtrise suffisante pour la même matière. Une demande doit être acceptée par son destinataire avant l’ouverture d’une conversation privée. La rubrique **Messagerie d’étude** affiche les demandes reçues, les demandes envoyées, les refus et les conversations acceptées.

Dans une conversation acceptée, les étudiants peuvent partager une position approximative pour proposer un rendez-vous à mi-chemin. La position est arrondie et expire après 30 minutes. Ils choisissent une date, un créneau et le type de salle recherché; le serveur calcule les salles disponibles les plus proches du point milieu à partir des infrastructures, des réservations approuvées, des emplois du temps et des activités personnelles. Depuis le résultat, chaque étudiant peut ouvrir la salle dans **Navigation intelligente**.

La rubrique **Découvrir les clubs** affiche les clubs enregistrés en base avec leur description, leur lieu de réunion, leur horaire et leur contact. Les activités liées à chaque club sont séparées en activités à venir et activités passées; le calendrier met en évidence leurs dates. Dans **Organiser sa journée**, seules les activités dont la date est encore à venir sont proposées à l’ajout. Les dates expirées disparaissent automatiquement de cette liste.

La rubrique **Découvrir les clubs** est restaurée. Elle reste sur un état vide tant qu’un catalogue officiel de clubs n’a pas été enregistré; aucune organisation fictive n’est présentée comme vérifiée. Les salles du module GEO-SEAT sont générées depuis `Topo/campus-infrastructures.json` via la base de données `campus_infrastructure_points`; les anciens noms de démonstration ne sont plus utilisés.

Les colonnes `course_schedule_url` et `exam_schedule_url` restent disponibles pour les documents accessibles par lien. Ces liens peuvent être renseignés dans PostgreSQL avec pgAdmin ou dans SQLite avec un outil adapté. Exemple pour le cycle ingénieur de 3e année :

```sql
UPDATE study_cycles
SET course_schedule_url = 'https://example.org/ingenieur-3-cours.pdf',
    exam_schedule_url = 'https://example.org/ingenieur-3-examens.pdf'
WHERE cycle_code = 'ingenieur-3';
```

Remplacez les deux adresses par les vrais liens HTTP ou HTTPS. La page lit les valeurs en base à son ouverture et affiche un bouton pour le PDF local associé ou, à défaut, le lien externe; si les deux sont absents, elle indique qu’aucun document n’est associé. Les autres codes sont `ingenieur-4-geodesie`, `ingenieur-4-geomatique`, `ingenieur-4-teledetection`, `ingenieur-5-geodesie`, `ingenieur-5-geomatique`, `ingenieur-5-teledetection`, `topographie-1`, `topographie-2`, `topographie-3`, `cartographie-1` et `cartographie-2`.

La dernière rubrique « À propos de l’ENSGTS » présente l’école avec une galerie que l’on peut parcourir. Les images sont chargées depuis le dossier `ENSGTS` (JPEG, PNG, GIF et WebP valides) et triées par nom; ajoutez une image à ce dossier pour qu’elle apparaisse dans la galerie. La page présente aussi les domaines de la géodésie/topographie, de la géomatique/cartographie, de la télédétection et des techniques spatiales, ainsi que les parcours disponibles dans la rubrique des emplois du temps. Elle précise que les programmes et conditions d’admission officiels doivent être vérifiés auprès de l’école.

GEO-NAV affiche également les points du fichier local `Topo/12112026mat-4.kml` après connexion. Les coordonnées déjà en longitude/latitude WGS 84 sont conservées; les coordonnées Easting/Northing sont converties localement depuis WGS 84 / UTM zone 30N (EPSG:32630). R138, R013, R51, R107, R076, uba19, R127, RH2, Dr2 et bloc10 gardent leurs repères en forme de goutte. ParkAdm1 et station libre indiquent le parking; R4 le restaurant; uba46 la bibliothèque; directeurG la direction; R09 le site universitaire; bloc2 et bloc5 des pictogrammes masculin et féminin; bloc3 la salle de sport; stade1 et jardinC4 un stade; et magasin6 le matériel topographique. Les autres points restent discrets. Les points peuvent être sélectionnés pour lire leurs noms, et ceux situés au même endroit partagent un repère. R138 sert de repère à l’entrée du campus; uba19 et R127 marquent les entrées des Blocs A et B pour le guidage vers les salles. L’accès aux données topographiques est réservé aux comptes connectés.

Les utilisateurs standards peuvent ouvrir « Mon profil » depuis l’en-tête pour consulter leur nom et leur e-mail. Le bouton « Modifier les informations du profil » ouvre le formulaire; « Retour au profil » annule les changements non enregistrés. Le mot de passe actuel est vérifié lors d’un changement d’e-mail ou de mot de passe; changer le mot de passe déconnecte les autres sessions du compte.

Dans le tableau de bord administrateur, la section « Créer un compte utilisateur » permet à un administrateur approuvé de créer un compte utilisateur standard. Le nom complet, l’e-mail universitaire et un mot de passe de 12 à 128 caractères sont requis. Une adresse e-mail déjà utilisée est refusée. Les utilisateurs standards ne peuvent pas créer eux-mêmes un compte depuis la fenêtre de connexion.

Les comptes administrateur approuvés voient une rubrique « Tableau de bord » avant GEO-SEAT dans « Choisissez votre rubrique ». Cette rubrique ouvre la gestion des utilisateurs, des signalements, des réservations et des demandes administrateur; elle ne s’ouvre pas automatiquement après la connexion.

Dans ce tableau de bord, un signalement peut être marqué comme résolu. Il disparaît alors de l’application, mais reste enregistré dans la base avec le statut « resolved ». Une demande de réservation peut être confirmée ou refusée, et sa décision reste visible. Une demande de compte administrateur peut être acceptée ou refusée; les refus restent enregistrés dans la base et la demande disparaît de la liste des demandes en attente.

L’interface est disponible en français, anglais et arabe. Les disponibilités GEO-SEAT, les affectations de salles, les plans, les clubs et les événements sont des exemples de démonstration : remplacez-les par les données officielles, horaires confirmés et lieux validés avant toute présentation comme information réelle.

Les administrateurs peuvent renseigner le nom et l’e-mail de l’organisateur en modifiant un événement. Ces coordonnées sont affichées dans sa fiche, et l’e-mail est cliquable. Les anciennes fiches restent sans coordonnées jusqu’à leur saisie.

## Lancer le site avec SQLite (tests et démonstration locale)

Ouvrir PowerShell dans le dossier du projet et créer le premier administrateur :

```powershell
python server.py create-admin
```

Saisir son nom, son adresse e-mail et un mot de passe d’au moins 12 caractères lorsque le terminal le demande. Le mot de passe n’est pas affiché. Cette commande ne peut créer qu’un administrateur initial.

Lancer ensuite le site :

```powershell
python server.py
```

Ouvrir <http://127.0.0.1:8000>. Utiliser cette adresse plutôt que d’ouvrir directement `index.html` : l’interface et l’API sont servies par le même serveur.

Sous Windows, double-cliquer sur [`lancer_geocampus.bat`](lancer_geocampus.bat) démarre le serveur s’il n’est pas déjà disponible, puis ouvre l’application dans Firefox. Si Firefox n’est pas détecté, le navigateur par défaut est utilisé. Python doit être accessible dans `PATH`.

Les demandes créées avec **Demander un compte administrateur** restent en attente. Un admin connecté peut les approuver depuis **Connexion administrateur**. Les nouveaux signalements sont visibles dans le même tableau de bord; ils ne sont jamais renvoyés aux visiteurs publics.

Les utilisateurs standards disposent d’une connexion séparée via **Connexion utilisateur**. Elle ne donne aucun accès au tableau de bord ni aux signalements privés réservés aux administrateurs.

## PostgreSQL + PostGIS (Windows, développement local)

Installer Docker Desktop et les dépendances Python :

```powershell
python -m pip install -r requirements.txt
```

Définir un mot de passe de développement, démarrer PostgreSQL/PostGIS, puis configurer l’application :

```powershell
$env:POSTGRES_PASSWORD = Read-Host "Mot de passe PostgreSQL"
docker compose up -d db
$dbPassword = [uri]::EscapeDataString($env:POSTGRES_PASSWORD)
$env:DATABASE_URL = "postgresql://campus_app:$dbPassword@127.0.0.1:5433/campus"
python server.py create-admin
python server.py
```

Au premier démarrage, l’application crée les tables et active PostGIS. Le schéma est dans [`database/schema.sql`](database/schema.sql). Il comprend les comptes et administrateurs, les bâtiments, niveaux, salles, équipements, campagnes et points de levé. Les points sont stockés en `PointZ` (X, Y et altitude); les géométries utilisent leur SRID. Choisissez le bon système de coordonnées de votre levé et gardez un SRID cohérent pour un même projet. La base PostgreSQL créée est vide; les données déjà présentes dans SQLite ne sont pas transférées automatiquement.

La table `campus_infrastructure_points` stocke les 47 repères GEO-NAV en géométrie PostGIS `Point` (EPSG:32630, WGS 84 / UTM zone 30N), avec les colonnes UTM `easting` et `northing` consultables directement. Au premier démarrage, elle est initialisée depuis `Topo/campus-infrastructures.json`; les lignes déjà présentes ne sont pas écrasées. Le champ `place_type` distingue les salles (`room`), les salles de TP (`practical_room`), les toilettes (`toilet`) et le bureau d’administration (`administrative_office`). Les codes WC et AM sont conservés dans `code`; B12 et B24 ont le type `practical_room`. L’API GEO-NAV lit ensuite les coordonnées de cette table.

Exemple pour consulter les repères et leurs coordonnées UTM dans pgAdmin :

```sql
SELECT code, name, place_type, purpose, building, floor, easting, northing
FROM campus_infrastructure_points
ORDER BY building, floor, code;
```

La configuration Docker ci-dessus est destinée au développement local. Pour la production, utilisez un service PostgreSQL géré avec PostGIS, sauvegardes et accès réseau privé; configurez `DATABASE_URL` comme variable secrète de l’environnement. Le pool PostgreSQL est limité par processus et peut être réglé avec `CAMPUS_DB_POOL_MIN_SIZE` et `CAMPUS_DB_POOL_MAX_SIZE`.

Sans `DATABASE_URL`, le serveur continue d’utiliser SQLite dans `data/campus.sqlite3`. Pour définir un autre emplacement SQLite, définissez `CAMPUS_DB_PATH`.

L’adresse d’écoute et le port peuvent être changés avec `CAMPUS_HOST` et `CAMPUS_PORT`, ou avec `--host` et `--port`.

Le serveur HTTP Python standard du projet reste conçu pour une démonstration locale, pas pour 10 000 connexions simultanées en production. PostgreSQL/PostGIS ne suffit pas à lui seul pour atteindre cette charge : il faudra déployer une API et un serveur web adaptés, dimensionner le pool, puis valider l’ensemble par des tests de charge.

## Déploiement sur Vercel + Supabase

Vercel exécute `server.py` comme une fonction Python via le `handler` exporté par le module; `pyproject.toml` sélectionne explicitement `server:handler`. Le handler initialise le schéma à la première requête, puis utilise PostgreSQL et le bucket Supabase. Il refuse le stockage local éphémère sur Vercel.

1. Dans Supabase, activez **PostGIS** sous **Database > Extensions** et créez le bucket privé `academic-resources`.
2. Dans Vercel, importez le dépôt GitHub. Gardez le répertoire racine du dépôt comme **Root Directory**, et le runtime Python par défaut. Le dépôt doit inclure `server.py`, `pyproject.toml`, `requirements.txt`, `database/schema.sql`, `index.html`, les dossiers `Galery`, `ENSGTS`, `Topo` et `Emploi du temp`.
3. Configurez ces variables dans **Project Settings > Environment Variables** pour l’environnement **Production** :
   - `DATABASE_URL` : chaîne PostgreSQL Supabase **Session pooler** (remplacez le placeholder de mot de passe dans le tableau de bord, sans partager la chaîne).
   - `CAMPUS_RESOURCE_STORAGE` : `supabase`.
   - `CAMPUS_SUPABASE_URL` : URL du projet Supabase.
   - `CAMPUS_SUPABASE_SERVICE_ROLE_KEY` : clé secrète service-role Supabase, jamais la clé publique/anon.
   - `CAMPUS_SUPABASE_BUCKET` : `academic-resources`.
   - `CAMPUS_COOKIE_SECURE` : `1`.
   - `CAMPUS_AI_PROVIDER` : `gemini`.
   - `CAMPUS_GEMINI_API_KEY` : clé Gemini.
   - `CAMPUS_GEMINI_MODEL` : `gemini-3.1-flash-lite`.
   - `CAMPUS_DB_POOL_MIN_SIZE` : `0`, et `CAMPUS_DB_POOL_MAX_SIZE` : `3`, pour limiter les connexions par instance serverless.
4. Redéployez après l’ajout des variables. Le premier accès initialise les tables dans PostgreSQL. Les erreurs d’initialisation sont visibles dans **Deployments > Functions > Logs**.
5. Après le premier déploiement réussi, créez l’administrateur initial depuis un terminal de confiance configuré avec le même `DATABASE_URL`, via `python server.py create-admin`. Le mot de passe est saisi masqué; ne le mettez pas dans le dépôt ou le chat.

La base de production est neuve : les comptes, horaires numériques et fichiers de la base SQLite locale ne sont pas transférés. `.gitignore` exclut `data/`, `.env` et `.vercel/`; vérifiez aussi qu’ils ne sont pas déjà suivis dans GitHub. Les PDF de cours et d’examens du dossier `Emploi du temp/` doivent rester dans le dépôt. Les plans gratuits ont des quotas et limites susceptibles d’évoluer; vérifiez les [limites des fonctions Vercel](https://vercel.com/docs/functions/limitations) et les [conditions Supabase](https://supabase.com/docs) avant d’y stocker des données importantes.

## Démarrage automatique sur Windows

Le script [`start_geocampus.ps1`](start_geocampus.ps1) attend que PostgreSQL soit prêt, puis démarre l’application sur `127.0.0.1:8001`. Il lit `DATABASE_URL` depuis les variables d’environnement de l’utilisateur Windows et écrit les journaux dans `%LOCALAPPDATA%\GeoCampus\`.

Pour un accès privé par Tailscale Serve, le script active les cookies sécurisés et autorise le nom d’hôte Tailscale configuré. Le conteneur PostgreSQL conserve ses données dans le volume Docker; ne publiez pas son port `5433`.

## Tests

```powershell
python -m unittest
```
#   A c a d e x  
 #   A c a d e x  
 # acadex
#   a c a d e x  
 #   a c a d e x  
 #   a c a d e x  
 