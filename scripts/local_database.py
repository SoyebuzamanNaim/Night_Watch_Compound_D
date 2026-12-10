"""Start a disposable local Postgres; URI goes only to an ignored local file."""
import json
import shlex
import tempfile
from pathlib import Path

import pgserver

path = Path(tempfile.mkdtemp(prefix='night-watch-pg-'))
server = pgserver.get_server(path, cleanup_mode=None)
uri = server.get_uri() + '&sslmode=disable' if '?' in server.get_uri() else server.get_uri() + '?sslmode=disable'
Path('.env.local').write_text('APP_ENV=local\nDATABASE_URL=' + shlex.quote(uri) + '\nENABLE_REDIS=false\n')
Path('evidence/local-database.json').write_text(json.dumps({'provider':'local PostgreSQL via pgserver 0.1.4','data_directory':str(path),'status':'RUNNING','supabase':False},indent=2)+'\n')
print('Local PostgreSQL running; connection stored in ignored .env.local (not Supabase)')
