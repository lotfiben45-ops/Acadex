#!/usr/bin/env python3
import argparse
import base64
import getpass
import hashlib
import hmac
import http.cookies
import json
import math
import os
import re
import secrets
import smtplib
import sqlite3
import sys
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import Request, urlopen

import ezdxf


ROOT = Path(__file__).resolve().parent
STATIC_FILES = {
    "/": (ROOT / "index.html", "text/html; charset=utf-8"),
    "/index.html": (ROOT / "index.html", "text/html; charset=utf-8"),
    "/icone.png": (ROOT / "icone.png", "image/png"),
    "/Galery/GEO-SEAT.jpg": (ROOT / "Galery" / "GEO-SEAT.jpg", "image/jpeg"),
    "/Galery/GEO-NAV.jpg": (ROOT / "Galery" / "GEO-NAV.jpg", "image/jpeg"),
    "/Galery/GEO-QUEUE.jpg": (ROOT / "Galery" / "GEO-QUEUE.jpg", "image/jpeg"),
    "/Galery/GEO-FLOW.jpg": (ROOT / "Galery" / "GEO-FLOW.jpg", "image/jpeg"),
    "/Galery/GEO-PLANNING.jpg": (ROOT / "Galery" / "GEO-PLANNING.jpg", "image/jpeg"),
    "/Galery/Emploi-du-temps.jpg": (ROOT / "Galery" / "Emploi-du-temps.jpg", "image/jpeg"),
    "/Galery/web.jpg": (ROOT / "Galery" / "web.jpg", "image/jpeg"),
    "/Galery/emploit%20du%20temp.jpg": (
        ROOT / "Galery" / "emploit du temp.jpg",
        "image/jpeg",
    ),
    "/Galery/assistence%20ia.jpg": (
        ROOT / "Galery" / "assistence ia.jpg",
        "image/jpeg",
    ),
    "/Galery/bibliotheque.jpg": (ROOT / "Galery" / "bibliotheque.jpg", "image/jpeg"),
    "/Galery/Clubs.jpg": (ROOT / "Galery" / "Clubs.jpg", "image/jpeg"),
    "/Galery/ENSGTS.jpg": (ROOT / "Galery" / "ENSGTS.jpg", "image/jpeg"),
    "/Galery/Message.jpg": (ROOT / "Galery" / "Message.jpg", "image/jpeg"),
    "/Galery/Tableau-de-bord.jpg": (ROOT / "Galery" / "Tableau-de-bord.jpg", "image/jpeg"),
    "/Galery/%C3%89v%C3%A9nements%20scientifiques%20%26%20techniques.jpg": (
        ROOT / "Galery" / "Événements scientifiques & techniques.jpg",
        "image/jpeg",
    ),
    "/ENSGTS/Photogramétrie.jpg": (
        ROOT / "ENSGTS" / "Photogramétrie.jpg",
        "image/jpeg",
    ),
    "/ENSGTS/Photogram%C3%A9trie.jpg": (
        ROOT / "ENSGTS" / "Photogramétrie.jpg",
        "image/jpeg",
    ),
}
ENSGTS_IMAGE_DIRECTORY = ROOT / "ENSGTS"
ENSGTS_IMAGE_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
PASSWORD_ITERATIONS = 600_000
SESSION_HOURS = 12
MAX_BODY_BYTES = 16_384
MAX_ASSISTANT_EXPORT_BYTES = 128 * 1024
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ACADEMIC_RESOURCE_DIRECTORY = ROOT / "data" / "academic_resources"
OLLAMA_URL = os.environ.get("CAMPUS_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("CAMPUS_OLLAMA_MODEL", "numerisation")
AI_PROVIDER = os.environ.get("CAMPUS_AI_PROVIDER", "gemini").strip().lower()
GEMINI_API_KEY = os.environ.get("CAMPUS_GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("CAMPUS_GEMINI_MODEL", "gemini-3.1-flash-lite")
SCHEDULE_PDF_DIRECTORIES = {
    "courses": ROOT / "Emploi du temp" / "Emploi du temps des cours",
    "exams": ROOT / "Emploi du temp" / "Emploi du temps des examens",
}

STUDY_CYCLES = (
    ("ingenieur-3", "Ingénieur d’État", "3e année"),
    ("ingenieur-4-geodesie", "Ingénieur d’État", "4e année — option Géodésie"),
    ("ingenieur-4-geomatique", "Ingénieur d’État", "4e année — option Géomatique"),
    ("ingenieur-4-teledetection", "Ingénieur d’État", "4e année — option Télédétection"),
    ("ingenieur-5-geodesie", "Ingénieur d’État", "5e année — option Géodésie"),
    ("ingenieur-5-geomatique", "Ingénieur d’État", "5e année — option Géomatique"),
    ("ingenieur-5-teledetection", "Ingénieur d’État", "5e année — option Télédétection"),
    (
        "topographie-1",
        "Formation en sciences géodésiques et techniques topographiques",
        "1re année",
    ),
    (
        "topographie-2",
        "Formation en sciences géodésiques et techniques topographiques",
        "2e année",
    ),
    (
        "topographie-3",
        "Formation en sciences géodésiques et techniques topographiques",
        "3e année",
    ),
    (
        "cartographie-1",
        "Formation en sciences géodésiques et techniques cartographiques",
        "1re année",
    ),
    (
        "cartographie-2",
        "Formation en sciences géodésiques et techniques cartographiques",
        "2e année",
    ),
)

SCIENCE_EVENTS = (
    (
        "scientific-projects",
        "Forum des projets scientifiques",
        "Découvrez les projets scientifiques et techniques des étudiants.",
        "Université",
        "Hall principal · Bâtiment central",
        "2026-12-13T10:00:00+00:00",
        "2026-12-13T12:00:00+00:00",
    ),
    (
        "geospatial-workshop",
        "Atelier cartographie & géospatial",
        "Initiation aux levés, aux SIG et à la cartographie du campus.",
        "Géospatial",
        "Salle TP A-12 · Atelier géospatial",
        "2026-12-14T15:00:00+00:00",
        "2026-12-14T16:30:00+00:00",
    ),
    (
        "sustainable-entrepreneurship",
        "Atelier : entrepreneuriat durable",
        "Échangez avec les entrepreneurs de demain.",
        "Club Entrepreneuriat",
        "Amphi A · Bâtiment des sciences",
        "2026-12-15T16:30:00+00:00",
        "2026-12-15T18:00:00+00:00",
    ),
    (
        "robotics-workshop",
        "Atelier robotique & IA",
        "Démonstration de projets et initiation à la robotique.",
        "Club Robotique & IA",
        "Salle TP A-12 · Club Robotique & IA",
        "2026-12-16T14:00:00+00:00",
        "2026-12-16T16:00:00+00:00",
    ),
    (
        "science-innovation-day",
        "Journée sciences & innovation",
        "Présentations, démonstrations et échanges autour des innovations scientifiques.",
        "Science",
        "Hall principal · Sciences",
        "2026-12-17T11:00:00+00:00",
        "2026-12-17T13:00:00+00:00",
    ),
    (
        "campus-innovation",
        "Conférence : campus et innovation",
        "Échange avec des intervenants invités et partenaires.",
        "Partenaires",
        "Salle Conférence C-201 · Partenaires invités",
        "2026-12-18T10:00:00+00:00",
        "2026-12-18T12:00:00+00:00",
    ),
    (
        "geospatial-meeting",
        "Atelier levés et SIG",
        "Séance pratique de relevé terrain et traitement sous QGIS.",
        "Club Géospatial",
        "Salle A12 · Bloc A",
        "2026-12-17T14:00:00+00:00",
        "2026-12-17T16:00:00+00:00",
    ),
    (
        "robotics-past",
        "Démonstration des robots",
        "Présentation des prototypes réalisés par les membres du club.",
        "Club Robotique & IA",
        "Salle TP A12 · Bloc A",
        "2026-12-10T14:00:00+00:00",
        "2026-12-10T16:00:00+00:00",
    ),
    (
        "photo-future",
        "Sortie photographie",
        "Sortie photo au jardin central et conseils de prise de vue.",
        "Club Photographie",
        "Jardin central",
        "2026-12-20T09:00:00+00:00",
        "2026-12-20T11:00:00+00:00",
    ),
    (
        "photo-past",
        "Atelier lumière naturelle",
        "Composition, lumière naturelle et retouche de base.",
        "Club Photographie",
        "Jardin central",
        "2026-12-09T10:00:00+00:00",
        "2026-12-09T12:00:00+00:00",
    ),
    (
        "entrepreneurship-future",
        "Pitch étudiant",
        "Présentation de projets étudiants et échanges avec le jury.",
        "Club Entrepreneuriat",
        "Salle B11 · Bloc B",
        "2026-12-19T15:00:00+00:00",
        "2026-12-19T17:00:00+00:00",
    ),
    (
        "sport-future",
        "Course collective",
        "Course conviviale ouverte aux membres du campus.",
        "Club Sport",
        "Terrain du campus",
        "2026-12-18T16:00:00+00:00",
        "2026-12-18T18:00:00+00:00",
    ),
    (
        "culture-future",
        "Soirée débat",
        "Prise de parole, argumentation et débat citoyen.",
        "Club Culture & Eloquence",
        "Salle C201 · Bloc C",
        "2026-12-21T14:00:00+00:00",
        "2026-12-21T16:00:00+00:00",
    ),
)

CLUBS = (
    (
        "geospatial",
        "Club Géospatial",
        "Scientifique",
        "Releve, cartographie, SIG, QGIS et applications du positionnement sur le territoire.",
        "Salle A12 · Bloc A",
        "Jeudi · 14:00 à 16:00",
        "Responsable du club",
        "club.geospatial@ensgts.dz",
        ["topographie","géodésie","cartographie","géomatique","qgis","sig","gps","levé","géospatial"],
    ),
    (
        "robotique-ia",
        "Club Robotique & IA",
        "Scientifique",
        "Conception de robots, programmation embarquee, vision artificielle et intelligence artificielle.",
        "Salle TP A12 · Bloc A",
        "Mercredi · 14:00 à 17:00",
        "Responsable robotique",
        "club.robotique@ensgts.dz",
        ["robotique","robot","intelligence artificielle","ia","informatique","programmation","vision","automatique"],
    ),
    (
        "photo",
        "Club Photographie",
        "Culturel",
        "Sorties photo, composition, retouche, prise de vue aerienne et exposition du campus.",
        "Jardin central",
        "Samedi · 09:00 à 12:00",
        "Responsable photographie",
        "club.photo@ensgts.dz",
        ["photographie","photo","imagerie","camera","caméra","télédétection"],
    ),
    (
        "entrepreneuriat",
        "Club Entrepreneuriat",
        "Professionnel",
        "Ideation, creation de projets, pitch, incubation et echanges avec des professionnels.",
        "Salle B11 · Bloc B",
        "Vendredi · 15:00 à 17:00",
        "Responsable entrepreneuriat",
        "club.entrepreneuriat@ensgts.dz",
        ["entrepreneuriat","projet","gestion","innovation","économie","business","marketing"],
    ),
    (
        "sport",
        "Club Sport",
        "Sportif",
        "Activites sportives collectives, preparation physique et competitions du campus.",
        "Terrain du campus",
        "Dimanche · 09:00 à 11:00",
        "Responsable sportif",
        "club.sport@ensgts.dz",
        ["sport","course","santé","condition physique","éducation physique"],
    ),
    (
        "culture",
        "Club Culture & Eloquence",
        "Culturel",
        "Debats, prise de parole, ecriture, theatre et decouvertes culturelles.",
        "Salle C201 · Bloc C",
        "Mardi · 14:00 à 16:00",
        "Responsable culture",
        "club.culture@ensgts.dz",
        ["culture","eloquence","éloquence","langue","communication","écriture","théâtre","débat"],
    ),
)


# Inverse WGS 84 / UTM zone 30N conversion (EPSG:32630).
def _utm30n_to_wgs84(easting, northing):
    a = 6_378_137.0
    flattening = 1 / 298.257223563
    scale = 0.9996
    eccentricity_squared = flattening * (2 - flattening)
    second_eccentricity_squared = eccentricity_squared / (1 - eccentricity_squared)
    x = easting - 500_000
    mu = northing / (
        scale
        * a
        * (
            1
            - eccentricity_squared / 4
            - 3 * eccentricity_squared**2 / 64
            - 5 * eccentricity_squared**3 / 256
        )
    )
    e1 = (1 - math.sqrt(1 - eccentricity_squared)) / (
        1 + math.sqrt(1 - eccentricity_squared)
    )
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
        + 151 * e1**3 / 96 * math.sin(6 * mu)
        + 1097 * e1**4 / 512 * math.sin(8 * mu)
    )
    sin_phi1 = math.sin(phi1)
    cos_phi1 = math.cos(phi1)
    tan_phi1 = math.tan(phi1)
    n1 = a / math.sqrt(1 - eccentricity_squared * sin_phi1**2)
    t1 = tan_phi1**2
    c1 = second_eccentricity_squared * cos_phi1**2
    r1 = (
        a
        * (1 - eccentricity_squared)
        / (1 - eccentricity_squared * sin_phi1**2) ** 1.5
    )
    d = x / (n1 * scale)
    latitude = phi1 - (n1 * tan_phi1 / r1) * (
        d**2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * second_eccentricity_squared)
        * d**4
        / 24
        + (
            61
            + 90 * t1
            + 298 * c1
            + 45 * t1**2
            - 252 * second_eccentricity_squared
            - 3 * c1**2
        )
        * d**6
        / 720
    )
    longitude = math.radians(-3) + (
        d
        - (1 + 2 * t1 + c1) * d**3 / 6
        + (
            5
            - 2 * c1
            + 28 * t1
            - 3 * c1**2
            + 8 * second_eccentricity_squared
            + 24 * t1**2
        )
        * d**5
        / 120
    ) / cos_phi1
    return math.degrees(latitude), math.degrees(longitude)


def _split_indoor_route_intersections(routes):
    segments = []
    insertions = {}
    for route_index, route in enumerate(routes):
        vertices = route["vertices"]
        segment_count = len(vertices) if route["closed"] else len(vertices) - 1
        for segment_index in range(segment_count):
            segments.append(
                (
                    route_index,
                    segment_index,
                    vertices[segment_index],
                    vertices[(segment_index + 1) % len(vertices)],
                )
            )
            insertions[(route_index, segment_index)] = []

    epsilon = 1e-9
    for first_index, first_segment in enumerate(segments):
        first_route, first_segment_index, first_start, first_end = first_segment
        first_vector = (
            first_end[0] - first_start[0],
            first_end[1] - first_start[1],
        )
        for second_segment in segments[first_index + 1 :]:
            second_route, second_segment_index, second_start, second_end = second_segment
            second_vector = (
                second_end[0] - second_start[0],
                second_end[1] - second_start[1],
            )
            denominator = (
                first_vector[0] * second_vector[1]
                - first_vector[1] * second_vector[0]
            )
            if abs(denominator) < epsilon:
                continue

            offset = (
                second_start[0] - first_start[0],
                second_start[1] - first_start[1],
            )
            first_fraction = (
                offset[0] * second_vector[1] - offset[1] * second_vector[0]
            ) / denominator
            second_fraction = (
                offset[0] * first_vector[1] - offset[1] * first_vector[0]
            ) / denominator
            if not (
                -epsilon <= first_fraction <= 1 + epsilon
                and -epsilon <= second_fraction <= 1 + epsilon
            ):
                continue

            first_fraction = min(1, max(0, first_fraction))
            second_fraction = min(1, max(0, second_fraction))
            intersection = (
                first_start[0] + first_fraction * first_vector[0],
                first_start[1] + first_fraction * first_vector[1],
            )
            insertions[(first_route, first_segment_index)].append(
                (first_fraction, intersection)
            )
            insertions[(second_route, second_segment_index)].append(
                (second_fraction, intersection)
            )

    split_routes = []
    for route_index, route in enumerate(routes):
        vertices = route["vertices"]
        expanded = [vertices[0]]
        segment_count = len(vertices) if route["closed"] else len(vertices) - 1
        for segment_index in range(segment_count):
            for _, point in sorted(insertions[(route_index, segment_index)]):
                if math.dist(expanded[-1], point) > epsilon:
                    expanded.append(point)
            next_index = (segment_index + 1) % len(vertices)
            if not route["closed"] or next_index != 0:
                if math.dist(expanded[-1], vertices[next_index]) > epsilon:
                    expanded.append(vertices[next_index])
        split_routes.append({"vertices": expanded, "closed": route["closed"]})
    return split_routes


def load_indoor_route_geometries():
    drawing_path = ROOT / "Topo" / "halckathon2026new-route-source.dxf"
    drawing = ezdxf.readfile(drawing_path)
    route_entities = [
        entity
        for entity in drawing.modelspace()
        if entity.dxf.layer.casefold() == "calque1"
    ]
    if not route_entities:
        raise ValueError("Le calque Calque1 ne contient aucune géométrie.")

    routes = []
    for entity in route_entities:
        if entity.dxftype() == "LINE":
            vertices = [
                (entity.dxf.start.x, entity.dxf.start.y),
                (entity.dxf.end.x, entity.dxf.end.y),
            ]
            closed = False
        elif entity.dxftype() == "LWPOLYLINE":
            vertices = [(x, y) for x, y in entity.get_points("xy")]
            closed = bool(entity.closed)
        elif entity.dxftype() == "POLYLINE":
            vertices = [
                (vertex.dxf.location.x, vertex.dxf.location.y)
                for vertex in entity.vertices
            ]
            closed = bool(entity.is_closed)
        else:
            continue

        if len(vertices) < 2:
            raise ValueError(
                "Une géométrie du calque Calque1 ne contient pas assez de sommets."
            )

        for easting, northing in vertices:
            if not (
                math.isfinite(easting)
                and math.isfinite(northing)
                and 100_000 <= easting <= 900_000
                and 0 <= northing <= 10_000_000
            ):
                raise ValueError(
                    "Coordonnées UTM invalides dans le calque Calque1."
                )

        routes.append({"vertices": vertices, "closed": closed})

    routes = _split_indoor_route_intersections(routes)
    serialized_routes = []
    for route in routes:
        coordinates = []
        for easting, northing in route["vertices"]:
            latitude, longitude = _utm30n_to_wgs84(easting, northing)
            coordinates.append({"lat": latitude, "lng": longitude})

        serialized_routes.append(
            {"coordinates": coordinates, "closed": route["closed"]}
        )

    if not serialized_routes:
        raise ValueError("Le calque Calque1 ne contient aucune géométrie exploitable.")
    return serialized_routes


def load_survey_points():
    namespace = {"k": "http://www.opengis.net/kml/2.2"}
    root = ET.parse(ROOT / "Topo" / "12112026mat-4.kml").getroot()
    placemarks = root.findall(".//k:Placemark", namespace)
    if not placemarks:
        raise ValueError("Le fichier KML ne contient aucun point.")

    points = []
    for index, placemark in enumerate(placemarks, start=1):
        name = (placemark.findtext("k:name", default="", namespaces=namespace) or "").strip()
        name = name or "Point {}".format(index)
        coordinates = placemark.find("k:Point/k:coordinates", namespace)
        if coordinates is None or not coordinates.text:
            raise ValueError("Coordonnées manquantes pour le point {!r}.".format(name))
        values = coordinates.text.split()
        if len(values) != 1:
            raise ValueError("Coordonnées invalides pour le point {!r}.".format(name))
        components = values[0].split(",")
        if len(components) < 2:
            raise ValueError("Coordonnées invalides pour le point {!r}.".format(name))
        try:
            x, y = float(components[0]), float(components[1])
        except ValueError as error:
            raise ValueError(
                "Coordonnées invalides pour le point {!r}.".format(name)
            ) from error
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("Coordonnées invalides pour le point {!r}.".format(name))

        if -180 <= x <= 180 and -90 <= y <= 90:
            longitude, latitude = x, y
        elif 100_000 <= x <= 900_000 and 0 <= y <= 10_000_000:
            latitude, longitude = _utm30n_to_wgs84(x, y)
        else:
            raise ValueError("Système de coordonnées inconnu pour le point {!r}.".format(name))
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise ValueError("Coordonnées hors limites pour le point {!r}.".format(name))
        points.append({"name": name, "latitude": latitude, "longitude": longitude})
    return points


