"""Stage 6 tests: Genie AI orchestrator, Gemini function calling, MCP bridge, SSE, memory, safety."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
from fastapi.testclient import TestClient
from google.genai import types

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
MCP_DIR = ROOT_DIR / "mcp-server"

_TEST_DB_FILE = Path(tempfile.gettempdir()) / "twiggy_genie_stage6_test.db"
if _TEST_DB_FILE.exists():
    _TEST_DB_FILE.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-stage6-tests"
os.environ["GEMINI_API_KEY"] = "test-gemini-key-never-exposed"
os.environ["DATASET_DIR"] = str(ROOT_DIR / "dataset")
os.environ["ORDER_SIMULATOR_STEP_SECONDS"] = "0"

from app.core.config import settings as backend_settings  # noqa: E402
from app.db.session import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.models.food import GenieConversation, GenieMessage, OrderConfirmation  # noqa: E402
from app.scripts.import_dataset import import_dataset  # noqa: E402
from app.services.genie_orchestrator import stream_genie_turn  # noqa: E402
from app.services.mcp_bridge import MCPToolBridge, _clean_schema_for_gemini  # noqa: E402

backend_settings.order_simulator_step_seconds = 0
backend_settings.gemini_api_key = "test-gemini-key-never-exposed"


class _FakeGeminiClient:
    """Scripted async Gemini client returning deterministic tool calls and text."""

    def __init__(self, scripted_responses: list[SimpleNamespace]) -> None:
        self._responses = list(scripted_responses)
        self.calls: list[dict] = []
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._generate_content))

    async def _generate_content(self, *, model: str, contents, config) -> SimpleNamespace:
        self.calls.append({"model": model, "contents": contents, "config": config})
        if not self._responses:
            return SimpleNamespace(candidates=[], function_calls=[], text="Done.")
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def _tool_call_resp(name: str, args: dict) -> SimpleNamespace:
    fc = SimpleNamespace(name=name, args=args)
    content = types.Content(role="model", parts=[types.Part.from_text(text=f"[call:{name}]")])
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=content)],
        function_calls=[fc],
        text="",
    )


def _text_resp(text: str) -> SimpleNamespace:
    content = types.Content(role="model", parts=[types.Part.from_text(text=text)])
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=content)],
        function_calls=[],
        text=text,
    )


class _InProcessMCPBridge(MCPToolBridge):
    """MCPToolBridge backed directly by the real mcp-server tools + ASGI FastAPI."""

    def __init__(self, bearer_token: str) -> None:
        super().__init__(bearer_token=bearer_token)
        # Load mcp-server modules in an isolated import pass
        if str(MCP_DIR) not in sys.path:
            sys.path.insert(0, str(MCP_DIR))
        saved_app_mods = {
            k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")
        }
        for k in saved_app_mods:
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
            sys.modules.update(saved_app_mods)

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


class Stage6GenieTestSuite(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.drop_all(bind=engine)
        init_db()
        with SessionLocal() as db:
            stats = import_dataset(db, fmt="json")
            assert stats.restaurants_inserted == 120
            assert stats.dishes_inserted == 3000
        cls.client = TestClient(fastapi_app)

    def _new_user_token(self, diet: str = "veg", budget: float = 5000) -> str:
        resp = self.client.post(
            "/api/eval/token",
            json={
                "diet": diet,
                "allergens": [],
                "city": "Bengaluru",
                "budget": budget,
                "delivery_address": "Indiranagar, Bengaluru",
            },
        )
        self.assertEqual(resp.status_code, 201)
        return resp.json()["token"]

    async def test_01_multi_turn_memory_and_all_eight_tools(self) -> None:
        token = self._new_user_token(diet="veg", budget=5000)
        headers = {"Authorization": f"Bearer {token}"}
        conv_id = self.client.post("/api/genie/conversations", headers=headers).json()["id"]
        bridge = _InProcessMCPBridge(bearer_token=token)

        with SessionLocal() as db:
            from app.models.food import User

            conv = db.query(GenieConversation).filter(GenieConversation.id == conv_id).first()
            user = db.query(User).filter(User.id == conv.user_id).first()

            # Turn 1: Search restaurants + menu with veg, budget, allergen exclusions
            fake1 = _FakeGeminiClient(
                [
                    _tool_call_resp("search_restaurants", {"city": "Bengaluru", "veg_only": True}),
                    _tool_call_resp(
                        "get_menu",
                        {
                            "restaurant_id": "R001",
                            "veg_type": "veg",
                            "max_price": 400,
                            "exclude_allergens": ["peanuts"],
                        },
                    ),
                    _text_resp("I found vegetarian options at Chaat Hub 1 under ₹400 without peanuts."),
                ]
            )
            events1 = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Find spicy vegetarian food under ₹400 with no peanuts.",
                    mcp_bridge=bridge,
                    gemini_client=fake1,
                )
            ]
            self.assertEqual(events1[-1]["type"], "done")
            mem = events1[-1]["memory_state"]
            self.assertEqual(mem["city"], "Bengaluru")
            self.assertEqual(mem["diet"], "veg")
            self.assertEqual(mem["budget"], 400)
            self.assertIn("peanuts", mem["allergens"])
            self.assertEqual(mem["selected_restaurant_id"], "R001")

            # Turn 2: Add to cart -> view cart -> preview order
            fake2 = _FakeGeminiClient(
                [
                    _tool_call_resp("add_to_cart", {"dish_id": "D0005", "quantity": 2}),
                    _tool_call_resp("view_cart", {}),
                    _tool_call_resp("preview_order", {}),
                    _text_resp("Here is your order summary. Would you like me to place this order?"),
                ]
            )
            events2 = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Add two portions of Idli Sambar and preview my order.",
                    mcp_bridge=bridge,
                    gemini_client=fake2,
                )
            ]
            types2 = [e["type"] for e in events2]
            self.assertIn("cart_updated", types2)
            self.assertIn("token", types2)
            self.assertIsNotNone(events2[-1]["memory_state"].get("pending_confirmation_id"))

            # Turn 3: Explicit affirmative -> place_order -> track_order -> cancel_order
            fake3 = _FakeGeminiClient(
                [
                    _tool_call_resp("place_order", {"confirmation_id": "ignored_replaced_by_pending"}),
                    _tool_call_resp("track_order", {}),
                    _text_resp("Your order has been successfully placed!"),
                ]
            )
            events3 = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Yes, place the order.",
                    mcp_bridge=bridge,
                    gemini_client=fake3,
                )
            ]
            self.assertIn("cart_updated", [e["type"] for e in events3])
            order_id = events3[-1]["memory_state"]["last_order_id"]
            self.assertIsNotNone(order_id)

            # Turn 4: Cancel order
            fake4 = _FakeGeminiClient(
                [
                    _tool_call_resp("cancel_order", {"order_id": order_id}),
                    _text_resp("Your order has been cancelled."),
                ]
            )
            events4 = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Actually, cancel that order.",
                    mcp_bridge=bridge,
                    gemini_client=fake4,
                )
            ]
            tool_res4 = [e for e in events4 if e["type"] == "tool_result"][0]
            self.assertTrue(tool_res4["ok"])

            # Verify no bearer tokens or API keys were stored in GenieMessage
            msgs = db.query(GenieMessage).filter(GenieMessage.conversation_id == conv.id).all()
            serialized = json.dumps([{"c": m.content, "t": m.tool_events} for m in msgs])
            self.assertNotIn(token, serialized)
            self.assertNotIn("test-gemini-key-never-exposed", serialized)

    async def test_02_order_safety_blocks_unconfirmed_and_stale_previews(self) -> None:
        token = self._new_user_token(diet="veg", budget=5000)
        headers = {"Authorization": f"Bearer {token}"}
        conv_id = self.client.post("/api/genie/conversations", headers=headers).json()["id"]
        bridge = _InProcessMCPBridge(bearer_token=token)

        with SessionLocal() as db:
            from app.models.food import User

            conv = db.query(GenieConversation).filter(GenieConversation.id == conv_id).first()
            user = db.query(User).filter(User.id == conv.user_id).first()

            # Gemini tries to place_order without preview -> blocked
            fake_no_prev = _FakeGeminiClient(
                [
                    _tool_call_resp("place_order", {"confirmation_id": "cnf_fake", "user_confirmed": True}),
                    _text_resp("Let me preview your order first."),
                ]
            )
            evs = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Yes, order now.",
                    mcp_bridge=bridge,
                    gemini_client=fake_no_prev,
                )
            ]
            tr = [e for e in evs if e["type"] == "tool_result"][0]
            self.assertFalse(tr["ok"])

            # Add + preview, then modify cart -> invalidates pending_confirmation_id
            fake_mod = _FakeGeminiClient(
                [
                    _tool_call_resp("add_to_cart", {"dish_id": "D0005", "quantity": 1}),
                    _tool_call_resp("preview_order", {}),
                    _tool_call_resp("add_to_cart", {"dish_id": "D0005", "quantity": 1}),
                    _text_resp("Updated your cart. Would you like a fresh preview?"),
                ]
            )
            evs2 = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Add Idli Sambar, preview, then add one more.",
                    mcp_bridge=bridge,
                    gemini_client=fake_mod,
                )
            ]
            self.assertIsNone(evs2[-1]["memory_state"].get("pending_confirmation_id"))

            # Preview again, then Gemini tries place_order on non-affirmative message -> blocked
            fake_non_aff = _FakeGeminiClient(
                [
                    _tool_call_resp("preview_order", {}),
                    _text_resp("Would you like me to place this order?"),
                ]
            )
            [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Preview my order.",
                    mcp_bridge=bridge,
                    gemini_client=fake_non_aff,
                )
            ]
            fake_try_place = _FakeGeminiClient(
                [
                    _tool_call_resp("place_order", {"confirmation_id": "x", "user_confirmed": True}),
                    _text_resp("Sure, I won't place it yet."),
                ]
            )
            evs3 = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Wait, how long will delivery take?",
                    mcp_bridge=bridge,
                    gemini_client=fake_try_place,
                )
            ]
            tr3 = [e for e in evs3 if e["type"] == "tool_result"][0]
            self.assertFalse(tr3["ok"])

    async def test_03_streaming_endpoint_and_user_isolation(self) -> None:
        token_a = self._new_user_token()
        token_b = self._new_user_token()
        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        async def _fake_stream(**kwargs):
            yield {"type": "tool_start", "tool": "search_restaurants", "label": "Searching restaurants..."}
            yield {"type": "tool_result", "tool": "search_restaurants", "ok": True, "summary": "Found 20 restaurants"}
            yield {"type": "token", "text": "Here are "}
            yield {"type": "token", "text": "some options."}
            yield {"type": "done", "conversation_id": kwargs["conversation"].id, "message_id": 1, "memory_state": {}}

        with patch("app.api.genie.stream_genie_turn", side_effect=_fake_stream):
            resp = self.client.post(
                "/api/genie/chat/stream",
                headers=headers_a,
                json={"message": "Find veg food"},
            )
            self.assertEqual(resp.status_code, 200)
            self.assertIn("text/event-stream", resp.headers["content-type"])
            body = resp.text
            self.assertIn('"type": "tool_start"', body)
            self.assertIn('"type": "token"', body)
            self.assertIn('"type": "done"', body)

        convs_a = self.client.get("/api/genie/conversations", headers=headers_a).json()
        self.assertEqual(len(convs_a), 1)
        conv_a_id = convs_a[0]["id"]

        # User B cannot list, read, stream into, or delete User A's conversation
        self.assertEqual(self.client.get("/api/genie/conversations", headers=headers_b).json(), [])
        self.assertEqual(self.client.get(f"/api/genie/conversations/{conv_a_id}", headers=headers_b).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/genie/conversations/{conv_a_id}", headers=headers_b).status_code, 404)
        self.assertEqual(
            self.client.post(
                "/api/genie/chat/stream",
                headers=headers_b,
                json={"conversation_id": conv_a_id, "message": "hi"},
            ).status_code,
            404,
        )

    async def test_04_gemini_and_mcp_error_handling(self) -> None:
        token = self._new_user_token()
        headers = {"Authorization": f"Bearer {token}"}
        conv_id = self.client.post("/api/genie/conversations", headers=headers).json()["id"]
        bridge = _InProcessMCPBridge(bearer_token=token)

        with SessionLocal() as db:
            from app.models.food import User

            conv = db.query(GenieConversation).filter(GenieConversation.id == conv_id).first()
            user = db.query(User).filter(User.id == conv.user_id).first()

            # Gemini 429 rate limit handled gracefully
            rate_limited = _FakeGeminiClient([RuntimeError("429 Resource Exhausted")])
            evs = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Hello",
                    mcp_bridge=bridge,
                    gemini_client=rate_limited,
                )
            ]
            self.assertEqual(evs[-1]["type"], "error")
            self.assertIn("too many requests", evs[-1]["message"].lower())

            # Unreachable MCP server handled gracefully
            down_bridge = MCPToolBridge(bearer_token=token, mcp_url="http://127.0.0.1:59998/mcp", timeout=0.5)
            evs_mcp = [
                ev
                async for ev in stream_genie_turn(
                    db=db,
                    user=user,
                    conversation=conv,
                    user_message="Hello",
                    mcp_bridge=down_bridge,
                    gemini_client=_FakeGeminiClient([]),
                )
            ]
            self.assertEqual(evs_mcp[-1]["type"], "error")
            self.assertIn("mcp", evs_mcp[-1]["message"].lower())


if __name__ == "__main__":
    unittest.main()
