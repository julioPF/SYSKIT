# SYSKIT

Outil en ligne de commande pour macOS, en zsh et Python : analyse du système et recherche de failles de sécurité. Il lit la configuration du Mac et ne modifie rien.

**Statut :** en développement. Deux modules sont disponibles sur les 25 prévus :

| Module | Contenu |
|---|---|
| `os` | Version de macOS, noyau, durée depuis le démarrage |
| `integrity` | SIP, Gatekeeper, volume système scellé, démarrage sécurisé |

## Installation

Il faut macOS 14 ou plus et Python 3.9 ou plus. Si Python manque :

```bash
xcode-select --install
```

Puis :

```bash
git clone https://github.com/julioPF/SYSKIT.git
cd SYSKIT
./syskit doctor
```

## Utilisation

```bash
./syskit scan
```

| Commande | Effet |
|---|---|
| `syskit scan` | Système et sécurité |
| `syskit info` | Système seulement |
| `syskit audit` | Sécurité seulement |
| `syskit list` | Modules disponibles |
| `syskit doctor` | Vérifie Python, les droits et les outils |

`syskit help` décrit les options, dont `--only`, `--skip`, `--quiet` et `--fail-on`.

## Lire le résultat

- Un contrôle impossible à faire est affiché **NON VÉRIFIÉ**, avec la raison. Il ne compte jamais comme réussi.
- Le **score** porte sur les contrôles effectués ; la **couverture** indique leur part. `--fail-on` ne réagit pas aux contrôles non vérifiés.

## Développement

```bash
python3 -m unittest discover -s tests -t .
```

- [Architecture et modules](docs/superpowers/specs/2026-12-26-syskit-design.md)
- [Plan de l'étape 1](docs/superpowers/plans/2026-12-26-syskit-etape-1.md)