def load_campus_infrastructure_seed_records():
    path = ROOT / "Topo" / "campus-infrastructures.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("crs") != "WGS 84 / UTM zone 30N":
        raise ValueError("Système de coordonnées invalide pour les infrastructures.")
    if data.get("units") != "m":
        raise ValueError("Unités invalides pour les infrastructures.")
    records = data.get("infrastructures")
    if not isinstance(records, list) or not records:
        raise ValueError("Aucune infrastructure de salle disponible.")

    infrastructures = []
    seen_ids = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Enregistrement d’infrastructure invalide.")
        identifier = record.get("id")
        name = record.get("name")
        building = record.get("building")
        floor = record.get("floor")
        aliases = record.get("aliases")
        if (
            not isinstance(identifier, str)
            or not identifier
            or identifier in seen_ids
            or not isinstance(name, str)
            or not name
            or not isinstance(building, str)
            or not building
            or not isinstance(floor, str)
            or not floor
            or not isinstance(aliases, list)
            or any(not isinstance(alias, str) or not alias for alias in aliases)
        ):
            raise ValueError("Métadonnées invalides pour une infrastructure.")
        seen_ids.add(identifier)
        try:
            easting = float(record["easting"])
            northing = float(record["northing"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                "Coordonnées UTM invalides pour l’infrastructure {!r}.".format(name)
            ) from error
        if (
            not math.isfinite(easting)
            or not math.isfinite(northing)
            or not 100_000 <= easting <= 900_000
            or not 0 <= northing <= 10_000_000
        ):
            raise ValueError(
                "Coordonnées UTM hors limites pour l’infrastructure {!r}.".format(name)
            )
        identifier_parts = identifier.split("-", 1)
        if len(identifier_parts) != 2 or not identifier_parts[1]:
            raise ValueError("Identifiant invalide pour une infrastructure.")
        suffix = identifier_parts[1]
        code = "AM" if suffix == "administration" else suffix.upper()
        if code == "WC":
            place_type = "toilet"
            place_name = "Toilettes"
        elif code == "AM":
            place_type = "administrative_office"
            place_name = "Bureau d'administration"
        elif code in {"B12", "B24"}:
            place_type = "practical_room"
            place_name = name
        else:
            place_type = "room"
            place_name = name
        purpose = {
            "toilet": "Toilettes",
            "administrative_office": "Bureau d'administration",
            "practical_room": "Salle de TP",
        }.get(place_type)
        place_aliases = list(aliases)
        for alias in (
            code,
            place_name,
            "TP " + code if place_type == "practical_room" else None,
            "Salle de TP " + code if place_type == "practical_room" else None,
        ):
            if alias and alias not in place_aliases:
                place_aliases.append(alias)
        annotation = record.get("annotation")
        if annotation is not None and not isinstance(annotation, str):
            raise ValueError(
                "Annotation invalide pour l’infrastructure {!r}.".format(name)
            )
        infrastructures.append({
            "id": identifier,
            "code": code,
            "name": place_name,
            "place_type": place_type,
            "purpose": purpose,
            "aliases": place_aliases,
            "building": building,
            "floor": floor,
            "easting": easting,
            "northing": northing,
            "annotation": annotation,
        })
    return infrastructures


def load_campus_infrastructures():
    with database() as connection:
        if connection.postgres:
            rows = connection.execute(
                """
                SELECT id, code, name, place_type, purpose, aliases, building,
                    floor, easting, northing, annotation
                FROM campus_infrastructure_points
                ORDER BY building, floor, code, id
                """
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT id, code, name, place_type, purpose, aliases, building,
                    floor, easting, northing, annotation
                FROM campus_infrastructure_points
                ORDER BY building, floor, code, id
                """
            ).fetchall()

    infrastructures = []
    for row in rows:
        aliases = row["aliases"]
        if isinstance(aliases, str):
            aliases = json.loads(aliases)
        if not isinstance(aliases, list):
            raise ValueError(
                "Alias invalides pour l’infrastructure {!r}.".format(row["name"])
            )
        easting = float(row["easting"])
        northing = float(row["northing"])
        latitude, longitude = _utm30n_to_wgs84(easting, northing)
        infrastructure = {
            "id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "place_type": row["place_type"],
            "purpose": row["purpose"],
            "aliases": aliases,
            "building": row["building"],
            "floor": row["floor"],
            "easting": easting,
            "northing": northing,
            "latitude": latitude,
            "longitude": longitude,
        }
        annotation = row["annotation"]
        if annotation:
            infrastructure["annotation"] = annotation
        infrastructures.append(infrastructure)
    return infrastructures


def is_real_campus_room_name(room_name):
    if not isinstance(room_name, str):
        return False
    normalized = room_name.strip().casefold()
    for place in load_campus_infrastructures():
        if place["place_type"] not in {"room", "practical_room"}:
            continue
        names = [place["name"]] + place.get("aliases", [])
        if any(name.strip().casefold() == normalized for name in names):
            return True
    return False
PROBLEM_TYPES = {
    "Éclairage",
    "Vidéoprojecteur / data show",
    "Prise électrique",
    "Mobilier",
    "Autre",
}


def database_path():
    configured = os.environ.get("CAMPUS_DB_PATH")
    path = Path(configured) if configured else ROOT / "data" / "campus.sqlite3"
    return path if path.is_absolute() else ROOT / path


def is_schedule_pdf(pdf_path):
    if pdf_path.is_symlink() or not pdf_path.is_file():
        return False
    with pdf_path.open("rb") as pdf_file:
        return pdf_file.read(5) == b"%PDF-"


def create_compact_summary_pdf(title, summary, key_points=None, definitions=None, revision_tips=None):
    try:
        import pymupdf
    except ImportError as error:
        raise RuntimeError(
            "La dépendance PyMuPDF est requise pour créer les résumés PDF."
        ) from error

    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    font_file = r"C:\Windows\Fonts\segoeui.ttf"
    bold_font_file = r"C:\Windows\Fonts\segoeuib.ttf"
    font_name = "Helvetica"
    bold_font_name = "Helvetica-Bold"
    text_font = None
    bold_text_font = None
    try:
        if Path(font_file).is_file():
            font_name = "CampusSegoe"
            bold_font_name = "CampusSegoe"
            page.insert_font(fontname=font_name, fontfile=font_file)
            text_font = pymupdf.Font(fontfile=font_file)
            bold_text_font = text_font
    except (OSError, RuntimeError, ValueError):
        font_name = "Helvetica"
        bold_font_name = "Helvetica-Bold"
        text_font = pymupdf.Font(fontname="Helvetica")
        bold_text_font = pymupdf.Font(fontname="Helvetica-Bold")

    margin_x = 38
    top_y = 46
    bottom_y = 806
    y = top_y

    def ensure_page(extra=16):
        nonlocal y, page
        if y + extra <= bottom_y:
            return
        page = document.new_page(width=595, height=842)
        if font_name != "Helvetica":
            page.insert_font(fontname=font_name, fontfile=font_file)
        y = top_y

    def insert_wrapped(text, size=9.5, leading=12.5, bold=False, indent=0):
        nonlocal y
        if not isinstance(text, str):
            text = str(text)
        text = " ".join(text.split())
        if not text:
            return
        font = bold_font_name if bold else font_name
        font_object = bold_text_font if bold else text_font
        max_width = 595 - 2 * margin_x - indent
        words = text.split(" ")
        line = ""
        for word in words:
            candidate = word if not line else line + " " + word
            measured_width = (
                font_object.text_length(candidate, fontsize=size)
                if font_object is not None
                else pymupdf.get_text_length(candidate, fontname=font, fontsize=size)
            )
            if measured_width <= max_width:
                line = candidate
                continue
            if line:
                ensure_page(leading)
                page.insert_text((margin_x + indent, y), line, fontname=font, fontsize=size)
                y += leading
            line = word
        if line:
            ensure_page(leading)
            page.insert_text((margin_x + indent, y), line, fontname=font, fontsize=size)
            y += leading

    def insert_heading(text):
        nonlocal y
        ensure_page(22)
        y += 5
        insert_wrapped(text, size=11.5, leading=15, bold=True)
        y += 3

    insert_wrapped(str(title or "Résumé de cours"), size=16, leading=20, bold=True)
    y += 8

    insert_heading("Résumé")
    for paragraph in re.split(r"\n\s*\n+", str(summary or "").strip()):
        insert_wrapped(paragraph, size=9.5, leading=12.5)
        y += 5

    if key_points:
        insert_heading("Points clés")
        for item in key_points:
            insert_wrapped("• " + str(item), size=9.5, leading=12.5, indent=4)

    if definitions:
        insert_heading("Définitions importantes")
        for item in definitions:
            if isinstance(item, dict):
                value = "{} — {}".format(item.get("term", ""), item.get("definition", "")).strip(" —")
            else:
                value = str(item)
            insert_wrapped("• " + value, size=9.5, leading=12.5, indent=4)

    if revision_tips:
        insert_heading("Conseils de révision")
        for item in revision_tips:
            insert_wrapped("• " + str(item), size=9.5, leading=12.5, indent=4)

    for page_number, pdf_page in enumerate(document, start=1):
        pdf_page.insert_text(
            (margin_x, 824),
            "{}  ·  {}".format(str(title or "Résumé"), page_number),
            fontname=font_name,
            fontsize=7,
            color=(0.35, 0.42, 0.53),
        )

    content = document.tobytes(
        garbage=4,
        deflate=True,
        deflate_images=True,
        clean=True,
    )
    document.close()
    return content


def extract_schedule_pdf_content(pdf_source):
    try:
        import pymupdf
    except ImportError as error:
        raise RuntimeError(
            "La dépendance PyMuPDF est requise pour analyser les PDF."
        ) from error

    try:
        if isinstance(pdf_source, bytes):
            document = pymupdf.open(stream=pdf_source, filetype="pdf")
        else:
            document = pymupdf.open(pdf_source)
    except (OSError, RuntimeError) as error:
        raise RuntimeError("Impossible d’ouvrir le PDF.") from error

    text_parts = []
    images = []
    try:
        if document.page_count > 20:
            raise RuntimeError("Le PDF dépasse la limite de 20 pages.")
        for page_number in range(document.page_count):
            page = document.load_page(page_number)
            text_parts.append(page.get_text("text"))
            if page_number < 8:
                pixmap = page.get_pixmap(
                    matrix=pymupdf.Matrix(1.4, 1.4), alpha=False
                )
                images.append(
                    base64.b64encode(pixmap.tobytes("png")).decode("ascii")
                )
    finally:
        document.close()

    return "\n".join(text_parts).strip(), images


def ensgts_image_content_type(image_path):
    if image_path.is_symlink() or not image_path.is_file():
        return None
    content_type = ENSGTS_IMAGE_CONTENT_TYPES.get(image_path.suffix.lower())
    if not content_type:
        return None
    with image_path.open("rb") as image_file:
        signature = image_file.read(12)
    if image_path.suffix.lower() in {".jpg", ".jpeg"}:
        valid_signature = signature.startswith(b"\xff\xd8\xff")
    elif image_path.suffix.lower() == ".png":
        valid_signature = signature.startswith(b"\x89PNG\r\n\x1a\n")
    elif image_path.suffix.lower() == ".gif":
        valid_signature = signature[:6] in {b"GIF87a", b"GIF89a"}
    else:
        valid_signature = signature[:4] == b"RIFF" and signature[8:12] == b"WEBP"
    return content_type if valid_signature else None


def list_ensgts_images():
    if ENSGTS_IMAGE_DIRECTORY.is_symlink() or not ENSGTS_IMAGE_DIRECTORY.is_dir():
        return []
    images = []
    for image_path in sorted(
        ENSGTS_IMAGE_DIRECTORY.iterdir(), key=lambda entry: entry.name.casefold()
    ):
        if ensgts_image_content_type(image_path):
            images.append({"filename": image_path.name})
    return images


class DatabaseConnection:
    def __init__(self, connection, postgres=False):
        self.connection = connection
        self.postgres = postgres

    def execute(self, query, parameters=()):
        if self.postgres:
            query = query.replace("?", "%s")
            return self.connection.execute(query, parameters)
        parameters = tuple(
            value.isoformat() if isinstance(value, datetime) else value
            for value in parameters
        )
        return self.connection.execute(query, parameters)

    def executescript(self, script):
        if self.postgres:
            raise RuntimeError("Les scripts SQL doivent être appliqués instruction par instruction.")
        return self.connection.executescript(script)


_POSTGRES_POOL = None
_POSTGRES_DSN = None
_POSTGRES_POOL_LOCK = threading.Lock()


def _postgres_pool():
    global _POSTGRES_POOL, _POSTGRES_DSN
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        return None
    with _POSTGRES_POOL_LOCK:
        if _POSTGRES_POOL is not None and _POSTGRES_DSN == dsn:
            return _POSTGRES_POOL
        if _POSTGRES_POOL is not None:
            _POSTGRES_POOL.close()
        try:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL est configuré, mais psycopg manque. "
                "Installez les dépendances avec : python -m pip install -r requirements.txt"
            ) from exc

        is_vercel = bool(os.environ.get("VERCEL"))
        min_size = int(os.environ.get("CAMPUS_DB_POOL_MIN_SIZE", "0" if is_vercel else "1"))
        max_size = int(os.environ.get("CAMPUS_DB_POOL_MAX_SIZE", "3" if is_vercel else "10"))
        if min_size < 0 or max_size < 1 or min_size > max_size:
            raise RuntimeError("Configuration du pool PostgreSQL invalide.")
        conn_kwargs = {"row_factory": dict_row}
        if is_vercel or "pooler." in dsn or ":6543" in dsn:
            conn_kwargs["prepare_threshold"] = None
        _POSTGRES_POOL = ConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            timeout=10,
            check=ConnectionPool.check_connection,
            kwargs=conn_kwargs,
        )
        _POSTGRES_DSN = dsn
        return _POSTGRES_POOL


def close_database_pool():
    global _POSTGRES_POOL, _POSTGRES_DSN
    with _POSTGRES_POOL_LOCK:
        if _POSTGRES_POOL is not None:
            _POSTGRES_POOL.close()
            _POSTGRES_POOL = None
            _POSTGRES_DSN = None


@contextmanager
def database():
    pool = _postgres_pool()
    if pool is not None:
        with pool.connection() as connection:
            yield DatabaseConnection(connection, postgres=True)
        return

    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield DatabaseConnection(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _resource_storage_backend():
    backend = os.environ.get("CAMPUS_RESOURCE_STORAGE", "local").strip().lower()
    if backend not in {"local", "supabase"}:
        raise RuntimeError("CAMPUS_RESOURCE_STORAGE doit valoir local ou supabase.")
    return backend


def _supabase_resource_storage_settings():
    base_url = os.environ.get("CAMPUS_SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.environ.get("CAMPUS_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.environ.get("CAMPUS_SUPABASE_BUCKET", "academic-resources").strip()
    parsed_url = urlsplit(base_url)
    if (
        parsed_url.scheme != "https"
        or not parsed_url.netloc
        or parsed_url.path not in {"", "/"}
        or parsed_url.query
        or parsed_url.fragment
        or not service_key
        or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,62}", bucket)
    ):
        raise RuntimeError("La configuration Supabase Storage est incomplète ou invalide.")
    return base_url, service_key, bucket


def validate_resource_storage_configuration():
    if _resource_storage_backend() != "supabase":
        return
    if not os.environ.get("DATABASE_URL", "").strip():
        raise RuntimeError("DATABASE_URL est obligatoire avec le stockage Supabase.")
    _supabase_resource_storage_settings()


def _validate_academic_resource_filename(filename):
    if not isinstance(filename, str) or not re.fullmatch(
        r"[0-9a-f]{32}\.(?:pdf|jpg|jpeg|png|webp)", filename
    ):
        raise RuntimeError("Référence du fichier pédagogique invalide.")
    return filename


def _supabase_resource_object_url(filename, method):
    _validate_academic_resource_filename(filename)
    base_url, service_key, bucket = _supabase_resource_storage_settings()
    object_path = "{}/{}".format(quote(bucket, safe=""), quote(filename, safe=""))
    access_path = "authenticated/" if method == "GET" else ""
    return (
        "{}/storage/v1/object/{}{}".format(base_url, access_path, object_path),
        service_key,
    )


def _supabase_resource_storage_request(method, filename, content=None, content_type=None):
    object_url, service_key = _supabase_resource_object_url(filename, method)
    headers = {
        "Authorization": "Bearer {}".format(service_key),
        "apikey": service_key,
    }
    if content_type:
        headers["Content-Type"] = content_type
    if method == "POST":
        headers["x-upsert"] = "false"
    request = Request(object_url, data=content, headers=headers, method=method)
    try:
        with urlopen(request, timeout=30) as response:
            response_content = response.read()
    except HTTPError as error:
        error.close()
        if method == "GET" and error.code == 404:
            raise FileNotFoundError("Fichier pédagogique introuvable dans Supabase Storage.") from error
        raise RuntimeError(
            "Supabase Storage a répondu avec le code HTTP {}.".format(error.code)
        ) from error
    except URLError as error:
        raise RuntimeError("Impossible de joindre Supabase Storage.") from error
    return response_content


def store_academic_resource_file(filename, content):
    _validate_academic_resource_filename(filename)
    if _resource_storage_backend() == "supabase":
        content_type = {
            ".pdf": "application/pdf",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
        }.get(Path(filename).suffix.lower())
        if not content_type:
            raise RuntimeError("Type de fichier pédagogique invalide.")
        _supabase_resource_storage_request(
            "POST", filename, content=content, content_type=content_type
        )
        return

    ACADEMIC_RESOURCE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    (ACADEMIC_RESOURCE_DIRECTORY / filename).write_bytes(content)


def read_academic_resource_file(filename):
    _validate_academic_resource_filename(filename)
    if _resource_storage_backend() == "supabase":
        return _supabase_resource_storage_request("GET", filename)
    file_path = ACADEMIC_RESOURCE_DIRECTORY / filename
    if file_path.is_symlink():
        raise RuntimeError("Référence du fichier pédagogique invalide.")
    return file_path.read_bytes()


def delete_academic_resource_file(filename):
    _validate_academic_resource_filename(filename)
    if _resource_storage_backend() == "supabase":
        _supabase_resource_storage_request("DELETE", filename)
        return
    file_path = ACADEMIC_RESOURCE_DIRECTORY / filename
    if file_path.is_symlink():
        raise RuntimeError("Référence du fichier pédagogique invalide.")
    file_path.unlink(missing_ok=True)


def _migrate_campus_messages_schema(connection):
    if connection.postgres:
        rows = connection.execute(
            """
            SELECT column_name, ordinal_position, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = current_schema()
                AND table_name = 'campus_messages'
            ORDER BY ordinal_position
            """
        ).fetchall()
        columns = {
            row["column_name"]: {
                "position": row["ordinal_position"],
                "nullable": row["is_nullable"] == "YES",
                "default": row["column_default"],
            }
            for row in rows
        }
    else:
        rows = connection.execute("PRAGMA table_info(campus_messages)").fetchall()
        columns = {
            row["name"]: {
                "position": position,
                "nullable": not row["notnull"],
                "default": row["dflt_value"],
            }
            for position, row in enumerate(rows)
        }

    sender_column = columns.get("sender")
    title_column = columns.get("title")
    if (
        sender_column
        and title_column
        and sender_column["position"] < title_column["position"]
        and sender_column["nullable"]
        and sender_column["default"] is None
    ):
        return

    existing_rows = connection.execute("SELECT * FROM campus_messages").fetchall()
    connection.execute("DROP INDEX IF EXISTS campus_messages_status_published_at")
    connection.execute("ALTER TABLE campus_messages RENAME TO campus_messages_legacy")
    if connection.postgres:
        connection.execute(
            """
            CREATE TABLE campus_messages_new (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                sender TEXT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('draft', 'published')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                published_at TIMESTAMPTZ,
                email_status TEXT NOT NULL CHECK (
                    email_status IN ('not_sent', 'pending', 'sent', 'partial', 'failed', 'needs_resend')
                ),
                email_sent_count INTEGER NOT NULL DEFAULT 0 CHECK (email_sent_count >= 0),
                email_recipient_count INTEGER NOT NULL DEFAULT 0 CHECK (email_recipient_count >= 0),
                email_last_error TEXT
            )
            """
        )
    else:
        connection.execute(
            """
            CREATE TABLE campus_messages_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('draft', 'published')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                published_at TEXT,
                email_status TEXT NOT NULL CHECK (
                    email_status IN ('not_sent', 'pending', 'sent', 'partial', 'failed', 'needs_resend')
                ),
                email_sent_count INTEGER NOT NULL DEFAULT 0,
                email_recipient_count INTEGER NOT NULL DEFAULT 0,
                email_last_error TEXT
            )
            """
        )

    legacy_columns = set(columns)
    for row in existing_rows:
        sender = row["sender"] if "sender" in legacy_columns else None
        if isinstance(sender, str):
            sender = sender.strip()
            if not sender or sender.casefold() == "administration":
                sender = None
            elif "<" not in sender or ">" not in sender:
                matching_admins = connection.execute(
                    """
                    SELECT email FROM admins
                    WHERE LOWER(full_name) = LOWER(?)
                    ORDER BY id
                    LIMIT 2
                    """,
                    (sender,),
                ).fetchall()
                if len(matching_admins) == 1:
                    sender = "{} <{}>".format(sender, matching_admins[0]["email"])
        connection.execute(
            """
            INSERT INTO campus_messages_new (
                id, sender, title, body, status, created_at, updated_at,
                published_at, email_status, email_sent_count,
                email_recipient_count, email_last_error
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["id"], sender, row["title"], row["body"], row["status"],
                row["created_at"], row["updated_at"], row["published_at"],
                row["email_status"], row["email_sent_count"],
                row["email_recipient_count"], row["email_last_error"],
            ),
        )

    connection.execute("DROP TABLE campus_messages_legacy")
    connection.execute("ALTER TABLE campus_messages_new RENAME TO campus_messages")
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS campus_messages_status_published_at
        ON campus_messages (status, published_at DESC)
        """
    )
    if connection.postgres:
        connection.execute(
            """
            SELECT setval(
                pg_get_serial_sequence('campus_messages', 'id'),
                COALESCE(MAX(id), 1),
                COUNT(*) > 0
            )
            FROM campus_messages
            """
        )


def initialize_database():
    with database() as connection:
        if connection.postgres:
            connection.execute("SELECT pg_advisory_xact_lock(72481901)")
            schema_path = ROOT / "database" / "schema.sql"
            schema = schema_path.read_text(encoding="utf-8")
            for statement in schema.split(";"):
                if statement.strip():
                    connection.execute(statement)
            _migrate_campus_messages_schema(connection)
            seed_science_events(connection)
            seed_study_cycles(connection)
            seed_campus_infrastructure_points(connection)
            seed_clubs(connection)
            return
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('pending', 'approved')),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS science_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_key TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                organizer_name TEXT NOT NULL DEFAULT '',
                organizer_email TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'scheduled'
                    CHECK (status IN ('scheduled', 'cancelled')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS study_cycles (
                cycle_code TEXT PRIMARY KEY,
                program_name TEXT NOT NULL,
                cycle_label TEXT NOT NULL,
                display_order INTEGER NOT NULL UNIQUE,
                course_schedule_url TEXT,
                exam_schedule_url TEXT,
                course_schedule_pdf_file TEXT,
                exam_schedule_pdf_file TEXT
            );
            CREATE TABLE IF NOT EXISTS cycle_schedule_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cycle_code TEXT NOT NULL REFERENCES study_cycles(cycle_code) ON DELETE CASCADE,
                schedule_kind TEXT NOT NULL CHECK (schedule_kind IN ('courses', 'exams')),
                weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
                course_name TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                room TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (end_time > start_time)
            );
            CREATE INDEX IF NOT EXISTS cycle_schedule_entries_cycle_kind_day
                ON cycle_schedule_entries(cycle_code, schedule_kind, weekday, start_time);
            CREATE TABLE IF NOT EXISTS academic_courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cycle_code TEXT NOT NULL REFERENCES study_cycles(cycle_code) ON DELETE CASCADE,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (cycle_code, title)
            );
            CREATE INDEX IF NOT EXISTS academic_courses_cycle
                ON academic_courses(cycle_code, title);
            CREATE TABLE IF NOT EXISTS academic_resources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL REFERENCES academic_courses(id) ON DELETE CASCADE,
                account_id INTEGER REFERENCES accounts(id) ON DELETE CASCADE,
                uploaded_by_admin_id INTEGER REFERENCES admins(id) ON DELETE SET NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                resource_kind TEXT NOT NULL CHECK (resource_kind IN ('pdf', 'image')),
                resource_category TEXT NOT NULL DEFAULT 'course'
                    CHECK (resource_category IN ('course', 'summary', 'subject')),
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL UNIQUE,
                file_size INTEGER NOT NULL CHECK (file_size > 0),
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TEXT,
                reviewed_by INTEGER REFERENCES admins(id) ON DELETE SET NULL
            );
            CREATE INDEX IF NOT EXISTS academic_resources_course_status
                ON academic_resources(course_id, status, created_at DESC);
            CREATE INDEX IF NOT EXISTS academic_resources_account
                ON academic_resources(account_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS campus_infrastructure_points (
                id TEXT PRIMARY KEY,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                place_type TEXT NOT NULL CHECK (
                    place_type IN ('room', 'practical_room', 'toilet', 'administrative_office')
                ),
                purpose TEXT,
                building TEXT NOT NULL,
                floor TEXT NOT NULL,
                easting REAL NOT NULL CHECK (easting BETWEEN 100000 AND 900000),
                northing REAL NOT NULL CHECK (northing BETWEEN 0 AND 10000000),
                aliases TEXT NOT NULL,
                annotation TEXT,
                UNIQUE (building, floor, code)
            );
            CREATE INDEX IF NOT EXISTS campus_infrastructure_points_building_floor
                ON campus_infrastructure_points(building, floor);
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('pending', 'active', 'suspended')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE UNIQUE INDEX IF NOT EXISTS accounts_email_lower
                ON accounts (LOWER(email));
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room TEXT NOT NULL,
                problem_type TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS admin_request_decisions (
                admin_id INTEGER PRIMARY KEY REFERENCES admins(id) ON DELETE CASCADE,
                decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS room_reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                room TEXT NOT NULL,
                reservation_date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                admin_id INTEGER NOT NULL REFERENCES admins(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS account_sessions (
                token_hash TEXT PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS day_planner_classes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                cycle_code TEXT NOT NULL REFERENCES study_cycles(cycle_code) ON DELETE CASCADE,
                weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
                course_name TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                room TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (end_time > start_time)
            );
            CREATE INDEX IF NOT EXISTS day_planner_classes_account_cycle_day
                ON day_planner_classes(account_id, cycle_code, weekday, start_time);
            CREATE TABLE IF NOT EXISTS day_planner_activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                cycle_code TEXT NOT NULL REFERENCES study_cycles(cycle_code) ON DELETE CASCADE,
                activity_type TEXT NOT NULL CHECK (activity_type IN ('club', 'event')),
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                activity_date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                location TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (end_time > start_time)
            );
            CREATE INDEX IF NOT EXISTS day_planner_activities_account_cycle_date
                ON day_planner_activities(account_id, cycle_code, activity_date, start_time);
            CREATE TABLE IF NOT EXISTS campus_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('draft', 'published')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                published_at TEXT,
                email_status TEXT NOT NULL CHECK (
                    email_status IN ('not_sent', 'pending', 'sent', 'partial', 'failed', 'needs_resend')
                ),
                email_sent_count INTEGER NOT NULL DEFAULT 0,
                email_recipient_count INTEGER NOT NULL DEFAULT 0,
                email_last_error TEXT
            );
            CREATE INDEX IF NOT EXISTS campus_messages_status_published_at
                ON campus_messages(status, published_at DESC);
            CREATE TABLE IF NOT EXISTS clubs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Autres',
                description TEXT NOT NULL,
                meeting_location TEXT NOT NULL,
                meeting_schedule TEXT NOT NULL,
                contact_name TEXT NOT NULL DEFAULT '',
                contact_email TEXT NOT NULL DEFAULT '',
                course_keywords TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active','inactive')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS study_partner_profiles (
                account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
                course_title TEXT NOT NULL DEFAULT '',
                mastery_score INTEGER NOT NULL DEFAULT 0 CHECK (mastery_score BETWEEN 0 AND 100),
                weak_points TEXT NOT NULL DEFAULT '[]',
                offers_help INTEGER NOT NULL DEFAULT 0 CHECK (offers_help IN (0,1)),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS study_partner_profiles_course_help
                ON study_partner_profiles(course_title, offers_help, mastery_score DESC);
            CREATE TABLE IF NOT EXISTS study_partner_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requester_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                target_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                course_title TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('pending','accepted','rejected')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(requester_id, target_id, course_title)
            );
            CREATE INDEX IF NOT EXISTS study_partner_requests_target_status
                ON study_partner_requests(target_id, status, created_at DESC);
            CREATE TABLE IF NOT EXISTS study_partner_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL REFERENCES study_partner_requests(id) ON DELETE CASCADE,
                sender_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS study_partner_messages_request
                ON study_partner_messages(request_id, created_at);
            CREATE TABLE IF NOT EXISTS study_partner_meetings (
                request_id INTEGER PRIMARY KEY REFERENCES study_partner_requests(id) ON DELETE CASCADE,
                requester_latitude REAL,
                requester_longitude REAL,
                requester_shared_at TEXT,
                target_latitude REAL,
                target_longitude REAL,
                target_shared_at TEXT,
                meeting_date TEXT,
                start_time TEXT,
                end_time TEXT,
                room_need TEXT NOT NULL DEFAULT 'all',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS reports_created_at ON reports(created_at DESC);
            CREATE INDEX IF NOT EXISTS room_reservations_account_id
                ON room_reservations(account_id);
            CREATE INDEX IF NOT EXISTS room_reservations_created_at
                ON room_reservations(created_at DESC);
            CREATE INDEX IF NOT EXISTS science_events_start_at
                ON science_events(start_at);
            CREATE INDEX IF NOT EXISTS admins_status_created_at ON admins(status, created_at);
            CREATE INDEX IF NOT EXISTS account_sessions_account_id ON account_sessions(account_id);
            """
        )
        _migrate_campus_messages_schema(connection)
        science_event_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(science_events)")
        }
        for column_name in ("organizer_name", "organizer_email"):
            if column_name not in science_event_columns:
                connection.execute(
                    "ALTER TABLE science_events ADD COLUMN {} TEXT NOT NULL DEFAULT ''".format(
                        column_name
                    )
                )
        study_cycle_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(study_cycles)")
        }
        for column_name, column_type in (
            ("course_schedule_pdf_file", "TEXT"),
            ("exam_schedule_pdf_file", "TEXT"),
        ):
            if column_name not in study_cycle_columns:
                connection.execute(
                    "ALTER TABLE study_cycles ADD COLUMN {} {}".format(
                        column_name, column_type
                    )
                )
        migrate_academic_resources_schema(connection)
        club_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(clubs)").fetchall()
        }
        if "category" not in club_columns:
            connection.execute(
                "ALTER TABLE clubs ADD COLUMN category TEXT NOT NULL DEFAULT 'Autres'"
            )
        if "course_keywords" not in club_columns:
            connection.execute(
                "ALTER TABLE clubs ADD COLUMN course_keywords TEXT NOT NULL DEFAULT '[]'"
            )
        seed_science_events(connection)
        seed_study_cycles(connection)
        seed_campus_infrastructure_points(connection)
        seed_clubs(connection)


