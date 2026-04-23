"""Tests for Tool Lambda functions — business logic with mocked DynamoDB.

Validates:
  - Req 4.3: Tool Lambda CRUD operations
  - Req 4.8: Stock deduction on order creation
  - Req 4.9: Stock restoration on order cancellation
  - Input validation and error handling
"""

import json
from decimal import Decimal
from unittest.mock import patch, MagicMock

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(body: dict) -> dict:
    return {"body": json.dumps(body)}


def _parse_body(response: dict) -> dict:
    return json.loads(response["body"])


# ---------------------------------------------------------------------------
# query_products tests
# ---------------------------------------------------------------------------

class TestQueryProducts:
    """Tests for query_products Lambda."""

    @patch("backend.tool_lambdas.query_products.table")
    def test_returns_all_products(self, mock_table):
        mock_table.scan.return_value = {
            "Items": [
                {"product_id": "PROD-001", "name": "iPhone", "manufacturer": "Apple",
                 "price": Decimal("8999"), "stock": 50},
            ]
        }
        from backend.tool_lambdas.query_products import handler

        resp = handler(_make_event({}), None)
        assert resp["statusCode"] == 200
        body = _parse_body(resp)
        assert body["count"] == 1
        assert body["products"][0]["product_id"] == "PROD-001"

    @patch("backend.tool_lambdas.query_products.table")
    def test_filter_by_name(self, mock_table):
        mock_table.scan.return_value = {"Items": []}
        from backend.tool_lambdas.query_products import handler

        resp = handler(_make_event({"name": "iPhone"}), None)
        assert resp["statusCode"] == 200
        # Verify scan was called with a FilterExpression
        call_kwargs = mock_table.scan.call_args[1]
        assert "FilterExpression" in call_kwargs

    @patch("backend.tool_lambdas.query_products.table")
    def test_empty_result(self, mock_table):
        mock_table.scan.return_value = {"Items": []}
        from backend.tool_lambdas.query_products import handler

        resp = handler(_make_event({}), None)
        body = _parse_body(resp)
        assert body["count"] == 0
        assert body["products"] == []

    @patch("backend.tool_lambdas.query_products.table")
    def test_pagination_handling(self, mock_table):
        """Should handle DynamoDB pagination."""
        mock_table.scan.side_effect = [
            {"Items": [{"product_id": "P1", "name": "A", "manufacturer": "X",
                        "price": Decimal("100"), "stock": 10}],
             "LastEvaluatedKey": {"product_id": "P1"}},
            {"Items": [{"product_id": "P2", "name": "B", "manufacturer": "Y",
                        "price": Decimal("200"), "stock": 20}]},
        ]
        from backend.tool_lambdas.query_products import handler

        resp = handler(_make_event({}), None)
        body = _parse_body(resp)
        assert body["count"] == 2


# ---------------------------------------------------------------------------
# get_product_detail tests
# ---------------------------------------------------------------------------

class TestGetProductDetail:
    """Tests for get_product_detail Lambda."""

    @patch("backend.tool_lambdas.get_product_detail.table")
    def test_returns_product(self, mock_table):
        mock_table.get_item.return_value = {
            "Item": {
                "product_id": "PROD-001", "name": "iPhone 16 Pro",
                "manufacturer": "Apple", "price": Decimal("8999"),
                "stock": 50, "specs": {"屏幕": "6.7寸"},
                "category": "手机", "description": "旗舰手机",
                "source": "mock", "source_url": "", "image_url": "",
                "created_at": "2025-01-01T00:00:00Z",
            }
        }
        from backend.tool_lambdas.get_product_detail import handler

        resp = handler(_make_event({"product_id": "PROD-001"}), None)
        assert resp["statusCode"] == 200
        body = _parse_body(resp)
        assert body["product"]["name"] == "iPhone 16 Pro"
        assert body["product"]["specs"] == {"屏幕": "6.7寸"}

    @patch("backend.tool_lambdas.get_product_detail.table")
    def test_missing_product_id(self, mock_table):
        from backend.tool_lambdas.get_product_detail import handler

        resp = handler(_make_event({}), None)
        assert resp["statusCode"] == 400

    @patch("backend.tool_lambdas.get_product_detail.table")
    def test_product_not_found(self, mock_table):
        mock_table.get_item.return_value = {}
        from backend.tool_lambdas.get_product_detail import handler

        resp = handler(_make_event({"product_id": "NONEXISTENT"}), None)
        assert resp["statusCode"] == 404


