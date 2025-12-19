import sys
import os
current_dir = os.getcwd()
sys.path.append(current_dir)
from src.commons import logger
import src.zoneomics.plu_jonsb_task.config as config
import datetime
import logging
from src.zoneomics.plu_jonsb_task.db_manager import DBConnection

# Get the current date as a string in the format YYYY-MM-DD
current_date = datetime.datetime.now().strftime("%Y-%m-%d")
DB = DBConnection(config)   # always returns the same instance

# Create the log file name with the current date
log_file = f"src/logs/logs_{current_date}.log"


logger.setup_logging(log_file, log_level=logging.INFO)


def process_zone_flags(city_ids):
    conn, cur = DB.connect()

    logger.log_message("\n.....PLU Flags Tagging Starting...", log_level=logging.INFO)

    for id in city_ids:
        logger.log_message("\n.....PLU Flags Tagging Starting For City Id: " + str(id), log_level=logging.INFO)
        print("\n.....PLU Flags Tagging Starting For City_id: ", id)
        flag = "single family"
        single_family_update = """
            UPDATE zones SET single_family_permitted = CASE
            WHEN plu_jsonb::text ILIKE %s THEN true
            ELSE false END
            WHERE city_id = %s
            AND plu_jsonb IS NOT NULL;
        """

        cur.execute(single_family_update, (f"%{flag}%", id))
        conn.commit()

        # print(f"Single family flags updated. {cur.rowcount} rows updated....")

        flag = "two family"
        two_family_update = """
            UPDATE zones SET two_family_permitted = CASE
            WHEN plu_jsonb::text ILIKE %s THEN true
            ELSE false END
            WHERE city_id = %s
            AND plu_jsonb IS NOT NULL;
            """

        cur.execute(two_family_update, (f"%{flag}%", id))
        conn.commit()

        # print(f"Two family flags updated. {cur.rowcount} rows updated....")

        flag = "multi family"
        multi_family_update = """
            UPDATE zones SET multi_family_permitted = CASE
            WHEN plu_jsonb::text ILIKE %s THEN true
            ELSE false END
            WHERE city_id = %s
            AND plu_jsonb IS NOT NULL;
            """

        cur.execute(multi_family_update, (f"%{flag}%", id))
        conn.commit()

        # print(f"Multi family flags updated. {cur.rowcount} rows updated....")

        flag = "commercial"
        commerical_uses_permitted = """
            UPDATE zones SET commercial_uses_permitted = CASE
            WHEN plu_jsonb::text ILIKE %s THEN true
            ELSE false END
            WHERE city_id = %s
            AND plu_jsonb IS NOT NULL;
            """

        cur.execute(commerical_uses_permitted, (f"%{flag}%", id))
        conn.commit()

        # print(f"Commercial uses flags updated. {cur.rowcount} rows updated....")

        flag = "industrial"
        industrial = """
            UPDATE zones SET industrial = CASE
            WHEN plu_jsonb::text ILIKE %s THEN true
            ELSE false END
            WHERE city_id = %s
            AND plu_jsonb IS NOT NULL;
            """
        cur.execute(industrial, (f"%{flag}%", id))
        conn.commit()

        # print(f"Industrial uses flags updated. {cur.rowcount} rows updated....")

        flag = "accessory dwelling unit"
        adu_local_permitted = """
            UPDATE zones SET adu_local_permitted = CASE
            WHEN plu_jsonb::text ILIKE %s THEN true
            ELSE false END
            WHERE city_id = %s
            AND plu_jsonb IS NOT NULL;
            """

        cur.execute(adu_local_permitted, (f"%{flag}%", id))
        conn.commit()

        flag = "residential"
        residential_permitted = """
            UPDATE zones SET general_residential_permitted = CASE
            WHEN plu_jsonb::text ILIKE %s THEN true
            ELSE false END
            WHERE city_id = %s
            AND plu_jsonb IS NOT NULL;
            """

        cur.execute(residential_permitted, (f"%{flag}%", id))
        conn.commit()