# syskit étape 1 (socle) : plan de réalisation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer `syskit scan`, `info`, `audit`, `list` et `doctor` avec les modules `os` et `integrity`.

**Architecture:** les collecteurs zsh enregistrent des sorties brutes et un `manifest.tsv` ; Python les transforme en faits et en résultats, puis affiche le rapport.

**Tech Stack:** zsh 5.9, Python 3.9+ (bibliothèque standard), `unittest`, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-26-syskit-design.md`

## Global Constraints

- macOS 14 et plus, Apple Silicon et Intel ; avertissement en dessous, code 3 hors macOS.
- Lecture seule, aucun accès réseau, aucune élévation automatique.
- Donnée absente ou illisible : `unknown`, jamais `pass`.
- Codes retour : 0 terminé, 1 seuil atteint, 2 erreur d'usage, 3 environnement inutilisable ou erreur interne.
- Dossier brut en 0700, supprimé à la fin et après Ctrl-C.
- Ne jamais lancer le relais `/usr/bin/python3`.
- Reporté aux étapes suivantes : enregistrement, `report`, `diff`, `--online`, `--no-save`, exceptions.

## Review Focus

1. Sortie inattendue d'une commande (nouvelle version de macOS) : `unknown` avec la sortie en preuve. Tâche 2.
2. Commande bloquée : arrêt au délai, analyse poursuivie. Tâche 1.
3. Ctrl-C pendant l'analyse : dossier temporaire supprimé, code 130. Tâche 3.
4. syskit appelé par un lien symbolique ou depuis un chemin avec espaces : il fonctionne. Tâche 3.
5. Caractères de contrôle dans une preuve : neutralisés à l'affichage. Tâche 2.

### Tâche 1 : exécution des commandes en zsh

**Files:** Create `lib/run.zsh` ; Test `tests/test_shell.py`

**Produces:** `run_cmd <id> <none|root|fda> <délai s> <commande...>`, qui utilise `SYSKIT_RAW` (dossier), `SYSKIT_IS_ROOT` et `SYSKIT_HAS_FDA` (0 ou 1). Ligne écrite : `id⇥droit⇥statut⇥code⇥ms`, code `-` si la commande n'a pas été lancée. Les `id` ont la forme `<module>.<clé>`.

- [ ] Tests : `ok` (sortie et code 0), `failed` (code 3 et stderr gardés), `missing`, `denied` pour root et fda, `timeout` en moins de 4 s avec un délai de 1 s sur `sleep 30`, arguments avec espaces transmis intacts. Les voir échouer.
- [ ] Implémenter : lancement en arrière-plan avec `LC_ALL=C` et stdin fermé, attente par `zselect`, TERM puis KILL.
- [ ] Tests verts, commit.

### Tâche 2 : analyse en Python

**Files:** Create `syskit_core/{__init__,models,snapshot,rules,scoring,engine,cli}.py`, `syskit_core/parsers/os.py`, `syskit_core/checks/integrity.py`, `syskit_core/report/terminal.py`, `rules/integrity.json` ; Test `tests/test_core.py`

**Produces:**
- `Fact(label: str, value: Optional[str], note: str = "")`, `Finding(id, module, status, severity, title, evidence, why, fix, needs)`, `Scan(facts: dict, findings: list)`
- `Snapshot.load(path)`, `.get(id) -> Capture(status, needs, code, out, err)` ; `status="absent"` si rien n'a été enregistré
- `parsers.<module>.parse(snapshot, now: float) -> list[Fact]`
- `checks.<module>.run(snapshot, rules, ctx: dict) -> list[Finding]`
- `scoring.score(findings) -> (Optional[int], Optional[int])` : score et couverture
- `cli.main(argv) -> int`, options `--raw --modules --arch --root --macos --quiet --color --fail-on`

| Contrôle | Gravité | Réussite | Échec |
|---|---|---|---|
| INT-001 SIP | critical | `status: enabled` | `disabled` ou `Custom Configuration` |
| INT-002 Gatekeeper | high | `assessments enabled` | `assessments disabled` |
| INT-003 volume système scellé | high | `Authenticated Root status: enabled` | `disabled` |
| INT-004 démarrage sécurisé | medium ; high si aucune protection | Full Security, `%02` | Reduced/Medium, `%01` ; Permissive/No, `%00` |

- [ ] Tests : chaque contrôle en réussite, échec, donnée absente et sortie inconnue ; score (poids, plafond à 50, `None` sans contrôle effectué, jamais 100 avec un échec) ; `--fail-on` ; module qui plante, transformé en `unknown` ; caractères de contrôle neutralisés. Les voir échouer.
- [ ] Implémenter, tests verts sous 3.9 et 3.13, commit.

### Tâche 3 : commande `syskit`

**Files:** Create `syskit`, `lib/{ui,env,main}.zsh`, `collectors/system/os.zsh`, `collectors/security/integrity.zsh` ; Test `tests/test_shell.py`

**Produces:** `syskit_main "$@"`. Chaque collecteur commence par `# desc:` et `# droits:`, lus par `syskit list`. `doctor` redéfinit `run_cmd` pour vérifier que les outils de chaque collecteur existent. `env_python_candidates` liste les Python possibles ; en root, seul celui d'Apple est accepté.

- [ ] Tests avec de fausses commandes macOS : scan complet, `--only`, `--skip`, erreurs d'usage (code 2), hors macOS (code 3), Python absent (code 3), `--fail-on` (code 1), lien symbolique et chemin avec espaces, Ctrl-C. Les voir échouer.
- [ ] Implémenter, tests verts, commit.

### Tâche 4 : vérification sur macOS

**Files:** Create `.github/workflows/ci.yml`, `.gitignore` ; Modify `README.md`, spec

- [ ] Workflow : tests, `doctor`, `scan` et sorties brutes des commandes d'`integrity`, sur runners macOS.
- [ ] Lire les journaux, corriger les analyseurs d'après les vraies sorties, mettre la spec à jour.
- [ ] README : installation, usage, limites. Commit et push.
