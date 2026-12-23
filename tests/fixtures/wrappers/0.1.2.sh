#!/bin/sh
# Written by pitboard setup (plan G10.5). Runs your own status line and Pit Board's segment; prints the segment first.
# pitboard-original-command: "echo COMMAND-HERE"
in=$(cat)
SH=sh; command -v bash >/dev/null 2>&1 && SH=bash
own=$(printf '%s' "$in" | "$SH" -c 'echo COMMAND-HERE' 2>/dev/null)
CAP=
if command -v timeout >/dev/null 2>&1; then CAP='timeout 1'; elif command -v gtimeout >/dev/null 2>&1; then CAP='gtimeout 1'; fi
pb=$(printf '%s' "$in" | PITBOARD_HOME=/HOME-HERE $CAP /HOME-HERE/bin/pitboard status 2>/dev/null) || pb=
nl='
'
if [ -n "$own" ] && [ -n "$pb" ]; then
  case "$own" in *"$nl"*) printf '%s\n%s' "$pb" "$own" ;; *) printf '%s · %s' "$pb" "$own" ;; esac
else printf '%s%s' "$own" "$pb"; fi
