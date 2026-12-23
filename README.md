# PIOLET · De la note vocale à la commande

Un client peut demander un devis sur WhatsApp, préciser le format par écrit puis valider à la voix. PIOLET conserve le fil de la conversation. **Seule la confirmation du devis actif déclenche la vente et la mise à jour du stock.**

[![CI](https://github.com/iLahrach/Exercice-1-PIOLET/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/iLahrach/Exercice-1-PIOLET/actions/workflows/ci.yml) · [Guide technique](docs/technique.md) · [Infrastructure](infra/main.tf)

## Vérifier le projet en local

Depuis la racine du dépôt avec **Python 3.13**, lancer les commandes suivantes. Les tests utilisent des données temporaires et fonctionnent sans compte Meta ni projet GCP.

```powershell
python -m venv .venv
.venv/Scripts/Activate.ps1
python -m pip install -r piolet/requirements.txt
python -m unittest discover -s piolet -t . -v
```

Sur Linux ou macOS, remplacer la ligne d’activation par `source .venv/bin/activate`.

## Rejouer une commande hors ligne

Le [test de conversation](piolet/test_conversation.py) simule Meta et la transcription vocale. Voici le parcours sur une base neuve.

| Message du client | Réponse attendue |
| --- | --- |
| « Cinq hydrofuges » | PIOLET retient la quantité et demande le format. |
| « Les petites » | Le devis 1 propose cinq plaques pour 44,50 €. |
| « Finalement 3 » | Le devis 2 remplace le premier. |
| « Mes devis » | Le premier devis apparaît comme remplacé. |
| « Je valide le devis deux » | La commande est confirmée pour trois plaques. |

Pour exécuter uniquement ce scénario, lancer `python -m unittest piolet.test_conversation.Conversation.test_cross_channel -v` dans l’environnement activé.

## Connecter WhatsApp

Copier `piolet/.env.example` vers `piolet/.env`, renseigner les identifiants Meta et la version Graph, puis définir `GROQ_API_KEY` pour la voix. Lancer `python -m piolet`. Relayer uniquement http://127.0.0.1:8788/webhook en HTTPS.

Le premier démarrage initialise un catalogue neuf. Conserver `piolet/orders.db` entre les lancements. Avant de reprendre une ligne existante, migrer le stock, les devis et les événements.

Utiliser des valeurs distinctes pour `VERIFY_TOKEN` et `META_APP_SECRET`. Les variables du processus priment sur le fichier `.env`. Garder un seul consommateur actif par ligne WhatsApp.

## Architecture cible sur Google Cloud

![Architecture de piolet](docs/architecture.svg)

La [CI](.github/workflows/ci.yml) exécute les tests Python et PostgreSQL et vérifie Terraform avec un fournisseur simulé. Si ces contrôles réussissent, elle construit et teste les deux images Docker. Un push ne déploie rien.

La [mise en production](.github/workflows/release.yml) se lance manuellement depuis `main` avec le SHA complet du commit. Consulter le [guide technique](docs/technique.md) pour les prérequis et les commandes de validation.

Image indépendante depuis la racine avec `docker build -f piolet/Dockerfile -t piolet .`. Le port interne est 8080. Le système de fichiers du conteneur est éphémère.
