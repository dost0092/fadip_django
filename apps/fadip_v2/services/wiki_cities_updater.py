from src.zoneomics.plu_jonsb_task.db_manager import DBConnection
import src.zoneomics.plu_jonsb_task.logging_table_update as logging_table_update
import src.zoneomics.plu_jonsb_task.config as config


class WikiCitiesUpdater:
    def __init__(self, city_ids):
        # store as list so psycopg2 treats it as ARRAY
        self.city_ids = list(city_ids) if city_ids else []
        DB = DBConnection(config)
        self.conn, self.cur = DB.connect()

    def run(self, comment=None):
        queries = [
            # Step 1: reset zoneomics_city_id
            """
            UPDATE wiki_cities 
            SET zoneomics_city_id = NULL 
            WHERE zoneomics_city_id = ANY(%s)
            """,

            # Step 2: match by city + state
            """
            UPDATE wiki_cities wc
            SET zoneomics_city_id = c.id
            FROM cities c
            WHERE wc.zoneomics_city_id IS NULL
              AND wc.city = c.name
              AND wc.state_name = c.state
              AND wc.county_name = c.county
              AND c.id = ANY(%s)
            """,

            # Step 3: match by lng/lat intersect
            """
            UPDATE wiki_cities wc
                SET zoneomics_city_id = c.id
                FROM cities c
                WHERE ST_Intersects(
                        c.geom,
                        ST_Transform(
                            ST_SetSRID(ST_Point(wc.lng, wc.lat), 4326),
                            3857
                        )
                      )
                  AND wc.zoneomics_city_id IS NULL AND c.id = ANY(%s);

            """,

            # Step 4: match by new_lng/new_lat intersect
            """
            UPDATE wiki_cities wc
                SET zoneomics_city_id = c.id
                FROM cities c
                WHERE ST_Intersects(
                        c.geom,
                        ST_Transform(
                            ST_SetSRID(ST_Point(wc.new_lng, wc.new_lat), 4326),
                            3857
                        )
                      )
                  AND wc.zoneomics_city_id IS NULL AND c.id = ANY(%s);
            """,

            # Step 5: match Unincorporated with buffer
            """
            UPDATE wiki_cities w
            SET zoneomics_city_id = c.id
            FROM cities c
            WHERE c.geom && ST_Transform(w.geom_buffer, 3857)
              AND ST_Intersects(ST_Transform(c.geom, 4326), w.geom_buffer)
              AND c.id = ANY(%s)
              AND c.name ILIKE '%%Unincorporated%%'
              AND c.county = w.county_name
              AND c.state = w.state_name
              AND w.zoneomics_city_id IS NULL
            """,

            # Step 6: fuzzy match city name with buffer
            """
            UPDATE wiki_cities w
            SET zoneomics_city_id = c.id
            FROM cities c
            WHERE c.geom && ST_Transform(w.geom_buffer, 3857)
              AND ST_Intersects(ST_Transform(c.geom, 4326), w.geom_buffer)
              AND c.id = ANY(%s)
              AND c.name ILIKE '%%' || w.city || '%%'
              AND c.county = w.county_name
              AND c.state = w.state_name
              AND w.zoneomics_city_id IS NULL
            """
        ]

        try:
            for idx, query in enumerate(queries, 1):
                print(f"🔹 Running query {idx} ...")
                self.cur.execute(query, (self.city_ids,))  # always pass list
                self.conn.commit()

            print("✅ All queries executed successfully.")

            for city_id in self.city_ids:
                logging_table_update.LoggingUpdate(city_id, "wiki_cities updated", comment)

        except Exception as e:
            print(f"❌ Error processing cities {self.city_ids}: {e}")
            self.conn.rollback()
