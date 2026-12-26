# syskit : architecture et modules

Cible : macOS 14 Sonoma. Ce document décrit quoi coder, le code reste à écrire.

## 1. Intention

`syskit` est un outil en ligne de commande pour macOS, écrit en zsh et en Python. Il dresse un état complet du Mac et signale ses failles de sécurité, avec pour chacune une preuve et une correction.

Usage supposé : auditer ses propres machines.

**Objectifs**
- Une seule commande donne l'état du système et la liste des failles, triées par gravité.
- Chaque résultat est compréhensible et vérifiable : ce qui a été lu, pourquoi c'est un problème, comment le corriger.
- Ajouter un contrôle ne demande de toucher qu'à un domaine.

**Hors périmètre**
- Linux et Windows.
- Corriger automatiquement : syskit affiche la commande, il ne la lance pas.
- Remplacer un antivirus, scanner d'autres machines, tourner en permanence.

**Ce qui en ferait un échec**
- Afficher « tout va bien » pour un contrôle qui n'a pas pu être fait.
- Modifier le système, ou écrire un secret en clair dans un rapport.
- Noyer les vrais problèmes sous de fausses alertes.

## 2. Contraintes

| Contrainte | Conséquence |
|---|---|
| macOS 14 Sonoma d'abord, versions suivantes si possible | Voir « Particularités de Sonoma » ci-dessous |
| Apple Silicon et Intel | Tester `sysctl -n hw.optional.arm64` : `uname -m` répond `x86_64` dans un terminal ouvert avec Rosetta |
| Python n'est pas livré avec macOS | `/usr/bin/python3` n'est qu'un relais vers les Command Line Tools. syskit teste `xcode-select -p` avant de l'appeler, sinon macOS ouvre une fenêtre d'installation |
| Le Python d'Apple peut être en 3.9 | Code compatible 3.9, bibliothèque standard seule, règles en JSON (pas de `tomllib`) |
| Pas de commande `timeout` sur macOS | Le délai maximal est géré par une fonction zsh |
| Certaines lectures exigent root, d'autres l'accès complet au disque | Ce sont deux droits distincts : le rapport dit lequel manque |
| Homebrew refuse de tourner en root | Sous `sudo`, `brew` est lancé au nom de `$SUDO_USER` |
| Lire Bureau, Documents ou Téléchargements ouvre une demande d'autorisation | Ces dossiers ne sont jamais parcourus |

### Particularités de Sonoma

- **Correctifs :** Apple ne corrige en général que les trois dernières versions de macOS. Sonoma en est probablement sorti : à vérifier sur le site d'Apple. Le module `updates` doit donc signaler une version de macOS qui n'est plus suivie, et pas seulement les mises à jour en attente.
- **XProtect :** lire la version dans `/Library/Apple/System/Library/CoreServices/XProtect.bundle/Contents/Info.plist`. La commande `xprotect` n'arrive qu'avec macOS 15.
- **`jq` n'est pas fourni :** lire le JSON avec Python.
- **zsh 5.9** est fourni, avec les modules `zsh/datetime` et `zsh/zselect`, utiles pour le délai maximal.

## 3. Approches envisagées

| Approche | Pour | Contre |
|---|---|---|
| **A. zsh collecte, Python analyse (retenue)** | Chaque langage fait ce qu'il fait bien ; l'analyse se teste sans Mac | Un format d'échange à maintenir |
| B. Tout en zsh, Python pour le rapport | Moins de pièces | Analyser du texte et des plist en zsh est fragile et difficile à tester |
| C. Tout en Python, zsh comme simple lanceur | Un seul langage | zsh ne sert presque plus à rien, alors que le projet veut les deux |

Précision par rapport à la première idée : zsh ne fabrique pas de JSON. Il enregistre la **sortie brute** de chaque commande, et Python l'interprète. On évite ainsi les erreurs d'échappement, et une sortie enregistrée sur un vrai Mac devient directement un cas de test.

## 4. Vue d'ensemble

```
 syskit (zsh)          options, droits, dossier temporaire
    |
    v
 collectors/*.zsh      lancent les commandes macOS, en lecture seule
    |
    v
 dossier brut          manifest.tsv + une sortie par commande (temporaire, 0700)
    |
    v
 parsers/*.py          texte / plist / JSON  ->  faits
    |
    v
 checks/*.py           faits + rules/*.json  ->  résultats
    |
    v
 scan.json             enregistré (0600)
    |
    +--> terminal | HTML | JSON | Markdown | diff
```

