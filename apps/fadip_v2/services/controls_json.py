import sys
import os
current_dir = os.getcwd()
sys.path.append(current_dir)
from src.commons import logger
import requests
import pandas as pd
import src.zoneomics.plu_jonsb_task.config as config
import json
import psycopg2
import copy
import time
import datetime
import logging
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update
from src.zoneomics.plu_jonsb_task.db_manager import DBConnection

# Get the current date as a string in the format YYYY-MM-DD
current_date = datetime.datetime.now().strftime("%Y-%m-%d")
DB = DBConnection(config)   # always returns the same instance

# Create the log file name with the current date
log_file = f"src/logs/logs_{current_date}.log"


logger.setup_logging(log_file, log_level=logging.INFO)
def process_zone(conn,cur,row, cnt, non_std_resp):

    df_lookup = pd.read_csv(config.parent_attr_file)
    id = row.id
    control_json = copy.deepcopy(config.base_json)
    for col in config.std_col_map:
        key = col[0]
        if row[col[0]] == None:
            value = ''
        else:
            value = row[col[0]]
        if value != '':
            control_json[col[1]]['standard'][key] = value



    cur.execute("SELECT DISTINCT skeys(other_ctrls) FROM zones where id =%s"%(id))
    keys = [key for (key,) in cur.fetchall()]
    keys_str = ', '.join(keys)
    max_tries = 3
    retry_count = 0
    retry_delay = 20
    if cnt != 0:
        response = non_std_resp
    else:
        while retry_count < max_tries:
            try:
                response = requests.post(config.cBASE + config.cENDPOINT, data={"controls": keys_str, "delimiter": config.cdelimiter})
                response = json.loads(response.text)
                non_std_resp = response
                # If the request is successful, break out of the loop
                break
            except (psycopg2.OperationalError, requests.exceptions.RequestException) as e:
                # Handle the exception
                print(f"Error: {e}")

                # Increment the retry count
                retry_count += 1

                if retry_count < max_tries:
                    # If there are more retries remaining, sleep before the next retry
                    print(f"Retrying in {retry_delay} seconds...")
                    time.sleep(retry_delay)
                else:
                    # If there are no more retries remaining, raise an exception or handle it as needed
                    raise Exception("Max retries exceeded")

    for index, key in enumerate(keys):
        sql_key = "'" + key + "'"
        cur.execute("SELECT other_ctrls->%s FROM zones WHERE id = %s" % (sql_key, id))
        value = cur.fetchone()
        resp = response[index]
        for index, row in df_lookup.iterrows():
            if resp == row.suffix:
                if key == 'max_density_du_per_acre':
                    pass
                    # non_std_key = row.parent_att
                    # control_json[non_std_key]['standard'][key] = str(value[0])
                else:
                    non_std_key = row.parent_att
                    control_json[non_std_key]['non-standard'][key] = str(value[0])

    data_dump = json.dumps(control_json)
    data = json.loads(data_dump)
    non_empty_json = {}
    for key in data:
        if data[key]['standard'] != {} or data[key]['non-standard'] != {}:
            non_empty_json[key] = data[key]
    non_empty_control_json_str = json.dumps(non_empty_json)

    update_query = "UPDATE zones SET controls_jsonb = %s WHERE id = %s"
    new_value = non_empty_control_json_str
    condition_value = id
    cur.execute(update_query, (new_value, condition_value))
    conn.commit()  # Commit the transaction
    # print("processing complete for id: ", id)
    return response


def get_json_control(city_ids,comment):
    conn, cur = DB.connect()
    for id in city_ids:
        print('\n.....Controls Tagging Starting For City Id: ', id)
        query = "SELECT id, min_lot_area_sq_ft,min_lot_width_ft,max_building_height_ft,max_far,open_space_percentage,private_open_space_percentage, \
                            min_front_yard_ft,min_rear_yard_ft,max_coverage, \
                            max_impervious_coverage_percentage,min_side_yard_ft,min_side_yard_at_least_one_ft,min_side_yard_both_ft, \
                            min_landscaped_space_percentage, max_density_du_per_acre FROM zones where city_id = "+str(id)+""

        df = pd.read_sql_query(query, conn)

        non_std_resp = []
        for index, row in df.iterrows():
            non_std_resp = process_zone(conn,cur,row, index, non_std_resp)
        update_query = "UPDATE zones SET controls_jsonb = null WHERE city_id = %s and controls_jsonb = '{}'; "%id
        cur.execute(update_query)
        conn.commit()  # Commit the transaction
        logging_table_update.LoggingUpdate(id,"controls flags updated",comment)


def update_date_modified_minor(city_ids):
    conn, cur = DB.connect()
    try:
        for city_id in city_ids:
            print('\n.....Processing City Id:', city_id)

            # Check the current value of post_processing_complete
            cur.execute("""
                SELECT post_processing_complete 
                FROM cities 
                WHERE id = %s
            """, (city_id,))
            result = cur.fetchone()

            if result is None:
                print(f"City ID {city_id} not found.")
                continue

            post_processing_complete = result[0]

            if not post_processing_complete:
                # Set post_processing_complete = true only
                cur.execute("""
                    UPDATE cities 
                    SET post_processing_complete = TRUE 
                    WHERE id = %s
                """, (city_id,))
                print("-> post_processing_complete set to TRUE")
            else:
                # Update date_modified_minor
                cur.execute("""
                    UPDATE cities 
                    SET date_modified_minor = CURRENT_TIMESTAMP 
                    WHERE id = %s
                """, (city_id,))
                print("-> date_modified_minor updated")

        conn.commit()
        print("\n✅ Processing completed successfully.")

    except psycopg2.Error as e:
        print("error:", e)