def seed_clubs(connection):
    now = datetime.now(timezone.utc)
    for club in CLUBS:
        connection.execute(
            """
            INSERT INTO clubs (
                slug, name, category, description, meeting_location, meeting_schedule,
                contact_name, contact_email, course_keywords, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            ON CONFLICT (slug) DO NOTHING
            """,
            (
                club[0],
                club[1],
                club[2],
                club[3],
                club[4],
                club[5],
                club[6],
                club[7],
                json.dumps(club[8], ensure_ascii=False),
                now,
                now,
            ),
        )
        connection.execute(
            """
            UPDATE clubs
            SET category = ?, name = ?, description = ?, meeting_location = ?,
                meeting_schedule = ?, contact_name = ?, contact_email = ?,
                course_keywords = ?, updated_at = ?
            WHERE slug = ?
            """,
            (
                club[2],
                club[1],
                club[3],
                club[4],
                club[5],
                club[6],
                club[7],
                json.dumps(club[8], ensure_ascii=False),
                now,
                club[0],
            ),
        )


def seed_science_events(connection):
    now = datetime.now(timezone.utc)
    for event in SCIENCE_EVENTS:
        connection.execute(
            """
            INSERT INTO science_events (
                event_key, title, description, category, location,
                start_at, end_at, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'scheduled', ?, ?)
            ON CONFLICT DO NOTHING
            """,
            (*event, now, now),
        )


def seed_study_cycles(connection):
    for display_order, cycle in enumerate(STUDY_CYCLES, start=1):
        connection.execute(
            """
            INSERT INTO study_cycles (
                cycle_code, program_name, cycle_label, display_order
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT DO NOTHING
            """,
            (*cycle, display_order),
        )


def seed_campus_infrastructure_points(connection):
    for place in load_campus_infrastructure_seed_records():
        aliases = json.dumps(place["aliases"], ensure_ascii=False)
        if connection.postgres:
            connection.execute(
                """
                INSERT INTO campus_infrastructure_points (
                    id, code, name, place_type, purpose, building, floor,
                    easting, northing, geom, aliases, annotation
                )

                VALUES (
                    ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ST_SetSRID(ST_MakePoint(?, ?), 32630), ?::jsonb, ?
                )
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    place["id"],
                    place["code"],
                    place["name"],
                    place["place_type"],
                    place["purpose"],
                    place["building"],
                    place["floor"],
                    place["easting"],
                    place["northing"],
                    place["easting"],
                    place["northing"],
                    aliases,
                    place["annotation"],
                ),
            )
        else:
            connection.execute(
                """
                INSERT INTO campus_infrastructure_points (
                    id, code, name, place_type, purpose, building, floor,
                    easting, northing, aliases, annotation
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    place["id"],
                    place["code"],
                    place["name"],
                    place["place_type"],
                    place["purpose"],
                    place["building"],
                    place["floor"],
                    place["easting"],
                    place["northing"],
                    aliases,
                    place["annotation"],
                ),
            )


def migrate_academic_resources_schema(connection):
    columns = {
        row["name"]: row
        for row in connection.execute("PRAGMA table_info(academic_resources)")
    }
    if not columns:
        return
    if (
        "uploaded_by_admin_id" in columns
        and "resource_category" in columns
        and not columns["account_id"]["notnull"]
    ):
        return

    connection.execute("DROP INDEX IF EXISTS academic_resources_course_status")
    connection.execute("DROP INDEX IF EXISTS academic_resources_account")
    connection.execute(
        """
        CREATE TABLE academic_resources_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL REFERENCES academic_courses(id) ON DELETE CASCADE,
            account_id INTEGER REFERENCES accounts(id) ON DELETE CASCADE,
            uploaded_by_admin_id INTEGER REFERENCES admins(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            resource_kind TEXT NOT NULL CHECK (resource_kind IN ('pdf', 'image')),
            resource_category TEXT NOT NULL DEFAULT 'course'
                CHECK (resource_category IN ('course', 'summary', 'subject')),
            original_filename TEXT NOT NULL,
            stored_filename TEXT NOT NULL UNIQUE,
            file_size INTEGER NOT NULL CHECK (file_size > 0),
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'approved', 'rejected')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT,
            reviewed_by INTEGER REFERENCES admins(id) ON DELETE SET NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO academic_resources_new (
            id, course_id, account_id, uploaded_by_admin_id, title, description,
            resource_kind, resource_category, original_filename, stored_filename,
            file_size, status,
            created_at, reviewed_at, reviewed_by
        )
        SELECT id, course_id, account_id, NULL, title, description,
            resource_kind, 'course', original_filename, stored_filename, file_size, status,
            created_at, reviewed_at, reviewed_by
        FROM academic_resources
        """
    )
    connection.execute("DROP TABLE academic_resources")
    connection.execute("ALTER TABLE academic_resources_new RENAME TO academic_resources")
    connection.execute(
        """
        CREATE INDEX academic_resources_course_status
        ON academic_resources(course_id, status, created_at DESC)
        """
    )
    connection.execute(
        """
        CREATE INDEX academic_resources_account
        ON academic_resources(account_id, created_at DESC)
        """
    )


def json_default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError("{} is not JSON serializable".format(type(value).__name__))


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )
    return salt.hex() + "$" + digest.hex()


def verify_password(password, encoded):
    try:
        salt_hex, digest_hex = encoded.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )
    return hmac.compare_digest(actual, expected)


def normalize_email(value):
    return value.strip().lower()


def is_planner_time(value):
    return isinstance(value, str) and re.fullmatch(
        r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value
    ) is not None


def valid_email(value):
    return len(value) <= 254 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value) is not None


def _send_notification_email(recipients, recipient_header, subject, body):
    host = os.environ.get("CAMPUS_SMTP_HOST", "").strip()
    sender = os.environ.get("CAMPUS_SMTP_FROM", "").strip()
    username = os.environ.get("CAMPUS_SMTP_USERNAME", "").strip()
    password = os.environ.get("CAMPUS_SMTP_PASSWORD", "")
    use_ssl = os.environ.get("CAMPUS_SMTP_USE_SSL", "0") == "1"
    use_tls = os.environ.get(
        "CAMPUS_SMTP_USE_TLS", "0" if use_ssl else "1"
    ) == "1"
    if not host or not sender:
        raise RuntimeError("Configuration SMTP incomplète.")
    if use_ssl and use_tls:
        raise RuntimeError("SMTP SSL et STARTTLS ne peuvent pas être activés ensemble.")
    if bool(username) != bool(password):
        raise RuntimeError("Identifiants SMTP incomplets.")
    try:
        port = int(os.environ.get("CAMPUS_SMTP_PORT", "465" if use_ssl else "587"))
        timeout = int(os.environ.get("CAMPUS_SMTP_TIMEOUT", "10"))
    except ValueError as exc:
        raise RuntimeError("Configuration SMTP invalide.") from exc
    if port < 1 or port > 65535 or timeout < 1:
        raise RuntimeError("Configuration SMTP invalide.")

    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient_header
    message["Subject"] = subject
    message.set_content(body)

    try:
        smtp_class = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP
        with smtp_class(host, port, timeout=timeout) as smtp:
            if use_tls:
                smtp.starttls()
            if username:
                smtp.login(username, password)
            if recipient_header == "undisclosed-recipients:;":
                refused = smtp.send_message(message, to_addrs=recipients)
            else:
                refused = smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise RuntimeError("Envoi de l’e-mail impossible.") from exc
    return refused


def send_notification_email(to_email, subject, body):
    _send_notification_email([to_email], to_email, subject, body)


def send_notification_emails(to_emails, subject, body):
    recipients = list(to_emails)
    if not recipients:
        return {}
    return _send_notification_email(
        recipients, "undisclosed-recipients:;", subject, body
    )


def normalize_schedule_time(value):
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"([01][0-9]|2[0-3])\s*h(?:\s*([0-5][0-9]))?", value.strip())
    if match:
        return "{}:{}".format(match.group(1), match.group(2) or "00")
    return value.strip() if is_planner_time(value.strip()) else None


class AIProviderHTTPError(RuntimeError):
    def __init__(self, status_code, message):
        self.status_code = status_code
        super().__init__(message)


def _raise_ai_provider_http_error(error):
    try:
        body = error.read(4096).decode("utf-8", errors="replace")
    except OSError:
        body = ""
    finally:
        error.close()
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        payload = {}
    error_detail = payload.get("error", {}) if isinstance(payload, dict) else {}
    if isinstance(error_detail, dict):
        message = error_detail.get("message", "")
    elif isinstance(error_detail, str):
        message = error_detail
    else:
        message = ""
    if not isinstance(message, str) or not message.strip():
        message = str(error.reason)
    message = " ".join(message.split())
    if GEMINI_API_KEY:
        message = message.replace(GEMINI_API_KEY, "[redacted]")
    raise AIProviderHTTPError(
        error.code,
        "{} returned HTTP {}: {}".format(AI_PROVIDER, error.code, message[:300]),
    ) from error


