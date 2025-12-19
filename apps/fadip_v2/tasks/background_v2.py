import time
from django.db import connection


from apps.fadip_v2.services.support_functions import (
    get_distinct_state_county,
    log_update,
    get_state,
    hit_basett_summary
)
from apps.fadip_v2.services.parcel_update import CityParcelUpdater, ParcelUpdater
from apps.fadip_v2.services.plu_tag_bulk import process_cities_tag
from apps.fadip_v2.services.controls_json import get_json_control, update_date_modified_minor
from apps.fadip_v2.services.plu_flags import process_zone_flags
from apps.fadip_v2.services.process_file_landtech import process_option
from apps.fadip_v2.services.gen_geojson import get_redfin_geom
from apps.fadip_v2.services.gen_geojson_v3 import get_geom_v3
from apps.fadip_v2.services import ctrl_tags
from apps.fadip_v2.services.city_meta import process_cities
from apps.fadip_v2.services.parcel_checker import parcel_checker
from apps.fadip_v2.services.fadip_table_logs import fadip__table_logs
from apps.fadip_v2.services.email_helper import email_helper
from apps.fadip_v2.services.wiki_cities_updater import WikiCitiesUpdater


def background_processing_v2(city_ids, function, comment, request_id):
    try:
        # Django manages DB connections internally
        if function == '*':
            process_state_county_parcels(city_ids, comment, source='v2')

        states = get_state(city_ids)

        for city_id, state in states:

            if function in ('*', 'exclude_parcel_update'):
                process_city(city_id, state, comment)

            elif function == 'geojson':
                if state == 'Florida':
                    process_option(city_ids=[city_id], comment=comment)

                get_redfin_geom(city_ids=[city_id], comment=comment)
                get_geom_v3(city_ids=[city_id], comment=comment)
                ctrl_tags.update_date_modified_minor(city_ids=[city_id])

            elif function == 'city_meta':
                process_cities(city_ids=[city_id], comment=comment)

            elif function == 'prospect_categories':
                CityParcelUpdater(city_id).update_data(comment=comment)

        if function in ('*', 'april_reports', 'exclude_parcel_update'):
            parcel_checker.zone_report(city_ids, comment)

        if function in ('*', 'sync_cities_with_server', 'prospect_categories', 'exclude_parcel_update'):
            CityParcelUpdater.sync_cities_with_server(city_ids, comment)

        if function in ('*', 'wiki_cities_updater'):
            WikiCitiesUpdater(city_ids).run(comment)

        if function in ('*', 'summary'):
            hit_basett_summary(city_ids, comment)

        if function == 'flum_updation':
            process_state_county_parcels(city_ids, comment)
            for city_id in city_ids:
                CityParcelUpdater(city_id).update_data(comment=comment)
                process_cities(city_ids=[city_id], comment=comment)
            CityParcelUpdater.sync_cities_with_server(city_ids, comment)

        fadip__table_logs.update_fadip_part2_request(request_id)
        email_helper.sendEmail()

        time.sleep(5)

    except Exception as e:
        print(f"❌ Error processing {city_ids}: {e}")



def process_state_county_parcels(city_ids, comment, source='v1', state=None, county=None):

    if state and county:
        state_county_list = [(state, county, city_ids)]
    else:
        state_county_list = get_distinct_state_county(city_ids)
        print(f"Distinct state and county combinations: {state_county_list}")

    for state, county, grouped_city_ids in state_county_list:
        print(f"Processing state: {state}, county: {county}")
        parcel_updater = ParcelUpdater()

        if not parcel_updater.process_parcels_and_zones(state, county, grouped_city_ids):
            print(f"[LOG] No parcel data exists for state: {state}, county: {county}. Skipping processing.")
            for city_id in grouped_city_ids:
                if source == 'v2':
                    log_update(city_id, "Running Fadipv2 manually", comment)
                log_update(city_id, "No parcel data exists", comment)
            continue

        for city_id in grouped_city_ids:
            if source == 'v2':
                log_update(city_id, "Running Fadipv2 manually", comment)
            log_update(city_id, "parcel update", comment)




def process_city(city_id, state, comment):
    """Processes a single city's data."""
    try:
        process_cities_tag(city_ids=[city_id], comment=comment)
        get_json_control(city_ids=[city_id], comment=comment)
        process_zone_flags(city_ids=[city_id])
        CityParcelUpdater(city_id).update_data(comment=comment)
        if state == 'Florida':
            process_option(city_ids=[city_id], comment=comment)

        get_redfin_geom(city_ids=[city_id], comment=comment)
        get_geom_v3(city_ids=[city_id], comment=comment)
        process_cities(city_ids=[city_id], comment=comment)
        update_date_modified_minor(city_ids=[city_id])

    except Exception as e:
        print(f"Error processing city {city_id}: {e}")