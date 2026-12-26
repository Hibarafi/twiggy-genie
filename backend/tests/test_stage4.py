"""Stage 4 verification tests: search, ETA, menu, cart, safety, orders, lifecycle, isolation."""

import asyncio
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

_TEST_DB_FILE = Path(tempfile.gettempdir()) / "twiggy_genie_stage4_test.db"
if _TEST_DB_FILE.exists():
    _TEST_DB_FILE.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-stage4-tests"
os.environ["DATASET_DIR"] = str(Path(__file__).resolve().parents[2] / "dataset")
os.environ["ORDER_SIMULATOR_STEP_SECONDS"] = "0.15"

from app.core.config import settings  # noqa: E402
from app.db.session import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.food import Dish, Order, OrderConfirmation, Restaurant  # noqa: E402
from app.scripts.import_dataset import import_dataset  # noqa: E402

settings.order_simulator_step_seconds = 0.15


class Stage4TestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.drop_all(bind=engine)
        init_db()
        cls.engine = engine
        cls.SessionLocal = SessionLocal
        with cls.SessionLocal() as db:
            stats = import_dataset(db, fmt="json")
            assert stats.restaurants_inserted == 120
            assert stats.dishes_inserted == 3000
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        pass

    def _new_eval_headers(
        self,
        diet: str = "any",
        allergens: list[str] | None = None,
        city: str = "Bengaluru",
        budget: float | None = 2000,
    ) -> dict[str, str]:
        resp = self.client.post(
            "/api/eval/token",
            json={
                "diet": diet,
                "allergens": allergens or [],
                "city": city,
                "budget": budget,
                "delivery_address": f"100 Feet Road, {city}",
            },
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        return {"Authorization": f"Bearer {resp.json()['token']}"}

    def test_01_restaurant_filters_and_eta(self) -> None:
        resp = self.client.get("/api/restaurants?city=Bengaluru&is_open=true&min_rating=4.0&veg_only=true")
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()
        self.assertTrue(len(rows) > 0)
        for r in rows:
            self.assertEqual(r["city"], "Bengaluru")
            self.assertTrue(r["is_open"])
            self.assertGreaterEqual(r["rating"], 4.0)
            self.assertIsNotNone(r["estimated_delivery_mins"])
            self.assertGreater(r["estimated_delivery_mins"], 0)

        # Search by name/cuisine + jain_only + price_band
        jain = self.client.get("/api/restaurants?jain_only=true&max_price_band=2&q=South")
        self.assertEqual(jain.status_code, 200)
        self.assertTrue(len(jain.json()) > 0)

        # ETA responds to user coordinates
        near = self.client.get("/api/restaurants/R001?user_lat=13.04221&user_lng=77.61355").json()
        far = self.client.get("/api/restaurants/R001?user_lat=12.80000&user_lng=77.40000").json()
        self.assertGreater(far["estimated_delivery_mins"], near["estimated_delivery_mins"])

    def test_02_menu_filtering(self) -> None:
        menu = self.client.get(
            "/api/restaurants/R001/menu?veg_type=veg&jain_friendly=true&max_spice_level=2&exclude_allergens=gluten"
        )
        self.assertEqual(menu.status_code, 200)
        dishes = menu.json()["dishes"]
        self.assertTrue(len(dishes) > 0)
        for d in dishes:
            self.assertEqual(d["veg_type"], "veg")
            self.assertTrue(d["jain_friendly"])
            self.assertLessEqual(d["spice_level"], 2)
            self.assertNotIn("gluten", [a.lower() for a in d["allergens"]])

    def test_03_cart_crud_and_safety_rejections(self) -> None:
        # User with veg diet, gluten allergen, budget 400
        headers = self._new_eval_headers(diet="veg", allergens=["gluten"], budget=400)

        # Allergen rejection: D0003 (Rava Upma) has gluten
        r_allergen = self.client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0003", "quantity": 1},
        )
        self.assertEqual(r_allergen.status_code, 400)
        self.assertIn("allergen", r_allergen.json()["detail"].lower())

        # Diet rejection: D0002 (Chettinad Chicken) is nonveg
        r_diet = self.client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0002", "quantity": 1},
        )
        self.assertEqual(r_diet.status_code, 400)
        self.assertIn("vegetarian", r_diet.json()["detail"].lower())

        # Valid veg, allergen-free dish within budget: D0005 (Idli Sambar, 286)
        r_add = self.client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0005", "quantity": 1},
        )
        self.assertEqual(r_add.status_code, 201, r_add.text)
        cart = r_add.json()
        self.assertEqual(cart["total_items"], 1)
        self.assertEqual(cart["subtotal"], 286.0)
        item_id = cart["items"][0]["id"]

        # Budget rejection on quantity update (2 * 286 = 572 > 400)
        r_budget = self.client.put(
            f"/api/cart/items/{item_id}",
            headers=headers,
            json={"quantity": 2},
        )
        self.assertEqual(r_budget.status_code, 400)
        self.assertIn("budget", r_budget.json()["detail"].lower())

        # Delete item and clear cart
        r_del = self.client.delete(f"/api/cart/items/{item_id}", headers=headers)
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(r_del.json()["total_items"], 0)

        # Jain user rejects non-Jain dish D0001
        jain_headers = self._new_eval_headers(diet="jain", budget=1000)
        r_jain = self.client.post(
            "/api/cart/items",
            headers=jain_headers,
            json={"dish_id": "D0001", "quantity": 1},
        )
        self.assertEqual(r_jain.status_code, 400)
        self.assertIn("jain", r_jain.json()["detail"].lower())

    def test_04_closed_restaurant_rejection(self) -> None:
        headers = self._new_eval_headers(diet="any", budget=2000)
        with self.SessionLocal() as db:
            closed_rest = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).first()
            if closed_rest is None:
                closed_rest = db.query(Restaurant).filter(Restaurant.id == "R002").first()
                closed_rest.is_open = False
                db.commit()
            closed_dish = db.query(Dish).filter(Dish.restaurant_id == closed_rest.id).first()
            closed_dish_id = closed_dish.id

        resp = self.client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": closed_dish_id, "quantity": 1},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("closed", resp.json()["detail"].lower())

    def test_05_order_preview_confirmation_placement_and_isolation(self) -> None:
        headers_a = self._new_eval_headers(diet="veg", budget=1500)
        headers_b = self._new_eval_headers(diet="veg", budget=1500)

        # Add D0005 (Idli Sambar, 286) for user A
        self.client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0005", "quantity": 2})

        # Preview order
        prev = self.client.post("/api/orders/preview", headers=headers_a, json={})
        self.assertEqual(prev.status_code, 201, prev.text)
        pdata = prev.json()
        conf_id = pdata["confirmation_id"]
        self.assertEqual(pdata["total_price"], 572.0)
        self.assertEqual(pdata["status"], "PENDING")

        # Missing confirmation ID rejected
        self.assertEqual(
            self.client.post("/api/orders", headers=headers_a, json={}).status_code,
            422,
        )

        # Invalid confirmation ID rejected
        self.assertEqual(
            self.client.post(
                "/api/orders",
                headers=headers_a,
                json={"confirmation_id": "cnf_nonexistent_12345"},
            ).status_code,
            404,
        )

        # User B cannot use User A's confirmation ID
        self.assertEqual(
            self.client.post(
                "/api/orders",
                headers=headers_b,
                json={"confirmation_id": conf_id},
            ).status_code,
            404,
        )

        # Expired confirmation ID rejected
        prev_exp = self.client.post("/api/orders/preview", headers=headers_a, json={}).json()
        with self.SessionLocal() as db:
            row = (
                db.query(OrderConfirmation)
                .filter(OrderConfirmation.confirmation_id == prev_exp["confirmation_id"])
                .first()
            )
            row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()

        r_exp = self.client.post(
            "/api/orders",
            headers=headers_a,
            json={"confirmation_id": prev_exp["confirmation_id"]},
        )
        self.assertEqual(r_exp.status_code, 400)
        self.assertIn("expired", r_exp.json()["detail"].lower())

        # Valid placement
        placed = self.client.post(
            "/api/orders",
            headers=headers_a,
            json={"confirmation_id": conf_id},
        )
        self.assertEqual(placed.status_code, 201, placed.text)
        order = placed.json()
        self.assertEqual(order["status"], "PLACED")
        self.assertEqual(order["total_amount"], 572.0)
        order_id = order["id"]

        # Reused confirmation ID rejected (prevents duplicate order)
        reused = self.client.post(
            "/api/orders",
            headers=headers_a,
            json={"confirmation_id": conf_id},
        )
        self.assertEqual(reused.status_code, 409)

        # Cart cleared after order
        cart_after = self.client.get("/api/cart", headers=headers_a).json()
        self.assertEqual(cart_after["total_items"], 0)

        # Isolation: User B cannot view or cancel User A's order
        self.assertEqual(
            self.client.get(f"/api/orders/{order_id}", headers=headers_b).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(f"/api/orders/{order_id}/cancel", headers=headers_b).status_code,
            404,
        )

        # Cancel while PLACED/ACCEPTED succeeds
        cancelled = self.client.post(f"/api/orders/{order_id}/cancel", headers=headers_a)
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], "CANCELLED")
        self.assertFalse(cancelled.json()["cancellable"])

        # Cancelling again or once PREPARING is rejected
        self.assertEqual(
            self.client.post(f"/api/orders/{order_id}/cancel", headers=headers_a).status_code,
            409,
        )

    def test_06_order_lifecycle_simulator(self) -> None:
        from app.services.order_simulator import schedule_order_progression

        prev_step = settings.order_simulator_step_seconds
        settings.order_simulator_step_seconds = 0.15
        try:
            headers = self._new_eval_headers(diet="veg", budget=1000)
            self.client.post("/api/cart/items", headers=headers, json={"dish_id": "D0005", "quantity": 1})
            conf_id = self.client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]

            placed = self.client.post(
                "/api/orders",
                headers=headers,
                json={"confirmation_id": conf_id},
            )
            self.assertEqual(placed.status_code, 201)
            order_id = placed.json()["id"]

            async def _run_sim() -> None:
                schedule_order_progression(order_id)
                await asyncio.sleep(0.95)

            asyncio.run(_run_sim())

            tracked = self.client.get(f"/api/orders/{order_id}", headers=headers)
            self.assertEqual(tracked.status_code, 200)
            self.assertEqual(tracked.json()["status"], "DELIVERED")
            self.assertFalse(tracked.json()["cancellable"])
        finally:
            settings.order_simulator_step_seconds = prev_step


if __name__ == "__main__":
    unittest.main()
