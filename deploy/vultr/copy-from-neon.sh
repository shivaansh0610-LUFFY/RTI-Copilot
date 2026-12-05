#!/bin/sh
# Copies the live Neon database (the cited corpus with its embeddings, accounts, saved RTIs) into
# the server's own database, in one transaction. Run once, from the repository root, after
# starting only the database and before the API's first start:
#
#   docker compose -f docker-compose.prod.yml up -d db
#   NEON_DATABASE_URL='postgresql://…' sh deploy/vultr/copy-from-neon.sh
#
# The URL is the one Render's DATABASE_URL holds (Neon dashboard → Connect). Nothing on Neon
# changes: it is only read.
set -eu

: "${NEON_DATABASE_URL:?Set NEON_DATABASE_URL to the Neon connection URL}"
# The app's URLs name the driver (postgresql+psycopg://); pg_dump wants the plain form.
source_url=$(printf '%s' "$NEON_DATABASE_URL" | sed 's#^postgresql+psycopg://#postgresql://#')
compose="docker compose -f docker-compose.prod.yml"

tables=$($compose exec -T db psql -U rti -d rti_copilot -Atc \
  "select count(*) from pg_tables where schemaname = 'public'")
if [ "$tables" != 0 ]; then
  echo "The server's database already has tables, so nothing was copied."
  echo "To start it over (this deletes the server's data): $compose down -v, then follow"
  echo "deploy/vultr/README.md again from step 5."
  exit 1
fi

echo "Copying from Neon (about a minute)…"
# The whole dump goes to a file first and is restored only if pg_dump finished without an error.
# Piped straight into psql, a dump cut off halfway (a dropped connection) would be restored as if
# it were complete.
$compose exec -T -e SOURCE_URL="$source_url" db sh -ec '
  trap "rm -f /tmp/neon.sql" EXIT
  pg_dump --no-owner --no-privileges --no-publications --no-subscriptions -f /tmp/neon.sql "$SOURCE_URL"
  psql -U rti -d rti_copilot -q -v ON_ERROR_STOP=1 --single-transaction -f /tmp/neon.sql >/dev/null
'

$compose exec -T db psql -U rti -d rti_copilot -Atc \
  "select 'documents: ' || (select count(*) from documents) || ', passages: ' || (select count(*) from passages)"
echo "Done. Now start everything: $compose up -d --build"
