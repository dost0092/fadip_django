import os
import sys
import json
import logging
import psycopg2
from typing import List, Dict, Tuple, Any, Optional
import src.zoneomics.plu_jonsb_task.config as config
from src.zoneomics.plu_jonsb_task.s3_manager import S3Manager
from src.zoneomics.plu_jonsb_task.queries import *
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Constants
LOCAL_FOLDER_PATH = "all_file"

# Database connection parameters
DB_PARAMS = {
    'dbname': config.db_database,
    'user': config.db_username,
    'password': config.db_password,
    'host': config.db_host,
    'port': config.db_port
}

def get_data(query: str, params: Optional[Tuple[Any]] = None) -> List[Dict[str, Any]]:
    """
    Executes a query on the PostgreSQL database and retrieves the results.
    """
    try:
        with psycopg2.connect(**DB_PARAMS) as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                result = cur.fetchall()
                colnames = [desc[0] for desc in cur.description]
                return [dict(zip(colnames, row)) for row in result]
    except Exception as e:
        logging.error(f"Error fetching data: {e}")
        return []


def fetch_city_ids() -> List[int]:
    """
    Retrieves all city IDs from the database.
    """
    query = "SELECT id FROM cities where id = 4065"
    city_data = get_data(query)
    return [row['id'] for row in city_data]
    


CATEGORY_MAPPINGS = [
    {'key': 'Warehouse', 'value': 'Storage and Warehouse'}, 
    {'key': 'Commercial Units', 'value': 'General Commercial'}, 
    {'key': 'Office Buildings', 'value': 'Professional Office'}, 
    {'key': 'Retail Units', 'value': 'General Retail'}, 
    {'key': 'Hecare Properties', 'value': 'Medical'}, 
    {'key': 'Mixed Use Buildings', 'value': 'Multi Family Dwelling Mixed Use'}, 
    {'key': 'Hotel Buildings', 'value': 'Hotel'}, 
    {'key': 'Self Storage Units', 'value': 'Storage and Warehouse'}, 
    {'key': 'Multi Family Homes', 'value': 'Multi Family Dwelling'}, 
    {'key': 'Apartment Buildings', 'value': 'Dwellings (unspecified)'}, 
    {'key': 'Duplex Units', 'value': 'Two Family'}, 
    {'key': 'Mobile Home Parks', 'value': 'Mobile Home'}, 
    {'key': 'Industrial Buildings', 'value': 'Industrial'}, 
    {'key': 'Agricultural Units', 'value': 'Agriculture'}, 
    {'key': 'Short Term Rentals', 'value': 'Short Term'}
]


def get_state_and_county(lat, lng):
    """Fetch state and county based on centroid latitude and longitude."""
    try:
        query = """
        SELECT state as state_name, county as county_name
        FROM cities
        WHERE ST_Intersects(geom, ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 3857));
        """
        result = get_data(query, (lng, lat))
        if result:
            return result[0]['state_name'], result[0]['county_name']
        else:
            raise ValueError("No matching state and county found for the given coordinates.")
    except Exception as e:
        print(f"Error fetching state and county: {e}")
        return None, None


