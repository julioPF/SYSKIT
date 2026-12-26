# Détection de l'environnement : macOS, puce, droits, Python.

env_detect() {
  if [[ $(uname -s) != Darwin ]]; then
    ui_error "syskit fonctionne uniquement sous macOS."
    return 3
  fi
  typeset -g SYSKIT_MACOS=$(sw_vers -productVersion)
  # uname -m répond x86_64 dans un terminal ouvert avec Rosetta.
  typeset -g SYSKIT_ARCH=x86_64
  [[ $(sysctl -n hw.optional.arm64 2>/dev/null) == 1 ]] && SYSKIT_ARCH=arm64
  typeset -gi SYSKIT_IS_ROOT=$(( EUID == 0 )) SYSKIT_HAS_FDA=0
  # Seule une vraie lecture révèle l'accès complet au disque : les droits du fichier ne suffisent pas.
  head -c 1 "/Library/Application Support/com.apple.TCC/TCC.db" >/dev/null 2>&1 && SYSKIT_HAS_FDA=1

  if [[ $SYSKIT_MACOS == <->* ]] && (( ${SYSKIT_MACOS%%.*} < 14 )); then
    ui_warn "syskit est prévu pour macOS 14 et plus (ici $SYSKIT_MACOS)."
  fi
  return 0
}

# Un Python par ligne, par ordre de préférence.
env_python_candidates() {
  local dev
  # /usr/bin/python3 est évité : sans les Command Line Tools, il ouvre une fenêtre d'installation.
  dev=$(xcode-select -p 2>/dev/null) && print -r -- $dev/usr/bin/python3
  # En root, ne pas exécuter un Python modifiable par un compte ordinaire.
  (( SYSKIT_IS_ROOT )) || print -rl -- /opt/homebrew/bin/python3 /usr/local/bin/python3
}

# Remplit SYSKIT_PYTHON, ou échoue si aucun Python 3.9+ n'est disponible.
env_find_python() {
  local candidate
  typeset -g SYSKIT_PYTHON=
  for candidate in ${(f)"$(env_python_candidates)"}; do
    [[ -x $candidate ]] || continue
    if "$candidate" -I -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
      SYSKIT_PYTHON=$candidate
      return 0
    fi
  done
  return 1
}
