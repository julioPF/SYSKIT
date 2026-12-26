# Exécution des commandes système et enregistrement de leur sortie brute.

zmodload zsh/datetime zsh/zselect

typeset -gi SYSKIT_CHILD=0   # commande en cours, arrêtée en cas de Ctrl-C

# run_cmd <id> <none|root|fda> <délai en s> <commande...>
#
# Écrit $SYSKIT_RAW/<id>.out, <id>.err et une ligne de manifest.tsv :
#   id  droit  statut  code  durée_ms
# Statuts : ok, failed, timeout, missing, denied. Ne fait jamais échouer l'appelant.
run_cmd() {
  emulate -L zsh
  setopt no_monitor no_bg_nice no_notify
  local id=$1 needs=$2 tool
  local -i limit=$3
  shift 3

  if [[ $needs == root ]] && (( ! SYSKIT_IS_ROOT )) ||
     [[ $needs == fda  ]] && (( ! SYSKIT_HAS_FDA )); then
    _run_record $id $needs denied - 0
    return 0
  fi
  if ! tool=$(whence -p -- $1); then
    _run_record $id $needs missing - 0
    return 0
  fi

  local -F start=$EPOCHREALTIME
  local -i code timed_out=0
  LC_ALL=C "$tool" "${@:2}" </dev/null >$SYSKIT_RAW/$id.out 2>$SYSKIT_RAW/$id.err &
  SYSKIT_CHILD=$!

  # macOS n'a pas de commande « timeout ».
  while kill -0 $SYSKIT_CHILD 2>/dev/null; do
    if (( EPOCHREALTIME - start >= limit )); then
      timed_out=1
      kill -TERM $SYSKIT_CHILD 2>/dev/null
      zselect -t 50
      kill -KILL $SYSKIT_CHILD 2>/dev/null
      break
    fi
    zselect -t 2
  done
  wait $SYSKIT_CHILD 2>/dev/null
  code=$?
  SYSKIT_CHILD=0

  local result=ok
  if (( timed_out )); then result=timeout
  elif (( code )); then result=failed
  fi
  local -i ms=$(( (EPOCHREALTIME - start) * 1000 ))
  _run_record $id $needs $result $code $ms
  return 0
}

_run_record() {
  print -r -- "${(pj:\t:)@}" >>$SYSKIT_RAW/manifest.tsv
}
