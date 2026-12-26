# Commandes et options de syskit.

typeset -g  SYSKIT_RAW=
typeset -gi SYSKIT_QUIET=0

main_usage() {
  cat <<'USAGE'
syskit : analyse du système et recherche de failles de sécurité (macOS)

  syskit scan      système et sécurité
  syskit info      système seulement
  syskit audit     sécurité seulement
  syskit list      modules disponibles
  syskit doctor    vérifier Python, les droits et les outils

Options de scan, info et audit :
  --only a,b            limiter à ces modules
  --skip a,b            exclure ces modules
  --fail-on GRAVITÉ     code retour 1 à partir de cette gravité
                        (critical, high, medium, low, info)
  --quiet               n'afficher que les problèmes
  --no-color            désactiver les couleurs

Codes retour : 0 terminé, 1 seuil atteint, 2 erreur d'usage, 3 erreur d'exécution
USAGE
}

syskit_main() {
  emulate -L zsh
  setopt extended_glob
  local command=${1:-help}
  (( $# )) && shift
  if (( ${@[(I)-h|--help]} )); then command=help; fi

  case $command in
    help|-h|--help) main_usage ;;
    scan)  main_scan "system security" "$@" ;;
    info)  main_scan system "$@" ;;
    audit) main_scan security "$@" ;;
    list|doctor)
      if (( $# )); then ui_error "$command n'accepte pas d'argument."; return 2; fi
      main_$command ;;
    *) ui_error "commande inconnue : $command (voir syskit help)"; return 2 ;;
  esac
}

main_list() {
  local category file
  for category in system security; do
    print -r -- "[$category]"
    for file in $SYSKIT_ROOT/collectors/$category/*.zsh(N); do
      printf '  %-14s %s (droits : %s)\n' ${file:t:r} \
        "$(sed -n 's/^# desc: //p' "$file")" "$(sed -n 's/^# droits: //p' "$file")"
    done
  done
}

main_scan() {
  local category value
  local -a categories=(${=1}) available selected only skip flags unknown
  local fail_on=
  local -i color=0
  [[ -t 1 && -z $NO_COLOR ]] && color=1
  shift

  while (( $# )); do
    case $1 in
      --only|--skip|--fail-on)
        if (( $# < 2 )); then ui_error "$1 attend une valeur."; return 2; fi
        value=$2
        case $1 in
          --only) only+=(${(s:,:)value}) ;;
          --skip) skip+=(${(s:,:)value}) ;;
          --fail-on) fail_on=$value ;;
        esac
        shift 2 ;;
      --only=*|--skip=*|--fail-on=*) set -- "${1%%=*}" "${1#*=}" "${@:2}" ;;
      --quiet) SYSKIT_QUIET=1; shift ;;
      --no-color) color=0; shift ;;
      *) ui_error "option inconnue : $1"; return 2 ;;
    esac
  done
  if [[ -n $fail_on && $fail_on != (critical|high|medium|low|info) ]]; then
    ui_error "gravité inconnue : $fail_on (critical, high, medium, low ou info)"
    return 2
  fi

  for category in $categories; do
    available+=($SYSKIT_ROOT/collectors/$category/*.zsh(N:t:r))
  done
  unknown=(${only:|available} ${skip:|available})
  if (( $#unknown )); then
    ui_error "module absent de cette commande : ${(j:, :)unknown} (voir syskit list)"
    return 2
  fi
  selected=($available)
  (( $#only )) && selected=(${available:*only})
  selected=(${selected:|skip})
  if (( ! $#selected )); then ui_error "aucun module à lancer."; return 2; fi

  env_detect || return
  if ! env_find_python; then
    ui_error "Python 3.9 ou plus est introuvable. Pour l'installer : xcode-select --install"
    return 3
  fi

  umask 077
  if ! SYSKIT_RAW=$(mktemp -d "${${TMPDIR:-/tmp}%/}/syskit.XXXXXXXX"); then
    ui_error "impossible de créer un dossier temporaire."
    return 3
  fi
  trap 'main_abort 130' INT
  trap 'main_abort 143' TERM
  trap 'main_abort 129' HUP

  local module
  for module in $selected; do
    ui_progress "Analyse : $module"
    main_collect $module
  done
  ui_progress ""

  (( color )) && flags+=(--color)
  (( SYSKIT_QUIET )) && flags+=(--quiet)
  (( SYSKIT_IS_ROOT )) && flags+=(--root)
  [[ -n $fail_on ]] && flags+=(--fail-on $fail_on)
  # -I : ignore PYTHONPATH et le dossier courant. -B : aucun fichier écrit dans le dépôt.
  "$SYSKIT_PYTHON" -I -B -c \
    'import sys; sys.path.insert(0, sys.argv.pop(1)); from syskit_core.cli import main; sys.exit(main())' \
    "$SYSKIT_ROOT" --raw "$SYSKIT_RAW" --modules ${(j:,:)selected} \
    --arch $SYSKIT_ARCH --macos "$SYSKIT_MACOS" $flags
  local -i code=$?
  main_cleanup
  return $code
}

# Dans une fonction, pour que les variables d'un collecteur ne débordent pas.
main_collect() {
  local file
  for file in $SYSKIT_ROOT/collectors/*/$1.zsh; do source $file; done
}

main_cleanup() {
  [[ -n $SYSKIT_RAW ]] && rm -rf -- "$SYSKIT_RAW"
  SYSKIT_RAW=
}

main_abort() {
  (( SYSKIT_CHILD )) && kill -KILL $SYSKIT_CHILD 2>/dev/null
  main_cleanup
  exit $1
}

main_doctor() {
  env_detect || return
  local -i code=0
  print -r -- "macOS    $SYSKIT_MACOS ($SYSKIT_ARCH)"
  if env_find_python; then
    print -r -- "Python   $("$SYSKIT_PYTHON" -I -c 'import platform; print(platform.python_version())') ($SYSKIT_PYTHON)"
  else
    print -r -- "Python   introuvable : xcode-select --install"
    code=3
  fi
  (( SYSKIT_IS_ROOT )) && print "Root     oui" || print "Root     non (sudo syskit scan pour tout vérifier)"
  (( SYSKIT_HAS_FDA )) && print "Disque   accès complet" || print "Disque   accès complet non accordé au terminal"

  # Les collecteurs sont relus avec un run_cmd qui note seulement les outils utilisés.
  local -aU tools
  local file tool
  run_cmd() { tools+=($4) }
  for file in $SYSKIT_ROOT/collectors/*/*.zsh; do main_collect ${file:t:r}; done
  print "Outils"
  for tool in ${(o)tools}; do
    whence -p -- $tool >/dev/null && print -r -- "  ok      $tool" || print -r -- "  absent  $tool"
  done
  return $code
}