def fetch_parcel_prospects(city_id, state, county, lat, lng):
    """Fetch parcel prospect data for the city based on CATEGORY_MAPPINGS."""
    try:
        parcel_prospects = {}

        for category in CATEGORY_MAPPINGS:
            category_value = category['value']  # Use the category value as the dictionary key
            query = parcel_prospect_query.format(
                state_name=state,
                county_name=county,
                city_id=city_id,
                category=category_value
            )
            result = get_data(query)

            # Ensure the result is in the expected JSON structure
            if result and isinstance(result[0], dict):
                if 'prospect_parcel_details' in result[0]:
                    details = result[0]['prospect_parcel_details']

                    # Check if details is None or empty
                    if details is None or not details:
                        parcel_prospects[category_value] =  []
                    elif isinstance(details, list):
                        address_samples = []
                        geometry_samples = []

                        for i, item in enumerate(details[:5]):
                            address_samples.append({
                                "parcel_id": item['parcel_id'],
                                "address": item['address']
                            })
                        
                        for i, item in enumerate(details[:1000]):
                            lat_lng = [item['lat'], item['lng']]
                            geometry_samples.append(lat_lng)

                            
                        parcel_prospects[category_value] = {
                            "address_samples": address_samples,
                            "geometry_samples": geometry_samples
                        }

                        # for item in details:
                        #     if not all(k in item for k in ['parcel_id', 'address', 'lat', 'lng']):
                        #         print(f"Invalid parcel data: {item}")
                        # parcel_prospects[category_value] = details
                    else:
                        print(f"Invalid 'prospect_parcel_details' format for category {category_value}. Expected a list.")
                        parcel_prospects[category_value] = []
                else:
                    print(f"Missing 'prospect_parcel_details' in result for category {category_value}.")
                    parcel_prospects[category_value] = []
            else:
                print(f"No data for category {category_value} or invalid result format.")
                parcel_prospects[category_value] = []
        # Return parcel_prospects directly without wrapping it
        return parcel_prospects  

    except Exception as e:
        print(f"Error fetching parcel prospects for city {city_id}: {e}")
        return {}  # Return an empty dictionary in case of error

def format_county_name(county_name: str) -> str:
    """Escape apostrophes in county names only if they exist."""
    if "'" in county_name:  
        return county_name.replace("'", "''")
    return county_name

def fetch_city_data(city_id):
    try:
        #Fetch data from the database
        zones_data = get_data(zones_query, (city_id,))
        plu_stats = get_data(plu_stats_query, (city_id,))
        zoning_districts = get_data(zoning_districts_query, (city_id,))
        popular_zoning = get_data(popular_zoning_query, (city_id, city_id))
        popular_zoning_prospect = get_data(popular_zoning_prospect_query, (city_id, city_id))
        prospect_categories = get_data(prospect_categories_query, (city_id,))
        city_data = get_data(get_city_ids_query1, (city_id,))
        zone_details = get_data(get_zonedetails_query, (city_id,))
        
        # Get city details for centroid coordinates
        city_details = city_data[0]['city_details'] if city_data else {}
        lat = city_details.get('centroid_lat')
        lng = city_details.get('centroid_lng')
 
        # Fetch state and county for parcel data
        state, county = get_state_and_county(lat, lng)
        if county:
            county = format_county_name(county)
        # Fetch parcel prospect data
        parcel_prospect = fetch_parcel_prospects(city_id, state, county, lat, lng) if state and county else []

        # Parse and handle `zone_details`
        parsed_zone_details = (
            zone_details[0]['zone_details'] if zone_details and 'zone_details' in zone_details[0] else {}
        )
        
        # Define fixed `properties` and `controls`
        fixed_properties = [
            "zoneCode", "zoneName", "plu_jsonb", "single_family_permitted", "two_family_permitted",
            "multi_family_permitted", "commercial_uses_permitted", "zone_type", "zone_sub_type",
            "zone_guide", "link", "min_lot_area_sq_ft", "min_lot_width_ft", "max_building_height_ft",
            "max_far", "max_coverage_percentage", "max_impervious_coverage_percentage",
            "min_front_yard_ft", "min_side_yard_ft", "min_side_yard_at_least_one_ft",
            "min_side_yard_both_ft", "min_rear_yard_ft", "min_landscaped_space_percentage",
            "open_space_percentage", "private_open_space_percentage", "other_ctrls", "city_id",
            "boundary", "check_if_user_can_unlock_address", "city_name", "city_region_slug",
            "stateObj_code", "is_code_data_available"
        ]
        
        fixed_parcel = []
        # Build the response
        response = {
            "top_zones_area_wise": zones_data[0]['top_zones_area_wise'] if zones_data else [],
            "plu_stats": plu_stats[0]['plu_stats'] if plu_stats else [],
            "zoning_districts": zoning_districts[0]['zoning_districts'] if zoning_districts else [],
            "popular_zoning": popular_zoning[0]['popular_zoning'] if popular_zoning else [],
            "popular_zoning_prospect": popular_zoning_prospect[0]['popular_zoning_prospect'] if popular_zoning_prospect else [],
            "parcel_prospect": parcel_prospect,
            "prospect_categories": prospect_categories[0]['prospect_categories'][0] if prospect_categories else {},
            "city_details": city_details,
            "zone_details": {
                "parkingRequirements": parsed_zone_details.get('parkingRequirements', []),
                "shortTermRental": parsed_zone_details.get('shortTermRental', []),
                "parcel": fixed_parcel,         
                "plus": parsed_zone_details.get('plus', []),
                "properties": fixed_properties,
                "controls": parsed_zone_details.get('controls', [])
            }
        }
        return response

    except Exception as e:
        print(f"Error fetching data for city {city_id}: {e}")
        return {"error": f"Error fetching data for city {city_id}: {e}"} 


