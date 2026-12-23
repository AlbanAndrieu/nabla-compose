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
- [ ] 3.5 Documents Bababou : passerelle qui vérifie le JWT Access puis `invité → pièce → échéance` ; 401, 403, 410 et non-cache testés avec une pièce synthétique.

## 4. Exploitation

- [ ] 4.1 Ranger adresses et approbateurs dans Vaultwarden et matérialiser le fichier privé `0600`.
- [ ] 4.2 Planifier chaque jour `guest_access.py --check --fail-expired` et le retrait des accès échus, avec alerte.
- [ ] 4.3 Recette de bout en bout : ouverture, échéance, retrait anticipé, dépassement de budget.