# ---------------------------------------------------------------------------
# query_orders tests
# ---------------------------------------------------------------------------

class TestQueryOrders:
    """Tests for query_orders Lambda."""

    @patch("backend.tool_lambdas.query_orders.table")
    def test_query_by_order_id(self, mock_table):
        mock_table.get_item.return_value = {
            "Item": {
                "order_id": "ORD-123", "user_name": "alice",
                "items": [], "total_amount": Decimal("100"),
                "status": "pending", "created_at": "2025-01-01T00:00:00Z",
                "updated_at": "2025-01-01T00:00:00Z",
            }
        }
        from backend.tool_lambdas.query_orders import handler

        resp = handler(_make_event({"order_id": "ORD-123"}), None)
        assert resp["statusCode"] == 200
        body = _parse_body(resp)
        assert body["count"] == 1
        assert body["orders"][0]["order_id"] == "ORD-123"

    @patch("backend.tool_lambdas.query_orders.table")
    def test_query_by_user_name(self, mock_table):
        mock_table.query.return_value = {
            "Items": [
                {"order_id": "ORD-1", "user_name": "bob", "items": [],
                 "total_amount": Decimal("50"), "status": "paid",
                 "created_at": "2025-01-01", "updated_at": "2025-01-01"},
            ]
        }
        from backend.tool_lambdas.query_orders import handler

        resp = handler(_make_event({"user_name": "bob"}), None)
        assert resp["statusCode"] == 200
        body = _parse_body(resp)
        assert body["count"] == 1

    @patch("backend.tool_lambdas.query_orders.table")
    def test_missing_params(self, mock_table):
        from backend.tool_lambdas.query_orders import handler

        resp = handler(_make_event({}), None)
        assert resp["statusCode"] == 400

    @patch("backend.tool_lambdas.query_orders.table")
    def test_order_not_found(self, mock_table):
        mock_table.get_item.return_value = {}
        from backend.tool_lambdas.query_orders import handler

        resp = handler(_make_event({"order_id": "NONEXISTENT"}), None)
        assert resp["statusCode"] == 404


# ---------------------------------------------------------------------------
# create_order tests
# ---------------------------------------------------------------------------

