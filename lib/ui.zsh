# Messages. Tout va sur stderr : stdout est réservé aux résultats.

ui_error() { print -ru2 -- "syskit : $*" }
ui_warn()  { print -ru2 -- "syskit : attention, $*" }

# Progression sur une ligne, seulement dans un terminal.
ui_progress() {
  [[ -t 2 ]] && (( ! SYSKIT_QUIET )) && print -nru2 -- $'\r\e[K'"$*"
  return 0
}