def get_state_and_region_slugs(city_id: int) -> Tuple[str, str]:
    """
    Fetches the state_slug and region_slug for a given city ID.
    """
    query = "SELECT state_slug, region_slug FROM cities WHERE id = %s"
    data = get_data(query, (city_id,))

    if not data:
        raise ValueError(f"No data found for city_id {city_id}. Cannot generate state and region slugs.")

    state_slug = data[0].get('state_slug')
    region_slug = data[0].get('region_slug')

    if not state_slug or not region_slug:
        raise ValueError(f"Invalid data for city_id {city_id}: state_slug or region_slug is missing.")

    return state_slug, region_slug



def save_to_local_folder(data, city_id):
    """Save city data to a local folder and return file path and name."""
    try:
        state_slug, region_slug = get_state_and_region_slugs(city_id)
        base_folder_path = "all_file"
        os.makedirs(base_folder_path, exist_ok=True)
        file_name = f"{state_slug}_{region_slug}.json"
        file_path = os.path.join(base_folder_path, file_name) 
        # Minify the data 
        minified_data = json.dumps(data, separators=(',', ':'))
        with open(file_path, 'w') as file:
            file.write(minified_data)
        
        print(f"Data saved locally as {file_path}")
        return file_path, file_name
    except Exception as e:
        print(f"Error saving data locally for city {city_id}: {e}")
        raise


def upload_to_s3(local_folder: str, s3_manager: S3Manager):
    """
    Uploads all files in the local folder to S3.
    """
    try:
        if not os.path.exists(local_folder):
            logging.error(f"Folder {local_folder} does not exist.")
            return

        for file_name in os.listdir(local_folder):
            file_path = os.path.join(local_folder, file_name)

            if not os.path.isfile(file_path):
                continue

            s3_key = file_name
            s3_manager.upload_file(file_path, s3_key)
    except Exception as e:
        logging.error(f"Error uploading files to S3: {e}")


def process_cities(city_ids,comment):
    """
    Fetches city data, saves it locally, and uploads it to S3.
    """
    try:
        s3_manager = S3Manager(
            aws_access_key_id=config.aws_access_key_id,
            aws_secret_access_key=config.aws_secret_access_key,
            region_name=config.aws_region,
            bucket_name=config.aws_bucket
        )

        for city_id in city_ids:
            logging.info(f"Processing city with ID: {city_id}")

            city_data = fetch_city_data(city_id)
            if not city_data or "error" in city_data:
                logging.error(f"Error fetching data for city ID {city_id}: {city_data.get('error', 'Unknown error')}")
                continue

            file_path, file_name = save_to_local_folder(city_data, city_id)
            state_slug, region_slug = get_state_and_region_slugs(city_id)
            s3_key = f"{state_slug}/{region_slug}.json"

            s3_manager.upload_file(file_path, s3_key)
            logging.info(f"Uploaded {file_name} to S3 as {s3_key}")
            logging_table_update.LoggingUpdate(city_id,"City Uploaded to S3",comment)

        logging.info("All cities processed and uploaded to S3 successfully.")
    except Exception as e:
        logging.error(f"Error processing cities: {e}")

