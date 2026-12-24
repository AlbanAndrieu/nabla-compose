# Tâches — Accès invités nominatifs et à échéance

## 1. Socle versionné (hors ligne)

- [x] 1.1 Registre et contrôle hors ligne : dates obligatoires, 90 jours au plus, aucune adresse, applications fermées refusées. **23/12, CODED/TESTED** (`scripts/access/guest_access.py`, `tests/test_guest_access.py`).
- [x] 1.2 Politique Cloudflare Access par application : MFA, approbation de session, invités actifs seulement. **23/12, CODED/TESTED** avec OpenTofu 1.12.5 et un fournisseur simulé : invité actif et dernier jour inclus ; échu et futur exclus ; liste vide fermée ; absence d'approbateur refusée. `plan` réel `NOT_RUN`.
- [x] 1.3 Équipe et plafonds LiteLLM. **23/12, CODED/TESTED** hors ligne ; exécution réelle `NOT_RUN`.
- [x] 1.4 Groupe et comptes OpenWebUI, retrait à l'échéance. **23/12, CODED/TESTED** avec une API simulée ; exécution réelle `NOT_RUN`.

## 2. Décisions du propriétaire

- [x] 2.1 Envoi des pièces à GPT-4.1 : **autorisé par le propriétaire le 23/12** (portée dans `design.md`).
- [x] 2.2 Plafonds de 20 USD par équipe et 5 USD par personne sur 30 jours : **confirmés le 23/12**. La durée de 90 jours au plus reste le défaut proposé.
- [ ] 2.3 Choisir les pièces par personne ; aucune n'est ouverte par défaut.

## 3. Ouverture par application

- [ ] 3.1 OpenWebUI : recette avec un compte de test selon [le runbook](../../../docs/runbooks/guest-access.md), puis `ready: true`.
- [ ] 3.2 OpenWebUI : seconde connexion LiteLLM avec une clé de l'équipe `external-guests`, réservée au groupe, pour que le plafond d'équipe s'applique.
- [ ] 3.3 OpenRAG : activer OAuth et prouver l'isolement entre deux utilisateurs avant toute ouverture.
- [ ] 3.4 OpenHands : instance dédiée aux invités, sans accès GitHub ni LAN, avec sa clé LiteLLM à échéance ; sinon conserver le refus.
- [x] 3.5 [hors-ligne] Documents Bababou : passerelle qui vérifie le JWT Access puis `invité → pièce → échéance` ; 401, 403, 410 et non-cache testés avec une pièce synthétique. **24/12, CODED/TESTED** : décision dans `scripts/access/bababou_gateway.py` (JWT Access RS256 vérifié par la clé JWKS, émetteur, audience, `exp`/`nbf`, puis invité → pièce → échéance), `tests/test_bababou_gateway.py` : 401 (jeton absent, `none`/HS256, mauvaise clé, claims falsifiés), 403, 410 et `no-store`. Raccordement forwardAuth (Traefik, URL des pièces, JWKS de l'équipe) et recette `NOT_RUN` ; la porte reste fermée.

## 4. Exploitation

- [ ] 4.1 Ranger adresses et approbateurs dans Vaultwarden et matérialiser le fichier privé `0600`.
- [x] 4.2 Contrôler chaque jour les accès échus, avec alerte. **24/12, CODED/TESTED :** le cron horaire TrueNAS lance `guest_access.py --check --fail-expired` à 08:00 ; un accès échu ou un registre invalide part dans le mail d'erreur du cron, chaque jour jusqu'au retrait. Exécution réelle : 4.4.
- [ ] 4.3 Recette de bout en bout : ouverture, échéance, retrait anticipé, dépassement de budget.
- [ ] 4.4 TrueNAS, après fusion (`NOT_RUN`, attend l'accès SSH) : le lendemain à 08:00, lire `✅ Accès invités` dans le journal du cron. Puis, sur une copie du dépôt hors du checkout de déploiement, ajouter un invité échu et vérifier la sortie 3 de `guest_access.py`.
- [ ] 4.5 Avant le premier `ready: true` : retirer automatiquement les comptes OpenWebUI échus. Il faut un accès administrateur OpenWebUI lisible par le cron, donc un secret de plus sur TrueNAS ; inutile tant qu'aucune application n'est ouverte.
