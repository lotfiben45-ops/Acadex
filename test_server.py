import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
import pymupdf
from datetime import date, datetime, timedelta, timezone
from email.message import Message
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

import server


class QuietCampusHandler(server.CampusHandler):
    def log_message(self, format_string, *args):
        pass


class CampusApiTests(unittest.TestCase):
    def valid_pdf_bytes(self, text):
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), text)
        content = document.tobytes()
        document.close()
        return content

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.previous_db_path = os.environ.get("CAMPUS_DB_PATH")
        self.previous_database_url = os.environ.pop("DATABASE_URL", None)
        self.previous_resource_storage = os.environ.pop(
            "CAMPUS_RESOURCE_STORAGE", None
        )
        os.environ["CAMPUS_DB_PATH"] = os.path.join(self.temp_dir.name, "campus.sqlite3")
        server.RATE_LIMITER = server.RateLimiter()
        server.initialize_database()
        self.admin_email = "admin@university.example"
        self.admin_password = "correct horse battery"
        with server.database() as connection:
            connection.execute(
                """
                INSERT INTO admins (full_name, email, password_hash, status, created_at)
                VALUES (?, ?, ?, 'approved', ?)
                """,
                (
                    "Campus Admin",
                    self.admin_email,
                    server.hash_password(self.admin_password),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            connection.execute(
                """
                INSERT INTO accounts (full_name, email, password_hash, status)
                VALUES (?, ?, ?, 'active')
                """,
                (
                    "Campus Student",
                    "student@university.example",
                    server.hash_password("correct horse battery account"),
                ),
            )

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), QuietCampusHandler)
        self.httpd.secure_cookie = False
        self.base_url = "http://127.0.0.1:{}".format(self.httpd.server_address[1])
        self.origin = self.base_url
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.admin_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.account_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.public_opener = build_opener()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        if self.previous_db_path is None:
            os.environ.pop("CAMPUS_DB_PATH", None)
        else:
            os.environ["CAMPUS_DB_PATH"] = self.previous_db_path
        if self.previous_database_url is not None:
            os.environ["DATABASE_URL"] = self.previous_database_url
        if self.previous_resource_storage is not None:
            os.environ["CAMPUS_RESOURCE_STORAGE"] = self.previous_resource_storage
        self.temp_dir.cleanup()

    def request(self, path, method="GET", body=None, opener=None, origin=None):
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if origin is not None:
            headers["Origin"] = origin
        request = Request(
            self.base_url + path,
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with (opener or self.public_opener).open(request) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as response:
            with response:
                return response.code, json.loads(response.read().decode("utf-8"))

    def multipart_request(
        self,
        path,
        fields,
        filename,
        content,
        opener=None,
        origin=None,
    ):
        boundary = "----GeoCampusAcademicBoundary"
        chunks = []
        for name, value in fields.items():
            chunks.append(
                (
                    "--{}\r\n"
                    'Content-Disposition: form-data; name="{}"\r\n\r\n'
                    "{}\r\n"
                ).format(boundary, name, value).encode("utf-8")
            )
        chunks.append(
            (
                "--{}\r\n"
                'Content-Disposition: form-data; name="file"; filename="{}"\r\n'
                "Content-Type: application/pdf\r\n\r\n"
            ).format(boundary, filename).encode("utf-8")
        )
        chunks.append(content)
        chunks.append("\r\n--{}--\r\n".format(boundary).encode("ascii"))
        body = b"".join(chunks)
        request = Request(
            self.base_url + path,
            data=body,
            headers={
                "Content-Type": "multipart/form-data; boundary={}".format(boundary),
                "Origin": origin or "",
            },
            method="POST",
        )
        try:
            with (opener or self.public_opener).open(request) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as response:
            with response:
                return response.code, json.loads(response.read().decode("utf-8"))

    def login_admin(self, opener, email, password):
        return self.request(
            "/api/admin/login",
            method="POST",
            body={"email": email, "password": password},
            opener=opener,
            origin=self.origin,
        )

    def login_account(self, opener, email, password):
        return self.request(
            "/api/account/login",
            method="POST",
            body={"email": email, "password": password},
            opener=opener,
            origin=self.origin,
        )

    def test_clubs_are_seeded_and_science_events_split_past_future(self):
        status, result = self.request("/api/clubs")
        self.assertEqual(status, 200)
        names = {club["name"] for club in result["clubs"]}
        self.assertIn("Club Géospatial", names)
        self.assertIn("Club Photographie", names)
        self.assertIn("Club Robotique & IA", names)
        categories = {club["category"] for club in result["clubs"]}
        self.assertIn("Scientifique", categories)
        self.assertIn("Culturel", categories)
        self.assertTrue(all("course_keywords" not in club for club in result["clubs"]))

        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        status, suggestions = self.request(
            "/api/clubs/suggestions?courseTitle=Topographie&weakPoints=lev%C3%A9s+SIG",
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        self.assertTrue(
            any(club["name"] == "Club Géospatial" for club in suggestions["clubs"])
        )

        status, result = self.request(
            "/api/science-events",
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        club_events = [
            event for event in result["events"]
            if event["category"].startswith("Club ")
        ]
        past = [event for event in club_events if event["start_at"] < "2026-12-16T00:00:00+00:00"]
        future = [event for event in club_events if event["start_at"] >= "2026-12-16T00:00:00+00:00"]
        self.assertTrue(past)
        self.assertTrue(future)

    def test_admin_can_create_update_and_delete_club(self):
        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        status, result = self.request(
            "/api/admin/clubs/save",
            method="POST",
            body={
                "name": "Club Test",
                "category": "Scientifique",
                "description": "Description du club test.",
                "meetingLocation": "Salle A02",
                "meetingSchedule": "Lundi · 14:00 à 16:00",
                "contactName": "Responsable Test",
                "contactEmail": "test.club@example.org",
                "courseKeywords": ["géodésie", "QGIS"],
            },
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        club_id = result["club"]["id"]

        status, result = self.request(
            "/api/admin/clubs",
            opener=self.admin_opener,
        )
        self.assertEqual(status, 200)
        club = next(item for item in result["clubs"] if item["id"] == club_id)
        self.assertEqual(club["course_keywords"], ["géodésie", "QGIS"])

        status, result = self.request(
            "/api/admin/clubs/save",
            method="POST",
            body={
                "clubId": club_id,
                "name": "Club Test Modifié",
                "category": "Culturel",
                "description": "Description modifiée.",
                "meetingLocation": "Salle A03",
                "meetingSchedule": "Mardi · 15:00 à 17:00",
                "contactName": "Nouveau responsable",
                "contactEmail": "responsable@example.org",
                "courseKeywords": ["culture", "communication"],
            },
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

        status, result = self.request(
            "/api/admin/clubs/delete",
            method="POST",
            body={"clubId": club_id},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

    def test_campus_infrastructure_points_are_seeded_and_classified(self):
        with server.database() as connection:
            rows = connection.execute(
                """
                SELECT id, code, name, place_type, purpose, easting, northing, aliases
                FROM campus_infrastructure_points
                """
            ).fetchall()
        self.assertEqual(len(rows), 47)
        places = {row["id"]: row for row in rows}

        toilets = [
            row for row in rows
            if row["place_type"] == "toilet"
        ]
        self.assertEqual(len(toilets), 3)
        self.assertTrue(all(row["name"] == "Toilettes" for row in toilets))
        for toilet in toilets:
            self.assertEqual(toilet["code"], "WC")
            self.assertIn("WC", json.loads(toilet["aliases"]))

        self.assertAlmostEqual(places["a1-a02"]["easting"], 742629.136845)
        self.assertAlmostEqual(places["a1-a02"]["northing"], 3971554.830722)

        office = places["a1-administration"]
        self.assertEqual(office["code"], "AM")
        self.assertEqual(office["name"], "Bureau d'administration")
        self.assertEqual(office["place_type"], "administrative_office")

        for identifier in ("b2-b12", "b2-b24"):
            place = places[identifier]
            self.assertEqual(place["place_type"], "practical_room")
            self.assertEqual(place["purpose"], "Salle de TP")

        self.assertEqual(
            sum(row["place_type"] == "room" for row in rows),
            41,
        )

    def test_gallery_images_are_served_as_jpegs(self):
        image_paths = (
            "/Galery/GEO-SEAT.jpg",
            "/Galery/GEO-NAV.jpg",
            "/Galery/GEO-QUEUE.jpg",
            "/Galery/GEO-FLOW.jpg",
            "/Galery/GEO-PLANNING.jpg",
            "/Galery/web.jpg",
            "/Galery/emploit%20du%20temp.jpg",
            "/Galery/assistence%20ia.jpg",
        )
        for path in image_paths:
            with self.public_opener.open(self.base_url + path) as response:
                content = response.read()
                self.assertEqual(response.headers.get_content_type(), "image/jpeg")
                self.assertTrue(content.startswith(b"\xff\xd8\xff"))

            request = Request(self.base_url + path, method="HEAD")
            with self.public_opener.open(request) as response:
                self.assertEqual(response.headers.get_content_type(), "image/jpeg")
                self.assertEqual(int(response.headers["Content-Length"]), len(content))

    def test_vercel_handler_is_a_python_http_entrypoint_and_serves_homepage(self):
        self.assertTrue(issubclass(server.handler, server.BaseHTTPRequestHandler))
        vercel_httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.handler)
        vercel_httpd.secure_cookie = False
        thread = threading.Thread(target=vercel_httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(
                "http://127.0.0.1:{}/".format(vercel_httpd.server_address[1])
            ) as response:
                body = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                self.assertIn("Acadex", body)
        finally:
            vercel_httpd.shutdown()
            vercel_httpd.server_close()
            thread.join(timeout=2)

    def test_vercel_origin_and_session_cookie_use_production_host(self):
        request_handler = object.__new__(server.VercelCampusHandler)
        request_handler.headers = Message()
        request_handler.headers["Host"] = "acadex-preview.vercel.app"
        request_handler.headers["Origin"] = "https://acadex-preview.vercel.app"
        request_handler.server = SimpleNamespace(secure_cookie=False)
        with patch.dict(
            os.environ,
            {"VERCEL": "1", "VERCEL_URL": "acadex-preview.vercel.app"},
        ):
            self.assertTrue(request_handler._origin_is_valid())
            self.assertIn("; Secure", request_handler._cookie("token", 60))

    def test_vercel_origin_allows_branch_preview_url(self):
        request_handler = object.__new__(server.VercelCampusHandler)
        request_handler.headers = Message()
        request_handler.headers["Host"] = "acadex-git-main-team.vercel.app"
        request_handler.headers["Origin"] = "https://acadex-git-main-team.vercel.app"
        request_handler.server = SimpleNamespace(secure_cookie=False)
        with patch.dict(
            os.environ,
            {"VERCEL": "1", "VERCEL_BRANCH_URL": "acadex-git-main-team.vercel.app"},
        ):
            self.assertTrue(request_handler._origin_is_valid())

    def test_postgres_schema_creates_tables_before_alter_statements(self):
        schema_path = server.ROOT / "database" / "schema.sql"
        schema_sql = schema_path.read_text(encoding="utf-8")
        created_tables = set()
        for statement in schema_sql.split(";"):
            normalized = " ".join(statement.split())
            create_match = re.match(
                r"CREATE TABLE IF NOT EXISTS\s+([a-zA-Z_][a-zA-Z0-9_]*)",
                normalized,
                re.IGNORECASE,
            )
            if create_match:
                created_tables.add(create_match.group(1).lower())
            alter_match = re.match(
                r"ALTER TABLE\s+([a-zA-Z_][a-zA-Z0-9_]*)",
                normalized,
                re.IGNORECASE,
            )
            if alter_match:
                table_name = alter_match.group(1).lower()
                self.assertIn(
                    table_name,
                    created_tables,
                    "ALTER TABLE {} appears before CREATE TABLE".format(table_name),
                )

    def test_vercel_postgres_pool_uses_serverless_defaults(self):
        server.close_database_pool()
        mock_pool_instance = MagicMock()
        try:
            with patch.dict(
                os.environ,
                {
                    "VERCEL": "1",
                    "DATABASE_URL": "postgresql://postgres:secret@aws-0-eu-west-1.pooler.supabase.com:5432/postgres",
                },
            ):
                os.environ.pop("CAMPUS_DB_POOL_MIN_SIZE", None)
                os.environ.pop("CAMPUS_DB_POOL_MAX_SIZE", None)
                with patch("psycopg_pool.ConnectionPool", return_value=mock_pool_instance) as pool_cls:
                    pool = server._postgres_pool()
            self.assertIs(pool, mock_pool_instance)
            kwargs = pool_cls.call_args.kwargs
            self.assertEqual(kwargs["min_size"], 0)
            self.assertEqual(kwargs["max_size"], 3)
            self.assertIs(kwargs["check"], pool_cls.check_connection)
            self.assertIsNone(kwargs["kwargs"]["prepare_threshold"])
        finally:
            server.close_database_pool()

    def test_vercel_requires_persistent_supabase_storage(self):
        previous_initialized = server._VERCEL_DATABASE_INITIALIZED
        server._VERCEL_DATABASE_INITIALIZED = False
        try:
            with patch.dict(
                os.environ,
                {"VERCEL": "1", "CAMPUS_RESOURCE_STORAGE": "local"},
            ):
                with self.assertRaisesRegex(
                    RuntimeError, "CAMPUS_RESOURCE_STORAGE=supabase"
                ):
                    server._initialize_vercel_database()
        finally:
            server._VERCEL_DATABASE_INITIALIZED = previous_initialized

    def test_survey_points_require_login_and_convert_mixed_kml_coordinates(self):
        path = "/api/campus/survey-points"
        status, payload = self.request(path)
        self.assertEqual(status, 401)
        self.assertIn("Connexion utilisateur", payload["error"])

        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        with self.account_opener.open(self.base_url + path) as response:
            account_payload = json.loads(response.read().decode("utf-8"))
        account_points = account_payload["points"]
        account_infrastructures = account_payload["infrastructures"]
        self.assertEqual(len(account_points), 243)
        self.assertEqual(len(account_infrastructures), 47)
        self.assertEqual(account_infrastructures[0]["name"], "Salle A02")
        self.assertEqual(account_infrastructures[0]["building"], "Bloc A")
        self.assertEqual(account_infrastructures[0]["floor"], "Étage 1")
        self.assertAlmostEqual(
            account_infrastructures[0]["latitude"], 35.85819859, places=7
        )
        self.assertAlmostEqual(
            account_infrastructures[0]["longitude"], -0.31305230, places=7
        )
        self.assertEqual(
            sum(point["name"] == "Salle A12" for point in account_infrastructures),
            2,
        )
        infrastructure_names = {point["name"] for point in account_infrastructures}
        self.assertNotIn("Salle B16", infrastructure_names)
        self.assertNotIn("Salle B17", infrastructure_names)

        self.assertNotIn(
            ("WC", "Bloc A", "Étage 2"),
            {
                (point["name"], point["building"], point["floor"])
                for point in account_infrastructures
            },
        )
        self.assertEqual(
            {
                (building, floor): sum(
                    point["building"] == building and point["floor"] == floor
                    for point in account_infrastructures
                )
                for building, floor in (
                    ("Bloc A", "Étage 1"),
                    ("Bloc A", "Étage 2"),
                    ("Bloc B", "Étage 1"),
                    ("Bloc B", "Étage 2"),
                )
            },
            {
                ("Bloc A", "Étage 1"): 10,
                ("Bloc A", "Étage 2"): 15,
                ("Bloc B", "Étage 1"): 9,
                ("Bloc B", "Étage 2"): 13,
            },
        )
        for infrastructure in account_infrastructures:
            self.assertGreaterEqual(infrastructure["longitude"], -0.32)
            self.assertLessEqual(infrastructure["longitude"], -0.30)
            self.assertGreaterEqual(infrastructure["latitude"], 35.85)
            self.assertLessEqual(infrastructure["latitude"], 35.87)
        self.assertEqual(account_points[0]["name"], "R01")
        self.assertEqual(account_points[1]["name"], "R001")
        self.assertAlmostEqual(
            account_points[0]["latitude"], account_points[1]["latitude"], places=8
        )
        self.assertAlmostEqual(
            account_points[0]["longitude"], account_points[1]["longitude"], places=8
        )
        self.assertEqual(account_points[2]["name"], "R002")
        for point in account_points:
            self.assertGreaterEqual(point["longitude"], -0.32)
            self.assertLessEqual(point["longitude"], -0.30)
            self.assertGreaterEqual(point["latitude"], 35.85)
            self.assertLessEqual(point["latitude"], 35.87)

        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        with self.admin_opener.open(self.base_url + path) as response:
            admin_payload = json.loads(response.read().decode("utf-8"))
        admin_points = admin_payload["points"]
        self.assertEqual(len(admin_points), len(account_points))
        self.assertEqual(
            admin_payload["infrastructures"], account_infrastructures
        )

    def test_indoor_routes_return_calque1_geometry(self):
        path = "/api/campus/indoor-routes"
        status, payload = self.request(path)
        self.assertEqual(status, 401)
        self.assertIn("Connexion utilisateur", payload["error"])

        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        with self.account_opener.open(self.base_url + path) as response:
            route_payload = json.loads(response.read().decode("utf-8"))

        routes = route_payload["routes"]
        self.assertEqual(len(routes), 35)
        self.assertTrue(all(len(route["coordinates"]) >= 2 for route in routes))
        self.assertTrue(all(not route["closed"] for route in routes))
        self.assertGreater(len(routes[9]["coordinates"]), 2)
        self.assertGreater(len(routes[25]["coordinates"]), 2)
        self.assertTrue(
            {
                (point["lat"], point["lng"])
                for point in routes[9]["coordinates"]
            }
            & {
                (point["lat"], point["lng"])
                for point in routes[25]["coordinates"]
            }
        )
        adjacency = {}
        for route in routes:
            nodes = [
                (round(point["lat"], 7), round(point["lng"], 7))
                for point in route["coordinates"]
            ]
            for first, second in zip(nodes, nodes[1:]):
                adjacency.setdefault(first, set()).add(second)
                adjacency.setdefault(second, set()).add(first)
            if route["closed"]:
                adjacency.setdefault(nodes[-1], set()).add(nodes[0])
                adjacency.setdefault(nodes[0], set()).add(nodes[-1])

        pending = [next(iter(adjacency))]
        connected = set()
        while pending:
            node = pending.pop()
            if node in connected:
                continue
            connected.add(node)
            pending.extend(adjacency[node] - connected)
        self.assertEqual(connected, set(adjacency))
        self.assertTrue(
            all(
                -90 <= point["lat"] <= 90 and -180 <= point["lng"] <= 180
                for route in routes
                for point in route["coordinates"]
            )
        )

    def test_content_security_policy_allows_esri_map_assets(self):
        with self.public_opener.open(self.base_url + "/") as response:
            policy = response.headers["Content-Security-Policy"]

        self.assertIn("script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net", policy)
        self.assertIn("style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net", policy)
        self.assertIn("img-src 'self' data: https://server.arcgisonline.com", policy)
        self.assertIn(
            "connect-src 'self' https://geocode.arcgis.com https://routing.openstreetmap.de",
            policy,
        )
        self.assertNotIn("google.com", policy)
        self.assertIn("frame-ancestors 'none'", policy)

    def test_homepage_uses_esri_satellite_without_google_maps_links(self):
        with self.public_opener.open(self.base_url + "/") as response:
            page = response.read().decode("utf-8")

        self.assertIn("<title>Acadex — Portail numérique du campus</title>", page)
        self.assertIn('<span class="brand-name">Acadex</span>', page)
        self.assertNotIn("Campus Flow", page)
        self.assertIn(
            'activeSessionRole === "admin" && adminRestrictedModuleCodes.has(code)',
            page,
        )
        self.assertIn(
            'activeSessionRole === "admin" && adminRestrictedViewNames.has(view)',
            page,
        )
        self.assertIn("card.hidden = isAdmin;", page)
        self.assertIn("World_Imagery/MapServer/tile/{z}/{y}/{x}", page)
        self.assertIn("Tiles &copy; Esri, Vantor, Earthstar Geographics", page)
        self.assertIn('id="route-to-campus"', page)
        self.assertNotIn("Continuer ?", page)
        self.assertNotIn('class="route-privacy-note"', page)
        self.assertIn("routed-foot/route/v1/foot/", page)
        self.assertIn('id="profile-open"', page)
        self.assertIn('id="profile-edit"', page)
        self.assertIn('id="profile-return"', page)
        self.assertIn('id="profile-form"', page)
        self.assertIn('id="schedule-digital-grid"', page)
        self.assertIn('id="schedule-admin-editor"', page)
        self.assertIn('id="schedule-import-button"', page)
        self.assertIn('id="academic-resources"', page)
        self.assertIn('id="academic-cycle-select"', page)
        self.assertIn('id="academic-upload-form"', page)
        self.assertIn('id="assistant"', page)
        self.assertIn('id="assistant-resource-select"', page)
        self.assertIn('id="assistant-quiz-type"', page)
        self.assertIn('data-module-card="STUDY-MESSAGING"', page)
        self.assertIn('id="study-messaging"', page)
        self.assertIn('data-module-card="SCHEDULES"', page)
        schedules_position = page.find('data-module-card="SCHEDULES"')
        schedules_end = page.find("</button>", schedules_position)
        self.assertIn(
            'src="Galery/emploit%20du%20temp.jpg"',
            page[schedules_position:schedules_end],
        )
        assistant_position = page.find('data-module-card="ASSISTANT"')
        assistant_end = page.find("</button>", assistant_position)
        self.assertIn(
            'src="Galery/assistence%20ia.jpg"',
            page[assistant_position:assistant_end],
        )
        self.assertEqual(page.count('src="Galery/web.jpg"'), 2)
        self.assertIn('Galery/bibliotheque.jpg', page)
        self.assertIn('Galery/Message.jpg', page)
        self.assertIn('Galery/GEO-PLANNING.jpg', page)
        self.assertIn('#campus-main[data-view="geo-nav"] .map-card', page)
        self.assertIn('min-height: 680px', page)
        self.assertIn('apiRequest("/api/campus/indoor-routes")', page)
        self.assertIn("Suivre les routes du campus par le chemin le plus court", page)
        self.assertIn('id="assistant-language" name="language"', page)
        self.assertIn('id="assistant-mode" name="mode"', page)
        self.assertIn('id="assistant-quiz-type" name="quizType"', page)
        reorder_position = page.find("const wantedOrder = [")
        academic_position = page.find('"ACADEMIC"', reorder_position)
        assistant_position = page.find('"ASSISTANT"', reorder_position)
        partner_position = page.find('"STUDY-MESSAGING"', reorder_position)
        schedules_position = page.find('"SCHEDULES"', reorder_position)
        planning_position = page.find('"GEO-PLANNING"', reorder_position)
        seat_position = page.find('[data-module-card="GEO-SEAT"', reorder_position)
        self.assertGreater(reorder_position, -1)
        self.assertLess(academic_position, assistant_position)
        self.assertLess(assistant_position, partner_position)
        self.assertLess(partner_position, schedules_position)
        self.assertLess(schedules_position, planning_position)
        self.assertGreater(seat_position, planning_position)
        self.assertIn('id="admin-dashboard-card"', page)
        self.assertIn('id="admin-dashboard-section"', page)
        self.assertNotIn('data-module-card="MESSAGES"', page)
        self.assertNotIn('data-module-card="GEO-QUEUE"', page)
        self.assertNotIn('data-module-card="GEO-FLOW"', page)
        self.assertNotIn('id="messages-section"', page)
        self.assertIn('data-module-card="CLUBS"', page)
        self.assertNotIn('data-module-card="SCI-TECH"', page)
        self.assertIn('id="clubs"', page)
        self.assertNotIn('id="evenements"', page)
        self.assertLess(
            page.index('data-module-card="ADMIN-DASHBOARD"'),
            page.index('data-module-card="GEO-SEAT"'),
        )
        self.assertNotIn('id="admin-panel-open"', page)
        self.assertNotIn('id="account-create-toggle"', page)
        self.assertNotIn('id="account-signup-form"', page)
        self.assertIn('id="admin-account-form"', page)
        self.assertEqual(page.count('class="room-report-button"'), 6)
        self.assertEqual(page.count("data-report-room="), 6)
        self.assertEqual(page.count('class="room-reservation-button"'), 6)
        self.assertEqual(page.count("data-reserve-room="), 6)
        self.assertNotIn("maps.google.com", page)
        self.assertNotIn("google.com/maps", page)
        self.assertNotIn('id="google-maps-link"', page)

    def test_admin_cannot_access_student_assistant_or_study_messages(self):
        status, _ = self.login_admin(
            self.admin_opener,
            self.admin_email,
            self.admin_password,
        )
        self.assertEqual(status, 200)

        status, payload = self.request(
            "/api/assistant/analyze",
            method="POST",
            body={},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "Connexion utilisateur requise.")

        status, payload = self.request(
            "/api/study-partners/conversations",
            opener=self.admin_opener,
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "Connexion utilisateur requise.")

    def test_standard_account_can_login_but_cannot_access_admin_data(self):
        status, _ = self.login_account(
            self.account_opener,
            "student@university.example",
            "incorrect password",
        )
        self.assertEqual(status, 401)

        status, result = self.login_account(
            self.account_opener,
            "student@university.example",
            "correct horse battery account",
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["account"]["email"], "student@university.example")

        status, result = self.request("/api/account/me", opener=self.account_opener)
        self.assertEqual(status, 200)
        self.assertEqual(result["account"]["full_name"], "Campus Student")

        status, _ = self.request("/api/admin/me", opener=self.account_opener)
        self.assertEqual(status, 401)
        status, _ = self.request("/api/admin/reports", opener=self.account_opener)
        self.assertEqual(status, 401)

        status, _ = self.request(
            "/api/account/logout",
            method="POST",
            body={},
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, _ = self.request("/api/account/me", opener=self.account_opener)
        self.assertEqual(status, 401)

    def test_day_planner_is_account_scoped_and_rejects_overlapping_items(self):
        cycle_code = "ingenieur-3"
        path = "/api/day-planner?cycleCode={}".format(cycle_code)
        status, _ = self.request(path)
        self.assertEqual(status, 401)

        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                current = cls(2030, 1, 7, 12, 0)
                return current.replace(tzinfo=tz) if tz else current

        with patch("server.datetime", FixedDateTime):
            status, _ = self.request(
                "/api/day-planner/activities",
                method="POST",
                body={
                    "cycleCode": cycle_code,
                    "activityType": "club",
                    "category": "Club Photo",
                    "title": "Atelier déjà passé",
                    "activityDate": "2030-01-07",
                    "startTime": "10:00",
                    "endTime": "11:00",
                    "location": "Jardin central",
                },
                opener=self.account_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 400)

        class_payload = {
            "cycleCode": cycle_code,
            "weekday": 0,
            "courseName": "Topographie",
            "startTime": "09:00",
            "endTime": "10:00",
            "room": "Salle A-12",
        }
        invalid_time_order = dict(
            class_payload, startTime="10:00", endTime="09:00"
        )
        status, result = self.request(
            "/api/day-planner/classes",
            method="POST",
            body=invalid_time_order,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 400)
        self.assertEqual(
            result["error"],
            "L'heure de fin doit être après l'heure de début.",
        )

        status, result = self.request(
            "/api/day-planner/classes",
            method="POST",
            body=class_payload,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        class_id = result["classEntry"]["id"]

        overlapping_class = dict(class_payload, startTime="09:30", endTime="10:30")
        status, _ = self.request(
            "/api/day-planner/classes",
            method="POST",
            body=overlapping_class,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 409)

        activity_date = date.today() + timedelta(days=1)
        while activity_date.weekday() != 0:
            activity_date += timedelta(days=1)
        activity_payload = {
            "cycleCode": cycle_code,
            "activityType": "club",
            "category": "Club Photo",
            "title": "Sortie photo",
            "activityDate": activity_date.isoformat(),
            "startTime": "09:30",
            "endTime": "10:30",
            "location": "Jardin central",
        }
        status, conflict = self.request(
            "/api/day-planner/activities",
            method="POST",
            body=activity_payload,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 409)
        self.assertEqual(
            conflict["error"],
            "Cette annonce chevauche un cours de votre emploi du temps.",
        )

        activity_payload.update(startTime="10:00", endTime="11:00")
        status, result = self.request(
            "/api/day-planner/activities",
            method="POST",
            body=activity_payload,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        activity_id = result["activity"]["id"]

        status, duplicate = self.request(
            "/api/day-planner/activities",
            method="POST",
            body=activity_payload,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 409)
        self.assertEqual(
            duplicate["error"],
            "Cette annonce est déjà ajoutée à votre planning.",
        )

        status, result = self.request(path, opener=self.account_opener)
        self.assertEqual(status, 200)
        self.assertEqual(len(result["classes"]), 1)
        self.assertEqual(len(result["activities"]), 1)

        other_account_email = "other.student@university.example"
        with server.database() as connection:
            connection.execute(
                """
                INSERT INTO accounts (full_name, email, password_hash, status)
                VALUES (?, ?, ?, 'active')
                """,
                (
                    "Other Student",
                    other_account_email,
                    server.hash_password("other secure account password"),
                ),
            )
        other_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.assertEqual(
            self.login_account(
                other_opener,
                other_account_email,
                "other secure account password",
            )[0],
            200,
        )
        status, result = self.request(path, opener=other_opener)
        self.assertEqual(status, 200)
        self.assertEqual(result["classes"], [])
        self.assertEqual(result["activities"], [])

        status, _ = self.request(
            "/api/day-planner/classes/delete",
            method="POST",
            body={"id": class_id},
            opener=other_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 404)

        status, _ = self.request(
            "/api/day-planner/activities/delete",
            method="POST",
            body={"id": activity_id},
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

    def test_admin_can_manage_digital_schedule_and_account_can_import_it(self):
        cycle_code = "ingenieur-3"
        schedule_path = (
            "/api/study-cycles/{}/schedule?kind=courses".format(cycle_code)
        )
        status, _ = self.request(schedule_path)
        self.assertEqual(status, 401)

        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        entries = [
            {
                "weekday": 0,
                "courseName": "Topographie",
                "startTime": "08:00",
                "endTime": "10:00",
                "room": "Salle A-12",
            },
            {
                "weekday": 0,
                "courseName": "Cartographie",
                "startTime": "10:00",
                "endTime": "12:00",
                "room": "Salle A-02",
            },
        ]
        status, result = self.request(
            "/api/admin/schedules/save",
            method="POST",
            body={
                "cycleCode": cycle_code,
                "scheduleKind": "courses",
                "entries": entries,
            },
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["entryCount"], 2)

        overlapping = dict(entries[1], startTime="09:30", endTime="11:30")
        status, _ = self.request(
            "/api/admin/schedules/save",
            method="POST",
            body={
                "cycleCode": cycle_code,
                "scheduleKind": "courses",
                "entries": [entries[0], overlapping],
            },
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 409)

        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        status, result = self.request(schedule_path, opener=self.account_opener)
        self.assertEqual(status, 200)
        self.assertEqual(len(result["entries"]), 2)
        self.assertEqual(result["entries"][0]["course_name"], "Topographie")
        self.assertEqual(result["entries"][0]["weekday"], 0)

        status, result = self.request(
            "/api/day-planner/import-schedule",
            method="POST",
            body={"cycleCode": cycle_code},
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["importedCount"], 2)

        status, result = self.request(
            "/api/day-planner?cycleCode={}".format(cycle_code),
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["classes"]), 2)

        status, result = self.request(
            "/api/day-planner/import-schedule",
            method="POST",
            body={"cycleCode": cycle_code},
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["importedCount"], 0)

    def test_academic_resources_require_admin_approval_and_are_visible_by_cycle(self):
        cycle_code = "ingenieur-3"
        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        status, result = self.request(
            "/api/admin/academic-courses",
            method="POST",
            body={"cycleCode": cycle_code, "title": "Topographie"},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        course_id = result["course"]["id"]

        status, _ = self.request(
            "/api/admin/schedules/save",
            method="POST",
            body={
                "cycleCode": cycle_code,
                "scheduleKind": "courses",
                "entries": [
                    {
                        "weekday": 0,
                        "courseName": "Géodésie spatiale",
                        "startTime": "08:00",
                        "endTime": "10:00",
                        "room": "",
                    }
                ],
            },
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, result = self.request(
            "/api/admin/academic-courses/import-schedule",
            method="POST",
            body={"cycleCode": cycle_code},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["importedCount"], 1)

        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        status, result = self.multipart_request(
            "/api/academic-resources/upload",
            fields={
                "cycleCode": cycle_code,
                "courseId": str(course_id),
                "title": "Résumé de topographie",
                "description": "Résumé approuvé pour la filière.",
                "resourceCategory": "summary",
            },
            filename="resume.pdf",
            content=self.valid_pdf_bytes("Résumé de topographie"),
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        resource_id = result["resourceId"]

        status, result = self.request(
            "/api/academic-resources?cycleCode={}".format(cycle_code),
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["resources"], [])

        status, result = self.request(
            "/api/admin/academic-resources/pending",
            opener=self.admin_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["resources"]), 1)
        self.assertEqual(result["resources"][0]["id"], resource_id)

        status, result = self.request(
            "/api/admin/academic-resources/decision",
            method="POST",
            body={"resourceId": resource_id, "decision": "approved"},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

        status, result = self.request(
            "/api/academic-resources?cycleCode={}&courseId={}".format(
                cycle_code, course_id
            ),
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["resources"]), 1)
        self.assertEqual(result["resources"][0]["title"], "Résumé de topographie")

        status, result = self.multipart_request(
            "/api/admin/academic-resources/upload",
            fields={
                "cycleCode": cycle_code,
                "courseId": str(course_id),
                "title": "Cours officiel de topographie",
                "description": "Document publié directement par l’administration.",
                "resourceCategory": "course",
            },
            filename="cours-officiel.pdf",
            content=self.valid_pdf_bytes("Cours officiel de topographie"),
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        self.assertEqual(
            result["message"],
            "Document ajouté et publié pour cette filière.",
        )

        status, result = self.request(
            "/api/academic-resources?cycleCode={}&courseId={}".format(
                cycle_code, course_id
            ),
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["resources"]), 2)
        self.assertIn(
            "Cours officiel de topographie",
            {resource["title"] for resource in result["resources"]},
        )
        categories = {
            resource["title"]: resource["resource_category"]
            for resource in result["resources"]
        }
        self.assertEqual(categories["Résumé de topographie"], "summary")
        self.assertEqual(categories["Cours officiel de topographie"], "course")
        assistant_resource_id = result["resources"][0]["id"]

        with patch("server.request_ai_json") as assistant:
            assistant.return_value = {
                "title": "Révision de topographie",
                "summary": "Résumé généré.",
                "keyPoints": ["Mesures"],
                "revisionTips": ["Revoir les formules"],
            }
            status, result = self.request(
                "/api/assistant/analyze",
                method="POST",
                body={
                    "resourceId": assistant_resource_id,
                    "mode": "summary",
                    "language": "fr",
                    "quizType": "mixed",
                },
                opener=self.account_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        self.assertEqual(result["result"]["summary"], "Résumé généré.")
        self.assertIn("résumé détaillé", assistant.call_args.args[0].lower())

        export_request = Request(
            self.base_url + "/api/assistant/export-summary",
            data=json.dumps(
                {
                    "title": "Topographie",
                    "summary": "Résumé détaillé de topographie.",
                    "keyPoints": ["Mesures"],
                    "definitions": [{"term": "Nivellement", "definition": "Mesure des altitudes."}],
                    "revisionTips": ["Revoir les formules."],
                }
            ).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Origin": self.origin,
            },
            method="POST",
        )
        with self.account_opener.open(export_request) as response:
            pdf_content = response.read()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "application/pdf")
            self.assertIn("attachment", response.headers.get("Content-Disposition"))
        self.assertTrue(pdf_content.startswith(b"%PDF-"))
        self.assertLess(len(pdf_content), 600_000)

        with patch("server.request_ai_json") as assistant:
            assistant.return_value = {
                "title": "Organigramme de topographie",
                "overview": "Notions principales et leurs liens.",
                "nodes": [
                    {
                        "label": "Topographie",
                        "details": "Étude des mesures terrestres.",
                        "children": [
                            {
                                "label": "Mesures",
                                "details": "Détermination des positions.",
                                "children": [],
                            }
                        ],
                    }
                ],
                "revisionSteps": [],
            }
            status, result = self.request(
                "/api/assistant/analyze",
                method="POST",
                body={
                    "resourceId": assistant_resource_id,
                    "mode": "scheme",
                    "language": "fr",
                    "quizType": "mixed",
                },
                opener=self.account_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        self.assertEqual(
            result["result"]["nodes"][0]["children"][0]["label"], "Mesures"
        )
        self.assertIn("organigramme hiérarchique", assistant.call_args.args[0].lower())

        with patch("server.request_ai_json") as assistant:
            assistant.return_value = {
                "title": "Quiz",
                "questions": [
                    {
                        "id": 1,
                        "type": "open",
                        "question": "Qu’est-ce qu’une mesure?",
                        "answer": "Une mesure.",
                        "explanation": "Réponse correcte.",
                    }
                ],
            }
            status, result = self.multipart_request(
                "/api/assistant/analyze",
                fields={
                    "mode": "quiz",
                    "language": "fr",
                    "quizType": "open",
                },
                filename="cours-prive.pdf",
                content=self.valid_pdf_bytes("Cours privé"),
                opener=self.account_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["result"]["questions"]), 1)

        with patch("server.request_ai_json") as assistant:
            assistant.return_value = {
                "score": 100,
                "correctCount": 1,
                "total": 1,
                "feedback": [{"questionId": 1, "correct": True, "comment": "Correct."}],
                "weakPoints": [],
                "reviewPlan": ["Continuer la révision."],
            }
            status, result = self.request(
                "/api/assistant/evaluate",
                method="POST",
                body={
                    "language": "fr",
                    "questions": [
                        {
                            "id": 1,
                            "type": "open",
                            "question": "Qu’est-ce qu’une mesure?",
                            "answer": "Une mesure.",
                        }
                    ],
                    "answers": {"1": "Une mesure."},
                },
                opener=self.account_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        self.assertEqual(result["result"]["score"], 100)

        request = Request(
            self.base_url + "/api/academic-resources/{}/file".format(resource_id)
        )
        with self.account_opener.open(request) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "application/pdf")
            self.assertTrue(response.read().startswith(b"%PDF-"))

    def test_supabase_resource_storage_round_trip_uses_server_credentials(self):
        filename = "a" * 32 + ".pdf"
        content = b"%PDF-test document"
        service_key = "test-only-service-key"
        with patch.dict(
            os.environ,
            {
                "CAMPUS_RESOURCE_STORAGE": "supabase",
                "CAMPUS_SUPABASE_URL": "https://acadex-test.supabase.co",
                "CAMPUS_SUPABASE_SERVICE_ROLE_KEY": service_key,
                "CAMPUS_SUPABASE_BUCKET": "academic-resources",
            },
        ):
            upload_response = MagicMock()
            upload_response.__enter__.return_value.read.return_value = b"{}"
            download_response = MagicMock()
            download_response.__enter__.return_value.read.return_value = content
            with patch(
                "server.urlopen",
                side_effect=[upload_response, download_response],
            ) as storage_request:
                server.store_academic_resource_file(filename, content)
                self.assertEqual(
                    server.read_academic_resource_file(filename), content
                )

        upload_request = storage_request.call_args_list[0][0][0]
        download_request = storage_request.call_args_list[1][0][0]
        self.assertEqual(upload_request.method, "POST")
        self.assertEqual(upload_request.data, content)
        self.assertEqual(
            upload_request.get_header("Authorization"), "Bearer " + service_key
        )
        self.assertEqual(upload_request.get_header("X-upsert"), "false")
        self.assertIn(
            "/storage/v1/object/academic-resources/" + filename,
            upload_request.full_url,
        )
        self.assertEqual(download_request.method, "GET")
        self.assertEqual(download_request.get_header("Apikey"), service_key)
        self.assertIn(
            "/storage/v1/object/authenticated/academic-resources/" + filename,
            download_request.full_url,
        )

    def test_supabase_deployment_requires_postgres_instead_of_local_sqlite(self):
        with patch.dict(
            os.environ,
            {
                "CAMPUS_RESOURCE_STORAGE": "supabase",
                "CAMPUS_SUPABASE_URL": "https://acadex-test.supabase.co",
                "CAMPUS_SUPABASE_SERVICE_ROLE_KEY": "test-only-service-key",
            },
        ):
            os.environ.pop("DATABASE_URL", None)
            with self.assertRaisesRegex(RuntimeError, "DATABASE_URL"):
                server.validate_resource_storage_configuration()

    def test_assistant_explains_temporary_provider_overload(self):
        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        with patch(
            "server.request_ai_json",
            side_effect=server.AIProviderHTTPError(503, "gemini returned HTTP 503"),
        ):
            status, result = self.multipart_request(
                "/api/assistant/analyze",
                fields={"mode": "translate", "language": "fr", "quizType": "mixed"},
                filename="synthetic.pdf",
                content=self.valid_pdf_bytes("Texte synthétique de diagnostic."),
                opener=self.account_opener,
                origin=self.origin,
            )

        self.assertEqual(status, 503)
        self.assertIn("temporairement saturé", result["error"])
        self.assertIn("Réessayez", result["error"])

    def test_study_partner_requests_and_private_messages(self):
        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        with server.database() as connection:
            cursor = connection.execute(
                """
                INSERT INTO accounts (full_name, email, password_hash, status)
                VALUES (?, ?, ?, 'active')
                """,
                (
                    "Étudiant Fort",
                    "strong@university.example",
                    server.hash_password("correct horse battery strong"),
                ),
            )
            strong_id = cursor.lastrowid
            if connection.postgres:
                strong_row = connection.execute(
                    "SELECT id FROM accounts WHERE email = ?",
                    ("strong@university.example",),
                ).fetchone()
                strong_id = strong_row["id"]
        strong_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.assertEqual(
            self.login_account(
                strong_opener,
                "strong@university.example",
                "correct horse battery strong",
            )[0],
            200,
        )

        status, _ = self.request(
            "/api/study-partners/profile",
            method="POST",
            body={
                "courseTitle": "Topographie",
                "masteryScore": 85,
                "offersHelp": True,
                "weakPoints": [],
            },
            opener=strong_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

        status, result = self.request(
            "/api/study-partners/search?courseTitle=Topographie",
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        self.assertTrue(
            any(peer["accountId"] == strong_id for peer in result["peers"])
        )

        status, result = self.request(
            "/api/study-partners/request",
            method="POST",
            body={"targetAccountId": strong_id, "courseTitle": "Topographie"},
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        request_id = result["requestId"]

        status, result = self.request(
            "/api/study-partners/decision",
            method="POST",
            body={"requestId": request_id, "decision": "accepted"},
            opener=strong_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

        status, result = self.request(
            "/api/study-partners/message",
            method="POST",
            body={"requestId": request_id, "message": "Quand pouvons-nous réviser ?"},
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

        status, result = self.request(
            "/api/study-partners/conversations/{}/messages".format(request_id),
            opener=strong_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["messages"][0]["body"], "Quand pouvons-nous réviser ?")

        status, _ = self.request(
            "/api/study-partners/meeting-location",
            method="POST",
            body={
                "requestId": request_id,
                "latitude": 35.8582,
                "longitude": -0.3131,
                "meetingDate": "2030-06-15",
                "startTime": "14:00",
                "endTime": "16:00",
                "roomNeed": "all",
            },
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

        status, _ = self.request(
            "/api/study-partners/meeting-location",
            method="POST",
            body={
                "requestId": request_id,
                "latitude": 35.8585,
                "longitude": -0.3128,
                "meetingDate": "2030-06-15",
                "startTime": "14:00",
                "endTime": "16:00",
                "roomNeed": "all",
            },
            opener=strong_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)

        status, result = self.request(
            "/api/study-partners/conversations/{}/meeting".format(request_id),
            opener=self.account_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "ready")
        self.assertIn("midpoint", result)
        self.assertTrue(len(result["rooms"]) > 0)

    def test_admin_can_import_schedule_pdf_with_ollama(self):
        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        ollama_response = {
            "message": {
                "content": json.dumps({
                    "entries": [
                        {
                            "weekday": 6,
                            "courseName": "Topographie",
                            "startTime": "08:00",
                            "endTime": "10:00",
                            "room": "Salle A-12",
                        },
                        {
                            "weekday": 6,
                            "courseName": "Calcul Topométrique",
                            "startTime": "08:00",
                            "endTime": "10:00",
                            "room": "Salle A-02",
                        }
                    ]
                })
            }
        }
        with patch("server.AI_PROVIDER", "ollama"), patch("server.urlopen") as ollama:
            ollama.return_value.__enter__.return_value.read.return_value = (
                json.dumps(ollama_response).encode("utf-8")
            )
            status, result = self.request(
                "/api/admin/schedules/import-pdf",
                method="POST",
                body={
                    "cycleCode": "ingenieur-3",
                    "scheduleKind": "courses",
                    "filename": "I3.pdf",
                },
                opener=self.admin_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        self.assertEqual(result["entryCount"], 2)

        status, result = self.request(
            "/api/study-cycles/ingenieur-3/schedule?kind=courses",
            opener=self.admin_opener,
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["entries"]), 2)
        self.assertEqual(
            {entry["course_name"] for entry in result["entries"]},
            {"Topographie", "Calcul Topométrique"},
        )
        self.assertTrue(all(entry["weekday"] == 6 for entry in result["entries"]))

    def test_ai_provider_http_errors_include_safe_provider_detail(self):
        response_body = json.dumps(
            {"error": {"message": "Request invalid for test-key"}}
        ).encode("utf-8")
        http_error = HTTPError(
            "https://example.invalid/generate",
            400,
            "Bad Request",
            hdrs=None,
            fp=BytesIO(response_body),
        )
        with patch("server.AI_PROVIDER", "gemini"), patch(
            "server.GEMINI_API_KEY", "test-key"
        ), patch("server.urlopen", side_effect=http_error):
            with self.assertRaises(RuntimeError) as raised:
                server.request_ai_json("synthetic prompt", [])

        self.assertIn("gemini returned HTTP 400", str(raised.exception))
        self.assertIn("Request invalid for [redacted]", str(raised.exception))
        self.assertNotIn("test-key", str(raised.exception))

    def test_unknown_ai_provider_is_rejected_without_fallback(self):
        with patch("server.AI_PROVIDER", "unknown"), patch("server.urlopen") as request:
            with self.assertRaisesRegex(RuntimeError, "CAMPUS_AI_PROVIDER"):
                server.request_ai_json("synthetic prompt", [])

        request.assert_not_called()

    def test_schedule_import_reports_gemini_overload_as_temporary(self):
        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        response_body = json.dumps(
            {"error": {"message": "Service is temporarily busy."}}
        ).encode("utf-8")
        http_error = HTTPError(
            "https://example.invalid/generate",
            503,
            "Service Unavailable",
            hdrs=None,
            fp=BytesIO(response_body),
        )
        with patch("server.AI_PROVIDER", "gemini"), patch(
            "server.GEMINI_API_KEY", "test-key"
        ), patch("server.urlopen", side_effect=http_error):
            status, result = self.request(
                "/api/admin/schedules/import-pdf",
                method="POST",
                body={
                    "cycleCode": "ingenieur-3",
                    "scheduleKind": "courses",
                    "filename": "I3.pdf",
                },
                opener=self.admin_opener,
                origin=self.origin,
            )

        self.assertEqual(status, 503)
        self.assertIn("temporairement saturé", result["error"])
        self.assertIn("Réessayez", result["error"])

    def test_admin_can_import_schedule_pdf_with_gemini(self):
        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        gemini_response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps({
                                    "entries": [
                                        {
                                            "weekday": 6,
                                            "courseName": "Topographie",
                                            "startTime": "08:00",
                                            "endTime": "10:00",
                                            "room": "Salle A-12",
                                        }
                                    ]
                                })
                            }
                        ]
                    }
                }
            ]
        }
        with patch("server.AI_PROVIDER", "gemini"), patch(
            "server.GEMINI_API_KEY", "test-key"
        ), patch("server.urlopen") as gemini:
            gemini.return_value.__enter__.return_value.read.return_value = (
                json.dumps(gemini_response).encode("utf-8")
            )
            status, result = self.request(
                "/api/admin/schedules/import-pdf",
                method="POST",
                body={
                    "cycleCode": "ingenieur-3",
                    "scheduleKind": "courses",
                    "filename": "I3.pdf",
                },
                opener=self.admin_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        self.assertEqual(result["entryCount"], 1)

    def test_admin_can_create_standard_account_and_duplicate_email_is_rejected(self):
        signup = {
            "fullName": "New Campus Student",
            "email": "new.student@university.example",
            "password": "secure password for signup",
        }
        status, result = self.request(
            "/api/admin/accounts/create",
            method="POST",
            body=signup,
            origin=self.origin,
        )
        self.assertEqual(status, 401)

        status, result = self.request(
            "/api/admin/accounts/create",
            method="POST",
            body=signup,
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 401)

        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        status, result = self.request(
            "/api/admin/accounts/create",
            method="POST",
            body=signup,
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        self.assertEqual(result["account"]["full_name"], "New Campus Student")

        status, result = self.request(
            "/api/admin/accounts/create",
            method="POST",
            body=signup,
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 409)
        self.assertEqual(result["error"], "Cette adresse e-mail est déjà utilisée.")

        account_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        status, result = self.login_account(
            account_opener,
            "new.student@university.example",
            "secure password for signup",
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["account"]["full_name"], "New Campus Student")

    def test_account_can_update_own_profile_and_revoke_other_sessions_on_password_change(self):
        path = "/api/account/profile"
        initial_body = {
            "fullName": "Updated Campus Student",
            "email": "student@university.example",
            "currentPassword": "",
            "newPassword": "",
        }
        status, _ = self.request(
            path,
            method="POST",
            body=initial_body,
            origin=self.origin,
        )
        self.assertEqual(status, 401)

        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        status, _ = self.request(
            path,
            method="POST",
            body=initial_body,
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 401)

        other_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        self.assertEqual(
            self.login_account(
                other_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )

        status, result = self.request(
            path,
            method="POST",
            body=initial_body,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["account"]["full_name"], "Updated Campus Student")

        sensitive_body = {
            "fullName": "Updated Campus Student",
            "email": "updated.student@university.example",
            "currentPassword": "",
            "newPassword": "new secure student password",
        }
        status, payload = self.request(
            path,
            method="POST",
            body=sensitive_body,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 400)
        self.assertIn("Mot de passe actuel requis", payload["error"])

        sensitive_body["currentPassword"] = "incorrect old password"
        status, _ = self.request(
            path,
            method="POST",
            body=sensitive_body,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 401)

        sensitive_body["currentPassword"] = "correct horse battery account"
        status, result = self.request(
            path,
            method="POST",
            body=sensitive_body,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["account"]["email"], "updated.student@university.example")
        status, _ = self.request("/api/account/me", opener=other_opener)
        self.assertEqual(status, 401)

        new_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        status, result = self.login_account(
            new_opener,
            "updated.student@university.example",
            "new secure student password",
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["account"]["full_name"], "Updated Campus Student")

    def test_reports_are_publicly_submittable_but_admin_only_to_read(self):
        status, result = self.request(
            "/api/reports",
            method="POST",
            body={
                "room": "Salle A02",
                "problemType": "Éclairage",
                "description": "La lumière du fond ne fonctionne plus.",
            },
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        self.assertIn("id", result)

        status, _ = self.request("/api/admin/reports")
        self.assertEqual(status, 401)

        status, _ = self.login_admin(
            self.admin_opener, self.admin_email, self.admin_password
        )
        self.assertEqual(status, 200)
        status, result = self.request("/api/admin/reports", opener=self.admin_opener)
        self.assertEqual(status, 200)
        self.assertEqual(result["reports"][0]["room"], "Salle A02")
        report_id = result["reports"][0]["id"]
        status, result = self.request(
            "/api/admin/reports/resolve",
            method="POST",
            body={"reportId": report_id},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, result = self.request("/api/admin/reports", opener=self.admin_opener)
        self.assertEqual(status, 200)
        self.assertEqual(result["reports"], [])

        with server.database() as connection:
            stored_report = connection.execute(
                "SELECT status FROM reports WHERE id = ?",
                (report_id,),
            ).fetchone()
        self.assertEqual(stored_report["status"], "resolved")

        status, _ = self.request(
            "/api/admin/logout",
            method="POST",
            body={},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, _ = self.request("/api/admin/me", opener=self.admin_opener)
        self.assertEqual(status, 401)

    def test_room_reservations_require_account_and_are_visible_to_admin(self):
        reservation = {
            "room": "Salle B02",
            "date": (datetime.now().date() + timedelta(days=1)).isoformat(),
            "startTime": "09:00",
            "endTime": "10:30",
            "description": "Réunion de travail avec le groupe.",
        }
        status, result = self.request(
            "/api/room-reservations",
            method="POST",
            body=reservation,
            origin=self.origin,
        )
        self.assertEqual(status, 401)
        self.assertIn("Connexion utilisateur", result["error"])

        self.assertEqual(
            self.login_account(
                self.account_opener,
                "student@university.example",
                "correct horse battery account",
            )[0],
            200,
        )
        invalid_reservation = dict(reservation, endTime="09:00")
        status, result = self.request(
            "/api/room-reservations",
            method="POST",
            body=invalid_reservation,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 400)
        self.assertEqual(result["error"], "Date et horaires de réservation invalides.")

        status, result = self.request(
            "/api/room-reservations",
            method="POST",
            body=reservation,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        self.assertIn("id", result)

        status, _ = self.request(
            "/api/admin/reservations", opener=self.account_opener
        )
        self.assertEqual(status, 401)

        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        status, result = self.request(
            "/api/admin/reservations", opener=self.admin_opener
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["reservations"]), 1)
        self.assertEqual(
            result["reservations"][0]["room"], "Salle B02"
        )
        self.assertEqual(result["reservations"][0]["full_name"], "Campus Student")
        self.assertEqual(result["reservations"][0]["status"], "pending")
        reservation_id = result["reservations"][0]["id"]
        with patch(
            "server.send_notification_email",
            side_effect=RuntimeError("SMTP unavailable"),
        ):
            status, result = self.request(
                "/api/admin/reservations/decide",
                method="POST",
                body={"reservationId": reservation_id, "decision": "approved"},
                opener=self.admin_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 503)
        status, result = self.request(
            "/api/admin/reservations", opener=self.admin_opener
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["reservations"][0]["status"], "pending")

        with patch("server.send_notification_email") as send_email:
            status, result = self.request(
                "/api/admin/reservations/decide",
                method="POST",
                body={"reservationId": reservation_id, "decision": "approved"},
                opener=self.admin_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        send_email.assert_called_once()
        self.assertEqual(send_email.call_args.args[0], "student@university.example")
        status, result = self.request(
            "/api/admin/reservations", opener=self.admin_opener
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["reservations"][0]["status"], "approved")

        rejected_reservation = dict(
            reservation,
            startTime="11:00",
            endTime="12:00",
            description="Demande de réunion refusée.",
        )
        status, _ = self.request(
            "/api/room-reservations",
            method="POST",
            body=rejected_reservation,
            opener=self.account_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 201)
        status, result = self.request(
            "/api/admin/reservations", opener=self.admin_opener
        )
        pending_reservation = next(
            item for item in result["reservations"] if item["status"] == "pending"
        )
        status, _ = self.request(
            "/api/admin/reservations/decide",
            method="POST",
            body={
                "reservationId": pending_reservation["id"],
                "decision": "rejected",
            },
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, result = self.request(
            "/api/admin/reservations", opener=self.admin_opener
        )
        rejected = next(
            item for item in result["reservations"]
            if item["id"] == pending_reservation["id"]
        )
        self.assertEqual(rejected["status"], "rejected")

    def test_admin_can_update_reschedule_and_cancel_science_events(self):
        status, _ = self.request("/api/science-events")
        self.assertEqual(status, 401)

        self.assertEqual(
            self.login_admin(
                self.admin_opener, self.admin_email, self.admin_password
            )[0],
            200,
        )
        status, result = self.request(
            "/api/science-events", opener=self.admin_opener
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["events"]), 6)
        event = result["events"][0]

        update_body = {
            "eventId": event["id"],
            "title": "Forum scientifique modifié",
            "description": "Description mise à jour de l’événement.",
            "category": "Science",
            "location": "Amphi A",
            "organizerName": "Nadia Benali",
            "organizerEmail": "Nadia.Benali@example.org",
            "startAt": "2026-12-20T10:00",
            "endAt": "2026-12-20T12:00",
        }
        invalid_body = dict(update_body)
        invalid_body["organizerEmail"] = "adresse-invalide"
        status, _ = self.request(
            "/api/admin/science-events/update",
            method="POST",
            body=invalid_body,
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 400)

        status, result = self.request(
            "/api/admin/science-events/update",
            method="POST",
            body=update_body,
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, result = self.request(
            "/api/science-events", opener=self.admin_opener
        )
        updated = next(item for item in result["events"] if item["id"] == event["id"])
        self.assertEqual(updated["title"], "Forum scientifique modifié")
        self.assertEqual(updated["location"], "Amphi A")
        self.assertEqual(updated["organizer_name"], "Nadia Benali")
        self.assertEqual(updated["organizer_email"], "nadia.benali@example.org")
        self.assertEqual(updated["status"], "scheduled")

        status, _ = self.request(
            "/api/admin/science-events/cancel",
            method="POST",
            body={"eventId": event["id"]},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, result = self.request(
            "/api/science-events", opener=self.admin_opener
        )
        cancelled = next(item for item in result["events"] if item["id"] == event["id"])
        self.assertEqual(cancelled["status"], "cancelled")

    def test_science_event_migration_adds_organizer_fields_to_existing_rows(self):
        legacy_database = os.path.join(self.temp_dir.name, "legacy.sqlite3")
        legacy_connection = sqlite3.connect(legacy_database)
        try:
            legacy_connection.execute(
                """
                CREATE TABLE science_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_key TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    location TEXT NOT NULL,
                    start_at TEXT NOT NULL,
                    end_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'scheduled',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            legacy_connection.execute(
                """
                INSERT INTO science_events (
                    event_key, title, description, category, location,
                    start_at, end_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "legacy-event",
                    "Ancien événement",
                    "Événement déjà enregistré.",
                    "Science",
                    "Amphi A",
                    "2026-12-20T10:00:00+00:00",
                    "2026-12-20T12:00:00+00:00",
                    "2026-12-01T10:00:00+00:00",
                    "2026-12-01T10:00:00+00:00",
                ),
            )
            legacy_connection.commit()
        finally:
            legacy_connection.close()

        current_database = os.environ["CAMPUS_DB_PATH"]
        try:
            os.environ["CAMPUS_DB_PATH"] = legacy_database
            server.initialize_database()
            with server.database() as connection:
                row = connection.execute(
                    """
                    SELECT title, organizer_name, organizer_email
                    FROM science_events WHERE event_key = ?
                    """,
                    ("legacy-event",),
                ).fetchone()
            self.assertEqual(row["title"], "Ancien événement")
            self.assertEqual(row["organizer_name"], "")
            self.assertEqual(row["organizer_email"], "")
        finally:
            os.environ["CAMPUS_DB_PATH"] = current_database

    def test_admin_signup_requires_approval_before_login(self):
        pending_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        status, _ = self.request(
            "/api/admin/signup",
            method="POST",
            body={
                "fullName": "Amel Benali",
                "email": "amel@university.example",
                "password": "safe password for admin",
            },
            opener=pending_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 202)
        status, _ = self.login_admin(
            pending_opener, "amel@university.example", "safe password for admin"
        )
        self.assertEqual(status, 401)

        status, _ = self.login_admin(
            self.admin_opener, self.admin_email, self.admin_password
        )
        self.assertEqual(status, 200)
        status, result = self.request(
            "/api/admin/requests", opener=self.admin_opener
        )
        self.assertEqual(status, 200)
        request_id = result["requests"][0]["id"]
        with patch("server.send_notification_email") as send_email:
            status, _ = self.request(
                "/api/admin/requests/approve",
                method="POST",
                body={"requestId": request_id},
                opener=self.admin_opener,
                origin=self.origin,
            )
        self.assertEqual(status, 200)
        send_email.assert_called_once()
        self.assertEqual(send_email.call_args.args[0], "amel@university.example")

        status, _ = self.login_admin(
            pending_opener, "amel@university.example", "safe password for admin"
        )
        self.assertEqual(status, 200)
        status, result = self.request("/api/admin/me", opener=pending_opener)
        self.assertEqual(status, 200)
        self.assertEqual(result["admin"]["email"], "amel@university.example")

        rejected_opener = build_opener(HTTPCookieProcessor(CookieJar()))
        status, _ = self.request(
            "/api/admin/signup",
            method="POST",
            body={
                "fullName": "Refused Admin",
                "email": "refused@university.example",
                "password": "safe password for refused admin",
            },
            opener=rejected_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 202)
        status, result = self.request(
            "/api/admin/requests", opener=self.admin_opener
        )
        self.assertEqual(status, 200)
        rejected_request = next(
            request
            for request in result["requests"]
            if request["email"] == "refused@university.example"
        )
        status, _ = self.request(
            "/api/admin/requests/reject",
            method="POST",
            body={"requestId": rejected_request["id"]},
            opener=self.admin_opener,
            origin=self.origin,
        )
        self.assertEqual(status, 200)
        status, result = self.request(
            "/api/admin/requests", opener=self.admin_opener
        )
        self.assertEqual(status, 200)
        self.assertNotIn(
            "refused@university.example",
            [request["email"] for request in result["requests"]],
        )

    def test_rejects_malformed_reports_and_cross_origin_mutations(self):
        status, result = self.request(
            "/api/reports",
            method="POST",
            body={
                "room": [],
                "problemType": "Éclairage",
                "description": "Description trop courte ou salle invalide.",
            },
            origin=self.origin,
        )
        self.assertEqual(status, 400)
        self.assertEqual(result["error"], "Salle inconnue.")

        status, _ = self.request(
            "/api/reports",
            method="POST",
            body={
                "room": "Salle A02",
                "problemType": "Éclairage",
                "description": "Description valide du problème.",
            },
            origin="http://attacker.example",
        )
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
