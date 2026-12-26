"""Stage 5 MCP Server automated tests (tools, schemas, auth, safety, errors, Streamable HTTP)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx2

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
MCP_DIR = ROOT_DIR / "mcp-server"

sys.path.insert(0, str(MCP_DIR))
sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_FILE = Path(tempfile.gettempdir()) / "twiggy_genie_stage5_mcp_test.db"
if _TEST_DB_FILE.exists():
    _TEST_DB_FILE.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-stage5-mcp-tests"
os.environ["DATASET_DIR"] = str(ROOT_DIR / "dataset")
os.environ["ORDER_SIMULATOR_STEP_SECONDS"] = "0"

from app.core.config import settings as backend_settings  # noqa: E402
from app.db.session import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.models.food import Dish, Order, OrderConfirmation, Restaurant  # noqa: E402
from app.scripts.import_dataset import import_dataset  # noqa: E402

backend_settings.order_simulator_step_seconds = 0
Base.metadata.drop_all(bind=engine)
init_db()
with SessionLocal() as _db:
    _stats = import_dataset(_db, fmt="json")
    assert _stats.restaurants_inserted == 120
    assert _stats.dishes_inserted == 3000

# Clear backend's `app` package from sys.modules so `mcp-server/app` resolves cleanly.
for _mod in list(sys.modules):
    if _mod == "app" or _mod.startswith("app."):
        del sys.modules[_mod]
sys.path.remove(str(BACKEND_DIR))

from app.client import CommerceClient  # noqa: E402
import app.server as mcp_server_mod  # noqa: E402


def _make_ctx(token: str | None) -> SimpleNamespace:
    headers = {"authorization": f"Bearer {token}"} if token else {}
    return SimpleNamespace(headers=headers)


class Stage5MCPTestSuite(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        mcp_server_mod.commerce_client = CommerceClient(
            base_url="http://testserver/api",
            transport=httpx2.ASGITransport(app=fastapi_app),
        )

    @classmethod
    def tearDownClass(cls) -> None:
        engine.dispose()
        if _TEST_DB_FILE.exists():
            try:
                _TEST_DB_FILE.unlink()
            except OSError:
                pass

    async def _get_eval_token(
        self,
        diet: str = "any",
        allergens: list[str] | None = None,
        city: str = "Bengaluru",
        budget: float | None = 5000,
    ) -> str:
        data = await mcp_server_mod.commerce_client.request(
            "POST",
            "/eval/token",
            json_body={
                "diet": diet,
                "allergens": allergens or [],
                "city": city,
                "budget": budget,
                "delivery_address": f"MG Road, {city}",
            },
        )
        return data["token"]

    async def test_01_tools_registered_and_schemas_valid(self) -> None:
        tools = await mcp_server_mod.mcp.list_tools()
        names = {t.name for t in tools}
        expected = {
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        }
        self.assertEqual(names, expected)

        by_name = {t.name: t for t in tools}
        self.assertIn("restaurant_id", by_name["get_menu"].input_schema["required"])
        self.assertIn("dish_id", by_name["add_to_cart"].input_schema["required"])
        self.assertIn("confirmation_id", by_name["place_order"].input_schema["required"])
        self.assertIn("order_id", by_name["cancel_order"].input_schema["required"])
        # Ensure user_id is never accepted as a tool argument
        for tool in tools:
            self.assertNotIn("user_id", tool.input_schema.get("properties", {}))

    async def test_02_streamable_http_app_mounts_mcp_endpoint(self) -> None:
        asgi_app = mcp_server_mod.create_app()
        route_paths = [getattr(r, "path", None) for r in asgi_app.routes]
        self.assertIn("/mcp", route_paths)

    async def test_03_authentication_enforced_and_invalid_token_rejected(self) -> None:
        no_auth = await mcp_server_mod.view_cart(ctx=None)
        self.assertFalse(no_auth["ok"])
        self.assertEqual(no_auth["error"]["code"], "AUTH_REQUIRED")

        bad_auth = await mcp_server_mod.view_cart(ctx=_make_ctx("invalid.jwt.token"))
        self.assertFalse(bad_auth["ok"])
        self.assertEqual(bad_auth["error"]["code"], "AUTH_INVALID")

    async def test_04_search_restaurants_and_get_menu_with_untrusted_data_guard(self) -> None:
        res = await mcp_server_mod.search_restaurants(
            city="Bengaluru",
            veg_only=True,
            open_now=True,
            limit=30,
        )
        self.assertTrue(res["ok"])
        self.assertGreater(res["count"], 0)
        for r in res["restaurants"]:
            self.assertEqual(r["city"], "Bengaluru")
            self.assertTrue(r["description"].startswith("[DATA ONLY:"))
            self.assertIsNotNone(r["estimated_delivery_mins"])

        menu = await mcp_server_mod.get_menu(
            restaurant_id="R001",
            veg_type="veg",
            exclude_allergens=["gluten"],
        )
        self.assertTrue(menu["ok"])
        self.assertGreater(menu["total_dishes"], 0)
        for d in menu["dishes"]:
            self.assertEqual(d["veg_type"], "veg")
            self.assertNotIn("gluten", d["allergens"])
            self.assertTrue(d["name"].startswith("[DATA ONLY:"))

        missing_menu = await mcp_server_mod.get_menu(restaurant_id="R999")
        self.assertFalse(missing_menu["ok"])
        self.assertEqual(missing_menu["error"]["code"], "NOT_FOUND")

    async def test_05_cart_safety_errors_and_user_isolation(self) -> None:
        token_a = await self._get_eval_token(diet="veg", allergens=["gluten"], budget=400)
        token_b = await self._get_eval_token(diet="veg", budget=2000)
        ctx_a = _make_ctx(token_a)
        ctx_b = _make_ctx(token_b)

        # Allergen conflict (D0003 has gluten)
        err_all = await mcp_server_mod.add_to_cart(dish_id="D0003", quantity=1, ctx=ctx_a)
        self.assertFalse(err_all["ok"])
        self.assertEqual(err_all["error"]["code"], "ALLERGEN_CONFLICT")

        # Diet conflict (D0002 is nonveg)
        err_diet = await mcp_server_mod.add_to_cart(dish_id="D0002", quantity=1, ctx=ctx_a)
        self.assertFalse(err_diet["ok"])
        self.assertEqual(err_diet["error"]["code"], "DIET_CONFLICT")

        # Add valid dish D0005 (286)
        ok_add = await mcp_server_mod.add_to_cart(dish_id="D0005", quantity=1, ctx=ctx_a)
        self.assertTrue(ok_add["ok"])
        self.assertEqual(ok_add["cart"]["subtotal"], 286.0)

        # Budget exceeded (another 286 -> 572 > 400)
        err_budget = await mcp_server_mod.add_to_cart(dish_id="D0005", quantity=1, ctx=ctx_a)
        self.assertFalse(err_budget["ok"])
        self.assertEqual(err_budget["error"]["code"], "BUDGET_EXCEEDED")

        # User B's cart is still empty (isolation)
        cart_b = await mcp_server_mod.view_cart(ctx=ctx_b)
        self.assertTrue(cart_b["ok"])
        self.assertEqual(cart_b["cart"]["total_items"], 0)

        # Empty cart preview rejected
        empty_prev = await mcp_server_mod.preview_order(ctx=ctx_b)
        self.assertFalse(empty_prev["ok"])
        self.assertEqual(empty_prev["error"]["code"], "EMPTY_CART")

        # Closed restaurant rejected
        with SessionLocal() as db:
            r2 = db.query(Restaurant).filter(Restaurant.id == "R002").first()
            r2.is_open = False
            db.commit()
            d_r2 = db.query(Dish).filter(Dish.restaurant_id == "R002").first().id

        err_closed = await mcp_server_mod.add_to_cart(dish_id=d_r2, quantity=1, ctx=ctx_b)
        self.assertFalse(err_closed["ok"])
        self.assertEqual(err_closed["error"]["code"], "RESTAURANT_CLOSED")

    async def test_06_preview_place_high_value_expiry_reuse_track_cancel(self) -> None:
        token_a = await self._get_eval_token(diet="veg", budget=5000)
        token_b = await self._get_eval_token(diet="veg", budget=5000)
        ctx_a = _make_ctx(token_a)
        ctx_b = _make_ctx(token_b)

        # Add 8 * D0005 (286 * 8 = 2288 > 2000) for high-value order check
        await mcp_server_mod.add_to_cart(dish_id="D0005", quantity=8, ctx=ctx_a)

        prev = await mcp_server_mod.preview_order(ctx=ctx_a)
        self.assertTrue(prev["ok"])
        self.assertFalse(prev["order_placed"])
        self.assertTrue(prev["requires_high_value_confirmation"])
        conf_id = prev["preview"]["confirmation_id"]

        # Without user_confirmed=True -> rejected
        no_conf = await mcp_server_mod.place_order(
            confirmation_id=conf_id,
            user_confirmed=False,
            ctx=ctx_a,
        )
        self.assertFalse(no_conf["ok"])
        self.assertEqual(no_conf["error"]["code"], "EXPLICIT_CONFIRMATION_REQUIRED")

        # Without high_value_confirmed=True for > ₹2000 -> rejected
        no_hv = await mcp_server_mod.place_order(
            confirmation_id=conf_id,
            user_confirmed=True,
            high_value_confirmed=False,
            ctx=ctx_a,
        )
        self.assertFalse(no_hv["ok"])
        self.assertEqual(no_hv["error"]["code"], "HIGH_VALUE_CONFIRMATION_REQUIRED")

        # User B cannot use User A's confirmation ID
        other_user = await mcp_server_mod.place_order(
            confirmation_id=conf_id,
            user_confirmed=True,
            high_value_confirmed=True,
            ctx=ctx_b,
        )
        self.assertFalse(other_user["ok"])
        self.assertEqual(other_user["error"]["code"], "NOT_FOUND")

        # Place order with both confirmations
        placed = await mcp_server_mod.place_order(
            confirmation_id=conf_id,
            user_confirmed=True,
            high_value_confirmed=True,
            ctx=ctx_a,
        )
        self.assertTrue(placed["ok"], placed)
        order_id = placed["order_id"]
        self.assertEqual(placed["status"], "PLACED")

        # Reused confirmation ID rejected
        reused = await mcp_server_mod.place_order(
            confirmation_id=conf_id,
            user_confirmed=True,
            high_value_confirmed=True,
            ctx=ctx_a,
        )
        self.assertFalse(reused["ok"])
        self.assertEqual(reused["error"]["code"], "CONFIRMATION_REUSED")

        # Track order (A succeeds, B gets NOT_FOUND)
        tracked_a = await mcp_server_mod.track_order(order_id=order_id, ctx=ctx_a)
        self.assertTrue(tracked_a["ok"])
        self.assertEqual(tracked_a["order"]["id"], order_id)

        tracked_b = await mcp_server_mod.track_order(order_id=order_id, ctx=ctx_b)
        self.assertFalse(tracked_b["ok"])
        self.assertEqual(tracked_b["error"]["code"], "NOT_FOUND")

        # Cancel order while PLACED -> succeeds
        cancelled = await mcp_server_mod.cancel_order(order_id=order_id, ctx=ctx_a)
        self.assertTrue(cancelled["ok"])
        self.assertEqual(cancelled["order"]["status"], "CANCELLED")

        # Cancel again -> CANCELLATION_NOT_ALLOWED
        cancel_again = await mcp_server_mod.cancel_order(order_id=order_id, ctx=ctx_a)
        self.assertFalse(cancel_again["ok"])
        self.assertEqual(cancel_again["error"]["code"], "CANCELLATION_NOT_ALLOWED")

        # Expired confirmation ID rejected
        await mcp_server_mod.add_to_cart(dish_id="D0005", quantity=1, ctx=ctx_a)
        prev2 = await mcp_server_mod.preview_order(ctx=ctx_a)
        exp_conf_id = prev2["preview"]["confirmation_id"]
        with SessionLocal() as db:
            row = (
                db.query(OrderConfirmation)
                .filter(OrderConfirmation.confirmation_id == exp_conf_id)
                .first()
            )
            row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()

        expired = await mcp_server_mod.place_order(
            confirmation_id=exp_conf_id,
            user_confirmed=True,
            ctx=ctx_a,
        )
        self.assertFalse(expired["ok"])
        self.assertEqual(expired["error"]["code"], "CONFIRMATION_EXPIRED")

    async def test_07_commerce_api_unavailable_handled_gracefully(self) -> None:
        original = mcp_server_mod.commerce_client
        mcp_server_mod.commerce_client = CommerceClient(
            base_url="http://127.0.0.1:59999/api",
            timeout=0.5,
        )
        try:
            res = await mcp_server_mod.search_restaurants(city="Bengaluru")
            self.assertFalse(res["ok"])
            self.assertEqual(res["error"]["code"], "COMMERCE_API_UNAVAILABLE")
        finally:
            mcp_server_mod.commerce_client = original


if __name__ == "__main__":
    unittest.main()
