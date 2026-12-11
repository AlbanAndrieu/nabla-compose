# CTEM — corrélation des scans reconnus dans les journaux WAF/SIEM

Architecture et alternatives communautaires maintenues dans
[Réutilisation OSS et refactorisation CTEM](../security/oss-reuse-ctem.md).
Les deux adaptateurs hors ligne partagent désormais un noyau de lecture et
d'écriture privée dans scripts/security/scan_evidence_io.py : aucun nouveau
collecteur, aucune base, aucun changement de modèle de confiance.

**Périmètre :** analyse **hors ligne** des scans HTTP identifiés par
`X-Nabla-Scan` / `User-Agent`. Ce runbook n'active ni scan, ni exemption WAF,
ni règle CrowdSec, ni journalisation HTTP supplémentaire. Le marqueur
HTTP est contrôlable par le client et **ne prouve jamais l'autorisation**.

## Sources des preuves

1. Un **manifeste de run approuvé par l'opérateur**, associé à une exécution
   GitHub Actions réelle ou à un changement manuel autorisé, avec dépôt,
   scanner, ID du run, SHA Git, début/fin UTC, noms d'hôtes autorisés et
   **adresses IP de sortie effectivement vérifiées**. Ne pas inférer l'IP de
   sortie d'après une plage publique entière de GitHub.
2. Un **export privé et limité** des événements WAF/Traefik, ensuite
   normalisé hors ligne. Les logs Vercel/Cloudflare ne contiennent pas
   forcément les en-têtes personnalisés : leur disponibilité doit être
   vérifiée avant réception.
3. Les artefacts de scan existants (Nuclei, ZAP, testssl.sh, etc.) et leurs
   conclusions exact-SHA. Un run dont la CI est `skipped`, échouée ou
   dont l'artefact est absent n'est pas attesté par cette corrélation.

Le manifeste est une saisie opérateur, **pas** une attestation cryptographique
ni un résultat de l'API GitHub. Les champs privés ne doivent pas être
mis en dépôt ni téléversés comme artefacts publics.

### Manifeste privé : contrat v1

Exemple **synthétique**, à remplacer uniquement avec des valeurs
vérifiées depuis l'environnement autorisé :

```json
{
  "schema_version": 1,
  "run": {
    "repository": "nabla-site-bababou",
    "tool": "nuclei",
    "id": "123456",
    "sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "started_at": "2026-12-09T20:00:00Z",
    "ended_at": "2026-12-09T20:10:00Z"
  },
  "scope": {
    "hosts": ["www.bababou.com"],
    "egress_ips": ["8.8.8.8"]
  }
}
```

Les valeurs sont fictives et ne correspondent pas à un scan réel. Durée
maximale acceptée : six heures ; au plus 25 hôtes, 32 IP explicites.
Aucun CIDR ouvert, identifiant arbitraire, lien privé ou jeton dans le
marqueur. Les outils supportés par cette analyse **HTTP** sont `nuclei`,
`httpx`, `head`, `testssl` et `zap`.

### Export d'événements privés normalisés v1

Le collecteur SIEM conserve les preuves sources sous contrôle d'accès,
puis projette **exclusivement** ces champs dans un fichier privé :

```json
{
  "schema_version": 1,
  "events": [{
    "timestamp": "2026-12-09T20:05:00Z",
    "client_ip": "8.8.8.8",
    "host": "www.bababou.com",
    "scan_marker": "nabla-site-bababou/nuclei/123456",
    "user_agent": "Nabla-Security-Scan/1.0 (nabla-site-bababou; nuclei)",
    "action": "challenge"
  }]
}
```

Les actions normalisées sont `allow`, `log`, `challenge`, `deny`,
`block`, `skip`, `unknown`. `scan_marker` et `user_agent` peuvent
être `null` lorsqu'absents. Le convertisseur Traefik est préparé ci-dessous ; les convertisseurs
Vercel/Cloudflare restent à intégrer selon les champs réellement exposés. Ne pas inventer un en-tête absent. Ce contrat
interne d'entrée est **une projection**, pas un schéma OCSF/SARIF certifié.

