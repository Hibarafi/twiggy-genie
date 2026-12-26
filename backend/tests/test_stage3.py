"""Stage 3 verification tests: DB, dataset import, auth, eval token, endpoints, isolation."""

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

# Configure an isolated test SQLite database before importing app modules.
_TEST_DB_FILE = Path(tempfile.gettempdir()) / "twiggy_genie_stage3_test.db"
if _TEST_DB_FILE.exists():
    _TEST_DB_FILE.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-stage3-tests"
os.environ["DATASET_DIR"] = str(Path(__file__).resolve().parents[2] / "dataset")

from app.db.session import Base, SessionLocal, check_database_connection, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.food import Cart, Dish, Restaurant  # noqa: E402
from app.scripts.import_dataset import import_dataset  # noqa: E402


class Stage3TestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.drop_all(bind=engine)
        init_db()
        cls.engine = engine
        cls.SessionLocal = SessionLocal
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        pass

    def test_01_database_connection_and_tables(self) -> None:
        self.assertTrue(check_database_connection())
        inspector = inspect(self.engine)
        tables = set(inspector.get_table_names())
        expected = {
            "users",
            "user_profiles",
            "restaurants",
            "dishes",
            "carts",
            "cart_items",
            "orders",
            "order_items",
            "order_confirmations",
        }
        self.assertTrue(expected.issubset(tables), f"Missing tables: {expected - tables}")

    def test_02_idempotent_dataset_import_json_and_csv(self) -> None:
        with self.SessionLocal() as db:
            stats_first = import_dataset(db, fmt="json")
            self.assertEqual(stats_first.restaurants_inserted, 120)
            self.assertEqual(stats_first.dishes_inserted, 3000)
            self.assertEqual(stats_first.errors, [])

            # Re-run using CSV to verify idempotency and both parsers
            stats_second = import_dataset(db, fmt="csv")
            self.assertEqual(stats_second.restaurants_inserted, 0)
            self.assertEqual(stats_second.restaurants_updated, 120)
            self.assertEqual(stats_second.dishes_inserted, 0)
            self.assertEqual(stats_second.dishes_updated, 3000)
            self.assertEqual(stats_second.errors, [])

            self.assertEqual(db.query(Restaurant).count(), 120)
            self.assertEqual(db.query(Dish).count(), 3000)

    def test_03_health_endpoint(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["database"], "connected")
        self.assertTrue(data["dataset_loaded"])

    def test_04_signup_login_and_profile_isolation(self) -> None:
        signup_a = self.client.post(
            "/api/auth/signup",
            json={
                "email": "alice@example.com",
                "password": "strongpassword1",
                "full_name": "Alice",
                "diet": "veg",
                "allergens": ["peanuts"],
                "default_budget": 450,
                "city": "Bengaluru",
                "delivery_address": "Indiranagar, Bengaluru",
            },
        )
        self.assertEqual(signup_a.status_code, 201, signup_a.text)
        token_a = signup_a.json()["token"]
        user_a_id = signup_a.json()["user_id"]

        # Duplicate signup rejected
        dup = self.client.post(
            "/api/auth/signup",
            json={
                "email": "alice@example.com",
                "password": "strongpassword1",
                "full_name": "Alice",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Wrong password rejected
        bad_login = self.client.post(
            "/api/auth/login",
            json={"email": "alice@example.com", "password": "wrong"},
        )
        self.assertEqual(bad_login.status_code, 401)

        # Valid login succeeds
        login_a = self.client.post(
            "/api/auth/login",
            json={"email": "alice@example.com", "password": "strongpassword1"},
        )
        self.assertEqual(login_a.status_code, 200)
        self.assertIn("token", login_a.json())

        # Second user B
        signup_b = self.client.post(
            "/api/auth/signup",
            json={
                "email": "bob@example.com",
                "password": "strongpassword2",
                "full_name": "Bob",
                "diet": "nonveg",
                "city": "Mumbai",
            },
        )
        self.assertEqual(signup_b.status_code, 201)
        token_b = signup_b.json()["token"]
        user_b_id = signup_b.json()["user_id"]
        self.assertNotEqual(user_a_id, user_b_id)

        # Unauthenticated profile rejected
        self.assertEqual(self.client.get("/api/profile").status_code, 401)

        # Profile isolation: A sees A, B sees B
        prof_a = self.client.get(
            "/api/profile",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        self.assertEqual(prof_a.status_code, 200)
        self.assertEqual(prof_a.json()["email"], "alice@example.com")
        self.assertEqual(prof_a.json()["diet"], "veg")

        prof_b = self.client.get(
            "/api/profile",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        self.assertEqual(prof_b.status_code, 200)
        self.assertEqual(prof_b.json()["email"], "bob@example.com")
        self.assertEqual(prof_b.json()["diet"], "nonveg")

        # Update B's profile and verify A is untouched
        upd_b = self.client.put(
            "/api/profile",
            headers={"Authorization": f"Bearer {token_b}"},
            json={"city": "Pune", "default_budget": 800},
        )
        self.assertEqual(upd_b.status_code, 200)
        self.assertEqual(upd_b.json()["city"], "Pune")
        self.assertEqual(upd_b.json()["default_budget"], 800)

        prof_a_after = self.client.get(
            "/api/profile",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        self.assertEqual(prof_a_after.json()["city"], "Bengaluru")
        self.assertEqual(prof_a_after.json()["default_budget"], 450)

        # Verify each user has an isolated Cart
        with self.SessionLocal() as db:
            carts = db.query(Cart).all()
            cart_user_ids = {c.user_id for c in carts}
            self.assertIn(user_a_id, cart_user_ids)
            self.assertIn(user_b_id, cart_user_ids)

    def test_05_eval_token_endpoint(self) -> None:
        resp = self.client.post(
            "/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanuts"],
                "city": "Bengaluru",
                "budget": 500,
            },
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        body = resp.json()
        self.assertIn("token", body)
        self.assertTrue(len(body["token"]) > 20)

        prof = self.client.get(
            "/api/profile",
            headers={"Authorization": f"Bearer {body['token']}"},
        )
        self.assertEqual(prof.status_code, 200)
        pdata = prof.json()
        self.assertEqual(pdata["diet"], "veg")
        self.assertEqual(pdata["allergens"], ["peanuts"])
        self.assertEqual(pdata["city"], "Bengaluru")
        self.assertEqual(pdata["default_budget"], 500)

    def test_06_restaurants_and_menu_endpoints(self) -> None:
        all_rest = self.client.get("/api/restaurants")
        self.assertEqual(all_rest.status_code, 200)
        self.assertEqual(len(all_rest.json()), 120)

        blr_rest = self.client.get("/api/restaurants?city=Bengaluru")
        self.assertEqual(blr_rest.status_code, 200)
        self.assertTrue(len(blr_rest.json()) > 0)
        self.assertTrue(all(r["city"] == "Bengaluru" for r in blr_rest.json()))

        r001 = self.client.get("/api/restaurants/R001")
        self.assertEqual(r001.status_code, 200)
        self.assertEqual(r001.json()["id"], "R001")
        self.assertEqual(r001.json()["name"], "Chaat Hub 1")

        self.assertEqual(self.client.get("/api/restaurants/R999").status_code, 404)

        menu = self.client.get("/api/restaurants/R001/menu")
        self.assertEqual(menu.status_code, 200)
        mdata = menu.json()
        self.assertEqual(mdata["total_dishes"], 25)
        self.assertEqual(mdata["dishes"][0]["id"], "D0001")

        veg_menu = self.client.get("/api/restaurants/R001/menu?veg_type=veg&exclude_allergens=gluten")
        self.assertEqual(veg_menu.status_code, 200)
        for dish in veg_menu.json()["dishes"]:
            self.assertEqual(dish["veg_type"], "veg")
            self.assertNotIn("gluten", dish["allergens"])


if __name__ == "__main__":
    unittest.main()