```
SYSKIT/
├── syskit                     # point d'entrée zsh
├── lib/
│   ├── ui.zsh                 # couleurs, progression, messages
│   ├── env.zsh                # version de macOS, puce, Python, root, utilisateur visé
│   ├── main.zsh               # commandes et options
│   └── run.zsh                # run_cmd : délai, code retour, manifeste
├── collectors/
│   ├── system/                # un fichier par module, voir § 6
│   └── security/
├── syskit_core/
│   ├── cli.py                 # appelé par le script zsh
│   ├── models.py              # Fact, Finding, Scan
│   ├── snapshot.py            # lecture du dossier brut
│   ├── parsers/               # un fichier par module
│   ├── checks/                # un fichier par module de sécurité
│   ├── secrets.py             # recherche de secrets (voir § 8)
│   ├── scoring.py
│   ├── store.py               # historique des analyses
│   ├── diff.py
│   ├── online.py              # seul fichier autorisé à utiliser le réseau
│   └── report/                # terminal.py, html.py, json.py, markdown.py
├── rules/                     # un JSON par module : gravité, seuils, conseils
├── tests/
│   ├── fixtures/              # sorties de ton Mac, anonymisées
│   ├── test_run_cmd.py        # exécution des commandes en zsh
│   ├── test_core.py           # analyse Python
│   └── test_command.py        # syskit complet, avec de fausses commandes macOS
└── docs/ARCHITECTURE.md
```

## 5. Contrats entre les parties

### Collecteur zsh → Python

Un collecteur ne fait qu'appeler `run_cmd` :

```zsh
# run_cmd <id> <droit requis> <délai en s> <commande...>
run_cmd encryption.filevault  none 10  fdesetup status
run_cmd privacy.tcc           fda  10  sqlite3 -readonly "$TCC_DB" "$TCC_QUERY"
run_cmd ssh.effective         root 10  sshd -T
```

`run_cmd` écrit `raw/<id>.out`, `raw/<id>.err` et une ligne de `manifest.tsv` :

`id ⇥ droit ⇥ statut ⇥ code retour ⇥ durée en ms`

Le statut vaut `ok`, `failed`, `timeout`, `missing` (commande absente) ou `denied` (droit manquant). Une commande qui échoue n'arrête jamais l'analyse.

### Résultat d'un contrôle

```json
{
  "id": "SSH-002",
  "module": "ssh",
  "status": "fail",
  "severity": "high",
  "title": "Connexion SSH par mot de passe autorisée",
  "evidence": "passwordauthentication yes",
  "why": "Le Mac est exposé aux essais de mots de passe.",
  "fix": "Ajouter « PasswordAuthentication no » dans /etc/ssh/sshd_config.d/",
  "needs": null
}
```

- `status` : `pass`, `fail`, `unknown` (non vérifié) ou `not_applicable`.
- `severity` : `critical`, `high`, `medium`, `low` ou `info`.
- `needs` : `root`, `fda` ou `null`. Toujours expliqué quand le statut est `unknown`.

**Règle centrale : une donnée absente ou illisible donne `unknown`, jamais `pass`.**

La logique d'un contrôle est en Python. Sa gravité, ses seuils et ses textes sont dans `rules/<module>.json`, modifiables sans toucher au code.

## 6. Modules

Chaque module se compose de :
- `collectors/<system|security>/<module>.zsh` : les appels à `run_cmd` ;
- `syskit_core/parsers/<module>.py` : la lecture des sorties ;
- pour la sécurité, `syskit_core/checks/<module>.py` et `rules/<module>.json`.

Les commandes marquées † sont à essayer d'abord à la main sur ton Mac : leur sortie ou les droits exigés varient selon la version de macOS.

### Système (`syskit info`)

