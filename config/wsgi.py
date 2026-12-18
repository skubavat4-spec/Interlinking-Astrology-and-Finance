"""
WSGI config for config project.
Exposes both `application` and `app` for standard WSGI and Vercel Python runtime.
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()
app = application
