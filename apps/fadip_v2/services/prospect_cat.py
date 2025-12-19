import src.zoneomics.plu_jonsb_task.config as config
import json
import requests
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update
from src.zoneomics.plu_jonsb_task.db_manager import DBConnection

class CityParcelUpdater:

    def __init__(self, city_id):
        DB = DBConnection(config)

        self.city_id = city_id
        self.connection, self.cursor = DB.connect()

    def update_data(self, comment):
        try:
            city_id = self.city_id
            print(f"\n🔍 Updating parcels exists and prospect_categories for city_id: {city_id}")

            # Fetch state and county for the city
            query = "SELECT state, county FROM cities WHERE id = %s;"
            self.cursor.execute(query, (city_id,))
            result = self.cursor.fetchone()

            if not result:
                return {"status": "error", "message": f"No city found with id {city_id}"}

            state, county = result
            county_slug, state_slug = self._get_state_county_slug(state, county)
            parcel_table = f'p_usa_{state_slug}_{county_slug}'

            self._update_parcels_exists_flag(parcel_table, city_id)
            self.update_city_id_if_no_parcels(parcel_table, city_id)
            self._update_prospect_categories(city_id, county, state)
            logging_table_update.LoggingUpdate(city_id, "prospect category and parcels_exists updated", comment)

            return {"status": "Success", "message": "City data updated with parcel flags and prospect categories"}

        except Exception as e:
            return {"status": "error", "message": str(e)}

    def _get_state_county_slug(self, state, county):
        county = str(county).lower().replace(' ', '_').replace('-', '_').replace("'", "_").replace('.', '')
        state = str(state).lower().replace(' ', '_').replace('-', '_').replace('.', '')
        return county, state

    def _update_parcels_exists_flag(self, parcel_table, city_id):
        try:
            # Check if the table exists in the database
            check_table_query = """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables 
                    WHERE table_name = %s
                );
            """
            self.cursor.execute(check_table_query, (parcel_table,))
            table_exists = self.cursor.fetchone()[0]

            if not table_exists:
                print(f"Table {parcel_table} does not exist. Setting parcels_exists to FALSE for city_id {city_id}.")
                self.cursor.execute("""
                    UPDATE cities
                    SET parcels_exists = FALSE
                    WHERE id = %s
                """, (city_id,))
                self.connection.commit()
                return

            # If table exists, proceed
            # 1. Check address coverage
            query = f"""
                SELECT
                    COUNT(*) AS total_parcels,
                    COUNT(address) FILTER (WHERE address IS NOT NULL) AS parcels_with_address
                FROM {parcel_table}
                WHERE city_id = %s
            """
            self.cursor.execute(query, (city_id,))
            total_parcels, parcels_with_address = self.cursor.fetchone()

            if total_parcels > 80:
                address_coverage = (parcels_with_address / total_parcels) * 100
            else:
                address_coverage = 0
            print("Address coverage is: ", address_coverage)

            # 2. Check parcels near city centroid (>200)
            centroid_check_query = f"""
                SELECT EXISTS (
                    SELECT 1
                    FROM {parcel_table}
                    WHERE ST_DWithin(
                        geom,
                        (SELECT ST_Centroid(geom) FROM cities WHERE id = %s),
                        100 -- roughly ~100m buffer (adjust if needed)
                    )
                )
            """
            self.cursor.execute(centroid_check_query, (city_id,))
            parcel_near_centroid_exists = self.cursor.fetchone()[0]  # TRUE or FALSE
            print(f"Parcel near centroid exists: {parcel_near_centroid_exists}")

            # Decide parcels_exists
            if address_coverage > 80 and parcel_near_centroid_exists:
                self.cursor.execute("""
                    UPDATE cities
                    SET parcels_exists = TRUE
                    WHERE id = %s
                """, (city_id,))
            else:
                self.cursor.execute("""
                    UPDATE cities
                    SET parcels_exists = FALSE
                    WHERE id = %s
                """, (city_id,))

            self.connection.commit()

        except Exception as e:
            print(f"Error: {e}")
            raise

    def update_city_id_if_no_parcels(self, table, city_id):
        try:
            # Check the current value of parcels_exists
            query = "SELECT parcels_exists FROM cities WHERE id = %s"
            self.cursor.execute(query, (city_id,))
            parcels_exists_result = self.cursor.fetchone()

            if not parcels_exists_result:
                print(f"No city found with id {city_id}")
                return {"status": "error", "message": f"No city found with id {city_id}"}

            parcels_exists = parcels_exists_result[0]

            if not parcels_exists:
                # Check if the parcel table exists before trying to update
                check_table_query = """
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = %s
                    );
                """
                self.cursor.execute(check_table_query, (table,))
                table_exists = self.cursor.fetchone()[0]

                if not table_exists:
                    print(f"⚠️ Table {table} does not exist. Skipping city_id nullification.")
                    return {"status": "warning",
                            "message": f"Table {table} does not exist. Skipped city_id NULL update."}

                # If table exists, proceed to NULL city_id
                update_query = f"UPDATE {table} SET city_id = NULL WHERE city_id = %s"
                self.cursor.execute(update_query, (city_id,))
                self.connection.commit()
                print(f"✅ Set city_id to NULL for all rows where city_id = {city_id} as parcels_exists is FALSE")
                return {"status": "success", "message": f"City ID {city_id} set to NULL in the table"}

            # If parcels_exists is TRUE, do nothing
            print(f"✅ parcels_exists is TRUE for city_id {city_id}. No changes made.")
            return {"status": "success", "message": f"No changes made as parcels_exists is TRUE for city_id {city_id}"}

        except Exception as e:
            print(f"Error updating city_id for city_id {city_id}: {e}")
            return {"status": "error", "message": str(e)}


    def _update_prospect_categories(self, city_id, county, state):
        try:
            # Check the current value of parcels_exists
            query = "SELECT parcels_exists FROM cities WHERE id = %s"
            self.cursor.execute(query, (city_id,))
            parcels_exists_result = self.cursor.fetchone()

            if not parcels_exists_result:
                print(f"No city found with id {city_id}")
                return

            parcels_exists = parcels_exists_result[0]

            if not parcels_exists:
                # If parcels_exists is FALSE, set prospect_categories to NULL
                update_query = "UPDATE cities SET prospect_categories = NULL WHERE id = %s"
                self.cursor.execute(update_query, (city_id,))
                self.connection.commit()
                print(f"✅ Set prospect_categories to NULL for city_id {city_id} as parcels_exists is FALSE")
                return

            # If parcels_exists is TRUE, calculate and update prospect_categories
            city_json = {}
            for key, value in config.plus_usage.items():
                query = """
                    SELECT
                        count(*)
                    FROM
                        (
                            SELECT
                                *
                            FROM
                                p_usa
                            WHERE
                                state = %s
                                AND county = %s
                                and address IS NOT NULL
                        ) AS tab1
                    INNER JOIN
                        (
                            SELECT
                                tab1.*, tab2.geom
                            FROM
                                (
                                    SELECT
                                        *
                                    FROM
                                        zones
                                    WHERE
                                        city_id = %s
                                    AND plu_jsonb::text ilike  %s
                                ) AS tab1
                            INNER JOIN
                                (
                                    SELECT
                                        *
                                    FROM
                                        geometries
                                    WHERE
                                        city_id = %s
                                ) AS tab2 ON tab1.id = tab2.zone_id
                        ) AS tab2 ON ST_Within(tab1.geom_pnt, tab2.geom)
                """
                self.cursor.execute(query, (state, county, city_id, f"%{value}%", city_id))
                result = self.cursor.fetchone()
                city_json[key] = result[0] if result else 0

            city_json_str = json.dumps(city_json)
            update_query = 'UPDATE cities SET prospect_categories = %s WHERE id = %s'
            self.cursor.execute(update_query, (city_json_str, city_id))
            self.connection.commit()
            print(f"✅ Updated prospect_categories for city_id {city_id}: {city_json_str}")
        except Exception as e:
            print(f"Error updating prospect_categories for city_id {city_id}: {e}")
            raise

    def sync_cities_with_server(city_ids, comment=None):
        """Send a request to sync the processed cities with the external server."""
        try:
            city_id_str = ','.join(map(str, city_ids))
            sync_url = f"{config.parcel_url}?city_id={city_id_str}"
            # ✅ Add comment if provided
            if comment:
                sync_url += f"&comment={requests.utils.quote(str(comment))}"

            response = requests.get(sync_url)
            print(f"Sync response: {response.status_code} - {response.text}")
        except Exception as e:
            print(f"Error syncing cities {city_ids}: {e}")