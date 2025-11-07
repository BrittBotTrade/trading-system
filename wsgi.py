"""
WSGI Configuration for PythonAnywhere (or similar WSGI servers)

This file configures the WSGI application server for deployment.
"""

import sys
import os

# ============================================================================
# PATH CONFIGURATION
# ============================================================================

# IMPORTANT: Change this to your actual project path
# Example: '/home/your_username/trading-system'
PROJECT_FOLDER = os.path.dirname(os.path.abspath(__file__))

# Add your project directory to the sys.path
if PROJECT_FOLDER not in sys.path:
    sys.path.insert(0, PROJECT_FOLDER)

# ============================================================================
# IMPORT APPLICATION
# ============================================================================

# Ensure the system can find modules like config, core, data, etc.
# Note: config must be imported before flask_app to ensure settings are loaded
import config 
from flask_app import app as application
from flask_app import start_scheduled_jobs

# Start the background scheduler
# Note: For long-running production environments (like PythonAnywhere), 
# it's generally safer to use external scheduled tasks (like a cron job) 
# to trigger the engines rather than APScheduler inside WSGI.
# However, for a self-contained system, we start it here.
try:
    start_scheduled_jobs()
    print("✅ Background jobs started by WSGI server.")
except Exception as e:
    print(f"⚠️  Could not start background jobs: {e}")
    # In a typical WSGI environment, this log might not be visible easily.

# ============================================================================
# APPLICATION OBJECT
# ============================================================================

# The 'application' variable is what most WSGI servers look for.
# Do not rename it!

if __name__ == '__main__':
    print("WSGI configuration loaded successfully")

