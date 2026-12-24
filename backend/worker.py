"""The worker process: takes investigation ids from the queue and runs them, one at a time.

From backend/: uv run python worker.py. It does not migrate or seed; the web process does that.
"""

from dotenv import load_dotenv
from rq import SimpleWorker

from app import create_app

load_dotenv("../.env")  # for local runs; containers set real environment variables
app = create_app()
with app.app_context():
    queue = app.extensions["queue"]
    # SimpleWorker runs jobs in this process: the app is loaded once and no memory is forked.
    SimpleWorker([queue], connection=queue.connection).work()
