# PIOLET · architecture et exploitation

[Retour au README](../README.md) · [Schéma vectoriel](architecture.svg) · [Infrastructure](../infra/main.tf) · [Tests Terraform](../infra/tests/architecture.tftest.hcl)

![Architecture PIOLET](architecture.svg)

## Deux modes indépendants

Les devis et le stock résident dans piolet/orders.db. Le webhook local est sur 8788. La démonstration locale traite les événements de façon synchrone. L’installation en mode éditable conserve le dossier `piolet/` du dépôt. Une installation depuis une roue utilise le sous-dossier `piolet/` du répertoire de lancement s’il existe, sinon ce répertoire. `PIOLET_DATA_DIR` peut désigner un autre dossier existant. Son Dockerfile sert à vérifier le webhook. Sans volume, les données du conteneur sont éphémères.

La variante Google Cloud possède sa propre image, sa base PostgreSQL 16, sa file et ses identités. Elle utilise une seule ligne WhatsApp. Les flèches décrivent le fonctionnement prévu après provisionnement. Aucun des tests de recette n’a transféré de données locales vers GCP.

### Cycle de commande

Les deux modes utilisent le même [traitement conversationnel](../src/piolet/application/turns.py) et les mêmes [règles de devis](../src/piolet/domain/quotations.py). Les adaptateurs SQL conservent leurs transactions propres à SQLite et PostgreSQL. Les règles de remplacement et les décisions produit en suspens sont décrites dans le [registre métier](business-rules.md).

1. Le worker interprète le texte ou récupère le média et le transcrit avec Whisper. L’interprétation structurée complète les règles déterministes. Le modèle ne dispose d’aucun droit d’écriture SQL.
2. Une demande incomplète conserve le brouillon et demande le format ou la quantité. Une nouvelle proposition rend caduque la version précédente. Les montants sont conservés en centimes.
3. La confirmation contrôle le client, le numéro de devis et l’état courant. La transaction PostgreSQL réserve le stock par mise à jour conditionnelle et enregistre la vente. La clé de vente associe conversation et version.
4. Si Meta devient indisponible après validation, vérifier le statut de la réponse avant de contacter le client. Une réponse incertaine ne justifie ni seconde réservation ni annulation automatique.

**Recette.** Demander sept mètres carrés standard puis cinq hydrofuges grand format. Vérifier 27,60 € puis 74,00 €. La première version est refusée. Deux confirmations de la seconde ne produisent qu’une vente et le stock HYD passe de 12 à 7 sur une base de test neuve. Les tests de transcription utilisent des doublures.

## Chaîne de traitement cloud

| Composant | Fonction et périmètre |
|---|---|
| [Webhook](../src/cloud/api.py) | Le relais HTTPS externe doit conserver le corps signé et les en-têtes Meta. Le GET vérifie le challenge. Le POST vérifie la signature HMAC et la ligne, puis acquitte après l’enregistrement durable. |
| [PostgreSQL](../src/cloud/orders.sql) | Une contrainte unique protège chaque événement. La table outbox conserve la référence de conversation et le travail en attente. Les rôles SQL sont séparés dans [grants.sql](../src/cloud/grants.sql). |
| [Publication](../src/cloud/pipeline.py) | Chaque minute, Cloud Scheduler appelle le service privé par OIDC. Le service sélectionne jusqu’à douze tâches, en tête de conversation, avec verrouillage des lignes. Le délai peut dépasser une minute. |
| [Cloud Tasks](../src/cloud/transport.py) | La tâche contient uniquement un UUID. Le nom inclut la tentative de publication. Une réponse 409 à une publication répétée est tolérée. Le compte appelant est limité à l’invocation du worker. |
| Worker orders | Le verrou de session protège le traitement des événements concurrents. Le corps est effacé à la fin. Un envoi déjà engagé n’est jamais répété automatiquement après une perte de réponse. |



## Recette reproductible sans déploiement

Exécuter depuis la racine du dépôt avec un environnement virtuel Python 3.13, pip 25.1 ou plus récent, Git, Docker, Terraform 1.13.5 et les exécutables PostgreSQL 16. Le test PostgreSQL initialise un cluster temporaire sur la boucle locale avec un mot de passe aléatoire. Lancer le script avec un compte non privilégié.

