# Exercice 1 · PIOLET

[Guide technique](docs/technique.md) · [Terraform](infra/main.tf) · [CI](.github/workflows/ci.yml) · [Promotion manuelle](.github/workflows/release.yml)

![Architecture de Piolet](docs/architecture.svg)

## Démarrage local

Assistant de commande WhatsApp par texte ou note vocale. Les devis, brouillons, stocks et ventes restent dans piolet/orders.db. Aucun registre médical ni lecteur PDF. Exécuter les commandes depuis le répertoire qui contient whatsapp.py.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r piolet/requirements.txt
.venv/Scripts/python -m unittest discover -s piolet -t . -v
.venv/Scripts/python -m piolet
```

Le test hors ligne utilise une base temporaire et simule Meta et la transcription. Pour connecter le webhook, copier piolet/.env.example vers piolet/.env, renseigner les identifiants Meta, vérifier la version Graph et définir GROQ_API_KEY pour la voix. Les variables du processus ont priorité. Ne pas réutiliser la même valeur pour VERIFY_TOKEN et META_APP_SECRET.

L’adresse locale est http://127.0.0.1:8788/webhook. Seul ce chemin doit être publié derrière HTTPS. Chaque ligne doit avoir un seul consommateur actif. Conserver la base entre les lancements. Le premier démarrage crée un catalogue neuf. Le passage depuis une démonstration existante nécessite la reprise du stock et des événements avant de recevoir le trafic.

Image indépendante depuis la racine avec `docker build -f piolet/Dockerfile -t piolet .`. Le port interne est 8080. Le système de fichiers du conteneur est éphémère.


## Validation de la variante Google Cloud

Les sources de cette application sont autonomes. Le [guide de recette](docs/technique.md) détaille les tests PostgreSQL, les deux images Docker, la validation Terraform avec fournisseur simulé et les prérequis de mise en service. Le mode local fonctionne sans projet GCP. Les workflows de vérification ne déploient aucun service. La promotion distante nécessite un lancement manuel séparé.
