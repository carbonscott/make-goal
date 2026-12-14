#!/usr/bin/env bash
# Server matrix for scripts/serve.py: run the real entry point, print each case's result.
set -u
SRV=/home/exedev/codes/make-goal/scripts/serve.py
P=/tmp/claude-1000/s/162905503617/scratchpad/proof
IP=$(hostname -I | awk '{print $1}')
cd "$P"
rm -f r1/answers.* r2/answers.*
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
start() { python3 "$SRV" "$@" > "$P/srv.log" 2>&1 & echo $! > "$P/srv.pid"; sleep 0.8; }
stop() { kill "$(cat "$P/srv.pid")" 2>/dev/null; wait "$(cat "$P/srv.pid")" 2>/dev/null; sleep 0.2; }

echo "== commit $(git -C /home/exedev/codes/make-goal rev-parse --short HEAD) · $(date -u +%FT%TZ) · $(python3 --version) · host $(python3 -c 'import socket;print(socket.getfqdn())')"

echo; echo "== 1. default on this exe.dev VM: banner"
start r1; cat srv.log
echo "listening: $(ss -ltn | awk '$4 ~ /:8765$/ {print $4}' | tr '\n' ' ')"

echo; echo "== 2. guards (default mode)"
echo "GET /                                   $(code http://localhost:8765/)"
echo "POST answers from this machine          $(code -X POST -H 'Content-Type: application/json' -d '{"page":"t","done":false}' http://localhost:8765/answers)"
echo "POST with a foreign Origin              $(code -X POST -H 'Origin: https://elsewhere.example' -d '{}' http://localhost:8765/answers)"
echo "POST from $IP, no login header       $(code -X POST -d '{}' http://$IP:8765/answers)"
echo "POST from $IP, X-ExeDev-UserID set   $(code -X POST -H 'X-ExeDev-UserID: u1' -d '{}' http://$IP:8765/answers)"
echo "POST body not JSON                      $(code -X POST -d 'not json' http://localhost:8765/answers)"
echo "POST body over 1 MiB                    $(head -c 1100000 /dev/zero | tr '\0' a | code -X POST --data-binary @- http://localhost:8765/answers)"
echo "POST to another path                    $(code -X POST -d '{}' http://localhost:8765/other)"

echo; echo "== 3. port taken: a second server on the same folder"
python3 "$SRV" r2 > srv2.log 2>&1 & PID2=$!; sleep 0.8; head -1 srv2.log
kill $PID2; wait $PID2 2>/dev/null; stop

echo; echo "== 4. --local"
start r1 --local; cat srv.log
echo "listening: $(ss -ltn | awk '$4 ~ /:8765$/ {print $4}' | tr '\n' ' ')"
echo "GET from $IP                         $(code --max-time 2 http://$IP:8765/)  (000 = refused)"
echo "GET from this machine                   $(code http://localhost:8765/)"
stop

echo; echo "== 5. --until-sent: exits when done:true arrives"
start r1 --until-sent
curl -s -X POST -d '{"page":"t","done":false}' http://localhost:8765/answers >/dev/null
sleep 0.3; kill -0 "$(cat srv.pid)" 2>/dev/null && echo "after a save: still running"
curl -s -X POST -d '{"page":"t","done":true}' http://localhost:8765/answers; echo
wait "$(cat srv.pid)"; echo "after Send: exited with $?"; tail -1 srv.log

echo; echo "== 6. no index.html"
mkdir -p empty; python3 "$SRV" empty; echo "exit $?"
rm -f r1/answers.* r2/answers.*