```bash
python -m pip install --group quality --group audit ".[cloud]"
python -m pip check
python -m ruff format --check src tests scripts tools
python -m ruff check src tests scripts tools --output-format concise
python -m ruff check src --select C901,PLR0912,PLR0915 --exit-zero --output-format concise
python -m mypy
python -m coverage run -m unittest discover -s tests -t . -q
python -m coverage xml --fail-under=0
python -m coverage report -m
python scripts/check_postgres.py "$(pg_config --bindir)"
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false -lockfile=readonly -input=false
terraform -chdir=infra validate
terraform -chdir=infra test
docker build -f docker/local.Dockerfile -t piolet-local:check .
docker run --rm -i --network none piolet-local:check python - local < scripts/smoke.py
docker build -f docker/cloud.Dockerfile -t piolet-cloud:check .
docker run --rm -i --network none piolet-cloud:check python - cloud < scripts/smoke.py
(
  set -e
  manifest="$(mktemp)"
  trap 'rm -f "$manifest"' EXIT
  status=0
  for variant in local cloud; do
    docker run --rm --network none "piolet-$variant:check" \
      python -m pip --disable-pip-version-check --no-cache-dir list --format=freeze --exclude piolet > "$manifest"
    python -m pip_audit --strict --no-deps --disable-pip -r "$manifest" || status=1
  done
  exit "$status"
)
docker run --rm --network none --mount "type=bind,source=$PWD,target=/repo,readonly" \
  -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo \
  ghcr.io/gitleaks/gitleaks@sha256:691af3c7c5a48b16f187ce3446d5f194838f91238f27270ed36eef6359a574d9 \
  git --no-banner --redact=100 --ignore-gitleaks-allow --verbose --log-opts=HEAD /repo
```

Sur Windows, utiliser Bash ou adapter la redirection Docker à PowerShell avec `Get-Content -Raw scripts/smoke.py | docker run --rm -i --network none piolet-local:check python - local` et adapter le nom et le dernier argument pour cloud. Fournir le chemin du dossier bin de PostgreSQL au script si pg_config est absent. Les installations et constructions peuvent télécharger des dépendances. `pip-audit` interroge le registre public d’avis pour les versions Python installées dans chaque image. L’initialisation Terraform peut utiliser un miroir local avec `-plugin-dir`. Les cinq scénarios Terraform simulent le fournisseur et exécutent des plans.

La couverture des lignes et des branches des paquets `piolet` et `cloud` doit atteindre 81 %. La suite hors ligne couvre les tests unitaires, SQLite, les contrats d’adaptateurs et les parcours HTTP simulés. Le cluster PostgreSQL jetable vérifie séparément le script de création du schéma, les rôles et les contrats de stockage. `coverage report` applique le seuil et GitHub Actions conserve le rapport XML. Gitleaks inspecte l’historique de `HEAD`. Pour les changements indexés localement, remplacer `--log-opts=HEAD` par `--pre-commit --staged`.

Les [tests d’architecture](../tests/unit/test_architecture.py) contrôlent le sens des imports et les cycles statiques des modules de production. Les imports dynamiques et les dépendances d’exécution se vérifient en revue. Pour tout changement de comportement commun aux deux modes, suivre les appels de [l’entrée locale](../src/piolet/service.py) et du [worker cloud](../src/cloud/pipeline.py) vers [le traitement partagé](../src/piolet/application/turns.py) et ses tests de contrat. Placer les règles de commande, devis et confirmation dans le domaine et les cas d’usage partagés. Examiner en revue les fonctions signalées par Ruff pour leur complexité cyclomatique, leur nombre de branches ou d’instructions.

