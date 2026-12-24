# H12 — pilote Docling sur le worker Talos de la workstation

## Item

H12 P1 ; OpenSpec `receive-ai-support-freshrss-h12-h21` 1.4. Manifestes :
[kubernetes/docling](../../kubernetes/docling/kustomization.yaml).
L'App TrueNAS reste le service utilisé : cette fiche ne la modifie pas avant l'étape 5.

## Préconditions

Workstation avec le contexte `nabla-talos`, PR fusionnée, `taloswkws` `Ready`. Documents
fictifs seulement avant la bascule.

## Commandes

1. Déployer, sans SSH. La première image pèse environ 2 Go à télécharger.

   ```sh
   kubectl top node taloswkws
   kubectl apply -k kubernetes/docling
   kubectl -n docling rollout status deploy/docling --timeout=15m
   ```

2. Convertir le PDF fictif depuis la workstation. Elle ne joint pas `172.17.0.53`
   (macvtap), d'où le `port-forward`, à lancer dans un autre terminal :

   ```sh
   kubectl -n docling port-forward --address 127.0.0.1 svc/docling 5001:5001
   python3 scripts/truenas/smoke-docling-synthetic-pdf.py --apply --port-forward
   ```

3. Vérifier le réseau. Depuis TrueNAS, avec SSH, l'accès doit réussir :

   ```sh
   ssh -o BatchMode=yes truenas 'sudo docker exec openrag-backend curl -fsS -m 5 http://172.17.0.53:30501/ready'
   ```

   Depuis une autre machine du LAN que TrueNAS et la workstation, il doit échouer :

   ```sh
   curl -m 5 http://172.17.0.53:30501/ready
   ```

4. Vérifier que les journaux envoyés à Loki ne contiennent aucun nom de document
   (résultat attendu : `0`) :

   ```sh
   curl -fsS -G http://172.17.0.50:31100/loki/api/v1/query_range --data-urlencode 'query={namespace="docling"} |= "nabla-synthetic"' | jq '.data.result | length'
   ```

5. Basculer OpenRAG, dans une PR séparée : `DOCLING_SERVE_URL=http://172.17.0.53:30501`,
   cibles Prometheus et Gatus, `runtime.provider` du catalogue, puis arrêt de l'App
   TrueNAS sans la supprimer. Avant cela, porter la VM de 8 à 12 Gio (redémarrage de la VM).
   Contrôle sans SSH ; `host` doit être l'adresse du pilote :

   ```sh
   curl -fsS http://172.17.0.24:31060/api/docling/health
   ```

## Critères d'acceptation

- `PASS: docling_synthetic_conversion` par `port-forward`.
- Accès réussi depuis `openrag-backend`, refusé depuis le reste du LAN.
- Un long PDF fictif et un scan fictif passent sans `OOMKilled`, OpenHands actif sur le
  même nœud.
- Après la bascule, TrueNAS regagne la mémoire de Docling : 0,8 Go au démarrage, 1,7 à
  2,1 Go après une conversion.

## Retour arrière

Avant la bascule : `kubectl delete -k kubernetes/docling` (aucune donnée persistante).
Après : remettre `DOCLING_SERVE_URL=http://docling:5001` et redémarrer l'App TrueNAS.

## Reçu

24/12/2026, Workstation, **CODED / TESTED ; DEPLOYED et ACCEPTED NOT_RUN** :

- image épinglée lancée dans Docker avec les restrictions du pod (UID 1001, système de
  fichiers en lecture seule, aucun réseau, 2 CPU, 4 Gio) : prête en 11 s, PDF fictif converti ;
- OCR d'un scan fictif de 5 pages : 150 lignes sur 150 en 20 s, pic du conteneur
  2,45 Gio, aucun OOM ; un scan plus long n'est pas mesuré ;
- avec `DOCLING_SERVE_LOG_LEVEL=WARNING`, aucun nom de fichier dans les journaux ;
- manifestes acceptés par le serveur (`--dry-run=server`), Checkov sans échec ;
- TrueNAS joint déjà `172.17.0.53` : la sonde Gatus `tcp://172.17.0.53:50000` réussit à
  100 % sur 7 jours. Le NodePort lui-même reste à tester.

Service TrueNAS actuel, vérifié le même jour par ses API, sans SSH :

- Docling 1.43.0 : `/ready` en 200, PDF fictif converti ;
- OpenRAG 0.7.1 : backend et Langflow actifs, `/api/docling/health` `healthy` vers
  `http://docling:5001` ; ingestion et recherche NOT_RUN ;
- Gatus sur 7 jours : Docling 99,7 %, OpenRAG 99,3 % ; Prometheus `up` : 99,7 % ;
- le processus tourne depuis 3,6 jours, avant la fusion de la limite de 4 Gio
  (nabla-compose#765) : elle n'est donc pas appliquée ;
- Loki TrueNAS ne reçoit pas les journaux de Docling ni d'OpenRAG (label
  `com.albandrieu.nabla.logs` absent).
