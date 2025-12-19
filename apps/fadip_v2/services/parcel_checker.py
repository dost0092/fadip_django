import requests
from psycopg2 import connect

import src.zoneomics.plu_jonsb_task.config as conf
import psycopg2
import sib_api_v3_sdk
from sib_api_v3_sdk.models import SendSmtpEmailAttachment
import src.zoneomics.plu_jonsb_task.config as config
from sib_api_v3_sdk.rest import ApiException
import datetime
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update
import urllib.parse
from src.zoneomics.plu_jonsb_task.db_manager import DBConnection

# Get the current date as a string in the format YYYY-MM-DD
current_date = datetime.datetime.now().strftime("%Y-%m-%d")
DB = DBConnection(config)   # always returns the same instance

def get_state_county_slug(state, county):
    """
    Generate slugs for state and county.
    """
    county = str(county).lower().replace(' ', '_').replace('-', '_').replace("'", "_").replace('.', '')
    state = str(state).lower().replace(' ', '_').replace('-', '_').replace('.', '')
    return county, state

def zone_report(city_ids,comment):
    # Create a list to store missing cities for email
    missing_cities = []


    # Process each city_id one by one
    for city_id in city_ids:
        conn, cur = DB.connect()
        query = "SELECT id, county, state FROM cities WHERE id = %s"
        cur.execute(query, (city_id,))  # Execute query for a single city_id
        cities = cur.fetchall()

        for city_id, county, state in cities:
            try:
                county_slug, state_slug = get_state_county_slug(state, county)
                table_name = f'p_usa_{state_slug}_{county_slug}'
                sql_query = f"""
                    WITH filtered_zones AS (
                        SELECT g.geom, z.zone_type
                        FROM zones z
                        JOIN geometries g ON z.id = g.zone_id
                        WHERE z.city_id = %s
                          AND z.zone_type IN ('Residential', 'Commercial')
                    ),
                    matching_addresses AS (
                        SELECT p.address,
                               fz.zone_type AS zt,
                               ST_X(ST_Centroid(ST_Transform(p.geom, 4326))) AS longitude,
                               ST_Y(ST_Centroid(ST_Transform(p.geom, 4326))) AS latitude
                        FROM {table_name} p
                        JOIN filtered_zones fz
                          ON ST_Intersects(p.geom, fz.geom)  -- Spatial join
                        WHERE p.address IS NOT NULL
                          AND p.address <> ''
                    )
                    SELECT address, zt, latitude, longitude
                    FROM matching_addresses
                    ORDER BY RANDOM()
                    LIMIT 3;
                """
                cur.execute(sql_query, (city_id,))
                addresses = cur.fetchall()
                print(addresses,city_id)
                if not addresses:
                    missing_cities.append({"city_id": city_id, "state": state, "county": county})
                    logging_table_update.LoggingUpdate(city_id, "Parcel data missing. Email sent for collection.",comment)
                    continue

                key = conf.api_key_april

                successfully_sent = False  # Track if at least one request was successfully sent

                for address, zone_type, lat, lng in addresses:
                    encoded_address = urllib.parse.quote(address)
                    api_url = (
                        f"https://user.zoneomics.com/log/data-team/create-report?"
                        f"lat={lat}&lng={lng}&address={encoded_address}&city_id={city_id}&api_key={key}"
                    )
                    print(f"Sending request to: {api_url}")

                    try:
                        response = requests.get(api_url)
                        print(f"API response status for {address}: {response.status_code}")

                        if response.status_code == 200:  # If API call is successful
                            successfully_sent = True
                        else:
                            # Log failure when status is not 200
                            logging_table_update.LoggingUpdate(
                                city_id,
                                f"API call failed for {address}. Status code: {response.status_code}",
                                comment
                            )

                    except Exception as e:
                        print(f"Error sending API request for {address}: {e}")
                        # Log any exception that occurs during API call
                        logging_table_update.LoggingUpdate(
                            city_id,
                            f"API call failed for {address}. Error: {e}",
                            comment
                        )

                # Log only if at least one request was successful
                if successfully_sent:
                    logging_table_update.LoggingUpdate(city_id, "Parcel exists and API call for April report", comment)



            except psycopg2.Error as db_error:
                conn.rollback()  # <--- add this
                logging_table_update.LoggingUpdate(city_id, "parcel dont exist and email send for collect of parcel",comment)
                # Check if the error is because the table does not exist
                if "relation" in str(db_error) and "does not exist" in str(db_error):
                    missing_cities.append({
                        "city_id": city_id,
                        "state": state,
                        "county": county
                    })
                    print(f"Missing parcel data for city {city_id}. Added to email list.")
                else:
                    # Handle other database-related errors
                    print(f"Database error while processing city {city_id}: {db_error}")

            except Exception as e:
                print(f"Unexpected error processing city {city_id}: {e}")

    # If there are missing cities, send a single email
    if missing_cities:
        print(missing_cities)
        sendParcelEmail(missing_cities)

def sendParcelEmail(missing_cities):
    # Initialize Sendinblue configuration
    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key['api-key'] = conf.api_key


    # Build the email content dynamically
    if missing_cities:
        html_content = "<p>Dear Team,</p>"
        html_content += "<p>Please find the missing parcel data for the following cities:</p>"
        html_content += "<table border='1' style='border-collapse: collapse; width: 100%;'>"
        html_content += "<thead><tr><th>City ID</th><th>State</th><th>County</th></tr></thead>"
        html_content += "<tbody>"
        for city in missing_cities:
            html_content += f"<tr><td>{city['city_id']}</td><td>{city['state']}</td><td>{city['county']}</td></tr>"
        html_content += "</tbody></table>"
        html_content += "<p>Best regards,</p><p>Zoneomics Data Science Team</p>"
    else:
        html_content = "<p>Dear Team,</p><p>No missing parcel data was found.</p><p>Best regards,</p><p>Zoneomics Data Science Team</p>"

    # Sender and recipient details
    sender = {"name": "Zoneomics Data Science Team", "email": "ds@zoneomics.com"}
    to = [{"email": "fanoos@zoneomics.com", "name": "Fanoos Haider"}]
    cc = [{"email": "muzaffar@zoneomics.com", "name": "Muhammad Muzaffar"},
          {"email": "abdullahhashmi005@gmail.com", "name": "Abdullah Hashmi"}]

    # Email subject
    subject = f"Find Parcel Data Report - {current_date}"

    # Create the email object
    send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(
        to=to,
        cc=cc,
        html_content=html_content,
        sender=sender,
        subject=subject
    )

    # Send the email
    try:
        api_instance = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))
        api_response = api_instance.send_transac_email(send_smtp_email)
        print(api_response)
    except ApiException as e:
        print("Exception when calling SMTPApi->send_transac_email: %s\n" % e)