**Ne jamais inclure** URI, paramètres, cookies, corps HTTP, jetons,
identifiants familiaux, adresses de messagerie, secrets d'authentification,
ou réponse brute. Pour SSH et les tests TLS natifs : aucun en-tête HTTP
n'est transporté ; corréler séparément le reçu privé à l'heure, à l'IP,
au port et à la cible.

## Recette d'exécution hors ligne

Contrôle préliminaire, sans accès réseau ni fichiers de preuve :

```bash
python3 scripts/security/correlate-scan-edge-events.py --check
```

Sur une workstation autorisée avec des preuves préparées en privé :

```bash
umask 077
python3 scripts/security/correlate-scan-edge-events.py \
  --manifest /chemin/prive/run-manifest.json \
  --events /chemin/prive/waf-normalized.json \
  --output /chemin/prive/scan-correlation.json
```

- **Sortie `CANDIDATES_ONLY`** : marqueurs concordants sur les IP/hôtes,
  dates, identifiants et agents attendus. Ceci **n'est ni un PASS de scan
  ni une preuve d'identité**, l'opérateur doit contrôler run GitHub, SHA,
  égress et events source indépendamment.
- **`PARTIAL_REVIEW` / `NO_CORRELATION`** : le processus retourne le
  code 3 ; les preuves sont incomplètes, altérées, absentées ou non
  observables. Aucune classification automatique de trafic « légitime ».
- Fichier de sortie créé une seule fois avec les droits `0600`, contenant
  uniquement les comptes par catégorie et actions WAF, sans IP/hôte/URL
  bruts. Ne pas publier dans GitHub, DefectDojo ou sur un site public.
  Conserver brièvement selon la politique des journaux privés.

Tests de contrat, sans accès réseau :

```bash
python3 -m unittest tests.test_scan_attribution \
  tests.test_scan_edge_correlation -v
```

Ces tests sont également intégrés au workflow `ctem-contracts.yml`.
Un succès de CI signifie seulement **CODED/TESTED (offline)**.

## Porte de déploiement future

1. Confirmer l'export réel des champs requis depuis **chaque** source
   Vercel, Cloudflare ou Traefik ; le filtrage WAF n'est pas désactivé.
2. Rapprocher un run contrôlé et son SHA exact aux IP de sortie **observées
   indépendamment**, au créneau UTC et au périmètre approuvé.
3. Vérifier les cas négatifs : en-tête falsifié depuis une autre IP,
   absence d'en-tête derrière un CDN, WAF `challenge`/429, rapport Nuclei
   incomplet, scan SSH sans en-tête HTTP.
4. Mettre les reçus privés et agrégats à disposition du collecteur CTEM
   et de FastAPI Sample **uniquement en OWNER**, après contrôle RBAC.
5. Validation séparée des règles SIEM et de leurs seuils, en mode
   observation avant toute automatisation. **Interdiction** de créer une
   allowlist ou un bypass à partir de `X-Nabla-Scan`.

État de déploiement : **NOT_RUN**. Un run marqué « identifié » n'est
jamais assimilé à « non malveillant », « terminé » ou « conforme ».

## H13 — adaptateur Traefik JSON hors ligne (10/12/2026)

Le nouvel adaptateur `scripts/security/normalize-traefik-scan-logs.py`
transforme une **copie privée** de journaux d'accès Traefik au format
**JSONL** en entrée `schema_version: 1` pour le corrélateur existant.
Il ne télécharge aucun log, ne sollicite aucun service et **ne configure
pas Traefik**. Son contrat a des tests synthétiques dans
`tests/test_traefik_scan_log_projection.py`.

Champs Traefik sélectionnés **uniquement** : `StartUTC`, `ClientHost`,
`RequestHost`, `request_X-Nabla-Scan`, `request_User-Agent`. Deux formes
d'en-têtes sont acceptées : les champs plats `request_*` du JSON Traefik
et un objet `RequestHeaders` explicite (pas les deux à la fois). Les
lignes étrangères aux scans identifiés sont ignorées ; les requêtes
à `User-Agent` de scanner mais sans marqueur restent examinables.
Les chemins/URL, cookies, paramètres, autres en-têtes et réponses ne
quittent **jamais** l'entrée brute, même dans les traces d'erreur.

