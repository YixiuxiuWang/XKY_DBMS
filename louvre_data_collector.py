#!/usr/bin/env python3
"""
Small, safe Louvre data collector for a DBMS course project.

It collects real artwork records from collections.louvre.fr JSON pages and
generates realistic business data for a museum management system. The default
limit is intentionally small so a test run never downloads the whole site.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html.parser
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable


BASE_URL = "https://collections.louvre.fr"
DEFAULT_LIMIT = 300
SAFETY_LIMIT = 300
REQUEST_TIMEOUT_SECONDS = 30

TABLE_FIELDS = {
    "artworks": [
        "artwork_id",
        "ark_id",
        "source_url",
        "title",
        "display_date",
        "start_year",
        "end_year",
        "collection_id",
        "room_id",
        "dimensions",
        "description",
        "image_url",
    ],
    "artists": ["artist_id", "name", "birth_year", "death_year", "nationality", "bio"],
    "artwork_artists": ["artwork_id", "artist_id", "role"],
    "collections": ["collection_id", "collection_name", "description"],
    "rooms": ["room_id", "room_name", "location", "floor", "description"],
    "materials": ["material_id", "name", "material_type"],
    "artwork_materials": ["artwork_id", "material_id"],
    "exhibitions": ["exhibition_id", "title", "venue", "start_date", "end_date", "description"],
    "artwork_exhibitions": ["artwork_id", "exhibition_id"],
    "loans": ["loan_id", "artwork_id", "borrower_museum", "loan_date", "return_date", "condition_notes"],
    "users": ["user_id", "name", "email", "password_hash", "user_type"],
    "ticket_orders": [
        "order_id",
        "user_id",
        "order_date",
        "visit_date",
        "quantity",
        "total_price",
        "payment_status",
    ],
    "reviews": ["review_id", "user_id", "artwork_id", "rating", "comment", "review_date"],
}


class LouvreLinkParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.paths: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        attrs_dict = dict(attrs)
        href = attrs_dict.get("href")
        if href:
            path = normalize_artwork_path(href)
            if path:
                self.paths.append(path)


def stable_id(value: str, prefix: int = 0) -> int:
    digest = hashlib.sha1(value.strip().lower().encode("utf-8")).hexdigest()
    return prefix + int(digest[:10], 16) % 900_000_000


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.replace("\r", "\n").split())
    return str(value)


def first_value(data: dict[str, Any], keys: Iterable[str]) -> str:
    for key in keys:
        value = clean_text(data.get(key))
        if value:
            return value
    return ""


def normalize_artwork_path(href: str) -> str | None:
    parsed = urllib.parse.urlparse(href)
    path = parsed.path
    if path.startswith("/en/ark:/53355/"):
        path = path[3:]
    if not path.startswith("/ark:/53355/"):
        return None
    if path.endswith(".json"):
        path = path[:-5]
    return path


def extract_artwork_paths(html: str) -> list[str]:
    parser = LouvreLinkParser()
    parser.feed(html)
    seen: set[str] = set()
    unique_paths: list[str] = []
    for path in parser.paths:
        if path not in seen:
            seen.add(path)
            unique_paths.append(path)
    return unique_paths


def artwork_json_url(path: str) -> str:
    normalized = normalize_artwork_path(path) or path
    return f"{BASE_URL}{normalized}.json"


def fetch_url(url: str, retries: int = 3, delay: float = 1.0) -> str:
    headers = {
        "User-Agent": "COMP3013 museum data collector; educational small-batch use",
        "Accept": "text/html,application/json",
    }
    request = urllib.request.Request(url, headers=headers)
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                return response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(delay * attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def fetch_search_page(page: int, per_page: int = 100) -> str:
    query = urllib.parse.urlencode({"page": page, "limit": per_page})
    return fetch_url(f"{BASE_URL}/en/recherche?{query}")


def fetch_artwork_json(path: str) -> dict[str, Any]:
    return json.loads(fetch_url(artwork_json_url(path)))


def collect_artworks(limit: int, delay: float = 0.5, per_page: int = 100) -> list[dict[str, Any]]:
    artworks: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    page = 1

    while len(artworks) < limit:
        html = fetch_search_page(page, per_page=per_page)
        paths = [path for path in extract_artwork_paths(html) if path not in seen_paths]
        if not paths:
            break

        for path in paths:
            if len(artworks) >= limit:
                break
            seen_paths.add(path)
            try:
                artworks.append(fetch_artwork_json(path))
            except (json.JSONDecodeError, RuntimeError) as exc:
                print(f"skip {path}: {exc}")
            time.sleep(delay)
        page += 1
        time.sleep(delay)

    return artworks


def extract_years(data: dict[str, Any]) -> tuple[Any, Any]:
    dates = data.get("dateCreated")
    if isinstance(dates, list) and dates:
        first = dates[0] if isinstance(dates[0], dict) else {}
        return first.get("startYear", ""), first.get("endYear", "")
    return "", ""


def extract_dimensions(data: dict[str, Any]) -> str:
    dimensions = data.get("dimension")
    if not isinstance(dimensions, list):
        return ""
    values = []
    for item in dimensions:
        if isinstance(item, dict):
            value = first_value(item, ["displayDimension", "value"])
            if value:
                values.append(value)
    return "; ".join(values)


def extract_image_url(data: dict[str, Any]) -> str:
    images = data.get("image")
    if isinstance(images, list) and images and isinstance(images[0], dict):
        return first_value(images[0], ["urlImage", "urlThumbnail"])
    return ""


def extract_materials(data: dict[str, Any]) -> list[tuple[str, str]]:
    materials: list[tuple[str, str]] = []
    index = data.get("index")
    if isinstance(index, dict):
        for key, material_type in [("material", "material"), ("technic", "technic")]:
            for item in index.get(key, []) or []:
                if isinstance(item, dict):
                    name = clean_text(item.get("value"))
                    if name:
                        materials.append((name, material_type))

    raw = clean_text(data.get("materialsAndTechniques"))
    for part in raw.replace("Technique :", "\nTechnique :").replace("Matériau :", "\nMatériau :").split("\n"):
        if ":" not in part:
            continue
        label, value = part.split(":", 1)
        name = clean_text(value)
        if not name:
            continue
        material_type = "technic" if "technique" in label.lower() else "material"
        materials.append((name, material_type))

    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str]] = []
    for name, material_type in materials:
        key = (name.lower(), material_type)
        if key not in seen:
            seen.add(key)
            unique.append((name, material_type))
    return unique


def transform_artwork(data: dict[str, Any], fallback_id: int) -> dict[str, list[dict[str, Any]]]:
    rows = {table: [] for table in TABLE_FIELDS}
    artwork_id = fallback_id
    ark_id = first_value(data, ["arkId"])
    collection_name = first_value(data, ["collection"]) or "Unknown collection"
    collection_id = stable_id(collection_name, 100_000_000)
    room_name = first_value(data, ["room", "currentLocation"]) or "Unknown location"
    room_id = stable_id(room_name, 200_000_000)
    start_year, end_year = extract_years(data)

    rows["artworks"].append(
        {
            "artwork_id": artwork_id,
            "ark_id": ark_id,
            "source_url": first_value(data, ["url"]) or artwork_json_url(f"/ark:/53355/{ark_id}"),
            "title": first_value(data, ["title"]) or "Untitled",
            "display_date": first_value(data, ["displayDateCreated"]),
            "start_year": start_year,
            "end_year": end_year,
            "collection_id": collection_id,
            "room_id": room_id,
            "dimensions": extract_dimensions(data),
            "description": first_value(data, ["description", "objectHistory"]),
            "image_url": extract_image_url(data),
        }
    )
    rows["collections"].append(
        {"collection_id": collection_id, "collection_name": collection_name, "description": ""}
    )
    rows["rooms"].append(
        {
            "room_id": room_id,
            "room_name": room_name,
            "location": first_value(data, ["currentLocation"]),
            "floor": "",
            "description": "",
        }
    )

    creators = data.get("creator") if isinstance(data.get("creator"), list) else []
    for creator in creators:
        if not isinstance(creator, dict):
            continue
        name = first_value(creator, ["value", "name", "label"])
        if not name:
            continue
        artist_id = stable_id(name, 300_000_000)
        rows["artists"].append(
            {
                "artist_id": artist_id,
                "name": name,
                "birth_year": first_value(creator, ["birthYear", "birth_year"]),
                "death_year": first_value(creator, ["deathYear", "death_year"]),
                "nationality": first_value(creator, ["nationality"]),
                "bio": first_value(creator, ["description", "bio"]),
            }
        )
        rows["artwork_artists"].append(
            {"artwork_id": artwork_id, "artist_id": artist_id, "role": first_value(creator, ["role"]) or "creator"}
        )

    for name, material_type in extract_materials(data):
        material_id = stable_id(f"{material_type}:{name}", 400_000_000)
        rows["materials"].append({"material_id": material_id, "name": name, "material_type": material_type})
        rows["artwork_materials"].append({"artwork_id": artwork_id, "material_id": material_id})

    exhibitions = data.get("exhibition") if isinstance(data.get("exhibition"), list) else []
    for exhibition in exhibitions:
        if not isinstance(exhibition, dict):
            continue
        title = first_value(exhibition, ["title", "value", "name"])
        if not title:
            continue
        exhibition_id = stable_id(title, 500_000_000)
        rows["exhibitions"].append(
            {
                "exhibition_id": exhibition_id,
                "title": title,
                "venue": first_value(exhibition, ["venue", "place"]),
                "start_date": first_value(exhibition, ["startDate", "dateStart"]),
                "end_date": first_value(exhibition, ["endDate", "dateEnd"]),
                "description": first_value(exhibition, ["dates", "description"]),
            }
        )
        rows["artwork_exhibitions"].append({"artwork_id": artwork_id, "exhibition_id": exhibition_id})

    borrower = first_value(data, ["longTermLoanTo"])
    if borrower:
        rows["loans"].append(
            {
                "loan_id": stable_id(f"{artwork_id}:{borrower}", 600_000_000),
                "artwork_id": artwork_id,
                "borrower_museum": borrower,
                "loan_date": "",
                "return_date": "",
                "condition_notes": "Imported from Louvre longTermLoanTo field",
            }
        )

    return rows


def add_unique(target: list[dict[str, Any]], row: dict[str, Any], key_fields: tuple[str, ...]) -> None:
    key = tuple(clean_text(row.get(field)) for field in key_fields)
    existing = {tuple(clean_text(item.get(field)) for field in key_fields) for item in target}
    if key not in existing:
        target.append(row)


def generate_business_rows(
    artwork_ids: list[int], synthetic_users: int, seed: int
) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    first_names = ["Alex", "Maya", "Leo", "Nina", "Chen", "Sara", "Omar", "Emma", "Noah", "Lina"]
    last_names = ["Martin", "Dubois", "Bernard", "Thomas", "Robert", "Richard", "Petit", "Moreau"]
    statuses = ["paid", "paid", "paid", "pending", "refunded"]
    comments = [
        "Impressive collection and clear label.",
        "Worth seeing again.",
        "The material details are very interesting.",
        "Good context for class research.",
        "Image and description helped me understand the object.",
    ]
    users: list[dict[str, Any]] = []
    orders: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    start = date(2024, 1, 1)

    for user_id in range(1, synthetic_users + 1):
        name = f"{rng.choice(first_names)} {rng.choice(last_names)}"
        users.append(
            {
                "user_id": user_id,
                "name": name,
                "email": f"user{user_id:05d}@museum.example",
                "password_hash": hashlib.sha256(f"user-{user_id}-{seed}".encode("utf-8")).hexdigest(),
                "user_type": "admin" if user_id % 25 == 0 else "visitor",
            }
        )

    for order_id in range(1, synthetic_users * 10 + 1):
        user_id = rng.randint(1, synthetic_users)
        order_date = start + timedelta(days=rng.randint(0, 730))
        quantity = rng.randint(1, 5)
        orders.append(
            {
                "order_id": order_id,
                "user_id": user_id,
                "order_date": order_date.isoformat(),
                "visit_date": (order_date + timedelta(days=rng.randint(1, 60))).isoformat(),
                "quantity": quantity,
                "total_price": f"{quantity * 17.00:.2f}",
                "payment_status": rng.choice(statuses),
            }
        )

    if artwork_ids:
        for review_id in range(1, synthetic_users * 2 + 1):
            reviews.append(
                {
                    "review_id": review_id,
                    "user_id": rng.randint(1, synthetic_users),
                    "artwork_id": rng.choice(artwork_ids),
                    "rating": rng.randint(1, 5),
                    "comment": rng.choice(comments),
                    "review_date": (start + timedelta(days=rng.randint(0, 730))).isoformat(),
                }
            )

    return {"users": users, "ticket_orders": orders, "reviews": reviews}


def build_dataset(
    artwork_jsons: list[dict[str, Any]], synthetic_users: int = 500, seed: int = 42
) -> dict[str, list[dict[str, Any]]]:
    dataset = {table: [] for table in TABLE_FIELDS}
    unique_keys = {
        "artists": ("artist_id",),
        "artwork_artists": ("artwork_id", "artist_id", "role"),
        "collections": ("collection_id",),
        "rooms": ("room_id",),
        "materials": ("material_id",),
        "artwork_materials": ("artwork_id", "material_id"),
        "exhibitions": ("exhibition_id",),
        "artwork_exhibitions": ("artwork_id", "exhibition_id"),
        "loans": ("loan_id",),
    }

    for index, data in enumerate(artwork_jsons, start=1):
        transformed = transform_artwork(data, fallback_id=index)
        dataset["artworks"].extend(transformed["artworks"])
        for table, rows in transformed.items():
            if table == "artworks":
                continue
            for row in rows:
                add_unique(dataset[table], row, unique_keys.get(table, tuple(TABLE_FIELDS[table])))

    business = generate_business_rows(
        [int(row["artwork_id"]) for row in dataset["artworks"]], synthetic_users=synthetic_users, seed=seed
    )
    dataset["users"].extend(business["users"])
    dataset["ticket_orders"].extend(business["ticket_orders"])
    dataset["reviews"].extend(business["reviews"])
    return dataset


def write_dataset(dataset: dict[str, list[dict[str, Any]]], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for table, fields in TABLE_FIELDS.items():
        path = output_dir / f"{table}.csv"
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(dataset.get(table, []))


def load_json_file(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        return [data]
    raise ValueError(f"{path} must contain a JSON object or a list of JSON objects")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect small-batch Louvre museum data into CSV tables.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="number of real Louvre artworks to fetch")
    parser.add_argument("--output-dir", type=Path, default=Path("louvre_dataset"), help="directory for CSV output")
    parser.add_argument("--delay", type=float, default=0.5, help="seconds to wait between requests")
    parser.add_argument("--synthetic-users", type=int, default=500, help="number of generated users")
    parser.add_argument("--seed", type=int, default=42, help="random seed for generated data")
    parser.add_argument("--from-json", type=Path, help="use a local JSON object/list instead of network fetching")
    parser.add_argument("--allow-large", action="store_true", help="allow --limit above the 300-record safety cap")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.limit < 1:
        raise SystemExit("--limit must be at least 1")
    if args.limit > SAFETY_LIMIT and not args.allow_large:
        raise SystemExit("Refusing to fetch more than 300 records without --allow-large")

    if args.from_json:
        artwork_jsons = load_json_file(args.from_json)[: args.limit]
    else:
        artwork_jsons = collect_artworks(limit=args.limit, delay=args.delay)

    dataset = build_dataset(artwork_jsons, synthetic_users=args.synthetic_users, seed=args.seed)
    write_dataset(dataset, args.output_dir)

    print(f"wrote {args.output_dir}")
    for table in TABLE_FIELDS:
        print(f"{table}: {len(dataset.get(table, []))}")


if __name__ == "__main__":
    main()
