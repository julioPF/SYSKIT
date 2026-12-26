# desc: Version de macOS, noyau, durée depuis le démarrage
# droits: aucun

run_cmd os.version  none 10 sw_vers
run_cmd os.kernel   none 5  uname -r
run_cmd os.arch     none 5  echo $SYSKIT_ARCH
run_cmd os.boottime none 5  sysctl -n kern.boottime
