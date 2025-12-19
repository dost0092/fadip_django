from .base import *

DEBUG = False

DATABASES['default'].update({
    'NAME': os.getenv('PROD_DB_NAME', DATABASES['default']['NAME']),
    'CONN_MAX_AGE': 1200,
})
