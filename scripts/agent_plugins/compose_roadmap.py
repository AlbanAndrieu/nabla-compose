"""Extension pass-triage v1 de nabla-compose : faits de roadmap, rien d'autre (PT-01).

Le moteur commun (nabla-openclaw, devbox-pass-triage.py) n'exécute que les octets
commités de ce fichier, dont l'empreinte SHA-256 doit être épinglée dans PLUGINS :
toute modification change l'empreinte et exige une nouvelle revue.

Contrat : JSON sur stdin, JSON sur stdout, aucun fichier, réseau ni sous-processus.
Source : l'index `docs/roadmap.md` ; le portefeuille (plus de 64 Kio) dépasse la
limite d'entrée du moteur. L'extension ne décide ni du parcage, ni de l'accès
runtime, ni des portes : ces règles restent dans `scripts/agent-pass-triage.py`,
conservé jusqu'à la parité prouvée.
"""
import json
import re
import sys

SOURCE = "docs/roadmap.md"
ROW = re.compile(r"^\| \*\*(\d+)\*\* \| \*\*(H\d\d)\b")


def queue(text):
    """Chantiers numérotés de l'index, dans l'ordre : [(id, ligne)], ou None si l'ordre est ambigu."""
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        found = ROW.match(line)
        if found:
            rows.append((int(found[1]), found[2], number))
    ids = [ident for _, ident, _ in rows]
    # Rang non consécutif ou chantier en double : jamais de choix implicite.
    if not rows or [rank for rank, _, _ in rows] != list(range(1, len(rows) + 1)) or len(set(ids)) != len(ids):
        return None
    return [(ident, line) for _, ident, line in rows]


def main():
    request = json.load(sys.stdin)
    fact = {key: request[key] for key in ("schema", "plugin", "repo", "phase", "head", "base")}
    fact.update(status="NOT_RUN", candidates=[], checks=[])
    order = queue(request["sources"].get(SOURCE, ""))
    if order:
        ident, line = order[0]
        fact["status"] = "PASS"
        if request["phase"] == "collect":
            fact["candidates"] = [{"id": ident, "source": SOURCE, "line": line, "command_id": "inspect-roadmap"}]
        else:
            check = "priority-order" if request["phase"] == "validate" else "roadmap-source"
            fact["checks"] = [{"id": check, "status": "PASS", "source": SOURCE, "line": line}]
    print(json.dumps(fact))


if __name__ == "__main__":
    main()
