"""
celery_worker.py
-----------------------------------------
Entry point for running Celery workers on Windows.

This file:
- Creates the Flask app using the factory pattern
- Attaches Celery to the Flask app (via make_celery)
- Exposes the Celery instance to the Celery CLI
-----------------------------------------
"""

import os
from smartscripts.app import create_app
from smartscripts.extensions import celery, make_celery


# ────────────────────────────────────────────────────────────────
# Step 1: Create Flask app using factory
# ────────────────────────────────────────────────────────────────
# Choose config mode: "development" or "production"
CONFIG_NAME = os.getenv("FLASK_CONFIG", "development")

flask_app = create_app(CONFIG_NAME)


# ────────────────────────────────────────────────────────────────
# Step 2: Bind Celery to Flask app (important!)
# ────────────────────────────────────────────────────────────────
make_celery(flask_app)


# ────────────────────────────────────────────────────────────────
# Step 3: Expose Celery instance for CLI
# Celery CLI will look for a variable named `celery_app`
# ────────────────────────────────────────────────────────────────
celery_app = celery


# ────────────────────────────────────────────────────────────────
# Debug confirmation (optional)
# ────────────────────────────────────────────────────────────────
print("✅ Celery configured with broker:", celery.conf.broker_url)
print("✅ Celery result backend:", celery.conf.result_backend)
print("🚀 Celery worker initialized and ready.")
