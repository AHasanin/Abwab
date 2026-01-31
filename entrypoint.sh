#!/bin/bash
set -e

echo "Waiting for PostgreSQL..."

# Wait for database to be ready
while ! python -c "
import os
import psycopg2
try:
    conn = psycopg2.connect(
        dbname=os.getenv('DB_NAME', 'abwab_db'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'postgres'),
        host=os.getenv('DB_HOST', 'localhost'),
        port=os.getenv('DB_PORT', '5432')
    )
    conn.close()
    exit(0)
except psycopg2.OperationalError:
    exit(1)
" 2>/dev/null; do
    echo "PostgreSQL is unavailable - sleeping..."
    sleep 1
done

echo "PostgreSQL is up - running migrations..."

# Run migrations
python manage.py migrate --noinput

echo "Migrations complete - starting server..."

# Execute the main command
exec "$@"
