"""Idempotent dataset importer for Twiggy Genie (supports JSON and CSV)."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal, init_db
from app.models.food import Dish, Restaurant


@dataclass
class ImportStats:
    """Summary counts and errors produced by an import run."""

    restaurants_inserted: int = 0
    restaurants_updated: int = 0
    dishes_inserted: int = 0
    dishes_updated: int = 0
    errors: list[str] = field(default_factory=list)


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def _parse_allergens(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [item.strip() for item in value.split(";") if item.strip()]
    return []


def _load_restaurants(dataset_dir: Path, fmt: str) -> list[dict[str, Any]]:
    json_path = dataset_dir / "restaurants.json"
    csv_path = dataset_dir / "restaurants.csv"

    use_json = fmt == "json" or (fmt == "auto" and json_path.exists())
    if use_json:
        if not json_path.exists():
            raise FileNotFoundError(f"Missing dataset file: {json_path}")
        return json.loads(json_path.read_text(encoding="utf-8"))

    if not csv_path.exists():
        raise FileNotFoundError(f"Missing dataset file: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _load_dishes(dataset_dir: Path, fmt: str) -> list[dict[str, Any]]:
    json_path = dataset_dir / "dishes.json"
    csv_path = dataset_dir / "dishes.csv"

    use_json = fmt == "json" or (fmt == "auto" and json_path.exists())
    if use_json:
        if not json_path.exists():
            raise FileNotFoundError(f"Missing dataset file: {json_path}")
        return json.loads(json_path.read_text(encoding="utf-8"))

    if not csv_path.exists():
        raise FileNotFoundError(f"Missing dataset file: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def import_dataset(
    db: Session,
    dataset_dir: Path | None = None,
    fmt: str = "auto",
) -> ImportStats:
    """Idempotently import restaurants and dishes into the database."""
    target_dir = dataset_dir or Path(settings.dataset_dir)
    if not target_dir.exists():
        raise FileNotFoundError(f"Dataset directory not found: {target_dir}")

    stats = ImportStats()
    raw_restaurants = _load_restaurants(target_dir, fmt)
    raw_dishes = _load_dishes(target_dir, fmt)

    existing_restaurants = {
        r.id: r for r in db.query(Restaurant).all()
    }

    for row in raw_restaurants:
        try:
            rid = str(row["id"]).strip()
            payload = {
                "name": str(row["name"]).strip(),
                "city": str(row["city"]).strip(),
                "cuisine": str(row["cuisine"]).strip(),
                "description": str(row.get("description") or "").strip(),
                "lat": float(row["lat"]),
                "lng": float(row["lng"]),
                "rating": float(row["rating"]),
                "open_hours": str(row["open_hours"]).strip(),
                "is_open": _parse_bool(row["is_open"]),
                "price_band": int(row["price_band"]),
            }
            existing = existing_restaurants.get(rid)
            if existing is None:
                restaurant = Restaurant(id=rid, **payload)
                db.add(restaurant)
                existing_restaurants[rid] = restaurant
                stats.restaurants_inserted += 1
            else:
                for key, value in payload.items():
                    setattr(existing, key, value)
                stats.restaurants_updated += 1
        except Exception as exc:
            stats.errors.append(f"Restaurant {row.get('id', '?')}: {exc}")

    db.flush()

    existing_dishes = {
        d.id: d for d in db.query(Dish).all()
    }

    for row in raw_dishes:
        try:
            did = str(row["id"]).strip()
            rid = str(row["restaurant_id"]).strip()
            if rid not in existing_restaurants:
                raise ValueError(f"Unknown restaurant_id '{rid}'")

            payload = {
                "restaurant_id": rid,
                "name": str(row["name"]).strip(),
                "veg_type": str(row["veg_type"]).strip(),
                "jain_friendly": _parse_bool(row["jain_friendly"]),
                "spice_level": int(row["spice_level"]),
                "allergens": _parse_allergens(row.get("allergens")),
                "price": float(row["price"]),
                "prep_minutes": int(row["prep_minutes"]),
                "rating": float(row["rating"]),
            }
            existing_dish = existing_dishes.get(did)
            if existing_dish is None:
                dish = Dish(id=did, **payload)
                db.add(dish)
                existing_dishes[did] = dish
                stats.dishes_inserted += 1
            else:
                for key, value in payload.items():
                    setattr(existing_dish, key, value)
                stats.dishes_updated += 1
        except Exception as exc:
            stats.errors.append(f"Dish {row.get('id', '?')}: {exc}")

    db.commit()
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Import Twiggy Genie dataset into DB")
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=Path(settings.dataset_dir),
        help="Path to the extracted dataset directory",
    )
    parser.add_argument(
        "--format",
        choices=["auto", "json", "csv"],
        default="auto",
        help="Dataset file format to import",
    )
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        stats = import_dataset(db=db, dataset_dir=args.dataset_dir, fmt=args.format)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()

    print(
        f"Restaurants: {stats.restaurants_inserted} inserted, "
        f"{stats.restaurants_updated} updated"
    )
    print(
        f"Dishes:      {stats.dishes_inserted} inserted, "
        f"{stats.dishes_updated} updated"
    )
    print(f"Errors:      {len(stats.errors)}")
    for err in stats.errors[:10]:
        print(f"  - {err}", file=sys.stderr)

    return 0 if not stats.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
