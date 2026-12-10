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
