import time
from apps.fadip.services.db_manager import DBConnection
from apps.fadip.services import (
    parcel_checker,
    city_meta,
    email_helper,
    fadip_table_logs,
)
from apps.fadip.services.parcel_service import process_state_county_parcels
from apps.fadip.services.city_service import process_city
from apps.fadip.services.geojson_service import (
    get_redfin_geom,
    get_geom_v3,
)
from apps.fadip.services.support_functions import get_state
from apps.fadip.services.wiki_cities_updater import WikiCitiesUpdater
from apps.fadip.services.basett_summary import hit_basett_summary
from apps.fadip.services.threadchecker import thread_checker


def start_process_data_v2(city_ids, function, comment, request_id, task_metadata):
    """
    Entry point called by Django view
    """

    def _runner():
        _background_processing_v2(city_ids, function, comment, request_id)

    # Reuse your existing thread manager
    thread_checker.add_task(_runner, task_metadata)


def _background_processing_v2(city_ids, function, comment, request_id):
    conn, cur = DBConnection.connect()

    try:
        # ---------------------------
        # State / County parcels
        # ---------------------------
        if function == "*":
            process_state_county_parcels(city_ids, comment, source="v2")

        # ---------------------------
        # Per-city processing
        # ---------------------------
        states = get_state(city_ids)

        for city_id, state in states:

            if function in ("*", "exclude_parcel_update"):
                process_city(city_id, state, comment)

            elif function == "geojson":
                if state == "Florida":
                    from apps.fadip.services.process_file_landtech import process_option
                    process_option(city_ids=[city_id], comment=comment)

                get_redfin_geom(city_ids=[city_id], comment=comment)
                get_geom_v3(city_ids=[city_id], comment=comment)

            elif function == "city_meta":
                city_meta.process_cities(city_ids=[city_id], comment=comment)

            elif function == "prospect_categories":
                from apps.fadip.services.prospect_cat import CityParcelUpdater
                CityParcelUpdater(city_id).update_data(comment=comment)

        # ---------------------------
        # Reports
        # ---------------------------
        if function in ("*", "april_reports", "exclude_parcel_update"):
            parcel_checker.zone_report(city_ids, comment)

        # ---------------------------
        # Sync
        # ---------------------------
        if function in ("*", "sync_cities_with_server", "prospect_categories", "exclude_parcel_update"):
            from apps.fadip.services.prospect_cat import CityParcelUpdater
            CityParcelUpdater.sync_cities_with_server(city_ids, comment)

        # ---------------------------
        # Wiki
        # ---------------------------
        if function in ("*", "wiki_cities_updater"):
            WikiCitiesUpdater(city_ids).run(comment)

        # ---------------------------
        # Summary
        # ---------------------------
        if function in ("*", "summary"):
            hit_basett_summary(city_ids, comment)

        # ---------------------------
        # FLUM
        # ---------------------------
        if function == "flum_updation":
            process_state_county_parcels(city_ids, comment)
            for city_id in city_ids:
                from apps.fadip.services.prospect_cat import CityParcelUpdater
                CityParcelUpdater(city_id).update_data(comment=comment)
                city_meta.process_cities(city_ids=[city_id], comment=comment)

        fadip_table_logs.update_fadip_part2_request(request_id)
        email_helper.sendEmail()

        print(f"Finished processing cities: {city_ids}")
        time.sleep(5)

    except Exception as e:
        print(f"Error processing cities {city_ids}: {e}")

    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()