**Limite de confiance :** `ClientHost` correspond au client **vu par
Traefik**, éventuellement le CDN ou le reverse-proxy, pas nécessairement
l'IP publique d'émission GitHub Actions. Le mode par défaut `observed-peer`
ignore les headers d'origine et refuse le réseau du tunnel connu comme
IP de scanner. Le mode explicite `cloudflare-tunnel` exige un pair dans
`10.200.2.0/24` et un `Cf-Connecting-Ip` global valide, non ambigu ;
`X-Forwarded-For` et `X-Real-IP` sont toujours ignorés. Traefik et
CrowdSec déclarent déjà ce réseau. Vérifier au runtime que seuls les
cloudflared autorisés y résident et que les headers sont remplacés à
l'edge : le CIDR seul ne prouve pas l'identité.
L'action normalisée est toujours `unknown` ; un HTTP 403, 429 ou 200
n'est jamais interprété comme une décision de WAF/CrowdSec.

### Préparation sur la workstation autorisée

Exporter seulement les journaux Traefik déjà autorisés, puis créer
une **copie locale propriétaire (`0600`)** dans un répertoire privé.
Ne jamais publier le fichier brut ni l'artefact normalisé dans GitHub.

```bash
python3 scripts/security/normalize-traefik-scan-logs.py --check
umask 077
# Sur des COPIES privées uniquement, ne pas chmod le log de Traefik en place.
chmod 600 /chemin/prive/traefik-access.jsonl /chemin/prive/run-manifest.json
python3 scripts/security/normalize-traefik-scan-logs.py \
  --input /chemin/prive/traefik-access.jsonl \
  --output /chemin/prive/traefik-scans.json
python3 scripts/security/correlate-scan-edge-events.py \
  --manifest /chemin/prive/run-manifest.json \
  --events /chemin/prive/traefik-scans.json \
  --output /chemin/prive/scan-correlation.json
```

Le normaliseur ET le corrélateur refusent désormais les sources non
propriétaires ou lisibles par groupe/autres et les liens symboliques de
fichier. Ne pas assouplir les droits d'un log partagé : créer d'abord
une copie privée sous l'identité de l'opérateur. Le normaliseur rejette
également les lignes JSON ambiguës et les fichiers de
plus de 8 MiB, les lignes de plus de 16 KiB, ou plus de 10 000
événements. Il crée un nouveau JSON propriétaire `0600`, sans écraser
les reçus existants. La sortie JSON est bornée à 2 000 000 octets, comme
l'entrée du corrélateur ; un dépassement ne crée aucun fichier. Un export
sans candidats renvoie `3` et doit
rester `NO_CORRELATION`, pas PASS.

### Pilote tunnel Cloudflare (opt-in)

Après revue du réseau de confiance et sur un export privé réservé au
tunnel, ajouter `--source-mode cloudflare-tunnel` à la commande du
normaliseur. Ne pas mélanger les deux points d'observation dans un même
export. Toute ligne candidate provenant d'un pair hors du réseau déclaré,
ou sans IP client globale non ambiguë, invalide ce lot. La provenance
du run GitHub et l'IP de sortie doivent encore être vérifiées séparément.

Le Compose actuel conserve User-Agent et Cf-Connecting-Ip, mais **pas
X-Nabla-Scan**. L'absence de ce dernier n'est jamais remplacée par un
marqueur généré. Un candidat sur User-Agent seul reste à examiner.
Aucun changement des flags Traefik, règles WAF ou rétention n'est
appliqué dans ce lot. Le corrélateur reste inchangé et conserve ses
contrôles d'accès aux manifestes de #564 : un seul normaliseur.

**Décision à prendre avant activation :** constater les champs
réellement exposés par la version Traefik en place. Ne pas activer
globalement l'enregistrement de tous les headers ni désactiver
leur masquage : `User-Agent` peut lui-même contenir des données
personnelles. Envisager une collecte courte sur un routeur approuvé,
avec liste minimale de champs et rétention privée, seulement après
validation. Source : documentation officielle Traefik
`https://doc.traefik.io/traefik/observe/logs-and-access-logs/`.

**Porte de réception :** un run dont l'IP de sortie est observée
indépendamment, un export Traefik réel et un événement WAF source
concordant. Vercel/Cloudflare nécessitent des adaptateurs distincts
suivant leurs schémas réellement disponibles. `TESTED` hors ligne
ne signifie pas `DEPLOYED` ou `ACCEPTED`.
