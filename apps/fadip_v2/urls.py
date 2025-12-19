from django.urls import path
from apps.fadip_v2.views.process_data_v2 import process_data_v2

urlpatterns = [
    path('process-data-v2/', process_data_v2, name='process_data_v2'),
]