# H12 — DSOMM sur le worker Talos de la workstation

## Item

H12 P1 ; OpenSpec `receive-ai-support-freshrss-h12-h21` 1.5 ; décision du propriétaire
du 24/12/2026. Manifestes : [kubernetes/dsomm](../../kubernetes/dsomm/kustomization.yaml).
L'App TrueNAS reste le service utilisé jusqu'à l'étape 4.

## Préconditions

Workstation avec le contexte `nabla-talos`, PR fusionnée, `taloswkws` `Ready`, App
TrueNAS `dsomm` en marche. Aucun SSH avant l'étape 4.

**Modifications faites dans le navigateur :** elles vivent dans son stockage local, lié à
l'adresse `172.17.0.24:31088`, et ne suivent pas. Les exporter depuis l'interface avant la
bascule, puis utiliser ces fichiers à la place de ceux de l'étape 1.

## Commandes

1. Copier l'évaluation servie par TrueNAS dans un répertoire privé, puis dans un Secret.
   `create`, jamais `apply` : le modèle dépasse la limite des annotations.

   ```sh
   umask 077; state=$(mktemp -d -p ~/w/nabla-ops/tmp); src=http://172.17.0.24:31088
   python3 scripts/truenas/check-dsomm-post-reboot.py --url "$src"
   for f in meta.yaml team-progress.yaml team-evidence.yaml; do curl -fsS "$src/assets/YAML/$f" -o "$state/$f"; done
   curl -fsS "$src/assets/YAML/default/model.yaml" -o "$state/model.yaml"
   kubectl apply -f kubernetes/dsomm/namespace.yaml
   kubectl -n dsomm create secret generic dsomm-state --from-file="$state"
   ```

2. Déployer, puis lire les mêmes données par Talos :

   ```sh
   kubectl apply -k kubernetes/dsomm
   kubectl -n dsomm rollout status deploy/dsomm --timeout=5m
   python3 scripts/truenas/check-dsomm-post-reboot.py --url http://172.17.0.50:30588 --browser
   ```

3. Comparer les deux instances (résultat attendu : aucune différence) :

   ```sh
   for f in meta.yaml default/model.yaml team-progress.yaml team-evidence.yaml; do
     cmp <(curl -fsS "$src/assets/YAML/$f") <(curl -fsS "http://172.17.0.50:30588/assets/YAML/$f") && echo "OK $f"
   done
   ```

4. Basculer dans une PR séparée : URL, sonde et `runtime` du catalogue, cible Gatus,
   contrôles après redémarrage qui visent `172.17.0.24:31088`, sort de `dsomm-baseline`,
   puis arrêt de l'App TrueNAS sans la supprimer.

Mise à jour de l'évaluation après la bascule : recréer le Secret, puis
`kubectl -n dsomm rollout restart deploy/dsomm` (un montage `subPath` ne se rafraîchit pas).

## Critères d'acceptation

- Étape 2 : `OK dsomm HTTP YAML acceptance`, 2 contextes, page affichée.
- Étape 3 : quatre fichiers identiques.
- Pod stable 24 h, sans redémarrage.

## Limites

- Gain faible sur TrueNAS : plafond de 128 Mio, 12 Mio mesurés au repos.
- La page suit la workstation : arrêtée, DSOMM est indisponible.
- `dsomm-baseline` reste sur TrueNAS : lancé à la main, il ne coûte rien au repos, et son
  image n'est publiée dans aucun registre que Talos puisse lire.

## Retour arrière

Avant la bascule : `kubectl delete -k kubernetes/dsomm`. Après : redémarrer l'App TrueNAS,
dont `/mnt/cpool/dsomm/state` n'est pas modifié.

## Reçu

24/12/2026, conteneur de développement, **CODED / TESTED ; DEPLOYED et ACCEPTED NOT_RUN** :

- image épinglée lancée avec les restrictions du pod (UID 65532, système de fichiers en
  lecture seule, toutes capacités retirées sauf `NET_BIND_SERVICE`, 128 Mio) : quatre
  fichiers servis, carte circulaire affichée dans Chromium, 12 Mio utilisés ;
- données de test : modèle amont 5.0.2 et évaluation initiale du dépôt, pas celle de TrueNAS ;
- `kubectl kustomize` rend les cinq objets ; Talos lui-même n'a pas été joint.
