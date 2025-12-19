import sys
import os
from wsgiref.util import request_uri
current_dir = os.getcwd()
sys.path.append(current_dir)
import src.zoneomics.plu_jonsb_task.config as config
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update
from src.zoneomics.plu_jonsb_task.support_functions import *
import warnings
from src.zoneomics.plu_jonsb_task.db_helpers import  fetch_plu_data, update_zone_jsonb
from src.zoneomics.plu_jonsb_task.db_manager import DBConnection

warnings.filterwarnings('ignore', message='pandas only supports SQLAlchemy connectable')

# Global variables
current_dir = os.getcwd()
sys.path.append(current_dir)
mfm_ids = {}

DB = DBConnection(config)   # always returns the same instance

plu_classes_file = os.path.join(current_dir, 'plu_classes.csv')
plu_classes = pd.read_csv(plu_classes_file)

def process_cities_tag(city_ids,comment):
    conn, cur = DB.connect()

    global mfm_ids
    mfm_ids = {}

    for city_id in city_ids:
        print(f"Tags Process Starting for City ID: {city_id}")
        offset, limit = 0, 100
        mfm_ids[city_id] = []

        while True:
            df = fetch_plu_data(conn, city_id, offset, limit, tag='cities')
            if df.empty:
                print(f"No more rows for City ID: {city_id}")
                break

            offset += limit
            params = call_api(df, tag='cities')
            response = process_api_response(params)

            if response:
                for obj in response:
                    zone_id = obj['id']
                    subclasses = obj['subclass'].split(', ')
                    class_subclass_dict = {}

                    if any("mfm" in subclass.lower() for subclass in subclasses):
                        mfm_ids[city_id].append((zone_id, obj))
                    else:
                        class_subclass_dict = map_subclasses_to_classes(subclasses, plu_classes)
                        update_zone_jsonb(conn,cur, zone_id, class_subclass_dict)

        # Update city stats and log
        try:
            cur.execute("SELECT fn_calculate_plu_coverage_stats(%s)", (city_id,))
            result = cur.fetchone()
            if not result or not result[0]:
                print(f"Skipping City ID {city_id}: No result returned from the fn_calculate_plu_coverage_stats.")
                conn.rollback()
                raise RuntimeError(f"No result for city {city_id}")
            conn.commit()
            print(f"{result[0]}")
            log_update(city_id, "plu tag updated", comment)
        except Exception as e:
            print(f"Error updating coverage stats for City ID {city_id}: {e}")
            conn.rollback()
            raise RuntimeError(f"No result for city {city_id}")

        process_zones_mfm_tags(mfm_ids)

def process_zones_mfm_tags(mfm_ids):
    conn, cur = DB.connect()

    for city_id, city_mfm_data in mfm_ids.items():
        if not city_mfm_data:
            print(f"No MFM zones found for City ID: {city_id}")
            continue

        offset, limit = 0, 100
        city_mfm_ids = [item[0] for item in city_mfm_data]
        print(f"Tags Process Starting for MFM in city_id: {city_id} and zone_ids {city_mfm_ids}")

        while True:
            df = fetch_plu_data(conn, city_mfm_ids, offset, limit, tag='zones')
            if df.empty:
                print(f"No more rows for City ID: {city_id}")
                break

            offset += limit
            params = call_api(df, tag='zones')
            response = process_api_response(params)

            if response:
                for obj in response:
                    zone_id = obj['id']
                    subclasses = obj['subclass'].split(', ')
                    class_subclass_dict = {}

                    matching_data = next((item for item in city_mfm_data if item[0] == zone_id), None)
                    subclasses_mfm = matching_data[1]['subclass'].split(',') if matching_data else []

                    if any("mfm" in subclass.lower() for subclass in subclasses):
                        subclasses_mfm = [subclass.strip() for subclass in subclasses_mfm]
                        class_subclass_dict = map_subclasses_to_classes(subclasses_mfm, plu_classes)
                    else:
                        subclasses_mfm = [subclass.strip() for subclass in subclasses_mfm if subclass.strip() != 'MFM']
                        class_subclass_dict = map_subclasses_to_classes(subclasses_mfm, plu_classes)

                    update_zone_jsonb(conn,cur, zone_id, class_subclass_dict)

    mfm_ids.clear()