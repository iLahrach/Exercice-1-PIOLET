# PIOLET · Démarrage avec Docker

[Retour au projet](../README.md) · [Configuration Compose](../compose.yaml) · [Image sur GitHub](https://github.com/iLahrach/Exercice-1-PIOLET/pkgs/container/exercice-1-piolet)

Docker Desktop en mode Linux ou Docker Engine avec Compose v2.24 ou plus récent suffit. L’image cible Linux AMD64. Sur ARM, prévoir une émulation AMD64. Les commandes partent de la racine du dépôt, dans le dossier contenant `compose.yaml`. Aucun projet GCP ni environnement Python local requis.

## 1. Démarrer sans authentification

L’image est publique. Docker peut la télécharger sans compte GitHub ni jeton personnel. Pour lancer la démonstration avec Compose, cloner le dépôt ou extraire [l’archive publique](https://github.com/iLahrach/Exercice-1-PIOLET/archive/refs/heads/main.zip). Si le projet est déjà ouvert à la racine, passer directement aux commandes Compose.

```sh
git clone https://github.com/iLahrach/Exercice-1-PIOLET.git
cd Exercice-1-PIOLET
```

```sh
docker compose pull
docker compose up -d --wait
docker compose ps
```

### Télécharger uniquement l’image

Cette commande fonctionne depuis n’importe quel dossier, sans les sources. Elle télécharge l’image sans lancer les services.

```sh
docker pull ghcr.io/ilahrach/exercice-1-piolet:latest
```

La commande suivante récupère la première version publique testée. Cette empreinte identifie la version vérifiée même si `latest` change.

```sh
docker pull ghcr.io/ilahrach/exercice-1-piolet@sha256:51cd600ff542a554f87f53f36a5da2c2cba21d2f20eb4a10c7fde5f45230dd4e
```

Pour sélectionner une version dans Compose, définir `DEMO_TAG` sur `sha-` suivi du SHA complet du commit publié avant de lancer les commandes. Par défaut, Compose utilise `latest`.

## 2. Vérifier le démarrage

Le webhook écoute sur `http://127.0.0.1:18878/webhook`. La base de commandes est dans `/data/orders.db`. Le conteneur ne fournit pas d’interface graphique.

Une requête GET sur le webhook sans jeton renvoie **403**. Le contrôle de santé attend cette réponse. Pour tester la signature et l’isolation dans un conteneur jetable sans réseau, utiliser PowerShell depuis la racine du dépôt.

```powershell
Get-Content -Raw scripts/smoke.py | docker run --rm -i --network none ghcr.io/ilahrach/exercice-1-piolet:latest python - local
```

Sous Bash, utiliser `docker run --rm -i --network none ghcr.io/ilahrach/exercice-1-piolet:latest python - local < scripts/smoke.py`. Le résultat attendu est `Smoke OK local`.

## 3. Connecter WhatsApp si nécessaire

Suivre [la procédure Meta du README](../README.md#connecter-whatsapp) pour remplir `piolet/.env` à partir du [modèle](../piolet/.env.example). Le fichier est facultatif pour le démarrage hors ligne. Compose injecte ses variables à la création du conteneur. Après modification, recréer les services.

```sh
docker compose up -d --force-recreate --wait
docker compose logs --tail 50
```

Pour une démonstration indépendante, utiliser `ngrok http 18878` puis ajouter `/webhook` à l’URL HTTPS dans Meta. Ne pas modifier une démonstration en cours. Un changement d’URL redirige les messages. Le routeur local de développement et ses bases ne sont pas fournis dans l’image. Garder un seul consommateur actif par ligne.


## 4. Arrêter ou mettre à jour

`docker compose down` conserve le volume nommé et ses données. Éviter l’option `-v` qui effacerait ce volume. Une nouvelle installation ne reprend pas les bases du mode Python. Pour mettre à jour, relancer `docker compose pull` puis `docker compose up -d --wait`.

## Construire depuis les sources sans accès GHCR

Avec le dépôt ou l’archive, construire localement avant de démarrer. Le premier build télécharge les dépendances. Adapter le terminal pour définir `DEMO_TAG=local` si nécessaire.

```powershell
$env:DEMO_TAG = "local"
docker build --platform linux/amd64 -f docker/local.Dockerfile -t ghcr.io/ilahrach/exercice-1-piolet:local .
docker compose up -d --pull never --wait
```

## Vérifier l’accès public

Dans GitHub Actions, le workflow manuel [Check GHCR access](../.github/workflows/check-package.yml) vérifie la visibilité du paquet puis lance un téléchargement avec une configuration Docker vierge. Il ne publie aucune image et ne déploie rien sur GCP.

## Publier une nouvelle version

Depuis **Actions → Publish public Docker image → Run workflow**, sélectionner `main`. Le [workflow de publication](../.github/workflows/docker.yml) exige un dépôt public et un paquet GHCR existant et public. Il s’arrête si la visibilité ne peut pas être vérifiée.

Après réussite de la CI, le workflow publie l’image locale testée sous le tag `sha-<SHA complet>`. Il vérifie le téléchargement anonyme et compare l’image obtenue à celle de la CI. Si le commit est toujours en tête de `main`, il met aussi à jour `latest` et répète le contrôle. L’empreinte de l’image figure dans le résumé de l’exécution.

Un simple push ne publie aucune image. La publication Docker ne déclenche aucun déploiement GCP.
