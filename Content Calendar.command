#!/bin/zsh
set -e
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
URL=http://127.0.0.1:47841
if curl --noproxy '*' -fs "$URL/api/state" >/dev/null; then
  open "$URL"
  exit
fi
if [[ ! -d calendar/node_modules/@modelcontextprotocol/sdk ]]; then
  npm ci --prefix calendar --ignore-scripts --no-audit --no-fund
fi
(
  for i in {1..45}; do
    if curl --noproxy '*' -fs "$URL/api/state" >/dev/null; then
      open "$URL"
      break
    fi
    sleep 0.3
  done
) &
exec node calendar/server.mjs
