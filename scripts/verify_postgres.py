"""Run the same acceptance suite on the isolated local PostgreSQL test instance."""
import os
from pathlib import Path
import subprocess
import sys
import psycopg

root = Path(__file__).resolve().parent.parent
url = os.environ.get('POSTGRES_TEST_SERVER', 'postgresql://snehal@127.0.0.1:55432/postgres')
with psycopg.connect(url, autocommit=True) as connection:
    if not connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", ['campusops_prototype']).fetchone():
        connection.execute('CREATE DATABASE campusops_prototype')
environment = os.environ.copy()
environment['DATABASE_URL'] = url.rsplit('/', 1)[0] + '/campusops_prototype'
subprocess.run([sys.executable, 'manage.py', 'migrate', '--noinput'], cwd=root, env=environment, check=True)
subprocess.run([sys.executable, 'manage.py', 'test', 'operations', '--verbosity', '1', '--noinput'], cwd=root, env=environment, check=True)
