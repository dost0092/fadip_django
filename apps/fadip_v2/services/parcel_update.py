from src.zoneomics.plu_jonsb_task.db_manager import DBConnection
import src.zoneomics.plu_jonsb_task.config as config

class ParcelUpdater:
    def __init__(self):
        """
        Initialize with a PostgreSQL database connection using config.
        """
        DB = DBConnection(config)
        self.connection, self.cursor = DB.connect()


    def _reset_parcel_city_zone_info(self, state, county, grouped_city_ids):
        """
        Reset city_id, city_name, zone_id, and flum_id to NULL for parcels.
        - If grouped_city_ids is provided, filter by those city_ids.
        - If grouped_city_ids is None, reset using parcel ID chunks of 100,000.
        """
        print(f"Resetting city_id, city_name, zone_id, and flum_id for state: {state}, county: {county}, city_id: {grouped_city_ids}")
        county_slug, state_slug = self._get_state_county_slug(state, county)
        table = f'p_usa_{state_slug}_{county_slug}'

        try:
            city_ids_str = ', '.join(map(str, grouped_city_ids))
            query = f"""
                UPDATE {table}
                SET city_id = NULL,
                    city_name = NULL,
                    zone_id = NULL,
                    flum_id = NULL
                WHERE city_id IN ({city_ids_str})
            """
            self.cursor.execute(query)
            self.connection.commit()
            print(f"✅ Successfully reset city/zone info for table {table}")

        except Exception as e:
            print(f"❌ Error resetting city/zone info for table {table}: {e}")

    def _get_state_county_slug(self, state, county):
        """
        Generate slugs for state and county.
        """
        county = str(county).lower().replace(' ', '_').replace('-', '_').replace("'", "_").replace('.', '')
        state = str(state).lower().replace(' ', '_').replace('-', '_').replace('.', '')
        return county, state

    def _get_parcel_min_max(self, parcel_table):
        """
        Get minimum and maximum parcel ID from a table.
        """
        self.cursor.execute(f"""
            SELECT
                MIN(id) AS min_parcel_id,
                MAX(id) AS max_parcel_id
            FROM
                {parcel_table}
        """)
        self.connection.commit()
        result = self.cursor.fetchone()
        return result

    def _get_included_city_ids(self, grouped_city_ids):
        try:
            query1 = """
                SELECT city_id
                FROM zones
                WHERE city_id = ANY(%s)
                GROUP BY city_id
                HAVING SUM(CASE WHEN zone_name <> 'No Zoning' THEN 1 ELSE 0 END) > 0
            """
            self.cursor.execute(query1, (grouped_city_ids,))
            zoning_cities = {row[0] for row in self.cursor.fetchall()}

            query2 = """
                SELECT city_id
                FROM zones
                WHERE city_id = ANY(%s)
                GROUP BY city_id
                HAVING SUM(CASE WHEN permitted_land_uses_jsonb IS NOT NULL THEN 1 ELSE 0 END) > 0;
            """
            self.cursor.execute(query2, (grouped_city_ids,))
            plu_cities = {row[0] for row in self.cursor.fetchall()}

            included_city_ids = zoning_cities.intersection(plu_cities)

            return included_city_ids
        except Exception as e:
            print(f"Error fetching excluded city IDs: {e}")
            return set()

    def _update_city_zone_info(self, state, county, grouped_city_ids,):
        """
        Update city zone info for a specific state and county.
        """
        print("Processing Zone Info for state: ", state, " county:", county, " for parcels table")

        county_slug, state_slug = self._get_state_county_slug(state, county)
        table = f'p_usa_{state_slug}_{county_slug}'

        # Get the IDs of cities to exclude
        included_city_ids = self._get_included_city_ids(grouped_city_ids)
        print("City IDs for parcels to Update Zone_info: ", included_city_ids)

        min_parcel_id, max_parcel_id = self._get_parcel_min_max(table)
        print("Min parcel id: ", min_parcel_id, " Max parcel id: ", max_parcel_id)

        while min_parcel_id <= max_parcel_id:
            if included_city_ids:
                query = f"""
                    UPDATE {table} AS parcel_table
                    SET zone_id = geometries.zone_id,
                        city_id = geometries.city_id,
                        city_name = cities.name
                    FROM geometries
                    JOIN cities ON cities.id = geometries.city_id
                    WHERE geometries.city_id IN %s
                      AND ST_Intersects(parcel_table.geom_pnt, geometries.geom)
                      AND parcel_table.id BETWEEN %s AND %s;
                """
                self.cursor.execute(query, (
                    tuple(included_city_ids),
                    min_parcel_id,
                    min_parcel_id + 100000
                ))
            self.connection.commit()
            min_parcel_id += 100000

    def _update_city_flum_info(self, state, county, grouped_city_ids):
        """
        Update city zone info for a specific state and county.
        """
        print("Processing FLum Info for state: ", state, " county:", county, " for parcels table")

        county_slug, state_slug = self._get_state_county_slug(state, county)
        table = f'p_usa_{state_slug}_{county_slug}'

        # Get the IDs of cities to exclude
        included_city_ids = self._get_included_city_ids(grouped_city_ids)
        print("Included city IDs for FLum: ", included_city_ids)

        min_parcel_id, max_parcel_id = self._get_parcel_min_max(table)
        print("Min parcel id: ", min_parcel_id, " Max parcel id: ", max_parcel_id)

        while min_parcel_id <= max_parcel_id:
            if included_city_ids:
                query = f"""
                    UPDATE {table} AS parcel_table
                    SET flum_id = flum_geometries.flum_zone_id
                    FROM flum_geometries
                    WHERE flum_geometries.flum_city_id IN (select id from flum_cities where city_id in(
                          SELECT id FROM cities WHERE state = %s AND county = %s and id in %s)
                      )
                      AND ST_Intersects(parcel_table.geom_pnt, flum_geometries.geom)
                      AND parcel_table.id BETWEEN %s AND %s
                """
                self.cursor.execute(query, (state,county,tuple(included_city_ids),min_parcel_id,min_parcel_id + 100000))

            self.connection.commit()
            min_parcel_id += 100000

    def _table_exists(self, table_name):
        """
        Check if the given table exists in the database.
        """
        query = """
            SELECT EXISTS (
                SELECT FROM pg_catalog.pg_tables
                WHERE tablename = %s
            )
        """
        try:
            self.cursor.execute(query, (table_name,))
            return self.cursor.fetchone()[0]
        except Exception as e:
            print(f"[ERROR] Error checking if table {table_name} exists: {e}")
            return False

    def _table_has_data(self, table_name):
        """
        Check if the given table contains at least one row.
        """
        query = f"SELECT COUNT(*) FROM {table_name}"
        try:
            self.cursor.execute(query)
            count = self.cursor.fetchone()[0]
            return count > 0
        except Exception as e:
            print(f"[ERROR] Error checking data in table {table_name}: {e}")
            return False

    def process_parcels_and_zones(self, state, county,grouped_city_ids):
        """
        Public method to process both city parcel and zone info.
        Steps:
        1. Check if the table exists.
        2. Check if the table contains data.
        3. If table is missing or empty, log and skip processing.
        4. Else, run the processing functions.
        """
        county_slug, state_slug = self._get_state_county_slug(state, county)
        table_name = f'p_usa_{state_slug}_{county_slug}'

        # Check if the table exists
        if not self._table_exists(table_name):
            return

        # Check if the table contains data
        if not self._table_has_data(table_name):
            return

        # Proceed with processing if table exists and has data
        print(f"Table {table_name} exists and has data. Starting processing for state: {state}, county: {county}.")
        self._reset_parcel_city_zone_info(state, county, grouped_city_ids)
        self._update_city_zone_info(state, county,grouped_city_ids)
        self._update_city_flum_info(state, county,grouped_city_ids)
        print(f" Processing complete for state: {state}, county: {county}")
        print()  # <-- This prints a blank line
        return True