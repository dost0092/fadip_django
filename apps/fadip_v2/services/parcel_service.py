from apps.fadip.services.parcel_update import ParcelUpdater
from apps.fadip.services.support_functions import get_distinct_state_county
from apps.fadip.services.logging_table_update import log_update


def process_state_county_parcels(city_ids, comment, source="v1", state=None, county=None):

    if state and county:
        state_county_list = [(state, county, city_ids)]
    else:
        state_county_list = get_distinct_state_county(city_ids)

    for state, county, grouped_city_ids in state_county_list:
        parcel_updater = ParcelUpdater()

        if not parcel_updater.process_parcels_and_zones(state, county, grouped_city_ids):
            for city_id in grouped_city_ids:
                if source == "v2":
                    log_update(city_id, "Running Fadipv2 manually", comment)
                log_update(city_id, "No parcel data exists", comment)
            continue

        for city_id in grouped_city_ids:
            if source == "v2":
                log_update(city_id, "Running Fadipv2 manually", comment)
            log_update(city_id, "parcel update", comment)
