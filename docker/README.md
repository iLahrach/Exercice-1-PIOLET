# PIOLET · Démarrage avec Docker

[Retour au projet](../README.md) · [Configuration Compose](../compose.yaml) · [Image sur GitHub](https://github.com/iLahrach/Exercice-1-PIOLET/pkgs/container/exercice-1-piolet)

Docker Desktop en mode Linux ou Docker Engine avec Compose v2.24 ou plus récent suffit. L’image cible Linux AMD64. Sur ARM, prévoir une émulation AMD64. Les commandes partent de la racine du dépôt, dans le dossier contenant `compose.yaml`. Aucun projet GCP ni environnement Python local requis.

## 1. Télécharger l’image privée

Demander l’accès en lecture au dépôt et au paquet. Pour [se connecter à GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry), créer un jeton personnel GitHub **classic** avec `read:packages`. Remplacer `VOTRE_IDENTIFIANT` par son propre identifiant et saisir le jeton à l’invite de mot de passe. Ne jamais le placer dans le fichier WhatsApp.

```sh
docker login ghcr.io -u VOTRE_IDENTIFIANT
docker compose pull
docker compose up -d --wait
docker compose ps
```

Image seule avec `docker pull ghcr.io/ilahrach/exercice-1-piolet:latest`. Pour reproduire une version précise, définir `DEMO_TAG` sur `sha-` suivi du SHA complet du commit publié avant les commandes Compose. Par défaut, Compose utilise `latest`.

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

`docker compose down` conserve le volume nommé et ses données. Éviter l’option `-v` qui effacerait ce volume. Une nouvelle installation ne reprend pas les bases du mode Python. Pour mettre à jour, relancer `docker compose pull` puis `docker compose up -d --wait`. Sur une machine partagée, utiliser `docker logout ghcr.io` après téléchargement.

## Construire depuis les sources sans accès GHCR

Avec le dépôt ou l’archive, construire localement avant de démarrer. Le premier build télécharge les dépendances. Adapter le terminal pour définir `DEMO_TAG=local` si nécessaire.

```powershell
$env:DEMO_TAG = "local"
docker build --platform linux/amd64 -f piolet/Dockerfile -t ghcr.io/ilahrach/exercice-1-piolet:local .
docker compose up -d --pull never --wait
```

## Publication réservée au mainteneur

Dans **Actions → Publish private Docker image**, lancer [le workflow](../.github/workflows/docker.yml) sur `main`. La CI vérifie les tests applicatifs, PostgreSQL, Terraform et les images. Seule l’image locale testée est publiée sur GHCR avec les tags `sha-<commit>` et `latest`. La publication vérifie la visibilité privée et relit l’image. Elle ne déclenche aucun déploiement GCP.