| Module | Contenu | Sources principales |
|---|---|---|
| `hardware` | Modèle, puce, mémoire, batterie et cycles | `system_profiler -json`, `sysctl` |
| `os` | Version, build, durée depuis le démarrage | `sw_vers`, `uname`, `sysctl kern.boottime` |
| `performance` | Charge, pression mémoire, swap, processus gourmands | `vm_stat`, `memory_pressure`, `sysctl vm.swapusage`, `ps` |
| `storage` | Volumes, espace libre, état SMART, instantanés | `df`, `diskutil`, `tmutil listlocalsnapshots /` |
| `network` | Interfaces, DNS, proxy, routes | `ifconfig`, `scutil --dns`, `scutil --proxy`, `netstat -rn` |
| `software` | Applications, paquets Homebrew, pip et npm globaux | `system_profiler SPApplicationsDataType -json`, `brew list --versions` |
| `crashes` | Plantages et kernel panics récents | Noms et dates dans `DiagnosticReports` |

`ps` est appelé avec le nom du programme seul, sans arguments : ils contiennent parfois des mots de passe.

### Sécurité (`syskit audit`)

| Module | Contrôles | Sources principales |
|---|---|---|
| `integrity` | SIP actif, Gatekeeper actif, volume système scellé, niveau de démarrage sécurisé | `csrutil status`, `csrutil authenticated-root status`, `spctl --status`, `system_profiler SPiBridgeDataType` (Apple Silicon), variable NVRAM `AppleSecureBootPolicy` (Intel avec puce T2) |
| `encryption` | FileVault actif, sauvegardes Time Machine chiffrées | `fdesetup status`, `tmutil destinationinfo` † |
| `updates` | Mises à jour automatiques actives, correctifs en attente, âge des données XProtect | `com.apple.SoftwareUpdate.plist`, `Info.plist` de XProtect † |
| `accounts` | Connexion automatique, compte invité, nombre d'administrateurs, compte root actif, verrouillage de l'écran | `dscl`, préférences `loginwindow`, `sysadminctl -screenLock status` † |
| `sudo` | `NOPASSWD`, règles trop larges, droits de `/etc/sudoers.d` | `/etc/sudoers` (root) |
| `ssh` | Service actif, mot de passe, connexion root, droits de `~/.ssh`, clés privées sans phrase secrète, `authorized_keys` | `sshd -T` (root), sinon fichiers de configuration ; `ssh-keygen -y` |
| `firewall` | Pare-feu applicatif, mode furtif, exceptions | `socketfilterfw` |
| `ports` | Services en écoute, distinction entre local et toutes interfaces | `lsof -nP -iTCP -sTCP:LISTEN`, `lsof -nP -iUDP` |
| `sharing` | Partage de fichiers, d'écran, gestion à distance, AirDrop ouvert à tous | `launchctl print-disabled system`, `sharing -l`, `defaults` † |
| `persistence` | LaunchAgents et LaunchDaemons, cron, éléments d'ouverture ; programme non signé, absent ou modifiable par tous | plist de lancement, `crontab -l`, `codesign`, `sfltool dumpbtm` † (root) |
| `extensions` | Extensions noyau tierces, extensions système | `kmutil showloaded`, `systemextensionsctl list` |
| `privacy` | Applications ayant l'accès complet au disque, l'accessibilité, l'enregistrement d'écran, le micro ou la caméra | `TCC.db` (accès complet au disque) |
| `profiles` | Profils de configuration, inscription MDM, autorités racines ajoutées | `profiles` †, `security dump-trust-settings -d` |
| `permissions` | SUID hors système, dossiers du `PATH` modifiables par tous, droits du dossier personnel | `find` limité à `/usr/local`, `/opt`, `/Library`, `/Applications`, `/Users/Shared` |
| `netconfig` | DNS ou proxy inattendu, `/etc/hosts` modifié, Wi-Fi ouvert ou WEP | `scutil`, `/etc/hosts`, `system_profiler SPAirPortDataType` † |
| `secrets` | Clés et jetons en clair dans les historiques, les fichiers de configuration du shell et ceux des outils cloud | Lecture directe par Python, liste fermée de fichiers |
| `docker` | API exposée sur le réseau, conteneurs privilégiés, socket monté | `docker info`, `docker inspect`, uniquement si Docker tourne |
| `vulns` | Failles connues des paquets pip et npm globaux ; paquets Homebrew en retard | `--online` seulement : API OSV.dev, `brew outdated` |

### Contrôles à coder

Gravités proposées, à ajuster dans `rules/`.

