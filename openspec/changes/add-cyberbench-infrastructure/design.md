# Conception — Infrastructure CyberBench

## Portefeuille transverse

Le sous-lot CB est priorisé P0 pour préparation hors ligne, P1 pour intégration, P2/P3 pour assistance et étude. L'ordre global H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18 reste inchangé. La vérité terrain et les métriques sont définies par `fastapi-sample/openspec/changes/add-cyberbench`, pas par Compose ; les références inter-dépôts deviennent actives après fusion des specs associées.

| ID | Priorité | Propriétaire, sortie |
| --- | --- | --- |
| CB-01 | P0 | FastAPI : fixtures 120 cas, runner et contrat de résultats |
| CB-02 | P0 | Compose : profils LiteLLM de test et télémétrie |
| CB-03 | P0 | Workstation : qualification locale GPU |
| CB-04 | P1 | Site Alban : Atlas et instantané public revu |
| CB-05 | P1 | FastAPI : recommandations CTEM |
| CB-06 | P1 | Compose : projection de sources H13/H05/H17/H16 |
| CB-07 | P2 | FastAPI : assistant SOC read-only |
| CB-08 | P2 | OpenClaw : propositions de réponse, simulation et revue |
| CB-09 | P3 | Compose/FastAPI/OpenClaw : étude XDR et Deception, après preuves |

## Routage et capacité

Réutiliser `apps/litellm/config.yaml`, upstream Workstation existant, groupe de test distinct et clés virtuelles scoped. Alias proposés : mist-8b, foundation-sec-instruct, foundation-sec-reasoning. Aucun alias de production ni fallback vers le cloud. Modèles 20B/27B conditionnels à CB-03 ; WhiteRabbitNeo uniquement dans un périmètre H04 reçu, pas d'accès outil. VRAM documentée 6 Go, un modèle à la fois, contexte initial court et concurrence 1 ; vérification réelle par Workstation. Profil désactivé tant que préflight, clés, budget, limites, licence et rollback ne sont pas reçus. Limites RPM/TPM, max tokens, timeout et nombre de runs ; budget effectif séparé, appels cloud synthétiques opt-in seulement sur décision OWNER, pas de prélèvement implicite sur coder/support. Réutiliser Langfuse/Prometheus, traces expurgées et coût null si indisponible ; désactiver capture de contenu, vérifier que les prompts et marqueurs n'apparaissent pas dans les logs.

## Sources existantes

DefectDojo et catalogue V2 : références privées (assetRef/entityRef, catalogRevision, findingRef, timestamp, état source, fraîcheur) et preuve minimale ; H13/crypto reste canonique pour imports. Alertes : réutiliser `define-intrusion-alerting`, historique 24 h et transport Alertmanager/Apprise, pas de nouvel envoi. Wazuh/Suricata, CrowdSec, Falco, Keycloak, Cloudflare Access et auditd → Loki uniquement si observés ; ne pas activer Wazuh sur la workstation contre l'arbitrage auditd + Loki déjà retenu. Ne pas remplacer l'indexer Wazuh sans preuve de parité du pilote existant. NetBox/Scanopy apportent contexte seulement via identités rapprochées V2. Valeurs manquantes = NOT_RUN/STALE/DENIED ou VISIBILITE_PERDUE, jamais RAS. Projection OWNER/SERVICE read-only fermée, version, source, horodatage, état, preuves opaques, dédoublonnage par ID et fenêtre, aucune donnée brute/PII/clé ; texte hostile traité comme donnée, seuls champs autorisés transmis. Simuler avec fixtures avant réception H17/H05/H13/H16. Jamais de requête LAN depuis site public ni ajout de service sans lacune démontrée.

## SOC / XDR et rollback

SOC léger = assistant de qualification, pas détecteur de substitution. XDR futur = corréler les preuves endpoint/réseau/IAM ; réutiliser matrice ATT&CK et capteurs existants, mesurer fraîcheur, perte, faux positifs, CPU/RAM, rétention et coût avant tout ajout. H04/HP/TP restent propriétaires de l'isolation Deception : aucun flux guest vers production, TrueNAS, secrets ou LiteLLM réel, aucun échantillon malveillant. Rejouer uniquement les fixtures inertes, pas de capture brute ou envoi externe. Arrêt du lot par kill switch et révocation de clé test, garder routes/scanners/alertes actuels ; aucune modification des profils TrueNAS ou de l'ordre des gates sans décision explicite.
