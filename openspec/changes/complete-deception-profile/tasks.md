# Tâches — Réception du profil DECEPTION et des transitions TrueNAS

## 1. Résidus à réceptionner

- [ ] 1.1 [TP-01] Compléter l'inventaire runtime en lecture seule : Apps/VM/crons/autostarts/exports/datasets/chiffrement/capacité ; joindre Catalogue V2, révisions et acteurs réels. Audit source déjà codé ; réception exhaustive NOT_RUN.
- [ ] 1.2 [TP-02] Recevoir la fermeture transitive, les exclusions et le budget CPU/RAM/disque à partir d'un inventaire frais ; tests de dépendance/plan négatif et zéro App hors liste. Preview/delta déjà codés.
- [ ] 1.3 [TP-03] Raccorder tous les chemins de démarrage/reprise non classés à la garde ; concevoir writer atomique, verrou exclusif, marqueur persistant et rollback boot environment ; tester perte du pool/état, concurrence et interruption en fixture. **23/12, CODED/TESTED hors ligne :** déployeurs et reprises raccordés à la garde, inventaire des scripts contrôlé en CI, writer testé sur fixture ([détail](../../../docs/runbooks/truenas-operational-profiles.md#sixième-incrément--writer-transactionnel-et-couverture-des-déployeurs-2312)). **24/12, CODED/TESTED hors ligne :** les quatre exceptions `OPEN` sont closes ; plus aucun script connu du dépôt ne démarre une charge TrueNAS sans garde ni exception motivée. Restent : recette de `run` et des refus sur le NAS (`NOT_RUN`, attend SSH), acteurs hors dépôt, persistance du marqueur et rollback boot environment réels.
- [ ] 1.4 [TP-04] Recevoir le pilote non sensible ECO ↔ DEVSECOPS avec arrêt gracieux, diff exact et rollback ; vérifier la continuité sans toucher aux fonctions critiques.
- [ ] 1.5 [TP-05 / TP-06] Vérifier exclusivité DECEPTION vs PRIVATE_AI, aucun dataset, copie de clé, identité, socket ou accès de production dans le guest ; cartographie des exports, sauvegardes, racines indépendantes et restauration. TP-05 autres modes hors de ce lot.
- [ ] 1.6 [TP-07] Répéter la recette négative sur version réellement installée, incluant toutes les voies de redémarrage, reboot/FAILED_SAFE, arrêt indépendant, absence de processus/flux résiduels et continuité. Le refus du 19/12 est un reçu partiel, pas une activation.
- [ ] 1.7 [TP-07 / HP-02 / HP-10] Recevoir les preuves indépendantes du lot workstation et de l'export ; revue opérateur explicite de la transition, de l'arrêt/rollback et de l'isolation. Lever BLOCKED seulement par une décision distincte au périmètre exact.

Les gates et reçus historiques restent dans la roadmap ; ne cocher qu'avec preuve au périmètre de la tâche. Aucune activation implicite.

Reprise 1.1 : [inventaire DECEPTION](../../../docs/recettes/h04-deception-inventory.md), capture décrite dans les
[préalables communs](../../../docs/recettes/README.md#captures-privées-communes). NOT_RUN sans SSH.
