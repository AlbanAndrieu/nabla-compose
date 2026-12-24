# H18 — inventaire HAOS cohérent

## Item

Rang 8, H18 P1 ; tâches OpenSpec `receive-haos-iot-h19-h18` 1.2/1.3 ouvertes.
Les références incohérentes sont refusées avant création de l'export privé.

## Préconditions

Réception H19 préalable ; propriétaire / Workstation autorisé à lire HAOS.
Script revu copié dans l'app Terminal HAOS, registres accessibles en lecture.
Aucun jeton ni registre brut dans Git ; pas de nouveau périphérique ni achat.

## Commandes

Dans le clone, test hors ligne :

```bash
uv run pytest -q tests/test_haos_iot_inventory.py
```

Dans l'app Terminal officielle HAOS, lecture seule et compteurs uniquement :

```bash
bash /config/export-haos-iot-inventory.sh --scope haos-main --check
```

Le scope est l'identifiant stable de cette instance, pas son adresse IP.
Pour rapprochement privé approuvé, utiliser `--output` avec un nouveau chemin
privé `.json` (mode 0600). Réutiliser le runbook HAOS et le contrat d'inventaire
existant ; aucun import NetBox ni actionneur commandé par cette recette.

## Critères d'acceptation

- Références d'intégrations et parents cohérentes ; aucun conflit silencieux.
- En cas d'incohérence : code 1, `NOT_VERIFIED`, aucun export créé.
- Export valide : `REVIEW_REQUIRED`, aucun protocole radio inventé pour
  Overkiz ou une intégration mixte, aucune donnée secrète dans la sortie.
- Rapprochement privé HAOS/NetBox/Scanopy/ntopng et jointure OWNER à recevoir
  séparément ; registre présent ne prouve pas une lecture physique.

## Reçu

NOT_RUN : pas de capture HAOS ni d'accès privé depuis la devbox.
Propriétaire / Workstation renseigne UTC, SHA, versions et résultats après
H19 et autorisation de lecture. Les tâches 1.2/1.3 restent ouvertes.