| Identifiant | Échec si… | Gravité |
|---|---|---|
| INT-001 | SIP désactivé ou en configuration personnalisée | critique |
| INT-002 | Gatekeeper désactivé | élevé |
| INT-003 | Volume système non scellé | élevé |
| INT-004 | Démarrage sécurisé réduit (élevé s'il est désactivé) | moyen |
| ENC-001 | FileVault désactivé | critique |
| ENC-002 | Sauvegarde Time Machine non chiffrée | moyen |
| UPD-001 | Version de macOS qui n'est plus corrigée | élevé |
| UPD-002 | Correctif de sécurité en attente | élevé |
| UPD-003 | Mises à jour automatiques désactivées | moyen |
| UPD-004 | Données XProtect anciennes | moyen |
| ACC-001 | Connexion automatique active | élevé |
| ACC-002 | Compte root activé | élevé |
| ACC-003 | Pas de mot de passe demandé au réveil | élevé |
| ACC-004 | Compte invité actif | faible |
| ACC-005 | Plusieurs administrateurs | faible |
| SUD-001 | Règle `NOPASSWD` | élevé |
| SUD-002 | Fichier sudoers modifiable par un autre compte que root | critique |
| SSH-001 | Connexion root autorisée | élevé |
| SSH-002 | Connexion par mot de passe autorisée, service actif | élevé |
| SSH-003 | `~/.ssh` ou clé privée lisible par d'autres | élevé |
| SSH-004 | Clé privée sans phrase secrète | moyen |
| FW-001 | Pare-feu désactivé | moyen |
| FW-002 | Mode furtif désactivé | faible |
| PORT-001 | Service en écoute sur toutes les interfaces | moyen |
| SHR-001 | Partage d'écran ou gestion à distance actifs | moyen |
| SHR-002 | Dossier partagé accessible aux invités | élevé |
| PER-001 | Élément lancé au démarrage modifiable par tous | critique |
| PER-002 | Élément lancé au démarrage non signé | moyen |
| PER-003 | Élément dont le programme n'existe plus | faible |
| EXT-001 | Extension noyau tierce chargée | moyen |
| PRV-001 | Application non signée avec un accès sensible | élevé |
| PRO-001 | Autorité racine ajoutée | élevé |
| PRM-001 | Programme SUID root hors du système | élevé |
| PRM-002 | Dossier du `PATH` modifiable par tous | élevé |
| NET-001 | Proxy configuré ou `/etc/hosts` modifié | moyen |
| NET-002 | Wi-Fi ouvert ou WEP | élevé |
| SEC-001 | Clé ou jeton en clair | élevé |
| DOC-001 | API Docker exposée sur le réseau | critique |
| DOC-002 | Conteneur privilégié ou socket Docker monté | élevé |
| VUL-001 | Paquet avec une faille connue | selon OSV |

### Sorties déjà relevées

Pour `integrity` et `os`, relevées sur macOS 15 et 26. À confirmer sur Sonoma.

| Commande | Réponse |
|---|---|
| `csrutil status` | `System Integrity Protection status: disabled.` |
| `csrutil authenticated-root status` | `Authenticated Root status: enabled` |
| `spctl --status` | `assessments enabled` |
| `system_profiler SPiBridgeDataType` (Apple Silicon) | `Secure Boot: Permissive Security` |
| `nvram 94b73556-2197-4702-82a8-3e1337dafbfb:AppleSecureBootPolicy` (Intel) | `%02` maximal, `%01` moyen, `%00` aucun (d'après la documentation) ; `data was not found` et code 1 si la variable n'existe pas |
| `sysctl -n kern.boottime` | `{ sec = 1798286035, usec = 0 } Sat Dec 26 11:53:55 2026` |
| `sw_vers` | `ProductName:`, `ProductVersion:` et `BuildVersion:`, suivis de tabulations |

**Limite de `vulns` :** la correspondance entre paquets Homebrew et CVE n'est pas fiable. La v1 signale donc les versions en retard, sans affirmer qu'elles sont vulnérables.

## 7. Commandes

```
syskit scan                      # info + audit, résumé, puis enregistrement
syskit info                      # système seulement
syskit audit                     # sécurité seulement
syskit list                      # modules et droits nécessaires
syskit report [--format html|json|md] [--output FICHIER] [SCAN]
syskit diff [ANCIEN NOUVEAU]     # par défaut, les deux dernières analyses
syskit doctor                    # Python, droits et outils disponibles

Options de scan, info et audit :
  --only a,b | --skip a,b        choisir les modules
  --online                       autoriser le réseau (module vulns)
  --fail-on GRAVITÉ              code retour 1 à partir de cette gravité
  --no-save | --quiet | --no-color
```

Codes retour : `0` analyse terminée, `1` seuil `--fail-on` atteint, `2` erreur d'usage, `3` environnement inutilisable.

Aperçu (exemple fictif) :

```
syskit · macOS 14 · Apple Silicon · sans root

 CRITIQUE  INT-001  SIP est désactivé
           preuve   System Integrity Protection status: disabled.
           corriger redémarrer en mode Récupération, puis « csrutil enable »

 ÉLEVÉ     SSH-002  Connexion SSH par mot de passe autorisée

 NON VÉRIFIÉ (3)    sudo (root), privacy (accès complet au disque), ...

 Score 50/100 · couverture 87 %
```

### Score

- Poids : critique 20, élevé 10, moyen 4, faible 1, info 0.
- Score = part du poids des contrôles réussis parmi ceux réellement effectués.
- Un échec critique plafonne le score à 50.
- La couverture, soit la part des contrôles applicables réellement effectués, est toujours affichée à côté.

### Exceptions

`~/.config/syskit/ignore.json` associe l'identifiant d'un contrôle à une raison obligatoire. Un résultat ignoré ne compte plus dans le score, mais reste visible dans une section à part.

## 8. Sécurité de syskit lui-même

- **Lecture seule.** Aucune commande d'un collecteur ne change un réglage.
- **Pas d'élévation automatique.** L'utilisateur choisit de lancer `sudo syskit scan`. L'analyse porte alors sur `$SUDO_USER`, et les fichiers créés lui appartiennent.
- **`PATH` fixe** (`/usr/bin:/bin:/usr/sbin:/sbin`). Homebrew et Docker sont cherchés à des chemins connus et lancés sans les droits root.
- **Secrets.** Python lit ces fichiers directement, pour que leur contenu ne passe jamais par le dossier brut. Un résultat ne contient que le type, le fichier et la ligne.
- **Plist de lancement.** Les variables d'environnement, qui peuvent contenir des jetons, sont écartées à la lecture.
- **Dossier brut** créé par `mktemp -d`, en 0700, supprimé à la fin, y compris après Ctrl-C.
- **HTML** : toute valeur est échappée et le fichier est autonome, sans ressource externe.
- **Réseau** : rien sans `--online`. Avec cette option, OSV.dev reçoit seulement les noms et versions de paquets ; `brew` contacte ses propres serveurs.

Les analyses vont dans `~/Library/Application Support/syskit/scans/`. Elles décrivent les points faibles du Mac : ne pas les publier.

## 9. Tests

- **Analyseurs et contrôles :** `unittest` sur des sorties enregistrées. Chaque contrôle couvre au moins réussite, échec et donnée absente.
- **zsh :** `zsh -n` sur chaque fichier, tests de `run_cmd` (délai, échec, commande absente) avec de fausses commandes.
- **Bout en bout :** de fausses commandes (`csrutil`, `sw_vers`…) placées en tête du `PATH` pendant les tests.
- **Sur ton Mac :** les commandes †, l'accès complet au disque et le mode `sudo`. GitHub Actions ne propose plus de machine Sonoma.

## 10. Ordre de réalisation

1. **Socle :** `syskit`, `lib/`, manifeste, modèles, rapport terminal, `doctor`, et deux modules pour valider la chaîne (`os`, `integrity`).
2. **Sécurité essentielle :** `encryption`, `updates`, `accounts`, `firewall`, `ssh`, `sudo`, `ports`, `sharing`.
3. **Système :** les six modules restants.
4. **Sécurité avancée :** `persistence`, `extensions`, `privacy`, `profiles`, `permissions`, `netconfig`, `secrets`, `docker`.
5. **Exploitation :** HTML, Markdown, historique, `diff`, exceptions.
6. **En ligne :** `vulns`.

Chaque étape donne un outil utilisable.

## 11. À décider en codant

Les seuils exacts, le style du rapport HTML et les expressions de détection des secrets.