class TestCreateOrder:
    """Tests for create_order Lambda."""

    @patch("backend.tool_lambdas.create_order.dynamodb_client")
    @patch("backend.tool_lambdas.create_order.products_table")
    def test_successful_order(self, mock_products, mock_client):
        mock_products.get_item.return_value = {
            "Item": {"product_id": "P1", "price": Decimal("100"), "stock": 10}
        }
        mock_client.transact_write_items.return_value = {}

        from backend.tool_lambdas.create_order import handler

        resp = handler(_make_event({
            "user_name": "alice",
            "items": [{"product_id": "P1", "quantity": 2}],
        }), None)
        assert resp["statusCode"] == 201
        body = _parse_body(resp)
        assert body["order"]["user_name"] == "alice"
        assert body["order"]["total_amount"] == 200.0
        assert body["order"]["status"] == "pending"
        assert body["order"]["order_id"].startswith("ORD-")

    @patch("backend.tool_lambdas.create_order.dynamodb_client")
    @patch("backend.tool_lambdas.create_order.products_table")
    def test_missing_user_name(self, mock_products, mock_client):
        from backend.tool_lambdas.create_order import handler

        resp = handler(_make_event({"items": [{"product_id": "P1", "quantity": 1}]}), None)
        assert resp["statusCode"] == 400

    @patch("backend.tool_lambdas.create_order.dynamodb_client")
    @patch("backend.tool_lambdas.create_order.products_table")
    def test_empty_items(self, mock_products, mock_client):
        from backend.tool_lambdas.create_order import handler

        resp = handler(_make_event({"user_name": "alice", "items": []}), None)
        assert resp["statusCode"] == 400

    @patch("backend.tool_lambdas.create_order.dynamodb_client")
    @patch("backend.tool_lambdas.create_order.products_table")
    def test_product_not_found(self, mock_products, mock_client):
        mock_products.get_item.return_value = {}
        from backend.tool_lambdas.create_order import handler

        resp = handler(_make_event({
            "user_name": "alice",
            "items": [{"product_id": "NOPE", "quantity": 1}],
        }), None)
        assert resp["statusCode"] == 404

    @patch("backend.tool_lambdas.create_order.dynamodb_client")
    @patch("backend.tool_lambdas.create_order.products_table")
    def test_insufficient_stock(self, mock_products, mock_client):
        """Stock check failure should return 409."""
        from botocore.exceptions import ClientError

        mock_products.get_item.return_value = {
            "Item": {"product_id": "P1", "price": Decimal("100"), "stock": 5}
        }

        # Create a real ClientError subclass that matches the except clause
        class TransactionCanceledException(ClientError):
            pass

        mock_client.exceptions.TransactionCanceledException = TransactionCanceledException

        error_response = {
            "Error": {"Code": "TransactionCanceledException", "Message": "Transaction cancelled"},
            "CancellationReasons": [{"Code": "ConditionalCheckFailed"}],
        }
        exc_instance = TransactionCanceledException(error_response, "TransactWriteItems")
        exc_instance.response = error_response
        mock_client.transact_write_items.side_effect = exc_instance

        from backend.tool_lambdas.create_order import handler

        resp = handler(_make_event({
            "user_name": "alice",
            "items": [{"product_id": "P1", "quantity": 100}],
        }), None)
        assert resp["statusCode"] == 409
        body = _parse_body(resp)
        assert "库存不足" in body["error"]

    @patch("backend.tool_lambdas.create_order.dynamodb_client")
    @patch("backend.tool_lambdas.create_order.products_table")
    def test_invalid_quantity(self, mock_products, mock_client):
        from backend.tool_lambdas.create_order import handler

        resp = handler(_make_event({
            "user_name": "alice",
            "items": [{"product_id": "P1", "quantity": 0}],
        }), None)
        assert resp["statusCode"] == 400


# ---------------------------------------------------------------------------
# update_order_status tests
# ---------------------------------------------------------------------------

class TestUpdateOrderStatus:
    """Tests for update_order_status Lambda."""

    @patch("backend.tool_lambdas.update_order_status.table")
    def test_successful_update(self, mock_table):
        mock_table.update_item.return_value = {"Attributes": {"status": "shipped"}}
        from backend.tool_lambdas.update_order_status import handler

        resp = handler(_make_event({"order_id": "ORD-1", "status": "shipped"}), None)
        assert resp["statusCode"] == 200
        body = _parse_body(resp)
        assert body["status"] == "shipped"

    @patch("backend.tool_lambdas.update_order_status.table")
    def test_missing_order_id(self, mock_table):
        from backend.tool_lambdas.update_order_status import handler

        resp = handler(_make_event({"status": "shipped"}), None)
        assert resp["statusCode"] == 400

    @patch("backend.tool_lambdas.update_order_status.table")
    def test_invalid_status(self, mock_table):
        from backend.tool_lambdas.update_order_status import handler

        resp = handler(_make_event({"order_id": "ORD-1", "status": "invalid"}), None)
        assert resp["statusCode"] == 400
        body = _parse_body(resp)
        assert "Invalid status" in body["error"]

    @patch("backend.tool_lambdas.update_order_status.table")
    def test_valid_statuses_accepted(self, mock_table):
        """All valid statuses should be accepted."""
        mock_table.update_item.return_value = {"Attributes": {}}
        from backend.tool_lambdas.update_order_status import handler

        for status in ["pending", "paid", "shipped", "delivered", "cancelled"]:
            resp = handler(_make_event({"order_id": "ORD-1", "status": status}), None)
            assert resp["statusCode"] == 200, f"Status '{status}' should be valid"


