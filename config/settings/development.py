from .base import *

DEBUG = True

DATABASES['default'].update({
    'NAME': os.getenv('DEV_DB_NAME', DATABASES['default']['NAME']),
})