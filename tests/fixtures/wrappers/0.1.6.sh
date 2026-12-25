#!/bin/sh
# Written by pitboard setup (plan G10.5). Runs your own status line and Pit Board's segment; prints the segment first.
# pitboard-original-command: "echo COMMAND-HERE"
in=$(cat; printf x); in=${in%x}
own=$(printf '%s' "$in" | /bin/sh -c 'echo COMMAND-HERE' 2>/dev/null)
H=/HOME-HERE
sid=; nm=; nok=; hit=; ok=; pb=
case $in in *'"session_id":"'*'"session_id":"'*) ;; *'"session_id":"'*) sid=${in#*'"session_id":"'}; sid=${sid%%'"'*} ;; esac
case $sid in *[!abcdefghijklmnopqrstuvwxyz0123456789-]*) sid= ;; esac
case $in in *'"session_name":"'*'"session_name":"'*) ;; *'"session_name":"'*) r=${in#*'"session_name":"'}
  while c=${r%%'"'*}; [ "$c" != "$r" ]; do nm=$nm$c; r=${r#*'"'}; b=${c##*[!\\]}
    [ $((${#b} % 2)) = 1 ] || { nok=1; break; }; nm=$nm'"'; done ;; *'"session_name"'*) ;; *) nok=1 ;; esac
f="$H/state/$sid.seg"
if [ -n "$sid" ] && [ -n "$nok" ] && [ -f "$f" ]; then
  { IFS= read -r h && IFS= read -r knm && IFS= read -r seg && n=0 && ok=1 &&
    while IFS= read -r d; do n=$((n+1)); case $d in
      '+ '*) { [ -e "${d#+ }" ] && [ "$f" -nt "${d#+ }" ]; } || ok= ;;
      '- '*) [ ! -e "${d#- }" ] || ok= ;;
      *) ok= ;; esac; done; } < "$f" 2>/dev/null
  set -f; set -- $h; set +f; p=0; [ -n "${NO_COLOR+x}" ] && p=1
  if [ -n "$ok" ] && [ "$1 $2" = "pitboard-seg 1" ] && [ "$6" = "$p" ] && [ "$7" = "$n" ] && [ "$knm" = "$nm" ]; then
    now=$(date +%s); [ "$now" -lt "$4" ] 2>/dev/null && [ "$now" -ge "$5" ] 2>/dev/null && pb=$seg && hit=1
  fi
fi
[ -n "$sid" ] && [ -n "$nok" ] && export PITBOARD_WRAPPER_SID="$sid" PITBOARD_WRAPPER_NAME="$nm"
cap() { python3 -I -c 'import os,signal,subprocess,sys;p=subprocess.Popen(sys.argv[2:],start_new_session=True,stdout=subprocess.PIPE)
try:
 o=p.communicate(timeout=float(sys.argv[1]))[0]
except subprocess.TimeoutExpired:
 os.killpg(p.pid,signal.SIGKILL);sys.exit(124)
sys.stdout.buffer.write(o);sys.exit(p.returncode)' 1 "$@"; }
[ -n "$hit" ] || pb=$(export PITBOARD_HOME=/HOME-HERE; printf '%s' "$in" | cap /HOME-HERE/bin/pitboard status 2>/dev/null) || pb='Pit Board: not read this time'
[ -n "$hit" ] || command -v python3 >/dev/null 2>&1 || pb='Pit Board could not start: no python3 on the PATH of the status line'
nl='
'
if [ -n "$own" ] && [ -n "$pb" ]; then
  case "$own" in *"$nl"*) printf '%s\n%s' "$pb" "$own" ;; *) printf '%s · %s' "$pb" "$own" ;; esac
else printf '%s%s' "$own" "$pb"; fi
