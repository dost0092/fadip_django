import json
import time
import threading
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from apps.fadip_v2.services.fadip_table_logs import fadip__table_logs
from apps.fadip_v2.services.threadchecker import thread_checker
from apps.fadip_v2.tasks.background_v2 import background_processing_v2


@api_view(['POST'])
def process_data_v2(request):
    """
    Django version of Flask /process_data_v2
    """

    try:
        data = request.data

        city_ids = data.get('city_ids')
        function = data.get('function')
        comment = data.get('comment')

        if not city_ids or not function:
            return Response(
                {"error": "city_ids and function are required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Ensure list
        if isinstance(city_ids, str):
            city_ids = json.loads(city_ids)

        task_metadata = {
            "url": request.build_absolute_uri(),
            "city_ids": city_ids,
            "function": function,
            "comment": comment,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        }

        # Insert request log
        request_id = fadip__table_logs.insert_fadip_part2_request(task_metadata)

        # Run background task
        def task():
            background_processing_v2(city_ids, function, comment, request_id)

        thread_checker.add_task(task, task_metadata)
        return Response(
            {"message": "Data processing initiated", "request_id": request_id},
            status=status.HTTP_200_OK
        )

    except Exception as e:
        return Response(
            {"error": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
