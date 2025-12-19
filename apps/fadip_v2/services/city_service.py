from apps.fadip.services import (
    plu_tag_bulk,
    controls_json as ctrl_tags,
    plu_flags,
    city_meta,
)
from apps.fadip.services.geojson_service import get_redfin_geom, get_geom_v3
from apps.fadip.services.prospect_cat import CityParcelUpdater
from apps.fadip.services.process_file_landtech import process_option


def process_city(city_id, state, comment):
    try:
        plu_tag_bulk.process_cities_tag(city_ids=[city_id], comment=comment)
        ctrl_tags.get_json_control(city_ids=[city_id], comment=comment)
        plu_flags.process_zone_flags(city_ids=[city_id])
        CityParcelUpdater(city_id).update_data(comment=comment)

        if state == "Florida":
            process_option(city_ids=[city_id], comment=comment)

        get_redfin_geom(city_ids=[city_id], comment=comment)
        get_geom_v3(city_ids=[city_id], comment=comment)
        city_meta.process_cities(city_ids=[city_id], comment=comment)
        ctrl_tags.update_date_modified_minor(city_ids=[city_id])

    except Exception as e:
        print(f"Error processing city {city_id}: {e}")