# ---------------------------------------------------------------------------
# cancel_order tests
# ---------------------------------------------------------------------------

class TestCancelOrder:
    """Tests for cancel_order Lambda."""

    @patch("backend.tool_lambdas.cancel_order.dynamodb_client")
    @patch("backend.tool_lambdas.cancel_order.orders_table")
    def test_successful_cancel(self, mock_orders, mock_client):
        mock_orders.get_item.return_value = {
            "Item": {
                "order_id": "ORD-1", "status": "pending",
                "items": json.dumps([{"product_id": "P1", "quantity": 2}]),
            }
        }
        mock_client.transact_write_items.return_value = {}

        from backend.tool_lambdas.cancel_order import handler

        resp = handler(_make_event({"order_id": "ORD-1"}), None)
        assert resp["statusCode"] == 200
        body = _parse_body(resp)
        assert body["status"] == "cancelled"

        # Verify transaction includes stock restoration + status update
        call_args = mock_client.transact_write_items.call_args[1]
        transact_items = call_args["TransactItems"]
        assert len(transact_items) == 2  # 1 stock restore + 1 status update

    @patch("backend.tool_lambdas.cancel_order.dynamodb_client")
    @patch("backend.tool_lambdas.cancel_order.orders_table")
    def test_missing_order_id(self, mock_orders, mock_client):
        from backend.tool_lambdas.cancel_order import handler

        resp = handler(_make_event({}), None)
        assert resp["statusCode"] == 400

    @patch("backend.tool_lambdas.cancel_order.dynamodb_client")
    @patch("backend.tool_lambdas.cancel_order.orders_table")
    def test_order_not_found(self, mock_orders, mock_client):
        mock_orders.get_item.return_value = {}
        from backend.tool_lambdas.cancel_order import handler

        resp = handler(_make_event({"order_id": "NOPE"}), None)
        assert resp["statusCode"] == 404

    @patch("backend.tool_lambdas.cancel_order.dynamodb_client")
    @patch("backend.tool_lambdas.cancel_order.orders_table")
    def test_already_cancelled(self, mock_orders, mock_client):
        mock_orders.get_item.return_value = {
            "Item": {"order_id": "ORD-1", "status": "cancelled", "items": "[]"}
        }
        from backend.tool_lambdas.cancel_order import handler

        resp = handler(_make_event({"order_id": "ORD-1"}), None)
        assert resp["statusCode"] == 409
        body = _parse_body(resp)
        assert "already cancelled" in body["error"]


# ---------------------------------------------------------------------------
# create_product tests
# ---------------------------------------------------------------------------

class TestCreateProduct:
    """Tests for create_product Lambda."""

    @patch("backend.tool_lambdas.create_product.table")
    def test_successful_create(self, mock_table):
        mock_table.put_item.return_value = {}
        from backend.tool_lambdas.create_product import handler

        resp = handler(_make_event({
            "name": "Test Product",
            "manufacturer": "TestCo",
            "price": 999,
            "category": "配件",
        }), None)
        assert resp["statusCode"] == 201
        body = _parse_body(resp)
        assert body["product"]["name"] == "Test Product"
        assert body["product"]["source"] == "amazon_search"
        assert body["product"]["product_id"].startswith("PROD-")

    @patch("backend.tool_lambdas.create_product.table")
    def test_missing_name(self, mock_table):
        from backend.tool_lambdas.create_product import handler

        resp = handler(_make_event({"manufacturer": "TestCo"}), None)
        assert resp["statusCode"] == 400
        body = _parse_body(resp)
        assert "name" in body["error"]

    @patch("backend.tool_lambdas.create_product.table")
    def test_stock_is_random_positive(self, mock_table):
        """Stock should be auto-generated as a random positive integer."""
        mock_table.put_item.return_value = {}
        from backend.tool_lambdas.create_product import handler

        resp = handler(_make_event({"name": "Widget"}), None)
        body = _parse_body(resp)
        assert body["product"]["stock"] > 0
