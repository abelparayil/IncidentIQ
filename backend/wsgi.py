"""Container entry point for gunicorn: bring the database up to date, then serve.

Doing this in the server process saves loading the app twice, which is slow on a free host. It is
safe only with a single worker.
"""

import logging

from flask_migrate import upgrade

from app import create_app
from app.errors import AppError
from app.seeding import seed_all

logger = logging.getLogger("gunicorn.error")

app = create_app()
with app.app_context():
    upgrade()
    try:
        added = seed_all(app.extensions["embeddings"])
        logger.info("Seeded %s demo records", added)
    except AppError as exc:
        # Start anyway: the app still works, and the next start tries again.
        logger.warning("Demo data incomplete: %s", exc.code)
