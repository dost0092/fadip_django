import json

import psycopg2
import os
import src.zoneomics.plu_jonsb_task.geojson_config as conf
import src.zoneomics.plu_jonsb_task.config as config
import src.zoneomics.plu_jonsb_task.geojson_support_functions as sf
import shutil, subprocess
import boto3
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update
import datetime
import logging
from src.commons import logger

# Get the current date as a string in the format YYYY-MM-DD
current_date = datetime.datetime.now().strftime("%Y-%m-%d")

# Create the log file name with the current date
log_file = f"src/logs/logs_{current_date}.log"


logger.setup_logging(log_file, log_level=logging.INFO)

def build_geojson(db, cur, option, option_id, temp_table_final):
    postgreSQL_select_Query = db.build_query(option, temp_table_final)

    # Use server-side cursor
    cur.itersize = 1000
    cur.execute(postgreSQL_select_Query)

    z_order = conf.files_orders.get(option_id, [])

    for row in cur:  # stream rows instead of fetchall
        feature = row[0] if isinstance(row[0], dict) else json.loads(row[0])

        # Reorder the properties based on property_order
        ordered_properties = {key: feature['properties'][key] for key in z_order if key in feature['properties']}
        feature['properties'] = ordered_properties

        yield feature

def get_redfin_geom(city_ids,comment):
    """Retrieve and export geographic data as GeoJSON files."""
    logger.log_message("\n.....Cities Geojson Starting...", log_level=logging.INFO)
    file_path = conf.file_path

    # Check if the specified path exists and is a directory
    if os.path.exists(file_path) and os.path.isdir(file_path):
        try:
            # Remove the directory and its contents recursively
            shutil.rmtree(file_path)
            print(f"Successfully removed: {file_path}")
        except OSError as e:
            print(f"Error: {e}")
    else:
        print(f"The specified path does not exist or is not a directory: {file_path}")
    db = sf.DatabaseConnector(
        host_name=config.db_host,
        port_number=config.db_port,
        database_name=config.db_database,
        user_name=config.db_username,
        password_user=config.db_password
    )

    with psycopg2.connect(
        host=config.db_host,
        port=config.db_port,
        database=config.db_database,
        user=config.db_username,
        password=config.db_password
    ) as conn:
        cur = conn.cursor()

        for city_id_begin in city_ids:
            print("Geojson Starting for: ", city_id_begin)
            logger.log_message("\n.....Geojson Starting for City ID: " + str(city_id_begin), log_level=logging.INFO)
            run_function = "select fn_update_plu_controls(%s)" % city_id_begin
            cur.execute(run_function)
            conn.commit()

            for option_type in conf.option_list:
                option = option_type[0]
                option_name = option_type[1]
                # print(f"Type of Option Running: {option_name}")

                if option == 'a':
                    option_id = 'z'
                    city_id = db.get_city_ids_z(city_id_begin)
                    flag = True
                elif option == 'b':
                    option_id = 'zp'
                    city_id = db.get_city_ids_zp(city_id_begin)
                    flag = False
                elif option == 'c':
                    option_id = 'zc'
                    city_id = db.get_city_ids_zc(city_id_begin)
                    flag = False
                elif option == 'd':
                    option_id = 'zpc'
                    city_id = db.get_city_ids_zpc(city_id_begin)
                    flag = False
                elif option == 'e':
                    option_id = 'zpt'
                    city_id = db.get_city_ids_zpt(city_id_begin)
                    flag = False
                elif option == 'f':
                    option_id = 'zct'
                    city_id = db.get_city_ids_zct(city_id_begin)
                    flag = False
                elif option == 'g':
                    option_id = 'zptct'
                    city_id = db.get_city_ids_zptct(city_id_begin)
                    flag = False

                for id_ in city_id:
                    id_ = id_[0]
                    directory = os.path.join(file_path, str(id_))

                    if not os.path.exists(directory):
                        os.makedirs(directory)

                    # Define the names of the temporary tables
                    temp_table_zones = f'temp_table_{id_}_zones_zptct'
                    temp_table_geom = f'temp_table_{id_}_geom_zptct'
                    temp_table_final = f'temp_table_{id_}_final_zptct'

                    if flag:
                        # Drop existing temporary tables
                        db.drop_table(temp_table_zones)
                        db.drop_table(temp_table_geom)
                        db.drop_table(temp_table_final)

                        create_table = "select id as gid, zone_code as g_zone_code, city_id as g_city_id, zone_id as g_zone_id, ST_Transform(geom, 4326) as wkb_geometry from geometries where city_id=%s" % (
                            id_)
                        db.create_table(temp_table_geom, create_table)

                        acc = "'%access%'"
                        get_plus = "SELECT EXISTS ( \
                            SELECT permitted_land_uses_jsonb \
                            FROM zones \
                            WHERE city_id = %s and permitted_land_uses_jsonb is not null \
                        );" % (id_)

                        cur.execute(get_plus)
                        plus = cur.fetchall()

                        create_table = f""" SELECT id,zone_code,zone_name,zone_type,zone_sub_type,zone_guide,zone_code_link,min_lot_area_sq_ft,min_lot_width_ft,max_building_height_ft,max_far,other_ctrls,city_id,single_family_permitted,two_family_permitted,multi_family_permitted,commercial_uses_permitted,max_coverage,industrial,min_front_yard_ft,min_rear_yard_ft,max_impervious_coverage_percentage,min_side_yard_ft,min_side_yard_at_least_one_ft,min_side_yard_both_ft,min_landscaped_space_percentage,open_space_percentage,private_open_space_percentage,adu_local_permitted,adu_state_permitted,short_term_rentals_permitted,date_modified,pg_audit_created_by,pg_audit_updated_by,pg_audit_created_at,pg_audit_updated_at,controls_jsonb,plu_jsonb,short_term_rental,controls_gde,area,parking_requirements,max_density_du_per_acre,gde_conditions,general_residential_permitted,
                                            (
                                                SELECT jsonb_object_agg(key, vals)
                                                FROM (
                                                    SELECT key, string_agg(elem, ', ' ORDER BY elem) AS vals
                                                    FROM (
                                                        SELECT key, elem
                                                        FROM jsonb_each(permitted_land_uses_jsonb) AS e(key, value)
                                                        CROSS JOIN LATERAL jsonb_array_elements_text(e.value) AS elem
                                                        WHERE jsonb_typeof(e.value) = 'array'
                                                    ) sub1
                                                    GROUP BY key
                                                ) sub2
                                            ) AS permitted_land_uses_jsonb,
                                           -- AS OF RIGHT
                                           (
                                               SELECT CASE
                                                          WHEN permitted_land_uses_jsonb->'as_of_right' IS NULL THEN NULL
                                                          ELSE jsonb_build_object(
                                                              'as_of_right',
                                                              (
                                                                  SELECT string_agg(value, ', ')
                                                                  FROM jsonb_array_elements_text(permitted_land_uses_jsonb->'as_of_right') AS value
                                                              )
                                                          )
                                                      END
                                           ) AS permitted_land_uses_as_of_right,
                                    
                                           -- CONDITIONAL
                                           (
                                               
                                                              SELECT jsonb_object_agg(key, vals)
                                                              FROM (
                                                                  SELECT key, string_agg(elem, ', ' ORDER BY elem) AS vals
                                                                  FROM (
                                                                      SELECT key, elem
                                                                      FROM jsonb_each(permitted_land_uses_jsonb) AS e(key, value)
                                                                      CROSS JOIN LATERAL jsonb_array_elements_text(e.value) AS elem
                                                                      WHERE jsonb_typeof(e.value) = 'array'
                                                                        AND key NOT IN (
                                                                            'as_of_right','prohibited','not_allowed','not_permitted','Prohibited','prohibited_uses'
                                                                        )
                                                                  ) sub1
                                                                  GROUP BY key
                                                              ) sub2
                                                         
                                           ) AS permitted_land_uses_conditional,
                                    
                                           -- ACCESSORIES
                                           (SELECT CASE  WHEN permitted_land_uses_jsonb IS NULL THEN NULL 
                                               ELSE ( SELECT jsonb_object_agg(key, vals) FROM (
                                                       SELECT key, string_agg(elem, ', ' ORDER BY elem) AS vals
                                                       FROM (
                                                           SELECT key, elem
                                                           FROM jsonb_each(permitted_land_uses_jsonb) AS e(key, value)
                                                           CROSS JOIN LATERAL jsonb_array_elements_text(e.value) AS elem
                                                           WHERE jsonb_typeof(e.value) = 'array'
                                                             AND key ILIKE %s
                                                       ) sub1
                                                       GROUP BY key
                                                   ) sub2
                                               )
                                           END) AS permitted_land_uses_accessories
                                    FROM zones
                                    WHERE city_id = %s""" % (acc, id_)

                        db.create_table(temp_table_zones, create_table)
                        query = "permitted_land_uses_as_of_right = '{}' \
                            WHERE permitted_land_uses_as_of_right is null;"
                        db.update_table(temp_table_zones, query)
                        query = "permitted_land_uses_conditional = '{}' \
                            WHERE permitted_land_uses_conditional is null;"
                        db.update_table(temp_table_zones, query)
                        query = "permitted_land_uses_accessories = '{}' \
                            WHERE permitted_land_uses_accessories is null;"
                        db.update_table(temp_table_zones, query)

                        row_count = db.count_records('zones', 'city_id', id_, where=True)
                        row_count2 = db.count_records(temp_table_zones, 'null', 'null', where=False)

                        if row_count[0][0] == row_count2[0][0]:
                            pass
                        else:
                            pass

                        table_name = "%s a USING %s b" % (temp_table_geom, temp_table_geom)
                        delete_duplicates_query = " a.gid < b.gid \
                            AND a.wkb_geometry = b.wkb_geometry;"
                        db.delete_records(table_name, delete_duplicates_query)

                        update_srid = 'wkb_geometry = ST_MakeValid(wkb_geometry) where st_isvalid(wkb_geometry,4326) = false'
                        db.update_table(temp_table_geom, update_srid)
                        # update_geometry_collection = "wkb_geometry = ST_CollectionExtract(wkb_geometry,3) where text(ST_AsText(wkb_geometry)) = 'GEOMETRY'"
                        geometry_text = '%GEOMETR%'
                        update_geometry_collection = "wkb_geometry = ST_CollectionExtract(wkb_geometry,3) where text(ST_AsText(wkb_geometry)) ilike '%s'"%(geometry_text)
                        db.update_table(temp_table_geom, update_geometry_collection)
                        delete_geom = 'length(ST_AsText(wkb_geometry))<160;'
                        db.delete_records(temp_table_geom, delete_geom)
                        delete_empty_geom = 'wkb_geometry is null;'
                        db.delete_records(temp_table_geom, delete_empty_geom)

                        tmp_table_2 = "'" + temp_table_zones + "'"
                        if plus[0][0]:
                            remove_non_ascii = 'select remove_non_ascii_v2(%s);' % (tmp_table_2)
                            cur.execute(remove_non_ascii)
                            conn.commit()

                        create_table = "select * from (select * from %s) as t1 inner join (select * \
                            from %s) as t2 on t1.g_zone_id=t2.id" % (temp_table_geom, temp_table_zones)
                        db.create_table(temp_table_final, create_table)
                    else:
                        pass

                    # geojson_data = build_geojson(db, cur, option, option_id, temp_table_final)

                    output_file_path = directory + '/' + str(id_) + '_' + option_id + '.geojson'
                    with open(output_file_path, 'w', encoding="utf-8") as f:
                        for feature in build_geojson(db, cur, option, option_id, temp_table_final):
                            json.dump(feature, f)
                            f.write('\n')

                    # Upload to S3 immediately after creating the file
                    upload_to_s3(output_file_path, 'geojson.data.delivery.stagging')
            if city_id_begin:
                logging_table_update.LoggingUpdate(city_id_begin,"gen_geojson updated",comment)

    for id in city_ids:
        table_name = 'temp_table_{}%'.format(id)
        drop_temp_table = """
                DO $$
                DECLARE
                    r text;
                BEGIN
                    FOR r IN (SELECT table_name FROM information_schema.tables WHERE table_name ILIKE '{}' LIMIT 2000)
                    LOOP
                        EXECUTE 'DROP TABLE IF EXISTS ' || r;
                    END LOOP;
                END $$;
        """.format(table_name)
        db.execute_query(drop_temp_table, None, False)

def upload_to_s3(local_file_path, s3_bucket):
    """Upload a single file to S3 and delete directory after each attempt."""
    session = boto3.Session(
        aws_access_key_id=config.aws_access_key_id,
        aws_secret_access_key=config.aws_secret_access_key
    )
    s3 = session.client('s3')
    relative_path = os.path.relpath(
        local_file_path,
        os.path.join('src', 'zoneomics', 'plu_jonsb_task', 'geojson_differential')
    )
    s3_key = os.path.join(relative_path).replace("\\", "/")

    try:
        s3.upload_file(local_file_path, s3_bucket, s3_key)
        print(f"Uploaded {local_file_path} to S3 as {s3_key}")
    except Exception as e:
        print(f"Error uploading {local_file_path}: {e}")
    finally:
        # remove the parent directory after each file attempt
        root_dir = os.path.join('src', 'zoneomics', 'plu_jonsb_task', 'geojson_differential')
        if os.path.exists(root_dir):
            try:
                shutil.rmtree(root_dir)
                print(f"Successfully removed: {root_dir}")
            except Exception as e:
                print(f"Error removing {root_dir}: {e}")
