#!/bin/sh
# Starts the service on the demo store inside its container (deploy/compose.demo.yaml),
# generating the store the first time only: the volume keeps it.
set -e
if [ ! -e "$AIBERFINANCE_STORE" ]; then
  # Under another name until it is whole: a start cut short generates it again.
  rm -f "$AIBERFINANCE_STORE.new"
  python /demo/generate.py "$AIBERFINANCE_STORE.new"
  mv "$AIBERFINANCE_STORE.new" "$AIBERFINANCE_STORE"
fi
exec uvicorn --factory --app-dir /demo serve:app --host 0.0.0.0 --port 8000 --workers 1
