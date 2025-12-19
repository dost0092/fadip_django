"""
Settings module initialization
Automatically loads the correct settings based on DJANGO_SETTINGS_MODULE
"""
import os

ENVIRONMENT = os.getenv('ENVIRONMENT', 'development')

if ENVIRONMENT == 'production':
    from .production import *
elif ENVIRONMENT == 'test':
    from .test import *
else:
    from .development import *