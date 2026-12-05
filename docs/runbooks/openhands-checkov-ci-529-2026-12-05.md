# CI Checkov après fusion de la PR #529 (5 décembre 2026)

**Constat prouvé sur le HEAD 08718089c** : workflow Pre-commit
[47578073612](https://github.com/AlbanAndrieu/nabla-compose/actions/runs/47578073612)
terminé en échec après la fusion ; son job pre-commit était vert,
le job MegaLinter échouait sur **deux résultats Checkov** :

- `CKV_K8S_22` sur `tests/fixtures/openhands/rendered.yaml` : le chart expérimental
  Agent Canvas produit `readOnlyRootFilesystem: false`, exception de runtime
  actuellement déclarée dans `kubernetes/openhands/values.yaml`. Avant
  production, tester un rootfs lecture seule avec volumes dédiés et documenter
  les écritures nécessaires.
- `CKV2_K8S_6` sur **la même fixture seule** : elle ne contient que les quatre
  ressources issues de `helm template`. Le Namespace Restricted et sa
  `NetworkPolicy` deny-all sont fournis séparément par
  `kubernetes/openhands/namespace-policy.yaml`, vérifiés par
  `scripts/talos/prepare-openhands.py` et les tests.

**Correctif CI** : conserver Checkov actif pour les manifests réels.
Configurer MegaLinter en mode `list_of_files` pour appliquer l'exclusion
précise et unique `^tests/fixtures/openhands/rendered[.]yaml$`.
Ne pas modifier la fixture : ses octets sont contractuellement ceux
du chart verrouillé. Ne pas ajouter de `skip-check` global sur les deux règles.

**Contrôle anti-régression** :
`python3 -m unittest -q tests.test_openhands_checkov_scope_contract`.
Le rendu exact du chart et la cohérence du deny-all restent vérifiés par
`tests/test_openhands_talos_render.py` et
`tests/test_openhands_talos_candidate.py`.

**Statut** : CODED sur la branche Big Bang ; vérification indépendante
MegaLinter/CI sur son HEAD courant **NOT_RUN**. Le correctif ne peut
pas faire repasser rétroactivement le workflow de la PR #529 déjà fusionnée.
