import pandas as pd
import psycopg2
import src.zoneomics.plu_jonsb_task.config as conf
import src.zoneomics.plu_jonsb_task.config_landtech as config_landtech
import re
import time
import requests
import json
from src.zoneomics.plu_jonsb_task.generate_geojson_file_landtech import generate_geojson
import os, shutil
from src.zoneomics.plu_jonsb_task.upload_to_s3 import *
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update
from src.zoneomics.plu_jonsb_task.db_manager import DBConnection


plu_classes = pd.read_csv(r'./plu_classes.csv')
DB = DBConnection(config)   # always returns the same instance


def process_option(city_ids, comment):
    conn, cur = DB.connect()

    base_dir = 'cities/'
    if os.path.exists(base_dir):
        shutil.rmtree(base_dir)

    os.makedirs(base_dir)

    try:
        for city_id in city_ids:
            print("Processing for city_id: ", city_id)
            city_folder = os.path.join(base_dir, str(city_id))

            os.makedirs(city_folder)

            temp_table = f"city_{city_id}_temp_table"
            try:
                print("dropping temp table if Already exists: ", temp_table)
                cur.execute(f"DROP TABLE IF EXISTS {temp_table};")
                conn.commit()
                
                create_table_query = f"""
                    CREATE TABLE {temp_table} AS
                    SELECT * FROM zones WHERE city_id = %s;
                """
                cur.execute(create_table_query, (city_id,))

                query = f"""ALTER TABLE {temp_table} ADD COLUMN conditional_tags jsonb;"""
                cur.execute(query)
                conn.commit()

                query = f"""ALTER TABLE {temp_table} add COLUMN as_of_right_tags jsonb;"""
                cur.execute(query)
                conn.commit()

                select_key_text = f"""
                    SELECT id,
                    (
                    SELECT string_agg(val, ', ' ORDER BY val)
                    FROM jsonb_array_elements_text(permitted_land_uses_jsonb->'as_of_right') AS t(val)
                    ) AS plu FROM {temp_table} 
                    WHERE permitted_land_uses_jsonb IS NOT NULL ORDER BY id;
                """
                df = pd.read_sql_query(select_key_text, conn)
                df = df.dropna(subset=['plu'])

                df['plu'] = df['plu'].apply(lambda x: re.sub(r'(?<!\d),(?!\d)', '|', x))

                if df.empty:
                    print(f"No more rows for as_of_right")

                selected_columns = df[["id", "plu"]]
                result_list = selected_columns.to_dict(orient='records')

                params = {
                    "plu_data": result_list,
                    "plu_string_delimiter": "|"
                }

                start_time = time.time()
                max_tries = 3
                retry_count = 0
                retry_delay = 20
                while retry_count < max_tries:
                    try:
                        response = requests.post(conf.plu_bulk_request, json=params)

                        end_time = time.time()  # End the timer
                        elapsed_time = end_time - start_time
                        print(f"Time taken for response: {elapsed_time:.2f} seconds")
                        break
                    except (psycopg2.OperationalError, requests.exceptions.RequestException) as e:
                        end_time = time.time()  # End the timer
                        elapsed_time = end_time - start_time
                        print(f"Time taken for error: {elapsed_time:.2f} seconds")
                        print(f"Error: {e}")

                        retry_count += 1

                        if retry_count < max_tries:
                            print(f"Retrying in {retry_delay} seconds...")
                            time.sleep(retry_delay)
                        else:
                            raise Exception("Max retries exceeded")
                if response.status_code == 200:
                    resp = response.json()
                    for obj in resp:
                        zone_id = obj['id']
                        classes = []
                        subclasses = []
                        class_subclass_list = []
                        classes.append(obj['class'])
                        subclass_list = obj['subclass'].split(', ')
                        subclasses.extend([conf.plu_to_full_form.get(subclass, subclass) for subclass in subclass_list])

                        for subclasses_name in subclasses:
                            class_subclass_list.append(str(subclasses_name).lower())

                        as_of_right_tags = json.dumps(class_subclass_list)  # Convert list to JSON
                        update_query = f"""
                            UPDATE {temp_table}
                            SET as_of_right_tags = %s
                            WHERE id = %s;
                        """

                        cur.execute(update_query, (as_of_right_tags, zone_id))
                        conn.commit()

                # --------------For Conditional Tags-----------------------------
                select_key_text = f"""
                    SELECT 
                        id,
                        (
                            SELECT jsonb_object_agg(key, vals)
                            FROM (
                                SELECT key, string_agg(val, ', ') AS vals
                                FROM (
                                    SELECT key, elem.val
                                    FROM jsonb_each(plu) AS e(key, value),
                                         jsonb_array_elements_text(e.value) AS elem(val)
                                ) t
                                GROUP BY key
                            ) grouped
                        ) AS plu FROM (
                        SELECT 
                            id,
                            (permitted_land_uses_jsonb - 'prohibited' - 'as_of_right') AS plu
                        FROM {temp_table}
                        WHERE permitted_land_uses_jsonb IS NOT NULL
                    ) sub
                    ORDER BY id;
                """
                df = pd.read_sql_query(select_key_text, conn)
                conn.commit()  # Commit the transaction so it's not idle

                df = df.dropna(subset=['plu'])

                for index, row in df.iterrows():
                    plu_string = row['plu']
                    if plu_string != '':
                        plu_string = ', '.join(plu_string.values())
                        df.at[index, 'plu'] = plu_string

                # Check if the DataFrame is empty
                if df.empty:
                    print(f"No more rows for table {temp_table}")
                    break

                df['plu'] = df['plu'].apply(lambda x: re.sub(r'(?<!\d),(?!\d)', '|', x))

                selected_columns = df[["id", "plu"]]
                result_list = selected_columns.to_dict(orient='records')

                params = {
                    "plu_data": result_list,
                    "plu_string_delimiter": "|"
                }

                start_time = time.time()
                max_tries = 3
                retry_count = 0
                retry_delay = 20
                while retry_count < max_tries:
                    try:
                        response = requests.post(conf.plu_bulk_request, json=params)

                        end_time = time.time()  # End the timer
                        elapsed_time = end_time - start_time
                        print(f"Time taken for response: {elapsed_time:.2f} seconds")
                        break
                    except (psycopg2.OperationalError, requests.exceptions.RequestException) as e:
                        end_time = time.time()  # End the timer
                        elapsed_time = end_time - start_time
                        print(f"Time taken for error: {elapsed_time:.2f} seconds")
                        print(f"Error: {e}")

                        retry_count += 1

                        if retry_count < max_tries:
                            print(f"Retrying in {retry_delay} seconds...")
                            time.sleep(retry_delay)
                        else:
                            raise Exception("Max retries exceeded")
                if response.status_code == 200:
                    resp = response.json()
                    for obj in resp:
                        zone_id = obj['id']
                        classes = []
                        subclasses = []
                        class_subclass_list = []
                        classes.append(obj['class'])
                        subclass_list = obj['subclass'].split(', ')
                        subclasses.extend([conf.plu_to_full_form.get(subclass, subclass) for subclass in subclass_list])

                        for subclasses_name in subclasses:
                            class_subclass_list.append(str(subclasses_name).lower())

                        class_subclass_json = json.dumps(class_subclass_list)  # Convert list to JSON
                        update_query = f"""
                            UPDATE {temp_table}
                            SET conditional_tags = %s
                            WHERE id = %s;
                        """

                        cur.execute(update_query, (class_subclass_json, zone_id))
                        conn.commit()
                for option in config_landtech.options:
                    generate_geojson(cur, city_id, temp_table, option)

                logging_table_update.LoggingUpdate(city_id, "geojson updated for lantech", comment)
            finally:
                print(f"Deleting temp table {temp_table} for city_id: {city_id}")
                cur.execute(f"DROP TABLE IF EXISTS {temp_table};")
                conn.commit()
    except Exception as e:
        print(f"❌ Error : {e}")

    # Call the function to upload all files in the directory
    local_path = os.path.join('cities')
    s3_bucket = 'geojson.data.delivery.landtech'
    upload_to_s3(local_path, s3_bucket)