def request_ai_json(prompt, images):
    if AI_PROVIDER == "gemini":
        if not GEMINI_API_KEY:
            raise RuntimeError("Clé Gemini non configurée.")
        parts = [{"text": prompt}]
        for image in images[:3]:
            parts.append(
                {"inline_data": {"mime_type": "image/png", "data": image}}
            )
        request_body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }
        request = Request(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + GEMINI_MODEL
            + ":generateContent",
            data=json.dumps(request_body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": GEMINI_API_KEY,
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=120) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            _raise_ai_provider_http_error(error)
        content = result.get("candidates", [{}])[0].get("content", {}).get(
            "parts", [{}]
        )[0].get("text", "")
    elif AI_PROVIDER == "ollama":
        request_body = {
            "model": OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt, "images": images}],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
        }
        request = Request(
            OLLAMA_URL.rstrip("/") + "/api/chat",
            data=json.dumps(request_body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=600) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            _raise_ai_provider_http_error(error)
        content = result.get("message", {}).get("content", "")
    else:
        raise RuntimeError("CAMPUS_AI_PROVIDER doit valoir gemini ou ollama.")

    try:
        return json.loads(content)
    except (TypeError, json.JSONDecodeError):
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            raise RuntimeError("L’IA n’a pas produit une réponse JSON exploitable.")
        return json.loads(match.group(0))


def academic_resource_kind(filename, content):
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" and content.startswith(b"%PDF-"):
        return "pdf"
    if suffix in {".jpg", ".jpeg"} and content.startswith(b"\xff\xd8\xff"):
        return "image"
    if suffix == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"
    if suffix == ".webp" and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image"
    return None


class RateLimiter:
    def __init__(self):
        self._events = {}
        self._lock = threading.Lock()

    def allowed(self, key, limit, window_seconds):
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            recent = [item for item in self._events.get(key, []) if item > cutoff]
            if len(recent) >= limit:
                self._events[key] = recent
                return False
            recent.append(now)
            self._events[key] = recent
            return True


RATE_LIMITER = RateLimiter()
_VERCEL_DATABASE_INITIALIZED = False
_VERCEL_DATABASE_LOCK = threading.Lock()


def _initialize_vercel_database():
    global _VERCEL_DATABASE_INITIALIZED
    if _VERCEL_DATABASE_INITIALIZED:
        return
    with _VERCEL_DATABASE_LOCK:
        if _VERCEL_DATABASE_INITIALIZED:
            return
        if os.environ.get("VERCEL") and _resource_storage_backend() != "supabase":
            raise RuntimeError(
                "Vercel requires CAMPUS_RESOURCE_STORAGE=supabase for persistent uploads."
            )
        validate_resource_storage_configuration()
        initialize_database()
        _VERCEL_DATABASE_INITIALIZED = True


class CampusHandler(BaseHTTPRequestHandler):
    server_version = "CampusFlow/1.0"

    def _secure_cookie_enabled(self):
        return (
            bool(getattr(getattr(self, "server", None), "secure_cookie", False))
            or os.environ.get("CAMPUS_COOKIE_SECURE") == "1"
            or bool(os.environ.get("VERCEL"))
        )

    def _security_headers(self):
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://server.arcgisonline.com; "
            "connect-src 'self' https://geocode.arcgis.com https://routing.openstreetmap.de; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")

    def _send_json(self, status, payload, extra_headers=None):
        body = json.dumps(payload, ensure_ascii=False, default=json_default).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status, message):
        self._send_json(status, {"error": message})

    def _read_json(self, max_bytes=MAX_BODY_BYTES):
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("Le contenu doit être envoyé au format JSON.")
        raw_length = self.headers.get("Content-Length", "")
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ValueError("Taille de requête invalide.") from exc
        if length < 1 or length > max_bytes:
            raise ValueError("La requête est vide ou trop volumineuse.")
        try:
            body = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Le JSON envoyé est invalide.") from exc
        if not isinstance(body, dict):
            raise ValueError("Le corps JSON doit être un objet.")
        return body

    def _read_multipart(self):
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type.lower():
            raise ValueError("Le fichier doit être envoyé avec multipart/form-data.")
        raw_length = self.headers.get("Content-Length", "")
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ValueError("Taille du fichier invalide.") from exc
        if length < 1 or length > MAX_UPLOAD_BYTES:
            raise ValueError("Le fichier doit peser entre 1 octet et 10 Mo.")
        raw_message = (
            "Content-Type: {}\r\nMIME-Version: 1.0\r\n\r\n".format(content_type).encode(
                "ascii", errors="strict"
            )
            + self.rfile.read(length)
        )
        message = BytesParser(policy=policy.default).parsebytes(raw_message)
        fields = {}
        file_name = None
        file_content = None
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if not name:
                continue
            if part.get_filename():
                file_name = part.get_filename()
                file_content = part.get_payload(decode=True)
            else:
                value = part.get_payload(decode=True)
                fields[name] = value.decode("utf-8") if value else ""
        if not file_name or file_content is None:
            raise ValueError("Aucun fichier n’a été envoyé.")
        return fields, file_name, file_content

    def _origin_is_valid(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if not origin or not host:
            return False
        expected_scheme = "https" if self._secure_cookie_enabled() else "http"
        parsed_origin = urlsplit(origin)
        parsed_host = urlsplit("//" + host)
        allowed_hosts = {"localhost", "127.0.0.1", "::1"}
        server_address = getattr(getattr(self, "server", None), "server_address", ())
        if isinstance(server_address, tuple) and server_address:
            allowed_hosts.add(str(server_address[0]).lower())
        allowed_hosts.update(
            entry.strip().lower()
            for entry in os.environ.get("CAMPUS_ALLOWED_HOSTS", "").split(",")
            if entry.strip()
        )
        for variable in (
            "VERCEL_URL",
            "VERCEL_BRANCH_URL",
            "VERCEL_PROJECT_PRODUCTION_URL",
        ):
            vercel_host = os.environ.get(variable, "").strip()
            if vercel_host:
                parsed_vercel_host = urlsplit(
                    vercel_host if "://" in vercel_host else "//" + vercel_host
                )
                if parsed_vercel_host.hostname:
                    allowed_hosts.add(parsed_vercel_host.hostname.lower())
        return (
            parsed_origin.scheme == expected_scheme
            and parsed_origin.netloc.lower() == host.lower()
            and parsed_origin.hostname is not None
            and parsed_origin.hostname.lower() in allowed_hosts
        )

    def _require_same_origin(self):
        if not self._origin_is_valid():
            self._send_error_json(403, "Origine de la requête refusée.")
            return False
        return True

    def _rate_allowed(self, action, limit, window_seconds):
        ip = self.client_address[0]
        if RATE_LIMITER.allowed((action, ip), limit, window_seconds):
            return True
        self._send_error_json(429, "Trop de tentatives. Réessayez plus tard.")
        return False

    def _session_token(self, cookie_name="campus_admin_session"):
        raw_cookie = self.headers.get("Cookie", "")
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(raw_cookie)
        except http.cookies.CookieError:
            return None
        morsel = cookie.get(cookie_name)
        return morsel.value if morsel else None

    def _current_account(self):
        token = self._session_token("campus_account_session")
        if not token:
            return None
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        now = int(time.time())
        with database() as connection:
            row = connection.execute(
                """
                SELECT accounts.id, accounts.full_name, accounts.email
                FROM account_sessions
                JOIN accounts ON accounts.id = account_sessions.account_id
                WHERE account_sessions.token_hash = ?
                    AND account_sessions.expires_at > ?
                    AND accounts.status = 'active'
                """,
                (token_hash, now),
            ).fetchone()
        return dict(row) if row else None

    def _current_admin(self):
        token = self._session_token()
        if not token:
            return None
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        now = int(time.time())
        with database() as connection:
            row = connection.execute(
                """
                SELECT admins.id, admins.full_name, admins.email
                FROM sessions
                JOIN admins ON admins.id = sessions.admin_id
                WHERE sessions.token_hash = ? AND sessions.expires_at > ?
                    AND admins.status = 'approved'
                """,
                (token_hash, now),
            ).fetchone()
        return dict(row) if row else None

    def _require_admin(self):
        admin = self._current_admin()
        if admin:
            return admin
        self._send_error_json(401, "Connexion administrateur requise.")
        return None

    def _cookie(self, token, max_age, cookie_name="campus_admin_session"):
        secure = "; Secure" if self._secure_cookie_enabled() else ""
        return (
            cookie_name
            + "="
            + token
            + "; Path=/; HttpOnly; SameSite=Strict; Max-Age="
            + str(max_age)
            + secure
        )

    def _serve_static(self, path):
        entry = STATIC_FILES.get(path)
        if not entry:
            self._send_error_json(404, "Ressource introuvable.")
            return
        file_path, content_type = entry
        try:
            content = file_path.read_bytes()
        except OSError:
            self._send_error_json(404, "Ressource introuvable.")
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self._security_headers()
        self.end_headers()
        self.wfile.write(content)

    def _serve_ensgts_image(self, image_path):
        if (
            ENSGTS_IMAGE_DIRECTORY.is_symlink()
            or image_path.is_symlink()
            or image_path.parent != ENSGTS_IMAGE_DIRECTORY
        ):
            self._send_error_json(400, "Image sélectionnée invalide.")
            return
        try:
            content_type = ensgts_image_content_type(image_path)
            if not content_type:
                self._send_error_json(404, "Image introuvable dans le dossier ENSGTS.")
                return
            content = image_path.read_bytes()
        except FileNotFoundError:
            self._send_error_json(404, "Image introuvable dans le dossier ENSGTS.")
            return
        except OSError as error:
            self.log_error("Unable to read ENSGTS image %s: %s", image_path.name, error)
            self._send_error_json(500, "Impossible de lire l’image sélectionnée.")
            return

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(content)

    def _send_schedule_pdf(self, pdf_path):
        try:
            if not is_schedule_pdf(pdf_path):
                self._send_error_json(404, "PDF d’emploi du temps introuvable.")
                return
            content_length = pdf_path.stat().st_size
            pdf_file = pdf_path.open("rb")
        except OSError as error:
            self.log_error("Unable to read schedule PDF %s: %s", pdf_path, error)
            self._send_error_json(500, "Impossible de lire le PDF de l’emploi du temps.")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(content_length))
        self.send_header("Content-Disposition", 'inline; filename="emploi-du-temps.pdf"')
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        with pdf_file:
            while True:
                chunk = pdf_file.read(64 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in STATIC_FILES:
            self._serve_static(path)
            return
        if path == "/api/campus/indoor-routes":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            try:
                routes = load_indoor_route_geometries()
            except (OSError, ezdxf.DXFError, ValueError) as error:
                self.log_error("Unable to load indoor route geometry: %s", error)
                self._send_error_json(
                    500,
                    "Le réseau de circulation du campus est indisponible.",
                )
                return
            self._send_json(
                200,
                {"routes": routes},
            )
            return
        if path == "/api/clubs":
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, slug, name, category, description, meeting_location,
                           meeting_schedule, contact_name, contact_email, course_keywords
                    FROM clubs
                    WHERE status = 'active'
                    ORDER BY name ASC
                    """
                ).fetchall()
            clubs = []
            for row in rows:
                club = dict(row)
                club.pop("course_keywords", None)
                clubs.append(club)
            self._send_json(200, {"clubs": clubs})
            return
        if path == "/api/admin/clubs":
            if not self._require_admin():
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, slug, name, category, description, meeting_location,
                           meeting_schedule, contact_name, contact_email, course_keywords
                    FROM clubs
                    WHERE status = 'active'
                    ORDER BY name ASC
                    """
                ).fetchall()
            clubs = []
            for row in rows:
                club = dict(row)
                if isinstance(club["course_keywords"], str):
                    try:
                        club["course_keywords"] = json.loads(club["course_keywords"])
                    except json.JSONDecodeError:
                        club["course_keywords"] = []
                clubs.append(club)
            self._send_json(200, {"clubs": clubs})
            return
        if path == "/api/clubs/suggestions":
            account = self._current_account()
            if not account:
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            course_title = query.get("courseTitle", [""])[0].strip()
            weak_points = query.get("weakPoints", [""])[0]
            searchable = (course_title + " " + weak_points).lower()
            searchable = "".join(
                character
                for character in __import__("unicodedata").normalize("NFD", searchable)
                if __import__("unicodedata").category(character) != "Mn"
            )
            if not searchable:
                self._send_error_json(400, "Cours ou points faibles requis.")
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, slug, name, category, description, meeting_location,
                           meeting_schedule, contact_name, contact_email, course_keywords
                    FROM clubs
                    WHERE status = 'active'
                    ORDER BY name ASC
                    """
                ).fetchall()
            suggestions = []
            for row in rows:
                raw_keywords = row["course_keywords"]
                if isinstance(raw_keywords, str):
                    try:
                        keywords = json.loads(raw_keywords)
                    except json.JSONDecodeError:
                        keywords = []
                else:
                    keywords = raw_keywords or []
                score = sum(
                    1
                    for keyword in keywords
                    if isinstance(keyword, str)
                    and "".join(
                        character
                        for character in __import__("unicodedata").normalize("NFD", keyword.lower())
                        if __import__("unicodedata").category(character) != "Mn"
                    ) in searchable
                )
                if score:
                    club = dict(row)
                    club.pop("course_keywords", None)
                    club["matchScore"] = score
                    suggestions.append(club)
            suggestions.sort(key=lambda club: (-club["matchScore"], club["name"]))
            self._send_json(200, {"clubs": suggestions[:6]})
            return
        partner_message_match = re.fullmatch(
            r"/api/study-partners/conversations/([1-9][0-9]*)/messages", path
        )
        partner_meeting_match = re.fullmatch(
            r"/api/study-partners/conversations/([1-9][0-9]*)/meeting", path
        )
        if path == "/api/study-partners/search":
            self._search_study_partners()
            return
        if path == "/api/study-partners/conversations":
            self._list_study_partner_conversations()
            return
        if partner_message_match:
            self._list_study_partner_messages(int(partner_message_match.group(1)))
            return
        if partner_meeting_match:
            self._get_study_meeting_plan(int(partner_meeting_match.group(1)))
            return
        if path == "/api/ensgts-images":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            try:
                images = list_ensgts_images()
            except OSError as error:
                self.log_error("Unable to list ENSGTS images: %s", error)
                self._send_error_json(500, "Impossible de charger les images du dossier ENSGTS.")
                return
            self._send_json(200, {"images": images})
            return
        if path == "/api/ensgts-image":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            filenames = query.get("filename", [])
            if (
                len(filenames) != 1
                or not filenames[0]
                or "\x00" in filenames[0]
                or Path(filenames[0]).name != filenames[0]
                or "/" in filenames[0]
                or "\\" in filenames[0]
                or Path(filenames[0]).suffix.lower() not in ENSGTS_IMAGE_CONTENT_TYPES
            ):
                self._send_error_json(400, "Image sélectionnée invalide.")
                return
            self._serve_ensgts_image(ENSGTS_IMAGE_DIRECTORY / filenames[0])
            return
        if path == "/api/campus/survey-points":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            try:
                self._send_json(
                    200,
                    {
                        "points": load_survey_points(),
                        "infrastructures": load_campus_infrastructures(),
                    },
                )
            except (OSError, ET.ParseError, ValueError) as error:
                self.log_error("Unable to load survey points: %s", error)
                self._send_error_json(500, "Impossible de charger les points topographiques.")
            return
        if path == "/api/messages":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, sender, title, body, published_at
                    FROM campus_messages
                    WHERE status = 'published'
                    ORDER BY published_at DESC, id DESC
                    LIMIT 300
                    """
                ).fetchall()
            self._send_json(200, {"messages": [dict(row) for row in rows]})
            return
        if path == "/api/admin/messages":
            if not self._require_admin():
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, sender, title, body, status, created_at, updated_at,
                        published_at, email_status, email_sent_count,
                        email_recipient_count, email_last_error
                    FROM campus_messages
                    ORDER BY updated_at DESC, id DESC
                    LIMIT 300
                    """
                ).fetchall()
            self._send_json(200, {"messages": [dict(row) for row in rows]})
            return
        if path == "/api/account/me":
            account = self._current_account()
            if not account:
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            self._send_json(200, {"account": account})
            return
        pdf_match = re.fullmatch(
            r"/api/study-cycles/([a-z0-9-]+)/pdfs/(courses|exams)", path
        )
        if pdf_match:
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            cycle_code, schedule_kind = pdf_match.groups()
            pdf_column = (
                "course_schedule_pdf_file"
                if schedule_kind == "courses"
                else "exam_schedule_pdf_file"
            )
            with database() as connection:
                row = connection.execute(
                    "SELECT {} AS pdf_file FROM study_cycles WHERE cycle_code = ?".format(
                        pdf_column
                    ),
                    (cycle_code,),
                ).fetchone()
            if not row or not row["pdf_file"]:
                self._send_error_json(404, "PDF d’emploi du temps introuvable.")
                return
            pdf_file = row["pdf_file"]
            if (
                not isinstance(pdf_file, str)
                or "\x00" in pdf_file
                or Path(pdf_file).name != pdf_file
                or "/" in pdf_file
                or "\\" in pdf_file
            ):
                self.log_error("Invalid stored schedule PDF reference for %s.", cycle_code)
                self._send_error_json(500, "Référence du PDF invalide.")
                return
            self._send_schedule_pdf(
                SCHEDULE_PDF_DIRECTORIES[schedule_kind] / pdf_file
            )
            return
        pdf_list_match = re.fullmatch(
            r"/api/admin/schedule-pdfs/(courses|exams)", path
        )
        if pdf_list_match:
            if not self._require_admin():
                return
            schedule_kind = pdf_list_match.group(1)
            pdf_directory = SCHEDULE_PDF_DIRECTORIES[schedule_kind]
            try:
                pdfs = []
                if pdf_directory.is_dir():
                    for pdf_path in sorted(
                        pdf_directory.iterdir(), key=lambda entry: entry.name.casefold()
                    ):
                        if pdf_path.suffix.lower() == ".pdf" and is_schedule_pdf(pdf_path):
                            pdfs.append({"filename": pdf_path.name})
            except OSError as error:
                self.log_error(
                    "Unable to list schedule PDFs in %s: %s",
                    pdf_directory,
                    error,
                )
                self._send_error_json(500, "Impossible de charger les PDF du dossier.")
                return
            self._send_json(200, {"pdfs": pdfs})
            return
        if path == "/api/admin/schedule-pdfs/preview":
            if not self._require_admin():
                return
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            schedule_kind = query.get("kind", [])
            filenames = query.get("filename", [])
            if (
                len(schedule_kind) != 1
                or schedule_kind[0] not in SCHEDULE_PDF_DIRECTORIES
                or len(filenames) != 1
                or not filenames[0]
                or "\x00" in filenames[0]
                or Path(filenames[0]).name != filenames[0]
                or "/" in filenames[0]
                or "\\" in filenames[0]
                or Path(filenames[0]).suffix.lower() != ".pdf"
            ):
                self._send_error_json(400, "PDF sélectionné invalide.")
                return
            pdf_directory = SCHEDULE_PDF_DIRECTORIES[schedule_kind[0]]
            pdf_path = pdf_directory / filenames[0]
            try:
                if (
                    pdf_path.is_symlink()
                    or pdf_path.resolve().parent != pdf_directory.resolve()
                ):
                    self._send_error_json(400, "PDF sélectionné invalide.")
                    return
            except OSError as error:
                self.log_error("Unable to resolve schedule PDF %s: %s", pdf_path, error)
                self._send_error_json(404, "PDF d’emploi du temps introuvable.")
                return
            self._send_schedule_pdf(pdf_path)
            return
        if path == "/api/study-cycles":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT cycle_code, program_name, cycle_label, display_order,
                        course_schedule_url, exam_schedule_url,
                        course_schedule_pdf_file IS NOT NULL
                            AS course_schedule_pdf_available,
                        exam_schedule_pdf_file IS NOT NULL
                            AS exam_schedule_pdf_available
                    FROM study_cycles
                    ORDER BY display_order ASC
                    """
                ).fetchall()
            cycles = []
            for row in rows:
                cycle = dict(row)
                cycle["course_schedule_pdf_available"] = bool(
                    cycle["course_schedule_pdf_available"]
                )
                cycle["exam_schedule_pdf_available"] = bool(
                    cycle["exam_schedule_pdf_available"]
                )
                cycles.append(cycle)
            self._send_json(200, {"cycles": cycles})
            return
        if path == "/api/academic-courses":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            cycle_codes = query.get("cycleCode", [])
            if (
                len(cycle_codes) != 1
                or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_codes[0])
            ):
                self._send_error_json(400, "Cycle de formation invalide.")
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT academic_courses.id, academic_courses.cycle_code,
                        academic_courses.title, academic_courses.created_at
                    FROM academic_courses
                    JOIN study_cycles ON study_cycles.cycle_code = academic_courses.cycle_code
                    WHERE academic_courses.cycle_code = ?
                    ORDER BY academic_courses.title ASC, academic_courses.id ASC
                    """,
                    (cycle_codes[0],),
                ).fetchall()
            self._send_json(200, {"courses": [dict(row) for row in rows]})
            return
        if path == "/api/academic-resources":
            account = self._current_account()
            admin = self._current_admin()
            if not (account or admin):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            cycle_codes = query.get("cycleCode", [])
            course_ids = query.get("courseId", [])
            if (
                len(cycle_codes) != 1
                or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_codes[0])
                or (course_ids and (len(course_ids) != 1 or not course_ids[0].isdigit()))
            ):
                self._send_error_json(400, "Filère ou matière invalide.")
                return
            parameters = [cycle_codes[0]]
            course_filter = ""
            if course_ids:
                course_filter = " AND academic_courses.id = ?"
                parameters.append(int(course_ids[0]))
            status_filter = "" if admin else " AND academic_resources.status = 'approved'"
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT academic_resources.id, academic_resources.course_id,
                        academic_resources.title, academic_resources.description,
                        academic_resources.resource_kind,
                        academic_resources.resource_category,
                        academic_resources.original_filename,
                        academic_resources.file_size, academic_resources.status,
                        academic_resources.created_at, academic_courses.title AS course_title,
                        academic_courses.cycle_code,
                        COALESCE(accounts.full_name, admins.full_name) AS uploader_name
                    FROM academic_resources
                    JOIN academic_courses ON academic_courses.id = academic_resources.course_id
                    LEFT JOIN accounts ON accounts.id = academic_resources.account_id
                    LEFT JOIN admins ON admins.id = academic_resources.uploaded_by_admin_id
                    WHERE academic_courses.cycle_code = ?
                    """
                    + course_filter
                    + status_filter
                    + " ORDER BY academic_resources.created_at DESC, academic_resources.id DESC",
                    tuple(parameters),
                ).fetchall()
            self._send_json(200, {"resources": [dict(row) for row in rows]})
            return
        if path == "/api/admin/academic-resources/pending":
            if not self._require_admin():
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT academic_resources.id, academic_resources.course_id,
                        academic_resources.title, academic_resources.description,
                        academic_resources.resource_kind,
                        academic_resources.resource_category,
                        academic_resources.original_filename,
                        academic_resources.file_size, academic_resources.status,
                        academic_resources.created_at, academic_courses.title AS course_title,
                        academic_courses.cycle_code,
                        COALESCE(accounts.full_name, admins.full_name) AS uploader_name,
                        COALESCE(accounts.email, admins.email) AS uploader_email
                    FROM academic_resources
                    JOIN academic_courses ON academic_courses.id = academic_resources.course_id
                    LEFT JOIN accounts ON accounts.id = academic_resources.account_id
                    LEFT JOIN admins ON admins.id = academic_resources.uploaded_by_admin_id
                    WHERE academic_resources.status = 'pending'
                    ORDER BY academic_resources.created_at ASC, academic_resources.id ASC
                    """
                ).fetchall()
            self._send_json(200, {"resources": [dict(row) for row in rows]})
            return
        resource_file_match = re.fullmatch(
            r"/api/academic-resources/([0-9]+)/file", path
        )
        if resource_file_match:
            account = self._current_account()
            admin = self._current_admin()
            if not (account or admin):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            resource_id = int(resource_file_match.group(1))
            status_filter = "" if admin else " AND status = 'approved'"
            with database() as connection:
                row = connection.execute(
                    """
                    SELECT original_filename, stored_filename, resource_kind
                    FROM academic_resources
                    WHERE id = ?"""
                    + status_filter,
                    (resource_id,),
                ).fetchone()
            if not row:
                self._send_error_json(404, "Ressource introuvable ou non approuvée.")
                return
            stored_filename = row["stored_filename"]
            if (
                not isinstance(stored_filename, str)
                or not re.fullmatch(r"[0-9a-f]{32}\.(?:pdf|jpg|jpeg|png|webp)", stored_filename)
            ):
                self.log_error("Invalid stored academic resource reference %s.", resource_id)
                self._send_error_json(500, "Référence du fichier invalide.")
                return
            try:
                content = read_academic_resource_file(stored_filename)
            except FileNotFoundError:
                self._send_error_json(404, "Fichier de ressource introuvable.")
                return
            except (OSError, RuntimeError) as error:
                self.log_error(
                    "Unable to read academic resource %s: %s", resource_id, error
                )
                self._send_error_json(503, "Impossible de lire le fichier de ressource.")
                return
            content_types = {
                "pdf": "application/pdf",
                "image": "image/jpeg",
            }
            content_type = content_types[row["resource_kind"]]
            if stored_filename.endswith(".png"):
                content_type = "image/png"
            elif stored_filename.endswith(".webp"):
                content_type = "image/webp"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header(
                "Content-Disposition",
                'inline; filename="{}"'.format(
                    row["original_filename"].encode("ascii", errors="ignore").decode(
                        "ascii"
                    ).replace('"', "")
                ),
            )
            self.send_header("Cache-Control", "no-store")
            self._security_headers()
            self.end_headers()
            self.wfile.write(content)
            return
        schedule_match = re.fullmatch(
            r"/api/study-cycles/([a-z0-9-]+)/schedule", path
        )
        if schedule_match:
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            cycle_code = schedule_match.group(1)
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            kinds = query.get("kind", [])
            if len(kinds) != 1 or kinds[0] not in {"courses", "exams"}:
                self._send_error_json(400, "Type d’emploi du temps invalide.")
                return
            with database() as connection:
                cycle = connection.execute(
                    "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                    (cycle_code,),
                ).fetchone()
                if not cycle:
                    self._send_error_json(404, "Cycle de formation introuvable.")
                    return
                rows = connection.execute(
                    """
                    SELECT id, cycle_code, schedule_kind, weekday, course_name,
                        start_time, end_time, room
                    FROM cycle_schedule_entries
                    WHERE cycle_code = ? AND schedule_kind = ?
                    ORDER BY weekday, start_time, id
                    """,
                    (cycle_code, kinds[0]),
                ).fetchall()
            self._send_json(200, {"entries": [dict(row) for row in rows]})
            return
        if path == "/api/day-planner":
            account = self._current_account()
            if not account:
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            cycle_codes = query.get("cycleCode", [])
            if (
                len(cycle_codes) != 1
                or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_codes[0])
            ):
                self._send_error_json(400, "Cycle de formation invalide.")
                return
            cycle_code = cycle_codes[0]
            with database() as connection:
                cycle = connection.execute(
                    "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                    (cycle_code,),
                ).fetchone()
                if not cycle:
                    self._send_error_json(404, "Cycle de formation introuvable.")
                    return
                classes = connection.execute(
                    """
                    SELECT id, cycle_code, weekday, course_name, start_time, end_time, room
                    FROM day_planner_classes
                    WHERE account_id = ? AND cycle_code = ?
                    ORDER BY weekday, start_time, id
                    """,
                    (account["id"], cycle_code),
                ).fetchall()
                activities = connection.execute(
                    """
                    SELECT id, cycle_code, activity_type, category, title,
                        activity_date, start_time, end_time, location
                    FROM day_planner_activities
                    WHERE account_id = ? AND cycle_code = ?
                    ORDER BY activity_date, start_time, id
                    """,
                    (account["id"], cycle_code),
                ).fetchall()
            self._send_json(
                200,
                {
                    "classes": [dict(row) for row in classes],
                    "activities": [dict(row) for row in activities],
                },
            )
            return
        if path == "/api/science-events":
            if not (self._current_account() or self._current_admin()):
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, event_key, title, description, category, location,
                        organizer_name, organizer_email, start_at, end_at, status,
                        created_at, updated_at
                    FROM science_events
                    ORDER BY start_at ASC, id ASC
                    """
                ).fetchall()
            self._send_json(200, {"events": [dict(row) for row in rows]})
            return
        if path == "/api/admin/me":
            admin = self._require_admin()
            if admin:
                self._send_json(200, {"admin": admin})
            return
        if path == "/api/admin/reports":
            if not self._require_admin():
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, room, problem_type, description, status, created_at
                    FROM reports
                    WHERE status = 'open'
                    ORDER BY created_at DESC, id DESC LIMIT 500
                    """
                ).fetchall()
            self._send_json(200, {"reports": [dict(row) for row in rows]})
            return
        if path == "/api/admin/reservations":
            if not self._require_admin():
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT room_reservations.id, room_reservations.room,
                        room_reservations.reservation_date, room_reservations.start_time,
                        room_reservations.end_time, room_reservations.description,
                        room_reservations.status, room_reservations.created_at,
                        accounts.full_name, accounts.email
                    FROM room_reservations
                    JOIN accounts ON accounts.id = room_reservations.account_id
                    ORDER BY room_reservations.created_at DESC, room_reservations.id DESC
                    LIMIT 500
                    """
                ).fetchall()
            self._send_json(200, {"reservations": [dict(row) for row in rows]})
            return
        if path == "/api/admin/requests":
            if not self._require_admin():
                return
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT id, full_name, email, created_at
                    FROM admins
                    WHERE status = 'pending'
                        AND NOT EXISTS (
                            SELECT 1 FROM admin_request_decisions
                            WHERE admin_request_decisions.admin_id = admins.id
                        )
                    ORDER BY created_at ASC, id ASC LIMIT 200
                    """
                ).fetchall()
            self._send_json(200, {"requests": [dict(row) for row in rows]})
            return
        self._send_error_json(404, "Ressource introuvable.")

    def do_POST(self):
        path = urlsplit(self.path).path
        pdf_match = re.fullmatch(
            r"/api/admin/study-cycles/([a-z0-9-]+)/pdfs/(courses|exams)", path
        )
        if path not in {
            "/api/admin/signup",
            "/api/admin/login",
            "/api/admin/logout",
            "/api/admin/requests/approve",
            "/api/admin/requests/reject",
            "/api/admin/reports/resolve",
            "/api/admin/reservations/decide",
            "/api/admin/accounts/create",
            "/api/admin/science-events/update",
            "/api/admin/science-events/cancel",
            "/api/admin/clubs/save",
            "/api/admin/clubs/delete",
            "/api/admin/messages/save",
            "/api/account/login",
            "/api/account/logout",
            "/api/account/profile",
            "/api/reports",
            "/api/room-reservations",
            "/api/day-planner/classes",
            "/api/day-planner/classes/delete",
            "/api/day-planner/activities",
            "/api/day-planner/activities/delete",
            "/api/admin/schedules/save",
            "/api/admin/schedules/import-pdf",
            "/api/admin/academic-courses",
            "/api/admin/academic-courses/import-schedule",
            "/api/admin/academic-resources/upload",
            "/api/admin/academic-resources/decision",
            "/api/academic-resources/upload",
            "/api/assistant/analyze",
            "/api/assistant/export-summary",
            "/api/assistant/evaluate",
            "/api/study-partners/profile",
            "/api/study-partners/request",
            "/api/study-partners/decision",
            "/api/study-partners/message",
            "/api/study-partners/meeting-location",
            "/api/day-planner/import-schedule",
        } and not pdf_match:
            self._send_error_json(404, "Ressource introuvable.")
            return
        if not self._require_same_origin():
            return

        if pdf_match:
            self._assign_study_cycle_pdf(*pdf_match.groups())
        elif path == "/api/admin/signup":
            self._signup()
        elif path == "/api/admin/login":
            self._login()
        elif path == "/api/admin/logout":
            self._logout()
        elif path == "/api/admin/accounts/create":
            self._create_account()
        elif path == "/api/admin/science-events/update":
            self._update_science_event()
        elif path == "/api/admin/science-events/cancel":
            self._cancel_science_event()
        elif path == "/api/admin/clubs/save":
            self._save_club()
        elif path == "/api/admin/clubs/delete":
            self._delete_club()
        elif path == "/api/admin/messages/save":
            self._save_message()
        elif path == "/api/account/login":
            self._account_login()
        elif path == "/api/account/logout":
            self._account_logout()
        elif path == "/api/account/profile":
            self._update_account_profile()
        elif path == "/api/admin/requests/approve":
            self._approve_request()
        elif path == "/api/admin/requests/reject":
            self._reject_request()
        elif path == "/api/admin/reports/resolve":
            self._resolve_report()
        elif path == "/api/admin/reservations/decide":
            self._decide_reservation()
        elif path == "/api/reports":
            self._create_report()
        elif path == "/api/room-reservations":
            self._create_room_reservation()
        elif path == "/api/day-planner/classes":
            self._add_day_planner_class()
        elif path == "/api/day-planner/classes/delete":
            self._delete_day_planner_class()
        elif path == "/api/day-planner/activities":
            self._add_day_planner_activity()
        elif path == "/api/day-planner/activities/delete":
            self._delete_day_planner_activity()
        elif path == "/api/admin/schedules/save":
            self._save_cycle_schedule()
        elif path == "/api/admin/schedules/import-pdf":
            self._import_cycle_schedule_pdf()
        elif path == "/api/admin/academic-courses":
            self._create_academic_course()
        elif path == "/api/admin/academic-courses/import-schedule":
            self._import_academic_courses_from_schedule()
        elif path == "/api/admin/academic-resources/decision":
            self._decide_academic_resource()
        elif path == "/api/admin/academic-resources/upload":
            self._upload_admin_academic_resource()
        elif path == "/api/academic-resources/upload":
            self._upload_academic_resource()
        elif path == "/api/assistant/analyze":
            self._analyze_with_assistant()
        elif path == "/api/assistant/export-summary":
            self._export_assistant_summary()
        elif path == "/api/assistant/evaluate":
            self._evaluate_assistant_quiz()
        elif path == "/api/study-partners/profile":
            self._save_study_partner_profile()
        elif path == "/api/study-partners/request":
            self._create_study_partner_request()
        elif path == "/api/study-partners/decision":
            self._decide_study_partner_request()
        elif path == "/api/study-partners/message":
            self._send_study_partner_message()
        elif path == "/api/study-partners/meeting-location":
            self._share_study_meeting_location()
        elif path == "/api/day-planner/import-schedule":
            self._import_cycle_schedule()

    def _save_message(self):
        admin = self._require_admin()
        if not admin:
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return

        message_id = body.get("id")
        title = body.get("title")
        message_body = body.get("body")
        publish = body.get("publish")
        if message_id is not None and (type(message_id) is not int or message_id < 1):
            self._send_error_json(400, "Identifiant de message invalide.")
            return
        if not isinstance(title, str):
            self._send_error_json(400, "Le titre du message doit être du texte.")
            return
        title = title.strip()
        if not 2 <= len(title) <= 160 or "\r" in title or "\n" in title:
            self._send_error_json(400, "Le titre doit contenir entre 2 et 160 caractères.")
            return
        if not isinstance(message_body, str):
            self._send_error_json(400, "Le contenu du message doit être du texte.")
            return
        message_body = message_body.strip()
        if not 1 <= len(message_body) <= 10_000:
            self._send_error_json(400, "Le message doit contenir entre 1 et 10 000 caractères.")
            return
        if type(publish) is not bool:
            self._send_error_json(400, "Le statut de publication est invalide.")
            return

        now = datetime.now(timezone.utc)
        with database() as connection:
            existing = None
            if message_id is not None:
                existing = connection.execute(
                    "SELECT * FROM campus_messages WHERE id = ?", (message_id,)
                ).fetchone()
                if not existing:
                    self._send_error_json(404, "Message introuvable.")
                    return

            status = "published" if publish or (
                existing and existing["status"] == "published"
            ) else "draft"
            published_at = (
                (existing["published_at"] if existing and existing["published_at"] else now)
                if status == "published"
                else None
            )
            content_changed = bool(
                existing
                and (existing["title"] != title or existing["body"] != message_body)
            )
            if publish:
                email_status = "pending"
                email_error = None
                sent_count = 0
                recipient_count = 0
            elif status == "published" and content_changed:
                email_status = "needs_resend"
                email_error = "Modifications non envoyées par e-mail."
                sent_count = 0
                recipient_count = 0
            elif existing:
                email_status = existing["email_status"]
                email_error = existing["email_last_error"]
                sent_count = existing["email_sent_count"]
                recipient_count = existing["email_recipient_count"]
            else:
                email_status = "not_sent"
                email_error = None
                sent_count = 0
                recipient_count = 0

            if existing:
                connection.execute(
                    """
                    UPDATE campus_messages
                    SET sender = ?, title = ?, body = ?, status = ?, updated_at = ?,
                        published_at = ?, email_status = ?, email_sent_count = ?,
                        email_recipient_count = ?, email_last_error = ?
                    WHERE id = ?
                    """,
                    (
                        "{} <{}>".format(admin["full_name"], admin["email"]),
                        title, message_body, status, now,
                        published_at, email_status, sent_count, recipient_count,
                        email_error, message_id,
                    ),
                )
                saved_id = message_id
            else:
                result = connection.execute(
                    """
                    INSERT INTO campus_messages (
                        sender, title, body, status, created_at, updated_at, published_at,
                        email_status, email_sent_count, email_recipient_count,
                        email_last_error
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (
                        "{} <{}>".format(admin["full_name"], admin["email"]),
                        title, message_body, status, now, now, published_at,
                        email_status, sent_count, recipient_count, email_error,
                    ),
                )
                saved_id = result.fetchone()["id"]

        email_result = None
        if publish:
            email_result = self._send_message_email(saved_id, title, message_body)
        with database() as connection:
            saved_message = connection.execute(
                """
                SELECT id, sender, title, body, status, created_at, updated_at,
                    published_at, email_status, email_sent_count,
                    email_recipient_count, email_last_error
                FROM campus_messages WHERE id = ?
                """,
                (saved_id,),
            ).fetchone()
        self._send_json(
            200 if message_id is not None else 201,
            {"message": dict(saved_message), "email": email_result},
        )

    def _send_message_email(self, message_id, title, message_body):
        with database() as connection:
            rows = connection.execute(
                """
                SELECT LOWER(email) AS email FROM accounts WHERE status = 'active'
                UNION
                SELECT LOWER(email) AS email FROM admins WHERE status = 'approved'
                ORDER BY email
                """
            ).fetchall()
        recipients = [row["email"] for row in rows]
        if not recipients:
            status = "failed"
            sent_count = 0
            error = "Aucun compte actif à notifier."
        else:
            try:
                refused = send_notification_emails(
                    recipients,
                    "[ENSGTS] " + title,
                    message_body
                    + "\n\nCe message est également disponible dans la rubrique « Messages » de l’application ENSGTS.",
                )
                sent_count = len(recipients) - len(refused)
                if not refused:
                    status = "sent"
                    error = None
                elif sent_count:
                    status = "partial"
                    error = "Certains e-mails n’ont pas pu être envoyés."
                else:
                    status = "failed"
                    error = "Aucun e-mail n’a pu être envoyé."
            except RuntimeError as send_error:
                status = "failed"
                sent_count = 0
                error = str(send_error)

        now = datetime.now(timezone.utc)
        with database() as connection:
            connection.execute(
                """
                UPDATE campus_messages
                SET email_status = ?, email_sent_count = ?,
                    email_recipient_count = ?, email_last_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, sent_count, len(recipients), error, now, message_id),
            )
        return {
            "status": status,
            "sentCount": sent_count,
            "recipientCount": len(recipients),
            "error": error,
        }

    def _assign_study_cycle_pdf(self, cycle_code, schedule_kind):
        if not self._require_admin():
            return

        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        pdf_file = body.get("filename")
        if (
            not isinstance(pdf_file, str)
            or not pdf_file
            or "\x00" in pdf_file
            or Path(pdf_file).name != pdf_file
            or "/" in pdf_file
            or "\\" in pdf_file
            or Path(pdf_file).suffix.lower() != ".pdf"
        ):
            self._send_error_json(400, "PDF sélectionné invalide.")
            return

        if schedule_kind == "courses":
            pdf_column = "course_schedule_pdf_file"
        else:
            pdf_column = "exam_schedule_pdf_file"
        pdf_directory = SCHEDULE_PDF_DIRECTORIES[schedule_kind]
        pdf_path = pdf_directory / pdf_file
        try:
            if (
                pdf_path.is_symlink()
                or pdf_path.resolve().parent != pdf_directory.resolve()
            ):
                self._send_error_json(400, "PDF sélectionné invalide.")
                return
            valid_pdf = is_schedule_pdf(pdf_path)
        except OSError as error:
            self.log_error("Unable to validate schedule PDF %s: %s", pdf_file, error)
            self._send_error_json(500, "Impossible de vérifier le PDF sélectionné.")
            return
        if not valid_pdf:
            self._send_error_json(400, "Le PDF sélectionné est introuvable ou invalide.")
            return

        with database() as connection:
            result = connection.execute(
                """
                UPDATE study_cycles
                SET {pdf_column} = ?
                WHERE cycle_code = ?
                RETURNING cycle_code
                """.format(pdf_column=pdf_column),
                (pdf_file, cycle_code),
            ).fetchone()
        if not result:
            self._send_error_json(404, "Cycle introuvable.")
            return
        self._send_json(200, {"message": "PDF de l’emploi du temps associé au cycle."})

    def _create_academic_course(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        cycle_code = body.get("cycleCode")
        title = body.get("title")
        if (
            not isinstance(cycle_code, str)
            or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
            or not isinstance(title, str)
            or not 2 <= len(title.strip()) <= 120
        ):
            self._send_error_json(400, "Informations de matière invalides.")
            return
        title = title.strip()
        with database() as connection:
            cycle = connection.execute(
                "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                (cycle_code,),
            ).fetchone()
            if not cycle:
                self._send_error_json(404, "Cycle de formation introuvable.")
                return
            existing = connection.execute(
                """
                SELECT id FROM academic_courses
                WHERE cycle_code = ? AND LOWER(title) = LOWER(?)
                """,
                (cycle_code, title),
            ).fetchone()
            if existing:
                self._send_error_json(409, "Cette matière existe déjà pour ce cycle.")
                return
            cursor = connection.execute(
                """
                INSERT INTO academic_courses (cycle_code, title)
                VALUES (?, ?)
                RETURNING id
                """,
                (cycle_code, title),
            )
            course_id = cursor.fetchone()["id"]
        self._send_json(
            201,
            {
                "message": "Matière ajoutée au catalogue.",
                "course": {
                    "id": course_id,
                    "cycle_code": cycle_code,
                    "title": title,
                },
            },
        )

    def _import_academic_courses_from_schedule(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        cycle_code = body.get("cycleCode")
        if (
            not isinstance(cycle_code, str)
            or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
        ):
            self._send_error_json(400, "Cycle de formation invalide.")
            return
        with database() as connection:
            cycle = connection.execute(
                "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                (cycle_code,),
            ).fetchone()
            if not cycle:
                self._send_error_json(404, "Cycle de formation introuvable.")
                return
            rows = connection.execute(
                """
                SELECT DISTINCT course_name
                FROM cycle_schedule_entries
                WHERE cycle_code = ? AND schedule_kind = 'courses'
                ORDER BY course_name
                """,
                (cycle_code,),
            ).fetchall()
            imported_count = 0
            for row in rows:
                title = row["course_name"].strip()
                if not title:
                    continue
                cursor = connection.execute(
                    """
                    INSERT INTO academic_courses (cycle_code, title)
                    VALUES (?, ?)
                    ON CONFLICT DO NOTHING
                    """,
                    (cycle_code, title),
                )
                imported_count += cursor.rowcount
        self._send_json(
            200,
            {
                "message": "Matières importées depuis l’emploi du temps.",
                "importedCount": imported_count,
            },
        )

    def _decide_academic_resource(self):
        admin = self._require_admin()
        if not admin:
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        resource_id = body.get("resourceId")
        decision = body.get("decision")
        if type(resource_id) is not int or resource_id < 1 or decision not in {
            "approved",
            "rejected",
        }:
            self._send_error_json(400, "Décision de ressource invalide.")
            return
        with database() as connection:
            cursor = connection.execute(
                """
                UPDATE academic_resources
                SET status = ?, reviewed_at = ?, reviewed_by = ?
                WHERE id = ? AND status = 'pending'
                """,
                (decision, datetime.now(timezone.utc), admin["id"], resource_id),
            )
        if cursor.rowcount != 1:
            self._send_error_json(404, "Ressource introuvable ou déjà traitée.")
            return
        self._send_json(
            200,
            {
                "message": (
                    "Ressource approuvée."
                    if decision == "approved"
                    else "Ressource refusée."
                )
            },
        )

    def _store_academic_resource(self, account=None, admin=None, pdf_only=False):
        try:
            fields, original_filename, content = self._read_multipart()
        except (ValueError, UnicodeEncodeError) as error:
            self._send_error_json(400, str(error))
            return
        cycle_code = fields.get("cycleCode", "")
        course_id = fields.get("courseId", "")
        title = fields.get("title", "").strip()
        description = fields.get("description", "").strip()
        resource_category = fields.get("resourceCategory", "course")
        if (
            not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
            or not course_id.isdigit()
            or not 2 <= len(title) <= 160
            or len(description) > 1000
            or resource_category not in {"course", "summary", "subject"}
            or not isinstance(original_filename, str)
            or not original_filename
            or len(original_filename) > 255
            or Path(original_filename).name != original_filename
            or "/" in original_filename
            or "\\" in original_filename
        ):
            self._send_error_json(400, "Informations de ressource invalides.")
            return
        resource_kind = academic_resource_kind(original_filename, content)
        if not resource_kind:
            self._send_error_json(
                400, "Le fichier doit être un PDF ou une image JPG, PNG ou WEBP valide."
            )
            return
        if pdf_only and resource_kind != "pdf":
            self._send_error_json(400, "Le document administrateur doit être un PDF.")
            return
        suffix = Path(original_filename).suffix.lower()
        stored_filename = "{}{}".format(secrets.token_hex(16), suffix)
        with database() as connection:
            course = connection.execute(
                """
                SELECT id FROM academic_courses
                WHERE id = ? AND cycle_code = ?
                """,
                (int(course_id), cycle_code),
            ).fetchone()
            if not course:
                self._send_error_json(404, "Matière introuvable pour cette filière.")
                return
            try:
                store_academic_resource_file(stored_filename, content)
            except (OSError, RuntimeError) as error:
                self.log_error("Unable to store academic resource: %s", error)
                self._send_error_json(503, "Impossible d’enregistrer le fichier.")
                return
            resource_id = None
            try:
                if admin:
                    cursor = connection.execute(
                        """
                        INSERT INTO academic_resources (
                            course_id, uploaded_by_admin_id, title, description,
                            resource_kind, resource_category, original_filename,
                            stored_filename, file_size, status, reviewed_at, reviewed_by
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved', ?, ?)
                        RETURNING id
                        """,
                        (
                            int(course_id),
                            admin["id"],
                            title,
                            description,
                            resource_kind,
                            resource_category,
                            original_filename,
                            stored_filename,
                            len(content),
                            datetime.now(timezone.utc),
                            admin["id"],
                        ),
                    )
                else:
                    cursor = connection.execute(
                        """
                        INSERT INTO academic_resources (
                            course_id, account_id, title, description, resource_kind,
                            resource_category, original_filename, stored_filename, file_size
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        RETURNING id
                        """,
                        (
                            int(course_id),
                            account["id"],
                            title,
                            description,
                            resource_kind,
                            resource_category,
                            original_filename,
                            stored_filename,
                            len(content),
                        ),
                    )
                resource_id = cursor.fetchone()["id"]
            finally:
                if resource_id is None:
                    try:
                        delete_academic_resource_file(stored_filename)
                    except (FileNotFoundError, OSError, RuntimeError) as error:
                        self.log_error(
                            "Unable to clean up academic resource %s: %s",
                            stored_filename,
                            error,
                        )
        self._send_json(
            201,
            {
                "message": (
                    "Document ajouté et publié pour cette filière."
                    if admin
                    else "Ressource envoyée. Elle sera visible après approbation."
                ),
                "resourceId": resource_id,
            },
        )

    def _upload_academic_resource(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        self._store_academic_resource(account=account)

    def _assistant_source(self, resource_id=None, uploaded_content=None, uploaded_name=None):
        if resource_id is not None:
            with database() as connection:
                row = connection.execute(
                    """
                    SELECT academic_resources.title,
                        academic_resources.original_filename,
                        academic_resources.stored_filename,
                        academic_courses.title AS course_title
                    FROM academic_resources
                    JOIN academic_courses ON academic_courses.id = academic_resources.course_id
                    WHERE academic_resources.id = ?
                        AND academic_resources.status = 'approved'
                    """,
                    (resource_id,),
                ).fetchone()
            if not row:
                raise ValueError("Ressource pédagogique introuvable ou non approuvée.")
            stored_filename = row["stored_filename"]
            if (
                not isinstance(stored_filename, str)
                or not re.fullmatch(r"[0-9a-f]{32}\.(?:pdf|jpg|jpeg|png|webp)", stored_filename)
            ):
                raise RuntimeError("Référence du fichier invalide.")
            try:
                content = read_academic_resource_file(stored_filename)
            except (FileNotFoundError, OSError) as error:
                raise RuntimeError("Fichier pédagogique introuvable.") from error
            title = row["course_title"]
            filename = row["original_filename"]
        else:
            if not uploaded_name or uploaded_content is None:
                raise ValueError("Choisissez un cours ou importez un document.")
            content = uploaded_content
            filename = uploaded_name
            title = Path(uploaded_name).stem

        if filename.lower().endswith(".pdf"):
            if not content.startswith(b"%PDF-"):
                raise ValueError("Le PDF importé est invalide.")
            text, images = extract_schedule_pdf_content(content)
        else:
            kind = academic_resource_kind(filename, content)
            if kind != "image":
                raise ValueError("Le document doit être un PDF ou une image valide.")
            text = ""
            images = [base64.b64encode(content).decode("ascii")]
        return title, text[:20_000], images[:3]

    def _export_assistant_summary(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json(MAX_ASSISTANT_EXPORT_BYTES)
        except ValueError as error:
            self._send_error_json(400, str(error))
            return

        title = body.get("title")
        summary = body.get("summary")
        key_points = body.get("keyPoints")
        definitions = body.get("definitions")
        revision_tips = body.get("revisionTips")
        if (
            not isinstance(title, str)
            or not isinstance(summary, str)
            or not summary.strip()
            or (key_points is not None and not isinstance(key_points, list))
            or (definitions is not None and not isinstance(definitions, list))
            or (revision_tips is not None and not isinstance(revision_tips, list))
        ):
            self._send_error_json(400, "Résumé PDF invalide.")
            return

        try:
            content = create_compact_summary_pdf(
                title=title[:160],
                summary=summary[:100_000],
                key_points=key_points,
                definitions=definitions,
                revision_tips=revision_tips,
            )
        except (OSError, RuntimeError, ValueError) as error:
            self.log_error("Unable to export assistant summary: %s", error)
            self._send_error_json(500, "Impossible de créer le PDF du résumé.")
            return

        safe_title = re.sub(r"[^\w.-]+", "-", title.strip(), flags=re.UNICODE).strip("-")
        filename = "{}-resume.pdf".format(safe_title[:80] or "resume")
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Content-Disposition", 'attachment; filename="{}"'.format(filename))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(content)

    def _analyze_with_assistant(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return

        content_type = self.headers.get("Content-Type", "").lower()
        if "multipart/form-data" in content_type:
            try:
                fields, filename, uploaded_content = self._read_multipart()
            except (ValueError, UnicodeEncodeError) as error:
                self._send_error_json(400, str(error))
                return
            resource_id = None
            mode = fields.get("mode", "")
            language = fields.get("language", "")
            quiz_type = fields.get("quizType", "mixed")
        else:
            try:
                body = self._read_json()
            except ValueError as error:
                self._send_error_json(400, str(error))
                return
            resource_id = body.get("resourceId")
            filename = None
            uploaded_content = None
            mode = body.get("mode")
            language = body.get("language")
            quiz_type = body.get("quizType", "mixed")

        languages = {"fr": "français", "en": "anglais", "ar": "arabe"}
        modes = {"translate": "traduction", "summary": "résumé", "scheme": "schéma de révision", "quiz": "quiz"}
        quiz_types = {"multiple": "choix multiples", "open": "questions ouvertes", "mixed": "mixte"}
        if (
            (resource_id is not None and (type(resource_id) is not int or resource_id < 1))
            or (resource_id is None and uploaded_content is None)
            or mode not in modes
            or language not in languages
            or quiz_type not in quiz_types
        ):
            self._send_error_json(400, "Paramètres de l’assistant invalides.")
            return

        try:
            title, text, images = self._assistant_source(
                resource_id=resource_id,
                uploaded_content=uploaded_content,
                uploaded_name=filename,
            )
        except (ValueError, RuntimeError, OSError) as error:
            self._send_error_json(400, str(error))
            return

        prompt = (
            "Tu es un assistant pédagogique universitaire. Analyse uniquement le contenu "
            "fournis et réponds en "
            + languages[language]
            + ". Retourne uniquement un objet JSON valide. "
            "La demande est : "
            + modes[mode]
            + ". "
        )
        if mode == "translate":
            prompt += (
                "Retourne {\"title\":..., \"sections\":[{\"heading\":..., \"content\":...}], "
                "\"vocabulary\":[{\"term\":..., \"definition\":...}]}. "
            )
        elif mode == "summary":
            prompt += (
                "Produis un résumé détaillé et pédagogique, pas une synthèse courte. "
                "Développe les notions importantes dans l’ordre du cours, en plusieurs "
                "paragraphes structurés. Pour un cours long, vise 5 à 8 paragraphes "
                "substantiels, proportionnels à la source. Explique les liens entre les "
                "idées et conserve les méthodes, étapes, formules, hypothèses et exemples "
                "présents dans la source. N’ajoute aucun fait absent du document. "
                "Retourne {\"title\":..., \"summary\":..., "
                "\"keyPoints\":[...], \"definitions\":[{\"term\":..., \"definition\":...}], "
                "\"revisionTips\":[...]}."
            )
        elif mode == "scheme":
            prompt += (
                "Construis un véritable organigramme hiérarchique, pas une liste à puces. "
                "Place le thème central dans le premier élément de nodes, les grands axes "
                "dans ses children, puis les sous-notions et exemples dans les niveaux "
                "suivants. Chaque nœud doit avoir un label, des details concis et un tableau "
                "children (vide si nécessaire). "
                "Retourne {\"title\":..., \"overview\":..., "
                "\"nodes\":[{\"label\":..., \"details\":..., \"children\":[...]}], "
                "\"revisionSteps\":[...]}."
            )
        else:
            prompt += (
                "Génère 8 questions au format "
                + quiz_types[quiz_type]
                + ". Retourne {\"title\":..., \"questions\":[{\"id\":1,\"type\":\"multiple\" "
                "ou \"open\",\"question\":..., \"options\":[...], \"answer\":..., "
                "\"explanation\":...}], \"studyAdvice\":[...]}."
            )
        prompt += " Matière : " + title + ". Contenu extrait :\n" + text

        try:
            result = request_ai_json(prompt, images)
        except AIProviderHTTPError as error:
            self.log_error("Unable to analyze assistant course: %s", error)
            if error.status_code in {429, 503}:
                self._send_error_json(
                    503,
                    "Le service IA est temporairement saturé. Réessayez dans quelques minutes.",
                )
            else:
                self._send_error_json(
                    502,
                    "Le service IA a refusé la demande. Vérifiez le document ou la configuration.",
                )
            return
        except (OSError, ValueError, json.JSONDecodeError, RuntimeError) as error:
            self.log_error("Unable to analyze assistant course: %s", error)
            self._send_error_json(502, "L’assistant IA est indisponible.")
            return
        self._send_json(200, {"mode": mode, "result": result})

    def _study_meeting_request_for_account(self, connection, request_id, account_id):
        return connection.execute(
            """
            SELECT id, requester_id, target_id, status
            FROM study_partner_requests
            WHERE id = ? AND status = 'accepted'
              AND (requester_id = ? OR target_id = ?)
            """,
            (request_id, account_id, account_id),
        ).fetchone()

    def _share_study_meeting_location(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        request_id = body.get("requestId")
        latitude = body.get("latitude")
        longitude = body.get("longitude")
        meeting_date = body.get("meetingDate")
        start_time = body.get("startTime")
        end_time = body.get("endTime")
        room_need = body.get("roomNeed", "all")
        if (
            type(request_id) is not int
            or request_id < 1
            or type(latitude) not in {int, float}
            or type(longitude) not in {int, float}
            or not isinstance(meeting_date, str)
            or not is_planner_time(start_time)
            or not is_planner_time(end_time)
            or start_time >= end_time
            or room_need not in {"all", "room", "practical_room"}
        ):
            self._send_error_json(400, "Informations de rendez-vous invalides.")
            return
        if not (-90 <= float(latitude) <= 90 and -180 <= float(longitude) <= 180):
            self._send_error_json(400, "Position invalide.")
            return
        try:
            parsed_date = date.fromisoformat(meeting_date)
        except ValueError:
            self._send_error_json(400, "Date de rendez-vous invalide.")
            return
        if parsed_date < date.today():
            self._send_error_json(400, "La date de rendez-vous est passée.")
            return
        now = datetime.now(timezone.utc)
        rounded_latitude = round(float(latitude), 3)
        rounded_longitude = round(float(longitude), 3)
        with database() as connection:
            request = self._study_meeting_request_for_account(
                connection, request_id, account["id"]
            )
            if not request:
                self._send_error_json(404, "Conversation introuvable ou non autorisée.")
                return
            if account["id"] == request["requester_id"]:
                requester_latitude = rounded_latitude
                requester_longitude = rounded_longitude
                target_latitude = None
                target_longitude = None
            else:
                requester_latitude = None
                requester_longitude = None
                target_latitude = rounded_latitude
                target_longitude = rounded_longitude
            existing = connection.execute(
                "SELECT request_id FROM study_partner_meetings WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if existing:
                if account["id"] == request["requester_id"]:
                    connection.execute(
                        """
                        UPDATE study_partner_meetings
                        SET requester_latitude = ?, requester_longitude = ?,
                            requester_shared_at = ?, meeting_date = ?,
                            start_time = ?, end_time = ?, room_need = ?, updated_at = ?
                        WHERE request_id = ?
                        """,
                        (
                            requester_latitude,
                            requester_longitude,
                            now,
                            meeting_date,
                            start_time,
                            end_time,
                            room_need,
                            now,
                            request_id,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        UPDATE study_partner_meetings
                        SET target_latitude = ?, target_longitude = ?,
                            target_shared_at = ?, meeting_date = ?,
                            start_time = ?, end_time = ?, room_need = ?, updated_at = ?
                        WHERE request_id = ?
                        """,
                        (
                            target_latitude,
                            target_longitude,
                            now,
                            meeting_date,
                            start_time,
                            end_time,
                            room_need,
                            now,
                            request_id,
                        ),
                    )
            else:
                if account["id"] == request["requester_id"]:
                    connection.execute(
                        """
                        INSERT INTO study_partner_meetings (
                            request_id, requester_latitude, requester_longitude,
                            requester_shared_at, meeting_date, start_time, end_time,
                            room_need, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            request_id,
                            requester_latitude,
                            requester_longitude,
                            now,
                            meeting_date,
                            start_time,
                            end_time,
                            room_need,
                            now,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        INSERT INTO study_partner_meetings (
                            request_id, target_latitude, target_longitude,
                            target_shared_at, meeting_date, start_time, end_time,
                            room_need, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            request_id,
                            target_latitude,
                            target_longitude,
                            now,
                            meeting_date,
                            start_time,
                            end_time,
                            room_need,
                            now,
                        ),
                    )
        self._send_json(200, {"message": "Position approximative partagée."})

    def _meeting_room_available(self, connection, room_name, meeting_date, start_time, end_time):
        if not all((meeting_date, start_time, end_time)):
            return True
        try:
            parsed_date = date.fromisoformat(meeting_date)
        except ValueError:
            return True
        weekday = (parsed_date.weekday() + 1) % 7
        reservation = connection.execute(
            """
            SELECT id FROM room_reservations
            WHERE LOWER(room) = LOWER(?) AND reservation_date = ?
              AND status = 'approved'
              AND start_time < ? AND end_time > ?
            LIMIT 1
            """,
            (room_name, meeting_date, end_time, start_time),
        ).fetchone()
        if reservation:
            return False
        schedule_conflict = connection.execute(
            """
            SELECT id FROM cycle_schedule_entries
            WHERE LOWER(room) = LOWER(?) AND weekday = ?
              AND start_time < ? AND end_time > ?
            LIMIT 1
            """,
            (room_name, weekday, end_time, start_time),
        ).fetchone()
        if schedule_conflict:
            return False
        planner_conflict = connection.execute(
            """
            SELECT id FROM day_planner_activities
            WHERE LOWER(location) = LOWER(?) AND activity_date = ?
              AND start_time < ? AND end_time > ?
            LIMIT 1
            """,
            (room_name, meeting_date, end_time, start_time),
        ).fetchone()
        return planner_conflict is None

    def _get_study_meeting_plan(self, request_id):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        with database() as connection:
            request = self._study_meeting_request_for_account(
                connection, request_id, account["id"]
            )
            if not request:
                self._send_error_json(404, "Conversation introuvable ou non autorisée.")
                return
            meeting = connection.execute(
                """
                SELECT requester_latitude, requester_longitude, requester_shared_at,
                       target_latitude, target_longitude, target_shared_at,
                       meeting_date, start_time, end_time, room_need
                FROM study_partner_meetings
                WHERE request_id = ?
                """,
                (request_id,),
            ).fetchone()
            if not meeting:
                self._send_json(200, {"status": "waiting", "rooms": []})
                return
            now = datetime.now(timezone.utc)

            def still_shared(shared_at):
                if not shared_at:
                    return False
                try:
                    parsed = datetime.fromisoformat(str(shared_at).replace("Z", "+00:00"))
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    return now - parsed <= timedelta(minutes=30)
                except ValueError:
                    return False

            requester_ready = (
                still_shared(meeting["requester_shared_at"])
                and meeting["requester_latitude"] is not None
                and meeting["requester_longitude"] is not None
            )
            target_ready = (
                still_shared(meeting["target_shared_at"])
                and meeting["target_latitude"] is not None
                and meeting["target_longitude"] is not None
            )
            if not requester_ready or not target_ready:
                self._send_json(
                    200,
                    {
                        "status": "waiting",
                        "requesterShared": requester_ready,
                        "targetShared": target_ready,
                        "rooms": [],
                    },
                )
                return
            midpoint_latitude = (
                float(meeting["requester_latitude"])
                + float(meeting["target_latitude"])
            ) / 2
            midpoint_longitude = (
                float(meeting["requester_longitude"])
                + float(meeting["target_longitude"])
            ) / 2
            infrastructures = load_campus_infrastructures()
            candidates = []
            room_need = meeting["room_need"] or "all"
            for place in infrastructures:
                if place["place_type"] not in {"room", "practical_room"}:
                    continue
                if room_need == "practical_room" and place["place_type"] != "practical_room":
                    continue
                if room_need == "room" and place["place_type"] != "room":
                    continue
                available = self._meeting_room_available(
                    connection,
                    place["name"],
                    meeting["meeting_date"],
                    meeting["start_time"],
                    meeting["end_time"],
                )
                if not available:
                    continue
                latitude = place["latitude"]
                longitude = place["longitude"]
                earth_radius = 6371000
                midpoint_lat = math.radians(midpoint_latitude)
                place_lat = math.radians(latitude)
                delta_lat = place_lat - midpoint_lat
                delta_lon = math.radians(longitude - midpoint_longitude)
                haversine = (
                    math.sin(delta_lat / 2) ** 2
                    + math.cos(midpoint_lat)
                    * math.cos(place_lat)
                    * math.sin(delta_lon / 2) ** 2
                )
                distance = earth_radius * 2 * math.atan2(
                    math.sqrt(haversine),
                    math.sqrt(max(0, 1 - haversine)),
                )
                candidates.append(
                    {
                        "name": place["name"],
                        "building": place["building"],
                        "floor": place["floor"],
                        "placeType": place["place_type"],
                        "latitude": latitude,
                        "longitude": longitude,
                        "distanceMeters": round(distance),
                    }
                )
            candidates.sort(
                key=lambda room: (
                    room["distanceMeters"],
                    room["building"],
                    room["floor"],
                    room["name"],
                )
            )
        self._send_json(
            200,
            {
                "status": "ready",
                "midpoint": {
                    "latitude": round(midpoint_latitude, 3),
                    "longitude": round(midpoint_longitude, 3),
                },
                "meetingDate": meeting["meeting_date"],
                "startTime": meeting["start_time"],
                "endTime": meeting["end_time"],
                "rooms": candidates[:5],
            },
        )

    def _save_study_partner_profile(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        course_title = body.get("courseTitle")
        mastery_score = body.get("masteryScore")
        offers_help = body.get("offersHelp")
        weak_points = body.get("weakPoints", [])
        if (
            not isinstance(course_title, str)
            or not 2 <= len(course_title.strip()) <= 160
            or type(mastery_score) is not int
            or mastery_score < 0
            or mastery_score > 100
            or type(offers_help) is not bool
            or not isinstance(weak_points, list)
        ):
            self._send_error_json(400, "Profil de révision invalide.")
            return
        now = datetime.now(timezone.utc)
        with database() as connection:
            profile = connection.execute(
                "SELECT account_id FROM study_partner_profiles WHERE account_id = ?",
                (account["id"],),
            ).fetchone()
            if profile:
                connection.execute(
                    """
                    UPDATE study_partner_profiles
                    SET course_title = ?, mastery_score = ?, weak_points = ?, offers_help = ?, updated_at = ?
                    WHERE account_id = ?
                    """,
                    (
                        course_title.strip(),
                        mastery_score,
                        json.dumps(weak_points[:20], ensure_ascii=False),
                        (True if offers_help else False) if connection.postgres else (1 if offers_help else 0),
                        now,
                        account["id"],
                    ),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO study_partner_profiles (
                        account_id, course_title, mastery_score, weak_points, offers_help, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        account["id"],
                        course_title.strip(),
                        mastery_score,
                        json.dumps(weak_points[:20], ensure_ascii=False),
                        (True if offers_help else False) if connection.postgres else (1 if offers_help else 0),
                        now,
                    ),
                )
        self._send_json(200, {"message": "Profil de révision enregistré."})

    def _search_study_partners(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        course_values = query.get("courseTitle", [])
        if len(course_values) != 1 or not 2 <= len(course_values[0].strip()) <= 160:
            self._send_error_json(400, "Matière de recherche invalide.")
            return
        course_title = course_values[0].strip()
        with database() as connection:
            rows = connection.execute(
                """
                SELECT p.account_id, p.course_title, p.mastery_score,
                       p.weak_points, a.full_name
                FROM study_partner_profiles p
                JOIN accounts a ON a.id = p.account_id
                WHERE p.account_id != ?
                  AND LOWER(p.course_title) = LOWER(?)
                  AND p.offers_help = ?
                  AND p.mastery_score >= 70
                  AND a.status = 'active'
                ORDER BY p.mastery_score DESC, a.full_name ASC
                LIMIT 30
                """,
                (
                    account["id"],
                    course_title,
                    True if connection.postgres else 1,
                ),
            ).fetchall()
        peers = []
        for row in rows:
            peers.append(
                {
                    "accountId": row["account_id"],
                    "fullName": row["full_name"],
                    "courseTitle": row["course_title"],
                    "masteryScore": row["mastery_score"],
                }
            )
        self._send_json(200, {"peers": peers})

    def _create_study_partner_request(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        target_id = body.get("targetAccountId")
        course_title = body.get("courseTitle")
        if (
            type(target_id) is not int
            or target_id < 1
            or target_id == account["id"]
            or not isinstance(course_title, str)
            or not 2 <= len(course_title.strip()) <= 160
        ):
            self._send_error_json(400, "Demande de révision invalide.")
            return
        now = datetime.now(timezone.utc)
        with database() as connection:
            target_profile_cursor = connection.execute(
                """
                SELECT account_id FROM study_partner_profiles
                WHERE account_id = ? AND LOWER(course_title) = LOWER(?)
                  AND offers_help = ? AND mastery_score >= 70
                """,
                (
                    target_id,
                    course_title.strip(),
                    True if connection.postgres else 1,
                ),
            )
            target_profile = target_profile_cursor.fetchone()
            target_profile_cursor.close()
            if not target_profile:
                self._send_error_json(404, "Étudiant disponible introuvable.")
                return
            existing_cursor = connection.execute(
                """
                SELECT id, status FROM study_partner_requests
                WHERE requester_id = ? AND target_id = ? AND LOWER(course_title) = LOWER(?)
                """,
                (account["id"], target_id, course_title.strip()),
            )
            existing = existing_cursor.fetchone()
            existing_cursor.close()
            if existing:
                if existing["status"] == "accepted":
                    request_id = existing["id"]
                elif existing["status"] == "rejected":
                    connection.execute(
                        "UPDATE study_partner_requests SET status = 'pending', updated_at = ? WHERE id = ?",
                        (now, existing["id"]),
                    )
                    request_id = existing["id"]
                else:
                    request_id = existing["id"]
            else:
                cursor = connection.execute(
                    """
                    INSERT INTO study_partner_requests (
                        requester_id, target_id, course_title, status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, 'pending', ?, ?)
                    RETURNING id
                    """,
                    (account["id"], target_id, course_title.strip(), now, now),
                )
                if connection.postgres:
                    request_id = cursor.fetchone()["id"]
                    cursor.close()
                else:
                    request_id = cursor.lastrowid
                    cursor.close()
        self._send_json(200, {"requestId": request_id, "message": "Demande envoyée."})

    def _list_study_partner_conversations(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        with database() as connection:
            rows = connection.execute(
                """
                SELECT r.id, r.requester_id, r.target_id, r.course_title, r.status,
                       r.created_at, r.updated_at,
                       a1.full_name AS requester_name, a2.full_name AS target_name
                FROM study_partner_requests r
                JOIN accounts a1 ON a1.id = r.requester_id
                JOIN accounts a2 ON a2.id = r.target_id
                WHERE r.requester_id = ? OR r.target_id = ?
                ORDER BY r.updated_at DESC, r.id DESC
                """,
                (account["id"], account["id"]),
            ).fetchall()
        conversations = []
        incoming_count = 0
        for row in rows:
            incoming = row["target_id"] == account["id"]
            if incoming and row["status"] == "pending":
                incoming_count += 1
            other_name = row["target_name"] if row["requester_id"] == account["id"] else row["requester_name"]
            conversations.append(
                {
                    "requestId": row["id"],
                    "courseTitle": row["course_title"],
                    "status": row["status"],
                    "incoming": incoming,
                    "otherName": other_name,
                    "updatedAt": row["updated_at"],
                }
            )
        self._send_json(200, {"conversations": conversations, "incomingCount": incoming_count})

    def _decide_study_partner_request(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        request_id = body.get("requestId")
        decision = body.get("decision")
        if type(request_id) is not int or request_id < 1 or decision not in {"accepted", "rejected"}:
            self._send_error_json(400, "Décision de révision invalide.")
            return
        now = datetime.now(timezone.utc)
        with database() as connection:
            request = connection.execute(
                "SELECT id, target_id, status FROM study_partner_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
            if not request or request["target_id"] != account["id"]:
                self._send_error_json(404, "Demande introuvable.")
                return
            if request["status"] != "pending":
                self._send_error_json(409, "Cette demande a déjà été traitée.")
                return
            connection.execute(
                "UPDATE study_partner_requests SET status = ?, updated_at = ? WHERE id = ?",
                (decision, now, request_id),
            )
        self._send_json(200, {"message": "Demande acceptée." if decision == "accepted" else "Demande refusée."})

    def _study_partner_request_for_account(self, connection, request_id, account_id):
        return connection.execute(
            """
            SELECT id, requester_id, target_id, status
            FROM study_partner_requests
            WHERE id = ? AND status = 'accepted'
              AND (requester_id = ? OR target_id = ?)
            """,
            (request_id, account_id, account_id),
        ).fetchone()

    def _list_study_partner_messages(self, request_id):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        with database() as connection:
            request = self._study_partner_request_for_account(connection, request_id, account["id"])
            if not request:
                self._send_error_json(404, "Conversation introuvable ou non autorisée.")
                return
            rows = connection.execute(
                """
                SELECT m.id, m.sender_id, m.body, m.created_at, a.full_name
                FROM study_partner_messages m
                JOIN accounts a ON a.id = m.sender_id
                WHERE m.request_id = ?
                ORDER BY m.created_at ASC, m.id ASC
                LIMIT 300
                """,
                (request_id,),
            ).fetchall()
        self._send_json(
            200,
            {
                "messages": [
                    {
                        "id": row["id"],
                        "senderId": row["sender_id"],
                        "senderName": row["full_name"],
                        "body": row["body"],
                        "createdAt": row["created_at"],
                        "own": row["sender_id"] == account["id"],
                    }
                    for row in rows
                ]
            },
        )

    def _send_study_partner_message(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        request_id = body.get("requestId")
        message = body.get("message")
        if type(request_id) is not int or request_id < 1 or not isinstance(message, str) or not 1 <= len(message.strip()) <= 2000:
            self._send_error_json(400, "Message de révision invalide.")
            return
        now = datetime.now(timezone.utc)
        with database() as connection:
            request = self._study_partner_request_for_account(connection, request_id, account["id"])
            if not request:
                self._send_error_json(404, "Conversation introuvable ou non autorisée.")
                return
            cursor = connection.execute(
                """
                INSERT INTO study_partner_messages (request_id, sender_id, body, created_at)
                VALUES (?, ?, ?, ?)
                RETURNING id
                """,
                (request_id, account["id"], message.strip(), now),
            )
            if connection.postgres:
                message_id = cursor.fetchone()["id"]
                cursor.close()
            else:
                message_id = cursor.lastrowid
                cursor.close()
            connection.execute(
                "UPDATE study_partner_requests SET updated_at = ? WHERE id = ?",
                (now, request_id),
            )
        self._send_json(200, {"messageId": message_id, "message": "Message envoyé."})

    def _evaluate_assistant_quiz(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        language = body.get("language")
        questions = body.get("questions")
        answers = body.get("answers")
        if (
            language not in {"fr", "en", "ar"}
            or not isinstance(questions, list)
            or len(questions) > 20
            or not isinstance(answers, dict)
        ):
            self._send_error_json(400, "Réponses du quiz invalides.")
            return
        prompt = (
            "Corrige ce quiz universitaire et réponds uniquement en "
            + {"fr": "français", "en": "anglais", "ar": "arabe"}[language]
            + ". Retourne {\"score\":nombre_sur_100,\"correctCount\":..., "
            "\"total\":..., \"feedback\":[{\"questionId\":...,\"correct\":bool,"
            "\"comment\":...}], \"weakPoints\":[...], \"reviewPlan\":[...]}."
            " Questions et réponses attendues : "
            + json.dumps({"questions": questions, "answers": answers}, ensure_ascii=False)
        )
        try:
            result = request_ai_json(prompt, [])
        except (OSError, ValueError, json.JSONDecodeError, RuntimeError) as error:
            self.log_error("Unable to evaluate assistant quiz: %s", error)
            self._send_error_json(502, "La correction IA est indisponible.")
            return
        course_title = body.get("courseTitle")
        score = result.get("score") if isinstance(result, dict) else None
        if (
            isinstance(course_title, str)
            and 2 <= len(course_title.strip()) <= 160
            and type(score) is int
        ):
            weak_points = result.get("weakPoints")
            if not isinstance(weak_points, list):
                weak_points = []
            now = datetime.now(timezone.utc)
            with database() as connection:
                profile = connection.execute(
                    "SELECT account_id FROM study_partner_profiles WHERE account_id = ?",
                    (account["id"],),
                ).fetchone()
                if profile:
                    connection.execute(
                        """
                        UPDATE study_partner_profiles
                        SET course_title = ?, mastery_score = ?, weak_points = ?, offers_help = ?, updated_at = ?
                        WHERE account_id = ?
                        """,
                        (
                            course_title.strip(),
                            max(0, min(100, score)),
                            json.dumps(weak_points, ensure_ascii=False),
                            (True if score >= 70 else False) if connection.postgres else (1 if score >= 70 else 0),
                            now,
                            account["id"],
                        ),
                    )
                else:
                    connection.execute(
                        """
                        INSERT INTO study_partner_profiles (
                            account_id, course_title, mastery_score, weak_points, offers_help, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            account["id"],
                            course_title.strip(),
                            max(0, min(100, score)),
                            json.dumps(weak_points, ensure_ascii=False),
                            (True if score >= 70 else False) if connection.postgres else (1 if score >= 70 else 0),
                            now,
                        ),
                    )
        self._send_json(200, {"result": result})

    def _upload_admin_academic_resource(self):
        admin = self._require_admin()
        if not admin:
            return
        self._store_academic_resource(admin=admin, pdf_only=True)

    def _save_cycle_schedule(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return

        cycle_code = body.get("cycleCode")
        schedule_kind = body.get("scheduleKind")
        entries = body.get("entries")
        if (
            not isinstance(cycle_code, str)
            or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
            or schedule_kind not in {"courses", "exams"}
            or not isinstance(entries, list)
            or len(entries) > 200
        ):
            self._send_error_json(400, "Emploi du temps invalide.")
            return

        normalized_entries = []
        for entry in entries:
            if not isinstance(entry, dict):
                self._send_error_json(400, "Une ligne de l’emploi du temps est invalide.")
                return
            weekday = entry.get("weekday")
            course_name = entry.get("courseName")
            start_time = entry.get("startTime")
            end_time = entry.get("endTime")
            room = entry.get("room")
            if (
                type(weekday) is not int
                or weekday not in range(7)
                or not isinstance(course_name, str)
                or not isinstance(room, str)
                or not is_planner_time(start_time)
                or not is_planner_time(end_time)
            ):
                self._send_error_json(400, "Une ligne de l’emploi du temps est invalide.")
                return
            course_name = course_name.strip()
            room = room.strip()
            if not 1 <= len(course_name) <= 120 or len(room) > 120:
                self._send_error_json(
                    400, "La matière ou la salle dépasse la longueur autorisée."
                )
                return
            if start_time >= end_time:
                self._send_error_json(
                    400, "L'heure de fin doit être après l'heure de début."
                )
                return
            normalized_entries.append(
                (weekday, course_name, start_time, end_time, room)
            )

        normalized_entries.sort(key=lambda entry: (entry[0], entry[2], entry[1]))
        for index, entry in enumerate(normalized_entries):
            if index and entry[0] == normalized_entries[index - 1][0]:
                previous = normalized_entries[index - 1]
                if previous[3] > entry[2]:
                    self._send_error_json(
                        409, "Deux lignes de l’emploi du temps se chevauchent."
                    )
                    return

        now = datetime.now(timezone.utc)
        with database() as connection:
            cycle = connection.execute(
                "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                (cycle_code,),
            ).fetchone()
            if not cycle:
                self._send_error_json(404, "Cycle de formation introuvable.")
                return
            connection.execute(
                """
                DELETE FROM cycle_schedule_entries
                WHERE cycle_code = ? AND schedule_kind = ?
                """,
                (cycle_code, schedule_kind),
            )
            for entry in normalized_entries:
                connection.execute(
                    """
                    INSERT INTO cycle_schedule_entries (
                        cycle_code, schedule_kind, weekday, course_name,
                        start_time, end_time, room, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cycle_code, schedule_kind, *entry, now, now),
                )
        self._send_json(
            200,
            {
                "message": "Emploi du temps numérique enregistré.",
                "entryCount": len(normalized_entries),
            },
        )

    def _import_cycle_schedule_pdf(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return

        cycle_code = body.get("cycleCode")
        schedule_kind = body.get("scheduleKind")
        pdf_file = body.get("filename")
        if (
            not isinstance(cycle_code, str)
            or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
            or schedule_kind not in {"courses", "exams"}
            or not isinstance(pdf_file, str)
            or not pdf_file
            or "\x00" in pdf_file
            or Path(pdf_file).name != pdf_file
            or "/" in pdf_file
            or "\\" in pdf_file
            or Path(pdf_file).suffix.lower() != ".pdf"
        ):
            self._send_error_json(400, "Informations d’analyse du PDF invalides.")
            return

        pdf_directory = SCHEDULE_PDF_DIRECTORIES[schedule_kind]
        pdf_path = pdf_directory / pdf_file
        try:
            if (
                pdf_path.is_symlink()
                or pdf_path.resolve().parent != pdf_directory.resolve()
                or not is_schedule_pdf(pdf_path)
            ):
                self._send_error_json(400, "PDF sélectionné invalide.")
                return
            extracted_text, page_images = extract_schedule_pdf_content(pdf_path)
        except (OSError, RuntimeError) as error:
            self.log_error("Unable to extract schedule PDF %s: %s", pdf_file, error)
            self._send_error_json(500, str(error))
            return

        prompt = (
            "Analyse cet emploi du temps universitaire. Retourne uniquement un objet JSON "
            "valide avec la clé entries, sans markdown et sans commentaire. entries est une "
            "liste d’objets contenant weekday (0=dimanche, 1=lundi, 2=mardi, 3=mercredi, "
            "4=jeudi, 5=vendredi, 6=samedi), courseName, startTime "
            "(HH:MM), endTime (HH:MM) et room (chaine vide si inconnue). Ignore les titres, "
            "légendes, dates hors semaine et informations non liées à une séance. Fusionne "
            "les informations répétées. Les emplois du temps concernés vont du dimanche au "
            "jeudi. Une cellule peut contenir plusieurs séances : crée une entrée distincte "
            "pour chaque matière avec son propre horaire. Lorsque deux matières sont indiquées "
            "dans la même cellule, conserve-les comme deux lignes séparées. Les jours vendredi "
            "et samedi n’ont aucun cours, donc ne crée aucune entrée pour ces deux jours. "
            "Si aucune séance "
            "n’est identifiable, retourne "
            '{"entries":[]}. '
            "Texte extrait du PDF:\n"
            + extracted_text[:20_000]
        )
        messages = [{"role": "user", "content": prompt}]
        if page_images:
            messages[0]["images"] = page_images
        try:
            if AI_PROVIDER == "gemini":
                if not GEMINI_API_KEY:
                    raise RuntimeError("Clé Gemini non configurée.")
                parts = [{"text": prompt}]
                for image in page_images[:3]:
                    parts.append(
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": image,
                            }
                        }
                    )
                gemini_request = {
                    "contents": [{"role": "user", "parts": parts}],
                    "generationConfig": {
                        "temperature": 0,
                        "responseMimeType": "application/json",
                    },
                }
                request = Request(
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    + GEMINI_MODEL
                    + ":generateContent",
                    data=json.dumps(gemini_request).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": GEMINI_API_KEY,
                    },
                    method="POST",
                )
                try:
                    with urlopen(request, timeout=120) as response:
                        result = json.loads(response.read().decode("utf-8"))
                except HTTPError as error:
                    _raise_ai_provider_http_error(error)
                content = result.get("candidates", [{}])[0].get("content", {}).get(
                    "parts", [{}]
                )[0].get("text", "")
            elif AI_PROVIDER == "ollama":
                ollama_request = {
                    "model": OLLAMA_MODEL,
                    "messages": messages,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0},
                }
                request = Request(
                    OLLAMA_URL.rstrip("/") + "/api/chat",
                    data=json.dumps(ollama_request).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request, timeout=600) as response:
                    result = json.loads(response.read().decode("utf-8"))
                content = result.get("message", {}).get("content", "")
            else:
                raise RuntimeError("CAMPUS_AI_PROVIDER doit valoir gemini ou ollama.")
        except AIProviderHTTPError as error:
            self.log_error("Unable to analyze schedule with %s: %s", AI_PROVIDER, error)
            if error.status_code in {429, 503}:
                self._send_error_json(
                    503,
                    "Gemini est temporairement saturé. Réessayez dans quelques minutes.",
                )
            else:
                self._send_error_json(
                    502,
                    "Gemini a refusé la demande. Vérifiez la clé API, le modèle ou le document.",
                )
            return
        except (OSError, ValueError, json.JSONDecodeError, RuntimeError) as error:
            self.log_error("Unable to analyze schedule with %s: %s", AI_PROVIDER, error)
            if AI_PROVIDER == "gemini":
                self._send_error_json(
                    502,
                    "Gemini est indisponible. Vérifiez la clé API et le modèle.",
                )
            elif AI_PROVIDER == "ollama":
                self._send_error_json(
                    502,
                    "Ollama est indisponible. Vérifiez le serveur local et le modèle "
                    + OLLAMA_MODEL + ".",
                )
            else:
                self._send_error_json(500, "Configuration du fournisseur IA invalide.")
            return
        try:
            parsed = json.loads(content)
        except (TypeError, json.JSONDecodeError):
            match = re.search(r"\{.*\}", content, flags=re.DOTALL)
            if not match:
                self._send_error_json(
                    422, "L’IA n’a pas produit une réponse JSON exploitable."
                )
                return
            try:
                parsed = json.loads(match.group(0))
            except json.JSONDecodeError:
                self._send_error_json(
                    422, "L’IA n’a pas produit une réponse JSON exploitable."
                )
                return

        entries = parsed.get("entries") if isinstance(parsed, dict) else None
        if not isinstance(entries, list) or len(entries) > 200:
            self._send_error_json(422, "La réponse de l’IA est invalide.")
            return

        normalized_entries = []
        seen_entries = set()
        for entry in entries:
            if not isinstance(entry, dict):
                self._send_error_json(422, "Une ligne reconnue par l’IA est invalide.")
                return
            weekday = entry.get("weekday")
            course_name = entry.get("courseName")
            start_time = normalize_schedule_time(entry.get("startTime"))
            end_time = normalize_schedule_time(entry.get("endTime"))
            room = entry.get("room", "")
            if (
                type(weekday) is not int
                or weekday not in range(7)
                or not isinstance(course_name, str)
                or not isinstance(room, str)
                or not is_planner_time(start_time)
                or not is_planner_time(end_time)
                or start_time >= end_time
            ):
                self._send_error_json(422, "Une ligne reconnue par l’IA est invalide.")
                return
            course_name = course_name.strip()
            room = room.strip()
            if not 1 <= len(course_name) <= 120 or len(room) > 120:
                self._send_error_json(422, "Une ligne reconnue par l’IA est trop longue.")
                return
            key = (weekday, course_name, start_time, end_time, room)
            if key not in seen_entries:
                seen_entries.add(key)
                normalized_entries.append(key)

        normalized_entries.sort(key=lambda entry: (entry[0], entry[2], entry[1]))
        if not normalized_entries:
            self._send_error_json(
                422, "Aucune ligne d’emploi du temps n’a été reconnue dans ce PDF."
            )
            return

        now = datetime.now(timezone.utc)
        with database() as connection:
            cycle = connection.execute(
                "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                (cycle_code,),
            ).fetchone()
            if not cycle:
                self._send_error_json(404, "Cycle de formation introuvable.")
                return
            connection.execute(
                """
                DELETE FROM cycle_schedule_entries
                WHERE cycle_code = ? AND schedule_kind = ?
                """,
                (cycle_code, schedule_kind),
            )
            for entry in normalized_entries:
                connection.execute(
                    """
                    INSERT INTO cycle_schedule_entries (
                        cycle_code, schedule_kind, weekday, course_name,
                        start_time, end_time, room, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cycle_code, schedule_kind, *entry, now, now),
                )
        self._send_json(
            200,
            {
                "message": "PDF analysé par l’IA et emploi du temps enregistré.",
                "entryCount": len(normalized_entries),
            },
        )

    def _import_cycle_schedule(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        cycle_code = body.get("cycleCode")
        if (
            not isinstance(cycle_code, str)
            or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
        ):
            self._send_error_json(400, "Cycle de formation invalide.")
            return

        with database() as connection:
            cycle = connection.execute(
                "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                (cycle_code,),
            ).fetchone()
            if not cycle:
                self._send_error_json(404, "Cycle de formation introuvable.")
                return
            entries = connection.execute(
                """
                SELECT weekday, course_name, start_time, end_time, room
                FROM cycle_schedule_entries
                WHERE cycle_code = ? AND schedule_kind = 'courses'
                ORDER BY weekday, start_time, id
                """,
                (cycle_code,),
            ).fetchall()
            if not entries:
                self._send_error_json(
                    404, "Aucun emploi du temps numérique n’est enregistré pour ce cycle."
                )
                return

            existing = connection.execute(
                """
                SELECT weekday, course_name, start_time, end_time, room
                FROM day_planner_classes
                WHERE account_id = ? AND cycle_code = ?
                """,
                (account["id"], cycle_code),
            ).fetchall()
            activities = connection.execute(
                """
                SELECT activity_date, start_time, end_time
                FROM day_planner_activities
                WHERE account_id = ? AND cycle_code = ?
                """,
                (account["id"], cycle_code),
            ).fetchall()
            existing_keys = {
                (
                    row["weekday"],
                    row["course_name"],
                    row["start_time"],
                    row["end_time"],
                    row["room"],
                )
                for row in existing
            }
            for entry in entries:
                key = (
                    entry["weekday"],
                    entry["course_name"],
                    entry["start_time"],
                    entry["end_time"],
                    entry["room"],
                )
                if key in existing_keys:
                    continue
                conflict = any(
                    row["weekday"] == entry["weekday"]
                    and row["start_time"] < entry["end_time"]
                    and row["end_time"] > entry["start_time"]
                    for row in existing
                )
                if conflict:
                    self._send_error_json(
                        409,
                        "L’import crée un chevauchement avec un cours déjà présent dans votre planning.",
                    )
                    return
                activity_conflict = any(
                    date.fromisoformat(activity["activity_date"]).weekday() == entry["weekday"]
                    and activity["start_time"] < entry["end_time"]
                    and activity["end_time"] > entry["start_time"]
                    for activity in activities
                )
                if activity_conflict:
                    self._send_error_json(
                        409,
                        "L’import crée un chevauchement avec une activité déjà présente dans votre planning.",
                    )
                    return

            imported_count = 0
            for entry in entries:
                key = (
                    entry["weekday"],
                    entry["course_name"],
                    entry["start_time"],
                    entry["end_time"],
                    entry["room"],
                )
                if key in existing_keys:
                    continue
                connection.execute(
                    """
                    INSERT INTO day_planner_classes (
                        account_id, cycle_code, weekday, course_name,
                        start_time, end_time, room
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        account["id"],
                        cycle_code,
                        entry["weekday"],
                        entry["course_name"],
                        entry["start_time"],
                        entry["end_time"],
                        entry["room"],
                    ),
                )
                existing_keys.add(key)
                imported_count += 1
        self._send_json(
            200,
            {
                "message": "Emploi du temps ajouté à votre planning.",
                "importedCount": imported_count,
            },
        )

    def _signup(self):
        if not self._rate_allowed("signup", 5, 3600):
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return

        full_name = body.get("fullName", "")
        email = body.get("email", "")
        password = body.get("password", "")
        if not isinstance(full_name, str) or not 2 <= len(full_name.strip()) <= 100:
            self._send_error_json(400, "Le nom doit contenir entre 2 et 100 caractères.")
            return
        full_name = full_name.strip()
        if not isinstance(email, str):
            self._send_error_json(400, "Adresse e-mail invalide.")
            return
        email = normalize_email(email)
        if not valid_email(email):
            self._send_error_json(400, "Adresse e-mail invalide.")
            return
        if not isinstance(password, str) or not 12 <= len(password) <= 128:
            self._send_error_json(400, "Le mot de passe doit contenir entre 12 et 128 caractères.")
            return

        with database() as connection:
            connection.execute(
                """
                INSERT INTO admins (full_name, email, password_hash, status, created_at)
                VALUES (?, ?, ?, 'pending', ?)
                ON CONFLICT DO NOTHING
                """,
                (
                    full_name,
                    email,
                    hash_password(password),
                    datetime.now(timezone.utc),
                )
            )
        self._send_json(
            202,
            {"message": "Demande reçue. Un administrateur doit approuver le compte."},
        )

    def _login(self):
        if not self._rate_allowed("login", 10, 900):
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return

        email = normalize_email(str(body.get("email", "")))
        password = body.get("password", "")
        if not isinstance(password, str) or len(password) > 128:
            password = ""
        with database() as connection:
            admin = connection.execute(
                "SELECT id, full_name, email, password_hash, status FROM admins WHERE email = ?",
                (email,),
            ).fetchone()

        encoded_hash = admin["password_hash"] if admin else (
            "00112233445566778899aabbccddeeff$" + ("00" * 32)
        )
        password_valid = verify_password(password, encoded_hash)
        if not admin or admin["status"] != "approved" or not password_valid:
            self._send_error_json(401, "Identifiants invalides ou compte en attente d’approbation.")
            return

        token = secrets.token_urlsafe(48)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        expires_at = int(time.time()) + SESSION_HOURS * 3600
        with database() as connection:
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (int(time.time()),))
            connection.execute(
                "INSERT INTO sessions (token_hash, admin_id, expires_at) VALUES (?, ?, ?)",
                (token_hash, admin["id"], expires_at),
            )
        self._send_json(
            200,
            {"admin": {"id": admin["id"], "full_name": admin["full_name"], "email": admin["email"]}},
            {"Set-Cookie": self._cookie(token, SESSION_HOURS * 3600)},
        )

    def _logout(self):
        admin = self._require_admin()
        if not admin:
            return
        token = self._session_token()
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        with database() as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        self._send_json(
            200,
            {"message": "Déconnexion effectuée."},
            {"Set-Cookie": self._cookie("", 0)},
        )

    def _account_login(self):
        if not self._rate_allowed("account_login", 10, 900):
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return

        email = normalize_email(str(body.get("email", "")))
        password = body.get("password", "")
        if not isinstance(password, str) or len(password) > 128:
            password = ""
        with database() as connection:
            account = connection.execute(
                "SELECT id, full_name, email, password_hash, status FROM accounts WHERE email = ?",
                (email,),
            ).fetchone()

        encoded_hash = account["password_hash"] if account else (
            "00112233445566778899aabbccddeeff$" + ("00" * 32)
        )
        password_valid = verify_password(password, encoded_hash)
        if not account or account["status"] != "active" or not password_valid:
            self._send_error_json(401, "Identifiants utilisateur invalides ou compte inactif.")
            return

        token = secrets.token_urlsafe(48)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        expires_at = int(time.time()) + SESSION_HOURS * 3600
        with database() as connection:
            connection.execute(
                "DELETE FROM account_sessions WHERE expires_at <= ?",
                (int(time.time()),),
            )
            connection.execute(
                """
                INSERT INTO account_sessions (token_hash, account_id, expires_at)
                VALUES (?, ?, ?)
                """,
                (token_hash, account["id"], expires_at),
            )
        self._send_json(
            200,
            {"account": {"id": account["id"], "full_name": account["full_name"], "email": account["email"]}},
            {"Set-Cookie": self._cookie(token, SESSION_HOURS * 3600, "campus_account_session")},
        )

    def _create_account(self):
        if not self._require_admin():
            return
        if not self._rate_allowed("create_account", 10, 3600):
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return

        full_name = body.get("fullName", "")
        email = body.get("email", "")
        password = body.get("password", "")
        if not isinstance(full_name, str) or not 2 <= len(full_name.strip()) <= 100:
            self._send_error_json(400, "Le nom doit contenir entre 2 et 100 caractères.")
            return
        full_name = full_name.strip()
        if not isinstance(email, str):
            self._send_error_json(400, "Adresse e-mail invalide.")
            return
        email = normalize_email(email)
        if not valid_email(email):
            self._send_error_json(400, "Adresse e-mail invalide.")
            return
        if not isinstance(password, str) or not 12 <= len(password) <= 128:
            self._send_error_json(400, "Le mot de passe doit contenir entre 12 et 128 caractères.")
            return

        with database() as connection:
            cursor = connection.execute(
                """
                INSERT INTO accounts (full_name, email, password_hash, status)
                VALUES (?, ?, ?, 'active')
                ON CONFLICT DO NOTHING
                RETURNING id, full_name, email
                """,
                (full_name, email, hash_password(password)),
            )
            account = cursor.fetchone()
        if not account:
            self._send_error_json(409, "Cette adresse e-mail est déjà utilisée.")
            return

        self._send_json(
            201,
            {
                "message": "Compte utilisateur créé.",
                "account": dict(account),
            },
        )

    def _account_logout(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        token = self._session_token("campus_account_session")
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        with database() as connection:
            connection.execute(
                "DELETE FROM account_sessions WHERE token_hash = ?",
                (token_hash,),
            )
        self._send_json(
            200,
            {"message": "Déconnexion effectuée."},
            {"Set-Cookie": self._cookie("", 0, "campus_account_session")},
        )

    def _update_account_profile(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return

        full_name = body.get("fullName")
        email = body.get("email")
        current_password = body.get("currentPassword", "")
        new_password = body.get("newPassword", "")
        if not isinstance(full_name, str) or not 2 <= len(full_name.strip()) <= 100:
            self._send_error_json(400, "Le nom doit contenir entre 2 et 100 caractères.")
            return
        full_name = full_name.strip()
        if not isinstance(email, str):
            self._send_error_json(400, "Adresse e-mail invalide.")
            return
        email = normalize_email(email)
        if not valid_email(email):
            self._send_error_json(400, "Adresse e-mail invalide.")
            return
        if not isinstance(current_password, str) or len(current_password) > 128:
            self._send_error_json(400, "Mot de passe actuel invalide.")
            return
        if not isinstance(new_password, str):
            self._send_error_json(400, "Le mot de passe doit contenir entre 12 et 128 caractères.")
            return
        if new_password and not 12 <= len(new_password) <= 128:
            self._send_error_json(400, "Le mot de passe doit contenir entre 12 et 128 caractères.")
            return

        email_changed = email.casefold() != account["email"].casefold()
        password_changed = bool(new_password)
        requires_password = email_changed or password_changed
        if requires_password and not current_password:
            self._send_error_json(
                400,
                "Mot de passe actuel requis pour modifier l’e-mail ou le mot de passe.",
            )
            return
        if requires_password and not self._rate_allowed("account_profile", 10, 900):
            return

        with database() as connection:
            stored_account = connection.execute(
                "SELECT password_hash FROM accounts WHERE id = ? AND status = 'active'",
                (account["id"],),
            ).fetchone()
            if not stored_account:
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            if requires_password and not verify_password(
                current_password, stored_account["password_hash"]
            ):
                self._send_error_json(401, "Mot de passe actuel incorrect.")
                return
            if email_changed:
                existing = connection.execute(
                    "SELECT id FROM accounts WHERE LOWER(email) = LOWER(?) AND id <> ?",
                    (email, account["id"]),
                ).fetchone()
                if existing:
                    self._send_error_json(409, "Cette adresse e-mail est déjà utilisée.")
                    return

            password_hash = (
                hash_password(new_password)
                if password_changed
                else stored_account["password_hash"]
            )
            cursor = connection.execute(
                """
                UPDATE accounts
                SET full_name = ?, email = ?, password_hash = ?
                WHERE id = ? AND status = 'active'
                """,
                (full_name, email, password_hash, account["id"]),
            )
            if cursor.rowcount != 1:
                self._send_error_json(401, "Connexion utilisateur requise.")
                return
            if password_changed:
                token = self._session_token("campus_account_session")
                token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
                connection.execute(
                    "DELETE FROM account_sessions WHERE account_id = ? AND token_hash <> ?",
                    (account["id"], token_hash),
                )

        self._send_json(
            200,
            {"account": {"id": account["id"], "full_name": full_name, "email": email}},
        )

    def _approve_request(self):
        admin = self._require_admin()
        if not admin:
            return
        if not self._rate_allowed("approve", 60, 3600):
            return
        try:
            body = self._read_json()
            request_id = int(body.get("requestId"))
        except (ValueError, TypeError) as exc:
            self._send_error_json(400, "Identifiant de demande invalide.")
            return
        try:
            with database() as connection:
                request = connection.execute(
                    "SELECT full_name, email FROM admins WHERE id = ? AND status = 'pending'",
                    (request_id,),
                ).fetchone()
                if not request:
                    self._send_error_json(404, "Demande introuvable ou déjà traitée.")
                    return
                cursor = connection.execute(
                    """
                    UPDATE admins
                    SET status = 'approved'
                    WHERE id = ? AND status = 'pending'
                        AND NOT EXISTS (
                            SELECT 1 FROM admin_request_decisions
                            WHERE admin_request_decisions.admin_id = admins.id
                        )
                    """,
                    (request_id,),
                )
                if cursor.rowcount != 1:
                    self._send_error_json(404, "Demande introuvable ou déjà traitée.")
                    return
                send_notification_email(
                    request["email"],
                    "Votre compte administrateur Acadex a été accepté",
                    "Bonjour {},\n\n"
                    "Votre demande de compte administrateur a été acceptée. "
                    "Vous pouvez maintenant vous connecter à Acadex.\n\n"
                    "Acadex".format(request["full_name"]),
                )
        except RuntimeError as exc:
            self.log_error("Unable to send administrator acceptance email: %s", exc)
            self._send_error_json(503, "Impossible d’envoyer l’e-mail de confirmation.")
            return
        self._send_json(200, {"message": "Compte administrateur approuvé."})

    def _reject_request(self):
        admin = self._require_admin()
        if not admin:
            return
        try:
            body = self._read_json()
            request_id = int(body.get("requestId"))
        except (ValueError, TypeError) as exc:
            self._send_error_json(400, "Identifiant de demande invalide.")
            return
        with database() as connection:
            request = connection.execute(
                "SELECT id FROM admins WHERE id = ? AND status = 'pending'",
                (request_id,),
            ).fetchone()
            if not request:
                self._send_error_json(404, "Demande introuvable ou déjà traitée.")
                return
            cursor = connection.execute(
                """
                INSERT INTO admin_request_decisions (admin_id, decision, created_at)
                VALUES (?, 'rejected', ?)
                ON CONFLICT DO NOTHING
                """,
                (request_id, datetime.now(timezone.utc)),
            )
        if cursor.rowcount != 1:
            self._send_error_json(404, "Demande introuvable ou déjà traitée.")
            return
        self._send_json(200, {"message": "Compte administrateur refusé."})

    def _resolve_report(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
            report_id = int(body.get("reportId"))
        except (ValueError, TypeError) as exc:
            self._send_error_json(400, "Identifiant de signalement invalide.")
            return
        with database() as connection:
            cursor = connection.execute(
                "UPDATE reports SET status = 'resolved' WHERE id = ? AND status = 'open'",
                (report_id,),
            )
        if cursor.rowcount != 1:
            self._send_error_json(404, "Signalement introuvable ou déjà résolu.")
            return
        self._send_json(200, {"message": "Signalement marqué comme résolu."})

    def _decide_reservation(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
            reservation_id = int(body.get("reservationId"))
            decision = body.get("decision")
        except (ValueError, TypeError) as exc:
            self._send_error_json(400, "Demande de réservation invalide.")
            return
        if decision not in {"approved", "rejected"}:
            self._send_error_json(400, "Décision de réservation invalide.")
            return
        try:
            with database() as connection:
                reservation = connection.execute(
                    """
                    SELECT room_reservations.room,
                        room_reservations.reservation_date,
                        room_reservations.start_time,
                        room_reservations.end_time,
                        accounts.full_name, accounts.email
                    FROM room_reservations
                    JOIN accounts ON accounts.id = room_reservations.account_id
                    WHERE room_reservations.id = ? AND room_reservations.status = 'pending'
                    """,
                    (reservation_id,),
                ).fetchone()
                if not reservation:
                    self._send_error_json(404, "Demande introuvable ou déjà traitée.")
                    return
                cursor = connection.execute(
                    """
                    UPDATE room_reservations
                    SET status = ?
                    WHERE id = ? AND status = 'pending'
                    """,
                    (decision, reservation_id),
                )
                if cursor.rowcount != 1:
                    self._send_error_json(404, "Demande introuvable ou déjà traitée.")
                    return
                if decision == "approved":
                    send_notification_email(
                        reservation["email"],
                        "Votre réservation Acadex a été confirmée",
                        "Bonjour {},\n\n"
                        "Votre demande de réservation pour {} le {} de {} à {} "
                        "a été confirmée.\n\n"
                        "Acadex".format(
                            reservation["full_name"],
                            reservation["room"],
                            reservation["reservation_date"],
                            reservation["start_time"],
                            reservation["end_time"],
                        ),
                    )
        except RuntimeError as exc:
            self.log_error("Unable to send reservation acceptance email: %s", exc)
            self._send_error_json(503, "Impossible d’envoyer l’e-mail de confirmation.")
            return
        message = (
            "Réservation confirmée."
            if decision == "approved"
            else "Réservation refusée."
        )
        self._send_json(200, {"message": message})

    def _create_report(self):
        if not self._rate_allowed("report", 20, 3600):
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return
        room = body.get("room")
        problem_type = body.get("problemType")
        description = body.get("description", "")
        if not isinstance(room, str) or not is_real_campus_room_name(room):
            self._send_error_json(400, "Salle inconnue.")
            return
        if not isinstance(problem_type, str) or problem_type not in PROBLEM_TYPES:
            self._send_error_json(400, "Type de problème invalide.")
            return
        if not isinstance(description, str):
            self._send_error_json(400, "La description doit être du texte.")
            return
        description = description.strip()
        if not 8 <= len(description) <= 1000:
            self._send_error_json(400, "La description doit contenir entre 8 et 1 000 caractères.")
            return
        with database() as connection:
            cursor = connection.execute(
                """
                INSERT INTO reports (room, problem_type, description, created_at)
                VALUES (?, ?, ?, ?)
                RETURNING id
                """,
                (room, problem_type, description, datetime.now(timezone.utc)),
            )
            report_id = cursor.fetchone()["id"]
        self._send_json(201, {"message": "Signalement transmis à l’administration.", "id": report_id})

    def _science_event_values(self, body):
        title = body.get("title")
        description = body.get("description")
        category = body.get("category")
        location = body.get("location")
        organizer_name = body.get("organizerName")
        organizer_email = body.get("organizerEmail")
        start_at = body.get("startAt")
        end_at = body.get("endAt")
        if not all(isinstance(value, str) for value in (
            title, description, category, location, start_at, end_at
        )):
            raise ValueError("Informations de l’événement invalides.")
        has_organizer_name = "organizerName" in body
        has_organizer_email = "organizerEmail" in body
        if has_organizer_name != has_organizer_email:
            raise ValueError(
                "Le nom et l’e-mail de l’organisateur doivent être renseignés ensemble."
            )
        if has_organizer_name:
            if not isinstance(organizer_name, str) or not isinstance(
                organizer_email, str
            ):
                raise ValueError("Informations de l’événement invalides.")
            organizer_name = organizer_name.strip()
            organizer_email = normalize_email(organizer_email)
            if bool(organizer_name) != bool(organizer_email):
                raise ValueError(
                    "Le nom et l’e-mail de l’organisateur doivent être renseignés ensemble."
                )
            if organizer_name and not 2 <= len(organizer_name) <= 100:
                raise ValueError(
                    "Le nom de l’organisateur doit contenir entre 2 et 100 caractères."
                )
            if organizer_email and not valid_email(organizer_email):
                raise ValueError("Adresse e-mail de l’organisateur invalide.")
        else:
            organizer_name = None
            organizer_email = None
        title = title.strip()
        description = description.strip()
        category = category.strip()
        location = location.strip()
        if not 2 <= len(title) <= 160:
            raise ValueError("Le titre doit contenir entre 2 et 160 caractères.")
        if not 2 <= len(description) <= 1000:
            raise ValueError("La description doit contenir entre 2 et 1 000 caractères.")
        if not 2 <= len(category) <= 80:
            raise ValueError("La catégorie doit contenir entre 2 et 80 caractères.")
        if not 2 <= len(location) <= 160:
            raise ValueError("Le lieu doit contenir entre 2 et 160 caractères.")
        try:
            start = datetime.fromisoformat(start_at.replace("Z", "+00:00"))
            end = datetime.fromisoformat(end_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Dates de l’événement invalides.") from exc
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        if end <= start:
            raise ValueError("La fin doit être après le début.")
        return (
            title,
            description,
            category,
            location,
            organizer_name,
            organizer_email,
            start,
            end,
        )

    def _save_club(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        club_id = body.get("clubId")
        name = body.get("name")
        category = body.get("category")
        description = body.get("description")
        meeting_location = body.get("meetingLocation")
        meeting_schedule = body.get("meetingSchedule")
        contact_name = body.get("contactName", "")
        contact_email = body.get("contactEmail", "")
        course_keywords = body.get("courseKeywords", [])
        if (
            (club_id is not None and (type(club_id) is not int or club_id < 1))
            or not isinstance(name, str)
            or not 2 <= len(name.strip()) <= 150
            or not isinstance(category, str)
            or not 2 <= len(category.strip()) <= 80
            or not isinstance(description, str)
            or not 2 <= len(description.strip()) <= 1000
            or not isinstance(meeting_location, str)
            or not 2 <= len(meeting_location.strip()) <= 200
            or not isinstance(meeting_schedule, str)
            or not 2 <= len(meeting_schedule.strip()) <= 200
            or not isinstance(contact_name, str)
            or not isinstance(contact_email, str)
            or not isinstance(course_keywords, list)
        ):
            self._send_error_json(400, "Informations du club invalides.")
            return
        name = name.strip()
        category = category.strip()
        description = description.strip()
        meeting_location = meeting_location.strip()
        meeting_schedule = meeting_schedule.strip()
        contact_name = contact_name.strip()
        contact_email = contact_email.strip()
        if contact_email and not valid_email(contact_email):
            self._send_error_json(400, "Adresse e-mail du club invalide.")
            return
        normalized_keywords = []
        for keyword in course_keywords:
            if isinstance(keyword, str) and 2 <= len(keyword.strip()) <= 80:
                normalized = keyword.strip()
                if normalized not in normalized_keywords:
                    normalized_keywords.append(normalized)
        normalized_name = unicodedata.normalize("NFKD", name)
        slug = re.sub(r"[^a-z0-9]+", "-", normalized_name.encode("ascii", "ignore").decode("ascii").lower()).strip("-")
        if not slug:
            self._send_error_json(400, "Nom de club invalide.")
            return
        now = datetime.now(timezone.utc)
        with database() as connection:
            existing = None
            if club_id is not None:
                existing_cursor = connection.execute(
                    "SELECT id, name FROM clubs WHERE id = ?",
                    (club_id,),
                )
                existing = existing_cursor.fetchone()
                existing_cursor.close()
                if not existing:
                    self._send_error_json(404, "Club introuvable.")
                    return
                duplicate_cursor = connection.execute(
                    "SELECT id FROM clubs WHERE LOWER(name) = LOWER(?) AND id != ?",
                    (name, club_id),
                )
                duplicate_name = duplicate_cursor.fetchone()
                duplicate_cursor.close()
                if duplicate_name:
                    self._send_error_json(409, "Un club porte déjà ce nom.")
                    return
                old_name = existing["name"]
                connection.execute(
                    """
                    UPDATE clubs
                    SET slug = ?, name = ?, category = ?, description = ?,
                        meeting_location = ?, meeting_schedule = ?, contact_name = ?,
                        contact_email = ?, course_keywords = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        slug,
                        name,
                        category,
                        description,
                        meeting_location,
                        meeting_schedule,
                        contact_name,
                        contact_email,
                        json.dumps(normalized_keywords, ensure_ascii=False),
                        now,
                        club_id,
                    ),
                )
                if old_name != name:
                    connection.execute(
                        "UPDATE science_events SET category = ?, updated_at = ? WHERE category = ?",
                        (name, now, old_name),
                    )
                saved_id = club_id
            else:
                duplicate_name_cursor = connection.execute(
                    "SELECT id FROM clubs WHERE LOWER(name) = LOWER(?)",
                    (name,),
                )
                duplicate_name = duplicate_name_cursor.fetchone()
                duplicate_name_cursor.close()
                duplicate_slug_cursor = connection.execute(
                    "SELECT id FROM clubs WHERE slug = ?",
                    (slug,),
                )
                duplicate_slug = duplicate_slug_cursor.fetchone()
                duplicate_slug_cursor.close()
                if duplicate_name or duplicate_slug:
                    self._send_error_json(409, "Un club porte déjà ce nom.")
                    return
                cursor = connection.execute(
                    """
                    INSERT INTO clubs (
                        slug, name, category, description, meeting_location,
                        meeting_schedule, contact_name, contact_email,
                        course_keywords, status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
                    RETURNING id
                    """,
                    (
                        slug,
                        name,
                        category,
                        description,
                        meeting_location,
                        meeting_schedule,
                        contact_name,
                        contact_email,
                        json.dumps(normalized_keywords, ensure_ascii=False),
                        now,
                        now,
                    ),
                )
                if connection.postgres:
                    saved_id = cursor.fetchone()["id"]
                    cursor.close()
                else:
                    saved_id = cursor.lastrowid
                    cursor.close()
        self._send_json(
            200,
            {
                "message": "Club enregistré.",
                "club": {"id": saved_id, "name": name, "category": category},
            },
        )

    def _delete_club(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
        except ValueError as error:
            self._send_error_json(400, str(error))
            return
        club_id = body.get("clubId")
        if type(club_id) is not int or club_id < 1:
            self._send_error_json(400, "Identifiant de club invalide.")
            return
        with database() as connection:
            club_cursor = connection.execute(
                "SELECT id, name FROM clubs WHERE id = ?",
                (club_id,),
            )
            club = club_cursor.fetchone()
            club_cursor.close()
            if not club:
                self._send_error_json(404, "Club introuvable.")
                return
            connection.execute(
                "DELETE FROM science_events WHERE category = ?",
                (club["name"],),
            )
            connection.execute(
                "DELETE FROM clubs WHERE id = ?",
                (club_id,),
            )
        self._send_json(200, {"message": "Club supprimé."})

    def _update_science_event(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
            event_id = int(body.get("eventId"))
            values = self._science_event_values(body)
        except (ValueError, TypeError) as exc:
            self._send_error_json(400, str(exc))
            return
        with database() as connection:
            cursor = connection.execute(
                """
                UPDATE science_events
                SET title = ?, description = ?, category = ?, location = ?,
                    organizer_name = COALESCE(?, organizer_name),
                    organizer_email = COALESCE(?, organizer_email),
                    start_at = ?, end_at = ?, status = 'scheduled', updated_at = ?
                WHERE id = ?
                """,
                (*values, datetime.now(timezone.utc), event_id),
            )
        if cursor.rowcount != 1:
            self._send_error_json(404, "Événement introuvable.")
            return
        self._send_json(200, {"message": "Événement mis à jour."})

    def _cancel_science_event(self):
        if not self._require_admin():
            return
        try:
            body = self._read_json()
            event_id = int(body.get("eventId"))
        except (ValueError, TypeError) as exc:
            self._send_error_json(400, "Identifiant d’événement invalide.")
            return
        with database() as connection:
            cursor = connection.execute(
                """
                UPDATE science_events
                SET status = 'cancelled', updated_at = ?
                WHERE id = ? AND status = 'scheduled'
                """,
                (datetime.now(timezone.utc), event_id),
            )
        if cursor.rowcount != 1:
            self._send_error_json(404, "Événement introuvable ou déjà annulé.")
            return
        self._send_json(200, {"message": "Événement annulé."})

    def _create_room_reservation(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        if not self._rate_allowed("room_reservation", 10, 3600):
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return

        room = body.get("room")
        reservation_date = body.get("date")
        start_time = body.get("startTime")
        end_time = body.get("endTime")
        description = body.get("description")
        if not isinstance(room, str) or not is_real_campus_room_name(room):
            self._send_error_json(400, "Salle inconnue.")
            return
        if not all(
            isinstance(value, str)
            for value in (reservation_date, start_time, end_time)
        ):
            self._send_error_json(400, "Date et horaires de réservation invalides.")
            return
        try:
            parsed_date = date.fromisoformat(reservation_date)
            parsed_start = datetime.strptime(start_time, "%H:%M").time()
            parsed_end = datetime.strptime(end_time, "%H:%M").time()
        except ValueError:
            self._send_error_json(400, "Date et horaires de réservation invalides.")
            return
        if (
            parsed_date.isoformat() != reservation_date
            or parsed_date < date.today()
            or parsed_start.strftime("%H:%M") != start_time
            or parsed_end.strftime("%H:%M") != end_time
            or parsed_start >= parsed_end
        ):
            self._send_error_json(400, "Date et horaires de réservation invalides.")
            return
        if not isinstance(description, str):
            self._send_error_json(400, "La justification doit être du texte.")
            return
        description = description.strip()
        if not 8 <= len(description) <= 1000:
            self._send_error_json(
                400, "La justification doit contenir entre 8 et 1 000 caractères."
            )
            return

        with database() as connection:
            cursor = connection.execute(
                """
                INSERT INTO room_reservations (
                    account_id, room, reservation_date, start_time, end_time,
                    description, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    account["id"],
                    room,
                    reservation_date,
                    start_time,
                    end_time,
                    description,
                    datetime.now(timezone.utc),
                ),
            )
            reservation_id = cursor.fetchone()["id"]
        self._send_json(
            201,
            {
                "message": "Votre demande de réservation a été transmise à l’administration.",
                "id": reservation_id,
            },
        )

    def _add_day_planner_class(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return

        cycle_code = body.get("cycleCode")
        weekday = body.get("weekday")
        course_name = body.get("courseName")
        start_time = body.get("startTime")
        end_time = body.get("endTime")
        room = body.get("room")
        if (
            not isinstance(cycle_code, str)
            or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
            or type(weekday) is not int
            or weekday not in range(7)
            or not isinstance(course_name, str)
            or not isinstance(room, str)
            or not is_planner_time(start_time)
            or not is_planner_time(end_time)
        ):
            self._send_error_json(400, "Informations de cours invalides.")
            return
        if start_time >= end_time:
            self._send_error_json(
                400, "L'heure de fin doit être après l'heure de début."
            )
            return
        course_name = course_name.strip()
        room = room.strip()
        if not 1 <= len(course_name) <= 120 or len(room) > 120:
            self._send_error_json(400, "Le cours ou la salle dépasse la longueur autorisée.")
            return

        with database() as connection:
            cycle = connection.execute(
                "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                (cycle_code,),
            ).fetchone()
            if not cycle:
                self._send_error_json(404, "Cycle de formation introuvable.")
                return
            conflict = connection.execute(
                """
                SELECT id FROM day_planner_classes
                WHERE account_id = ? AND cycle_code = ? AND weekday = ?
                    AND start_time < ? AND end_time > ?
                LIMIT 1
                """,
                (account["id"], cycle_code, weekday, end_time, start_time),
            ).fetchone()
            if conflict:
                self._send_error_json(409, "Ce cours chevauche un autre cours.")
                return
            activities = connection.execute(
                """
                SELECT activity_date, start_time, end_time
                FROM day_planner_activities
                WHERE account_id = ? AND cycle_code = ?
                """,
                (account["id"], cycle_code),
            ).fetchall()
            if any(
                date.fromisoformat(activity["activity_date"]).weekday() == weekday
                and activity["start_time"] < end_time
                and activity["end_time"] > start_time
                for activity in activities
            ):
                self._send_error_json(
                    409, "Ce cours chevauche une activité déjà planifiée."
                )
                return
            cursor = connection.execute(
                """
                INSERT INTO day_planner_classes (
                    account_id, cycle_code, weekday, course_name, start_time, end_time, room
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    account["id"],
                    cycle_code,
                    weekday,
                    course_name,
                    start_time,
                    end_time,
                    room,
                ),
            )
            class_id = cursor.fetchone()["id"]
        self._send_json(
            201,
            {
                "classEntry": {
                    "id": class_id,
                    "cycle_code": cycle_code,
                    "weekday": weekday,
                    "course_name": course_name,
                    "start_time": start_time,
                    "end_time": end_time,
                    "room": room,
                }
            },
        )

    def _delete_day_planner_class(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return
        class_id = body.get("id")
        if type(class_id) is not int or class_id < 1:
            self._send_error_json(400, "Identifiant de cours invalide.")
            return
        with database() as connection:
            cursor = connection.execute(
                "DELETE FROM day_planner_classes WHERE id = ? AND account_id = ?",
                (class_id, account["id"]),
            )
        if cursor.rowcount != 1:
            self._send_error_json(404, "Cours introuvable.")
            return
        self._send_json(200, {"message": "Cours supprimé du planning."})

    def _add_day_planner_activity(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return

        cycle_code = body.get("cycleCode")
        activity_type = body.get("activityType")
        category = body.get("category")
        title = body.get("title")
        activity_date = body.get("activityDate")
        start_time = body.get("startTime")
        end_time = body.get("endTime")
        location = body.get("location")
        if (
            not isinstance(cycle_code, str)
            or not re.fullmatch(r"[a-z0-9-]{1,60}", cycle_code)
            or not isinstance(activity_type, str)
            or activity_type not in {"club", "event"}
            or not isinstance(category, str)
            or not isinstance(title, str)
            or not isinstance(activity_date, str)
            or not is_planner_time(start_time)
            or not is_planner_time(end_time)
            or not isinstance(location, str)
            or start_time >= end_time
        ):
            self._send_error_json(400, "Informations d’activité invalides.")
            return
        try:
            parsed_date = date.fromisoformat(activity_date)
            parsed_start = datetime.strptime(start_time, "%H:%M").time()
        except ValueError:
            self._send_error_json(400, "Date d’activité invalide.")
            return
        category = category.strip()
        title = title.strip()
        location = location.strip()
        if (
            parsed_date.isoformat() != activity_date
            or datetime.combine(parsed_date, parsed_start) < datetime.now()
            or not 1 <= len(category) <= 100
            or not 1 <= len(title) <= 150
            or not 1 <= len(location) <= 200
        ):
            self._send_error_json(400, "Informations d’activité invalides.")
            return

        weekday = parsed_date.weekday()
        with database() as connection:
            cycle = connection.execute(
                "SELECT cycle_code FROM study_cycles WHERE cycle_code = ?",
                (cycle_code,),
            ).fetchone()
            if not cycle:
                self._send_error_json(404, "Cycle de formation introuvable.")
                return
            duplicate = connection.execute(
                """
                SELECT id FROM day_planner_activities
                WHERE account_id = ? AND cycle_code = ? AND title = ?
                  AND activity_date = ? AND start_time = ?
                LIMIT 1
                """,
                (account["id"], cycle_code, title, activity_date, start_time),
            ).fetchone()
            if duplicate:
                self._send_error_json(409, "Cette annonce est déjà ajoutée à votre planning.")
                return
            class_conflict = connection.execute(
                """
                SELECT id FROM day_planner_classes
                WHERE account_id = ? AND cycle_code = ? AND weekday = ?
                    AND start_time < ? AND end_time > ?
                LIMIT 1
                """,
                (account["id"], cycle_code, weekday, end_time, start_time),
            ).fetchone()
            activity_conflict = connection.execute(
                """
                SELECT id FROM day_planner_activities
                WHERE account_id = ? AND cycle_code = ? AND activity_date = ?
                    AND start_time < ? AND end_time > ?
                LIMIT 1
                """,
                (
                    account["id"],
                    cycle_code,
                    activity_date,
                    end_time,
                    start_time,
                ),
            ).fetchone()
            if class_conflict:
                self._send_error_json(
                    409, "Cette annonce chevauche un cours de votre emploi du temps."
                )
                return
            if activity_conflict:
                self._send_error_json(
                    409, "Cette annonce chevauche une activité déjà planifiée."
                )
                return
            cursor = connection.execute(
                """
                INSERT INTO day_planner_activities (
                    account_id, cycle_code, activity_type, category, title,
                    activity_date, start_time, end_time, location
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    account["id"],
                    cycle_code,
                    activity_type,
                    category,
                    title,
                    activity_date,
                    start_time,
                    end_time,
                    location,
                ),
            )
            activity_id = cursor.fetchone()["id"]
        self._send_json(
            201,
            {
                "activity": {
                    "id": activity_id,
                    "cycle_code": cycle_code,
                    "activity_type": activity_type,
                    "category": category,
                    "title": title,
                    "activity_date": activity_date,
                    "start_time": start_time,
                    "end_time": end_time,
                    "location": location,
                }
            },
        )

    def _delete_day_planner_activity(self):
        account = self._current_account()
        if not account:
            self._send_error_json(401, "Connexion utilisateur requise.")
            return
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_error_json(400, str(exc))
            return
        activity_id = body.get("id")
        if type(activity_id) is not int or activity_id < 1:
            self._send_error_json(400, "Identifiant d’activité invalide.")
            return
        with database() as connection:
            cursor = connection.execute(
                "DELETE FROM day_planner_activities WHERE id = ? AND account_id = ?",
                (activity_id, account["id"]),
            )
        if cursor.rowcount != 1:
            self._send_error_json(404, "Activité introuvable.")
            return
        self._send_json(200, {"message": "Activité supprimée du planning."})

    def do_HEAD(self):
        path = urlsplit(self.path).path
        if path in STATIC_FILES:
            file_path, content_type = STATIC_FILES[path]
            if not file_path.is_file():
                self._send_error_json(404, "Ressource introuvable.")
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(file_path.stat().st_size))
            self.send_header("Cache-Control", "no-cache")
            self._security_headers()
            self.end_headers()
            return
        self._send_error_json(404, "Ressource introuvable.")


class VercelCampusHandler(CampusHandler):
    def setup(self):
        _initialize_vercel_database()
        super().setup()


handler = VercelCampusHandler


def create_initial_admin():
    initialize_database()
    email = normalize_email(input("E-mail de l’administrateur initial : "))
    full_name = input("Nom complet : ").strip()
    password = ""
    confirmation = ""
    while len(password) < 12:
        password = getpass.getpass("Mot de passe (12 caractères minimum) : ")
        if len(password) < 12:
            print("Le mot de passe est trop court.", file=sys.stderr)
    confirmation = getpass.getpass("Confirmer le mot de passe : ")
    if password != confirmation:
        raise SystemExit("Les mots de passe ne correspondent pas.")
    if not valid_email(email) or not 2 <= len(full_name) <= 100:
        raise SystemExit("Nom ou adresse e-mail invalide.")
    with database() as connection:
        if connection.postgres:
            connection.execute("LOCK TABLE admins IN EXCLUSIVE MODE")
        else:
            connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT COUNT(*) AS count FROM admins WHERE status = 'approved'"
        ).fetchone()["count"]
        if existing:
            raise SystemExit("Un administrateur existe déjà. Les comptes suivants doivent être approuvés depuis l’espace admin.")
        connection.execute(
            """
            INSERT INTO admins (full_name, email, password_hash, status, created_at)
            VALUES (?, ?, ?, 'approved', ?)
            """,
            (full_name, email, hash_password(password), datetime.now(timezone.utc)),
        )
    print("Compte administrateur initial créé.")


def serve(host, port):
    validate_resource_storage_configuration()
    initialize_database()
    server = ThreadingHTTPServer((host, port), CampusHandler)
    server.daemon_threads = True
    server.secure_cookie = os.environ.get("CAMPUS_COOKIE_SECURE") == "1"
    print("Acadex : http://{}:{}".format(host, port))
    print("Arrêtez le serveur avec Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
    finally:
        server.server_close()
        close_database_pool()


def main():
    parser = argparse.ArgumentParser(description="Serveur local Acadex")
    parser.add_argument("command", nargs="?", choices=("serve", "create-admin"), default="serve")
    parser.add_argument("--host", default=os.environ.get("CAMPUS_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("CAMPUS_PORT", "8000")))
    args = parser.parse_args()
    if args.command == "create-admin":
        create_initial_admin()
    else:
        serve(args.host, args.port)


if __name__ == "__main__":
    main()
