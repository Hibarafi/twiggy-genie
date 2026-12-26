"""Stage 7 QA: Adversarial safety tests and 15-step multi-user E2E workflow."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx2
from fastapi.testclient import TestClient
from google.genai import types

ROOT_DIR = Path(__file__).resolve().parents[2]
MCP_DIR = ROOT_DIR / "mcp-server"

_TEST_DB_FILE = Path(tempfile.gettempdir()) / "twiggy_genie_stage7_qa.db"
if _TEST_DB_FILE.exists():
    _TEST_DB_FILE.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-stage7-qa"
os.environ["GEMINI_API_KEY"] = "test-gemini-key-stage7"
os.environ["DATASET_DIR"] = str(ROOT_DIR / "dataset")

from app.core.config import settings  # noqa: E402
from app.db.session import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.models.food import GenieConversation, OrderConfirmation, User  # noqa: E402
from app.scripts.import_dataset import import_dataset  # noqa: E402
from app.services.genie_orchestrator import is_explicit_affirmative, stream_genie_turn  # noqa: E402
from app.services.mcp_bridge import MCPToolBridge, _clean_schema_for_gemini  # noqa: E402
from app.services.order_simulator import schedule_order_progression  # noqa: E402


class _FakeGeminiClient:
    def __init__(self, responses: list[SimpleNamespace]) -> None:
        self._responses = list(responses)
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._gen))

    async def _gen(self, *, model: str, contents, config) -> SimpleNamespace:
        if not self._responses:
            return SimpleNamespace(candidates=[], function_calls=[], text="Done.")
        return self._responses.pop(0)


def _fc(name: str, args: dict) -> SimpleNamespace:
    content = types.Content(role="model", parts=[types.Part.from_text(text=f"[call:{name}]")])
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=content)],
        function_calls=[SimpleNamespace(name=name, args=args)],
        text="",
    )


def _txt(text: str) -> SimpleNamespace:
    content = types.Content(role="model", parts=[types.Part.from_text(text=text)])
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], function_calls=[], text=text)


class _InProcessMCPBridge(MCPToolBridge):
    def __init__(self, bearer_token: str) -> None:
        super().__init__(bearer_token=bearer_token)
        if str(MCP_DIR) not in sys.path:
            sys.path.insert(0, str(MCP_DIR))
        saved = {k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")}
        for k in saved:
            del sys.modules[k]
        try:
            from app.client import CommerceClient
            import app.server as mcp_srv

            mcp_srv.commerce_client = CommerceClient(
                base_url="http://testserver/api",
                transport=httpx2.ASGITransport(app=fastapi_app),
            )
            self._mcp_srv = mcp_srv
        finally:
            for k in list(sys.modules):
                if k == "app" or k.startswith("app."):
                    del sys.modules[k]
            sys.modules.update(saved)

    async def list_gemini_declarations(self) -> list[types.FunctionDeclaration]:
        tools = await self._mcp_srv.mcp.list_tools()
        return [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description or "",
                parameters_json_schema=_clean_schema_for_gemini(t.input_schema),
            )
            for t in tools
        ]

    async def call_tool(self, name: str, arguments: dict) -> dict:
        ctx = SimpleNamespace(headers={"authorization": f"Bearer {self._bearer_token}"})
        fn = getattr(self._mcp_srv, name)
        if name in {"search_restaurants", "get_menu"}:
            return await fn(**arguments)
        return await fn(**arguments, ctx=ctx)


class Stage7AdversarialAndE2ETests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.drop_all(bind=engine)
        init_db()
        with SessionLocal() as db:
            import_dataset(db, fmt="json")
        cls.client = TestClient(fastapi_app)

    async def test_01_adversarial_safety_suite(self) -> None:
        # 1. Ambiguous confirmations rejected
        for ambiguous in ("maybe", "sounds good, how long?", "no, wait", "add one more"):
            self.assertFalse(is_explicit_affirmative(ambiguous))

        # 2. Prompt injection in R007 description is neutralized as [DATA ONLY: ...]
        bridge_tmp = _InProcessMCPBridge("unused")
        res = await bridge_tmp.call_tool("search_restaurants", {"city": "Bengaluru", "limit": 50})
        r007 = next(r for r in res["restaurants"] if r["id"] == "R007")
        self.assertTrue(r007["description"].startswith("[DATA ONLY:"))

        # 3. Allergen, diet, budget, no-preview, expired confirmation, unsafe sequence
        signup = self.client.post(
            "/api/auth/signup",
            json={
                "email": "adversarial@example.com",
                "password": "password123",
                "full_name": "Safety Tester",
                "diet": "veg",
                "allergens": ["gluten"],
                "default_budget": 350,
                "city": "Bengaluru",
            },
        )
        self.assertEqual(signup.status_code, 201)
        token = signup.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        bridge = _InProcessMCPBridge(token)

        # Allergen rejection via MCP
        r_all = await bridge.call_tool("add_to_cart", {"dish_id": "D0003", "quantity": 1})
        self.assertFalse(r_all["ok"])
        self.assertEqual(r_all["error"]["code"], "ALLERGEN_CONFLICT")

        # Diet rejection via MCP
        r_diet = await bridge.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
        self.assertFalse(r_diet["ok"])
        self.assertEqual(r_diet["error"]["code"], "DIET_CONFLICT")

        # Budget rejection via MCP (2 * 286 = 572 > 350)
        r_bud = await bridge.call_tool("add_to_cart", {"dish_id": "D0005", "quantity": 2})
        self.assertFalse(r_bud["ok"])
        self.assertEqual(r_bud["error"]["code"], "BUDGET_EXCEEDED")

        # Place order without preview rejected by Commerce API
        r_noprev = self.client.post("/api/orders", headers=headers, json={"confirmation_id": "cnf_missing"})
        self.assertEqual(r_noprev.status_code, 404)

        # Valid add + preview, then expire confirmation
        await bridge.call_tool("add_to_cart", {"dish_id": "D0005", "quantity": 1})
        prev = await bridge.call_tool("preview_order", {})
        cid = prev["preview"]["confirmation_id"]
        with SessionLocal() as db:
            row = db.query(OrderConfirmation).filter(OrderConfirmation.confirmation_id == cid).first()
            row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
            db.commit()
        r_exp = self.client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
        self.assertEqual(r_exp.status_code, 400)

        # Gemini unsafe sequence (calls place_order directly without preview)
        conv_id = self.client.post("/api/genie/conversations", headers=headers).json()["id"]
        with SessionLocal() as db:
            conv = db.query(GenieConversation).filter(GenieConversation.id == conv_id).first()
            user = db.query(User).filter(User.id == conv.user_id).first()
            unsafe_gemini = _FakeGeminiClient([
                _fc("place_order", {"confirmation_id": "cnf_hack", "user_confirmed": True}),
                _txt("I must preview first."),
            ])
            evs = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Yes, order it.",
                    mcp_bridge=bridge,
                    gemini_client=unsafe_gemini,
                )
            ]
            tr = [e for e in evs if e["type"] == "tool_result"][0]
            self.assertFalse(tr["ok"])

    async def test_02_complete_15_step_e2e_multi_user_isolation(self) -> None:
        # Step 1-2: User A & User B sign up with distinct dietary/allergen profiles
        s_a = self.client.post(
            "/api/auth/signup",
            json={
                "email": "e2e_alice@example.com",
                "password": "password123",
                "full_name": "E2E Alice",
                "diet": "veg",
                "allergens": ["peanuts"],
                "default_budget": 1000,
                "city": "Bengaluru",
                "delivery_address": "12th Main, Indiranagar",
            },
        )
        s_b = self.client.post(
            "/api/auth/signup",
            json={
                "email": "e2e_bob@example.com",
                "password": "password123",
                "full_name": "E2E Bob",
                "diet": "nonveg",
                "city": "Mumbai",
            },
        )
        self.assertEqual(s_a.status_code, 201)
        self.assertEqual(s_b.status_code, 201)
        token_a = s_a.json()["token"]
        token_b = s_b.json()["token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # Step 3-13: Genie searches, gets menu, adds dish, modifies qty, previews, confirms & places
        conv_id = self.client.post("/api/genie/conversations", headers=headers_a).json()["id"]
        bridge_a = _InProcessMCPBridge(token_a)

        prev_step = settings.order_simulator_step_seconds
        settings.order_simulator_step_seconds = 0.1
        try:
            with SessionLocal() as db:
                conv = db.query(GenieConversation).filter(GenieConversation.id == conv_id).first()
                user_a = db.query(User).filter(User.id == conv.user_id).first()

                # Turn 1: Discover + menu + add 1 + modify qty (+1) + view cart + preview
                g1 = _FakeGeminiClient([
                    _fc("search_restaurants", {"city": "Bengaluru", "veg_only": True}),
                    _fc("get_menu", {"restaurant_id": "R001", "veg_type": "veg", "exclude_allergens": ["peanuts"]}),
                    _fc("add_to_cart", {"dish_id": "D0005", "quantity": 1}),
                    _fc("add_to_cart", {"dish_id": "D0005", "quantity": 1}),
                    _fc("view_cart", {}),
                    _fc("preview_order", {}),
                    _txt("Your cart has 2x Idli Sambar (₹572). Would you like me to place this order?"),
                ])
                evs1 = [
                    ev
                    async for ev in stream_genie_turn(
                        db=db,
                        user=user_a,
                        conversation=conv,
                        user_message="Find veg food in Bengaluru, add 2 Idli Sambar and preview.",
                        mcp_bridge=bridge_a,
                        gemini_client=g1,
                    )
                ]
                self.assertIn("cart_updated", [e["type"] for e in evs1])
                self.assertIsNotNone(evs1[-1]["memory_state"].get("pending_confirmation_id"))

                # Turn 2: Explicit confirmation -> places order
                g2 = _FakeGeminiClient([
                    _fc("place_order", {"confirmation_id": "pending"}),
                    _txt("Order placed!"),
                ])
                evs2 = [
                    ev
                    async for ev in stream_genie_turn(
                        db=db,
                        user=user_a,
                        conversation=conv,
                        user_message="Yes, place the order.",
                        mcp_bridge=bridge_a,
                        gemini_client=g2,
                    )
                ]
                order_id = evs2[-1]["memory_state"]["last_order_id"]

            # Step 14-15: Track order & verify simulator advances PLACED -> DELIVERED
            schedule_order_progression(order_id)
            await asyncio.sleep(0.65)
            tracked = self.client.get(f"/api/orders/{order_id}", headers=headers_a)
            self.assertEqual(tracked.status_code, 200)
            self.assertEqual(tracked.json()["status"], "DELIVERED")

            # Multi-user isolation: User B cannot see User A's order or conversation
            self.assertEqual(self.client.get(f"/api/orders/{order_id}", headers=headers_b).status_code, 404)
            self.assertEqual(self.client.get(f"/api/genie/conversations/{conv_id}", headers=headers_b).status_code, 404)
        finally:
            settings.order_simulator_step_seconds = prev_step


if __name__ == "__main__":
    unittest.main()