**Démonstration WhatsApp.** Lors du test autonome, une note vocale demandant 7 m² de plaques standard a produit un devis de 27,60 € pour trois plaques, sans modification du stock. Le remplacement et la confirmation avaient été testés sur WhatsApp avant la séparation des dépôts et rejoués hors ligne sur la version autonome. Pour les reproduire avec cette application autonome, suivre la [configuration WhatsApp](../README.md#connecter-whatsapp). La CI utilise des échanges simulés.

**Limites de la validation.** Le workflow de déploiement n’a pas été lancé. Les autorisations IAM effectives, les quotas et les échanges entre services sur GCP restent à vérifier.

## Préparation distante proposée

1. Isoler le projet et l’état GCS. Activer les API nécessaires pour IAM, Secret Manager, Cloud Run, Cloud SQL, Cloud Tasks, Scheduler, Artifact Registry, Logging, Monitoring et Storage. Fournir le relais HTTPS authentifié et les canaux Monitoring. Aucun accès anonyme n’est accordé par les fichiers du dépôt.
2. Examiner [les variables](../infra/variables.tf) et [les valeurs factices](../infra/terraform.tfvars.example). Même sans runtime, une application réelle du plan créerait notamment une instance Cloud SQL facturable, un dépôt, une file et les conteneurs de secrets. La préparation initiale et les migrations restent des étapes d’exploitation séparées.
3. Sur la base vide orders, fournir temporairement ORDERS_DSN au propriétaire de schéma et exécuter `python -m cloud.db orders` via le connecteur SQL. Créer les rôles de connexion inbox_orders, publish_orders, work_orders, puis appliquer [les autorisations SQL](../src/cloud/grants.sql) dans cette seule base. Le script initialise les tables. Il ne migre aucune base SQLite existante.
4. Charger les valeurs des secrets hors Terraform. Les secrets INBOX_DSN, PUBLISH_DSN, WORK_DSN contiennent les paramètres de connexion propres à chaque rôle. Cloud Run impose le socket de connexion et le nom de la base. LINE est l’identifiant du numéro Meta. Renseigner VERIFY_TOKEN, META_APP_SECRET et WHATSAPP_TOKEN séparément, ainsi que GROQ_API_KEY pour la voix. Le [modèle runtime](../infra/runtime.example.json) contient seulement les versions de secrets et les identifiants d’accès.
5. Vérifier le relais, les droits hérités et les identités Cloud Run. Éviter toute journalisation du challenge, des jetons ou des messages. Une ligne de démonstration ne doit avoir qu’un consommateur actif. Réconcilier les données avant tout changement de routage.

## CI/CD et reprise

- [CI](../.github/workflows/ci.yml) sur push vers `main`, pull request, lancement manuel ou appel réutilisable. Les contrôles Python, Terraform et Gitleaks s’exécutent en parallèle. La CI construit chaque image une fois, exécute le smoke test sans réseau et audite les versions installées avant toute exportation demandée par les workflows manuels.
- [Promotion](../.github/workflows/release.yml) uniquement sur demande via workflow_dispatch depuis main avec le SHA complet courant. Une nouvelle CI produit une archive pour la promotion. Configurer des approbateurs obligatoires dans l’environnement GitHub `piolet-production` et limiter la fédération d’identité au dépôt, à la branche et à cet environnement. Le YAML ne configure pas les approbateurs.
- Configurer les variables GitHub suivantes dans l’environnement de livraison. GCP_PROJECT, GCP_REGION, GRAPH_VERSION, TF_STATE_BUCKET, RUNTIME_JSON, WIF_PROVIDER et DEPLOYER. RUNTIME_JSON suit le fichier exemple. Ne pas y mettre les valeurs des secrets. L’état utilise le préfixe `piolet`. La promotion publie l’image testée dans le dépôt piolet, récupère son empreinte, refuse les plans comprenant une suppression et applique le plan enregistré. Cette procédure n’a pas été lancée pendant la recette.
- Après déploiement, vérifier les statuts du webhook et les journaux du worker. Les alertes surveillent les réponses 5xx, les erreurs de traitement ou de remise et les tâches de plus de dix minutes. Surveiller séparément l’absence d’exécution du planificateur. La file tente chaque tâche au maximum cinq fois. Après quinze minutes sans résultat, le service peut republier la référence, dans la limite de trois cycles. Examiner manuellement les tâches restantes.
- Pour revenir en arrière, suspendre les publications, rapprocher les opérations incertaines et vérifier la compatibilité du schéma avant de promouvoir une révision corrective sur main. Ne pas rejouer les envois déjà engagés.
