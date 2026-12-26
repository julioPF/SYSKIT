# desc: SIP, Gatekeeper, volume système scellé, démarrage sécurisé
# droits: aucun

run_cmd integrity.sip        none 10 csrutil status
run_cmd integrity.sealed     none 10 csrutil authenticated-root status
run_cmd integrity.gatekeeper none 10 spctl --status

if [[ $SYSKIT_ARCH == x86_64 ]]; then
  run_cmd integrity.secureboot none 10 nvram 94b73556-2197-4702-82a8-3e1337dafbfb:AppleSecureBootPolicy
else
  run_cmd integrity.secureboot none 30 system_profiler SPiBridgeDataType
fi
