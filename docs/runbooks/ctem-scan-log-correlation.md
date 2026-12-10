# CTEM — corrélation des scans reconnus dans les journaux WAF/SIEM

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

## Adaptateur Traefik privé (préparation)

Le Compose existant active les journaux JSON et conserve uniquement
`User-Agent` et `Cf-Connecting-Ip` parmi les en-têtes explicitement
autorisés ; **X-Nabla-Scan n'est pas conservé actuellement**. Aucun
changement de configuration active dans ce lot. Les captures déjà
disponibles peuvent donc produire des marqueurs absents, jamais inventés.

Sur workstation autorisée, préparer un export JSONL borné, privé (0600),
provenant du tunnel Cloudflare vérifié, sélectionné sur le créneau de
scan. Pas de lecture du fichier de log actif ni d'export public.
Le contrat reprend la frontière existante `10.200.2.0/24` de Traefik
et CrowdSec ; vérifier que seuls les pairs cloudflared autorisés y
résident. Une IP du sous-réseau n'est pas une preuve indépendante
d'identité. Le fichier est rejeté si un pair est hors de ce périmètre,
si l'IP client n'est pas globale, si un événement est malformé, si un
lien est utilisé ou si le plafond (2 000 000 octets / 10 000 lignes)
est dépassé. Pas de troncature silencieuse.

```bash
umask 077
python3 scripts/security/correlate-scan-edge-events.py \
  --manifest "$PRIVATE_MANIFEST" \
  --traefik-log "$PRIVATE_TRAEFIK_EXPORT" \
  --output "$PRIVATE_NEW_SUMMARY"
```

La projection ne conserve ni URI, ni cookie, ni autorisation ni corps.
`StartUTC` est ramené à la précision microseconde du contrat v1.
Une réponse HTTP 403 ou 429 ne prouve pas une décision WAF :
l'action reste `unknown`, même pour un candidat corrélé. La sortie
reste privée et non certifiée ; aucune exemption ou règle automatique.

Pour le futur pilote, faire revoir une capture sélective du seul
en-tête X-Nabla-Scan, sa durée de rétention, les routes et accès aux
logs avant activation. Vérifier la disponibilité réelle des champs
sur TrueNAS, les pairs du tunnel et la provenance GitHub ; ne pas
modifier le WAF pour obtenir une corrélation. Les tests utilisent des
fixtures synthétiques, pas de logs réels.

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
l'IP publique d'émission GitHub Actions. L'adaptateur ignore volontairement
`X-Forwarded-For`, `X-Real-IP` et `CF-Connecting-IP` : leur fiabilité
dépend d'une chaîne de proxies explicitement configurée et auditée.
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
les reçus existants. Un export sans candidats renvoie `3` et doit
rester `NO_CORRELATION`, pas PASS.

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
