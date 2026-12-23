# PIOLET · De la note vocale à la commande

Un client peut demander un devis sur WhatsApp, préciser le format par écrit puis valider à la voix. PIOLET conserve le fil de la conversation. **Seule la confirmation du devis actif déclenche la vente et la mise à jour du stock.**

[![CI](https://github.com/iLahrach/Exercice-1-PIOLET/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/iLahrach/Exercice-1-PIOLET/actions/workflows/ci.yml) · [Guide technique](docs/technique.md) · [Infrastructure](infra/main.tf)

## Démarrage avec Docker

[Guide Docker dédié](docker/README.md) · [Fichier Compose](compose.yaml)

Image publique `ghcr.io/ilahrach/exercice-1-piolet:latest`. Le guide couvre le téléchargement sans authentification, le démarrage hors ligne, les volumes persistants et la configuration WhatsApp.

Depuis la racine du dépôt, avec Docker Compose v2.24 ou plus récent, aucune connexion à GitHub n’est nécessaire.

```sh
docker compose pull
docker compose up -d --wait
```

Le webhook écoute sur `http://127.0.0.1:18878/webhook`. Une requête sans jeton renvoie HTTP 403.

## Livrables

| Livrable | Où le consulter |
| --- | --- |
| Assistant WhatsApp | [Traitement des messages](src/piolet/application/turns.py) · [Transcription vocale](src/piolet/infrastructure/voice.py) |
| Catalogue et commandes | [Produits et tarifs](src/piolet/domain/catalog.py) · [Devis, confirmation et stock](src/piolet/orders.py) |
| Tests métier | [Conversations](tests/integration/test_conversation.py) · [Webhook](tests/e2e/test_webhook.py) |
| Configuration WhatsApp | [Modèle de configuration](piolet/.env.example) · [Procédure de connexion](#connecter-whatsapp) |
| Architecture GCP | [Schéma](docs/architecture.svg) · [Guide technique](docs/technique.md) · [Services Python](src/cloud/) |
| Terraform | [Cloud Run et identités](infra/main.tf) · [Projet, région et image](infra/variables.tf) |
| GitHub Actions | [Intégration continue](.github/workflows/ci.yml) · [Déploiement manuel](.github/workflows/release.yml) |

## Validation

**Scénario de référence.** Sur une base neuve, 7 m² de plaques standard donnent 3 plaques à 27,60 € au total. La demande de 5 hydrofuges grand format remplace ce devis par un devis de 74,00 €. Seul le second devis peut être confirmé, une seule fois.

Résultats historiques de la démonstration et de la CI.

| Contrôle | Résultat | Périmètre |
| --- | --- | --- |
| Application | 12 tests réussis | En local et sur GitHub Actions, avec échanges WhatsApp simulés |
| [Intégration PostgreSQL](tests/integration/postgres_integration.py) | 6 tests réussis | Base temporaire, sans instance Cloud SQL |
| [Terraform](infra/tests/architecture.tftest.hcl) | 5 scénarios réussis | Format et configuration vérifiés, plans avec fournisseur Google simulé |
| [Docker](scripts/smoke.py) | 2 images construites et testées | Images locale et cloud, tests sans accès réseau |
| WhatsApp réel | Devis vocal vérifié sur la version autonome | 7 m² de plaques standard ont donné un devis de 27,60 € pour 3 plaques. Le parcours complet avait été testé avant la séparation. |
| Déploiement GCP | Procédure proposée, non exécutée | Aucune ressource créée par la CI |

[Historique de la CI](https://github.com/iLahrach/Exercice-1-PIOLET/actions/workflows/ci.yml) · [Commandes de validation](docs/technique.md#recette-reproductible-sans-déploiement)

La CI démarre sur `push`, `pull_request`, lancement manuel ou appel depuis un autre workflow. Les tâches `application` et `terraform` s’exécutent en parallèle. La tâche `images` exige la réussite des deux.

## Vérifier le projet en local

Depuis la racine du dépôt avec **Python 3.13**, lancer les commandes suivantes. Les tests utilisent des données temporaires et fonctionnent sans compte Meta ni projet GCP.

```powershell
python -m venv .venv
.venv/Scripts/Activate.ps1
python -m pip install -e ".[cloud]"
python -m unittest discover -s tests -t . -v
```

Pour installer uniquement les dépendances autonomes, utiliser `python -m pip install -e .`.

Sur Linux ou macOS, remplacer la ligne d’activation par `source .venv/bin/activate`.

## Rejouer une commande hors ligne

Le [test de conversation](tests/integration/test_conversation.py) simule Meta et la transcription vocale. Voici le parcours sur une base neuve.

| Message du client | Réponse attendue |
| --- | --- |
| « Cinq hydrofuges » | PIOLET retient la quantité et demande le format. |
| « Les petites » | Le devis 1 propose cinq plaques pour 44,50 €. |
| « Finalement 3 » | Le devis 2 remplace le premier. |
| « Mes devis » | Le premier devis apparaît comme remplacé. |
| « Je valide le devis deux » | La commande est confirmée pour trois plaques. |

Pour exécuter uniquement ce scénario, lancer `python -m unittest tests.integration.test_conversation.Conversation.test_cross_channel -v` dans l’environnement activé.

## Connecter WhatsApp

**Les tests hors ligne ne demandent aucun jeton.** Suivre cette section uniquement pour échanger des messages avec un téléphone via [WhatsApp Cloud API](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/).

### 1. Créer le fichier local

Depuis la racine du dépôt, copier [le modèle](piolet/.env.example) une seule fois. Si le fichier existe, le modifier directement. Conserver son emplacement dans `piolet/`.

```powershell
if (-not (Test-Path piolet/.env)) { Copy-Item piolet/.env.example piolet/.env }
notepad piolet/.env
```

Sous Linux ou macOS, utiliser `cp -n piolet/.env.example piolet/.env` puis ouvrir le fichier dans un éditeur. Garder une variable par ligne au format `NOM=valeur`, sans virgule ni barre oblique finale. Ne jamais publier le fichier, les jetons ou les captures contenant leurs valeurs.

### 2. Préparer le numéro de test Meta

1. Ouvrir [Meta for Developers → Mes applications](https://developers.facebook.com/apps/). Sélectionner une application ou en créer une avec le cas d’utilisation WhatsApp et l’associer au portefeuille professionnel de test.
2. Ouvrir **WhatsApp → API Setup** ou la page de test du cas d’utilisation WhatsApp. Dans **From**, sélectionner le numéro de test fourni par Meta.
3. Dans **To**, ajouter son propre numéro WhatsApp avec indicatif international et saisir le code reçu. Envoyer le message de test proposé par Meta. Sa réception confirme que le téléphone est joignable. Le webhook sera vérifié à l’étape 4.

### 3. Remplir `piolet/.env`

| Variable du modèle | Où trouver la valeur |
| --- | --- |
| `WHATSAPP_TOKEN` | Dans **API Setup**, cliquer sur **Generate access token**, autoriser le compte de test et copier le jeton temporaire seul, sans le préfixe `Bearer`. À expiration, le renouveler ou suivre la procédure ci-dessous. |
| `WHATSAPP_PHONE_NUMBER_ID` | Copier **Phone number ID** sous le numéro d’envoi sélectionné dans **From**. C’est un identifiant numérique distinct du numéro affiché avec un indicatif et du numéro du destinataire. |
| `META_APP_SECRET` | Dans la même application, ouvrir **App settings → Basic → App secret → Show** et confirmer son identité si demandé. Ce secret sert à vérifier la signature des messages entrants. |
| `VERIFY_TOKEN` | Générer une valeur aléatoire avec la commande ci-dessous. La reporter à l’identique dans Meta lors de la vérification du webhook. Ne jamais réutiliser le secret de l’application. |
| `GRAPH_VERSION` | Reprendre la version indiquée dans l’URL de l’exemple Meta après `graph.facebook.com/`. Conserver le préfixe `v`, par exemple `v25.0`. |
| `GROQ_API_KEY` | Pour les notes vocales et l’interprétation assistée, ouvrir [GroqCloud → API Keys](https://console.groq.com/keys), choisir **Create API Key**, nommer la clé et la copier dans ce champ. Laisser vide pour tester uniquement les règles textuelles. |

Générer uniquement la valeur de `VERIFY_TOKEN` dans un terminal privé, puis la copier après le signe `=` et enregistrer le fichier.

```shell
python -c "import secrets; print(secrets.token_hex(32))"
```

<details>
<summary>Pour des tests répétés, obtenir un jeton d’utilisateur système</summary>

1. Dans [Meta Business Settings](https://business.facebook.com/settings/), sélectionner le portefeuille qui détient le compte WhatsApp. Avec les droits d’administration, ouvrir **Users → System users** et créer ou sélectionner un utilisateur système.
2. Dans **Assign assets**, attribuer l’application et le compte WhatsApp correspondant au WABA ID de la page de test. Vérifier les deux affectations, y compris l’accès à la ligne choisie.
3. Cliquer sur **Generate token**, sélectionner la même application et choisir une durée disponible. Accorder `whatsapp_business_messaging` pour les messages et les médias.
4. Enregistrer le nouveau jeton dans `WHATSAPP_TOKEN` et redémarrer les processus. Même un jeton sans échéance peut être révoqué. En cas de fuite, révoquer le jeton exposé et le remplacer.

</details>

### 4. Relier le webhook

Lancer `python -m piolet` dans l’environnement activé. Au premier démarrage, PIOLET initialise le catalogue. Conserver `piolet/orders.db` entre les lancements. Avant de reprendre une ligne existante, migrer le stock, les devis et les événements.

Dans un autre terminal, créer un tunnel HTTPS vers le port du webhook. Avec [ngrok](https://dashboard.ngrok.com/get-started/setup), installer l’agent et suivre la commande d’authentification du tableau de bord une seule fois. Le jeton ngrok reste dans la configuration de l’agent.

```shell
ngrok http 8788
```

1. Dans **WhatsApp → Configuration → Webhooks**, saisir l’adresse HTTPS publique affichée par le tunnel suivie de `/webhook`, par exemple `https://votre-domaine.ngrok-free.dev/webhook`. Elle doit atteindre `http://127.0.0.1:8788/webhook`.
2. Dans **Verify token**, coller la valeur de `VERIFY_TOKEN`, cliquer sur **Verify and save** puis s’abonner au champ **messages** du compte WhatsApp.
3. Garder l’application et le tunnel ouverts. Si l’adresse publique change, mettre à jour l’URL dans Meta. Sur une ligne partagée entre les exercices, changer la destination du tunnel pour tester un seul webhook à la fois. Modifier un callback existant redirige son trafic.

### 5. Vérifier la connexion

Envoyer « cinq hydrofuges » depuis le téléphone vérifié au numéro de test Meta. Sur une conversation neuve, PIOLET doit demander le format. Pour essayer la voix, envoyer ensuite « les petites » en note vocale avec la clé Groq configurée. Utiliser des données fictives, car le service transmet à Groq l’audio à transcrire et peut lui envoyer du texte à interpréter.

| Symptôme | Vérification |
| --- | --- |
| Meta refuse la vérification | Vérifier le port, le suffixe `/webhook` et la valeur de `VERIFY_TOKEN`. Ouvrir l’URL sans les paramètres de vérification de Meta donne normalement un HTTP 403. |
| Vérification réussie, aucun événement | Vérifier l’abonnement à `messages`, le compte associé à l’application et le numéro de test utilisé. |
| Signature refusée sur un POST | Reprendre le secret de la bonne application dans `META_APP_SECRET`. |
| Réception sans réponse | Vérifier l’expiration du jeton, ses permissions, le Phone Number ID et le destinataire de test autorisé. |

Après chaque modification du fichier, redémarrer les processus Python concernés. Les variables déjà définies dans le terminal sont prioritaires sur le fichier `.env`.

## Architecture cible sur Google Cloud

![Architecture de piolet](docs/architecture.svg)

La [mise en production](.github/workflows/release.yml) se lance manuellement depuis `main` avec le SHA complet du commit. Consulter le [guide technique](docs/technique.md) pour les prérequis et les commandes de validation.

Le [guide Docker](docker/README.md) décrit les ports et la persistance des données.
