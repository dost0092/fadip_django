import pandas as pd
import requests, psycopg2, time, json
import src.zoneomics.plu_jonsb_task.config as config
import time
import re
from src.zoneomics.plu_jonsb_task.logging_table_update import LoggingUpdate
from src.zoneomics.plu_jonsb_task.db_manager import DBConnection
import requests

DB = DBConnection(config)   # always returns the same instance

def join_jsonb_values(jsonb_obj):
    values = [str(value) for value in jsonb_obj.values()]
    return ', '.join(values)

def process_data(df, tag):
    if tag == 'cities':
        # Apply the function to the DataFrame to create a new column
        df['joined_values'] = df['plu'].apply(join_jsonb_values)
        df['joined_values'] = df.apply(
            lambda row: f"{row['joined_values']},{row['zone_sub_type']}" if pd.notna(row['zone_sub_type']) else row[
                'joined_values'], axis=1)
        # df['joined_values'] = df['joined_values'].apply(lambda x: re.sub(r'(?<!\d),(?!\d)', '|', x))
        df = df.drop(columns=['plu'])
        df = df.rename(columns={'joined_values': 'plu'})
        selected_columns = df[["id", "plu"]]
        result_list = selected_columns.to_dict(orient='records')

        params = {
            "plu_data": result_list,
            "plu_string_delimiter": ","
        }

        return params

    else:
        df['joined_values'] = df['plu'].apply(join_jsonb_values)

        # df['joined_values'] = df['joined_values'].apply(lambda x: re.sub(r'(?<!\d),(?!\d)', '|', x))
        df = df.drop(columns=['plu'])
        df = df.rename(columns={'joined_values': 'plu'})
        selected_columns = df[["id", "plu"]]
        result_list = selected_columns.to_dict(orient='records')

        params = {
            "plu_data": result_list,
            "plu_string_delimiter": ","
        }

        return params


def plu_api_function(params):
    start_time = time.time()  # Start the timer

    max_tries = 3
    retry_count = 0
    retry_delay = 20

    while retry_count < max_tries:
        try:
            response = requests.post(config.plu_bulk_request, json=params)

            end_time = time.time()  # End the timer
            elapsed_time = end_time - start_time
            print(f"Time taken for response: {elapsed_time:.2f} seconds")
            # If the request is successful, break out of the loop
            return response

        except (psycopg2.OperationalError, requests.exceptions.RequestException) as e:
            # Handle the exception
            end_time = time.time()  # End the timer
            elapsed_time = end_time - start_time
            print(f"Time taken for error: {elapsed_time:.2f} seconds")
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


def call_api(data, tag):
    # Prepare API request payload
    params = process_data(data, tag=tag)
    return params

def process_api_response(params):
    start_time = time.time()
    response = plu_api_function(params)
    if response.status_code == 200:
        return response.json()
    else:
        print(f"API call failed with status code {response.status_code}")
        return None

def read_plu_classes(file_path):
    try:
        return pd.read_csv(file_path)
    except FileNotFoundError:
        print(f"PLU classes file not found at {file_path}")
        raise

def log_update(city_id, message,comment):
    LoggingUpdate(city_id, message,comment)

def map_subclasses_to_classes(subclasses, plu_classes):
    class_subclass_dict = {}
    for subclass in subclasses:
        for _, row in plu_classes.iterrows():
            if str(subclass).upper() == str(row['subclass']).upper():
                class_key = str(row['class']).lower()
                class_subclass_dict.setdefault(class_key, []).append(str(row['subclass_full_form']).lower())
    return class_subclass_dict

def get_distinct_state_county(city_ids):
    conn, cur = DB.connect()
    try:
        query = """
            SELECT 
                state,county,ARRAY_AGG(id ORDER BY id) AS city_ids
            FROM cities
            WHERE id IN (%s)
            GROUP BY state, county;
        """
        format_strings = ','.join(['%s'] * len(city_ids))
        query = query % format_strings
        cur.execute(query, city_ids)
        state_county_list = cur.fetchall()

        return state_county_list
    except Exception as e:
        print(f"Error fetching distinct state and county: {e}")
        return []


def get_distinct_city_ids_for_state_county(state, county):
    conn, cur = DB.connect()
    try:
        query = """
                SELECT DISTINCT id
                FROM cities
                WHERE state = %s AND county = %s
            """
        cur.execute(query, (state, county))
        rows = cur.fetchall()
        city_ids = [row[0] for row in rows]  # Extract the first column (city ID) from each row
        return city_ids
    except Exception as e:
        print(f"Error fetching distinct city IDs for state '{state}' and county '{county}': {e}")
        return []

def get_state(city_ids):
    conn, cur = DB.connect()
    try:
        query = "SELECT id, state FROM cities WHERE id IN (%s)"
        format_strings = ','.join(['%s'] * len(city_ids))
        query = query % format_strings
        cur.execute(query, city_ids)
        state = cur.fetchall()

        return state
    except Exception as e:
        print(f"Error fetching distinct state and county: {e}")
        return []

def hit_basett_summary(city_ids, comment):
    try:
        # Local import to avoid circular dependency
        from application import application, basett_summary

        # Flask test context to simulate a POST request
        with application.test_request_context(
            '/basett_summary',
            method='POST',
            json={'city_ids': city_ids, 'comment': comment}
        ):
            response = basett_summary()  # call the function directly
            # If endpoint returns (jsonify(...), status_code)
            if isinstance(response, tuple):
                data, status = response
                print(f"✅ Status: {status}, Response: {data.get_json()}")
            else:
                print("✅ Response:", response.get_json())

    except Exception as e:
        print(f"❌ Error running Basett summary directly: {e}")