"""Module to test main app"""

import pytest
from httpx import Timeout
from redis.asyncio.retry import Retry
from redis.exceptions import ConnectionError, TimeoutError
from starlette.testclient import TestClient


class TestMain:
    """Tests app endpoints"""

    def test_app_shares_orcid_client(self):
        """Tests the shared ORCID client is created with the API host and
        the request timeout, and closed on shutdown."""
        from orcid_service_server.main import app

        with TestClient(app):
            orcid_client = app.state.orcid_client
            assert "http://example.com/pub/" == str(orcid_client.base_url)
            assert "application/json" == orcid_client.headers["Accept"]
            assert Timeout(8.0) == orcid_client.timeout
            assert not orcid_client.is_closed
        assert orcid_client.is_closed

    def test_get_healthcheck(self, client: TestClient):
        """Tests healthcheck"""
        response = client.get("/healthcheck")
        assert 200 == response.status_code

    def test_app_with_redis(self, client_with_redis: TestClient):
        """Tests client is instantiated correctly when redis_url set."""
        from orcid_service_server import main

        response = client_with_redis.get("/healthcheck")
        assert 200 == response.status_code
        kwargs = main.from_url.call_args.kwargs
        assert kwargs["socket_timeout"] == 5
        assert kwargs["socket_connect_timeout"] == 5
        assert kwargs["health_check_interval"] == 30
        assert isinstance(kwargs["retry"], Retry)
        assert kwargs["retry_on_error"] == [ConnectionError, TimeoutError]

    def test_app_with_in_memory_cache(self, client: TestClient):
        """Tests client is instantiated correctly when redis_url None."""
        response = client.get("/healthcheck")
        assert 200 == response.status_code

    def test_operation_ids_are_clean(self, client: TestClient):
        """Tests the generated client gets readable method names"""
        spec = client.get("/openapi.json").json()
        operation_ids = {
            path: list(ops.values())[0]["operationId"]
            for path, ops in spec["paths"].items()
        }
        assert "get_health" == operation_ids["/healthcheck"]
        assert "get_orcid" == operation_ids["/orcid/{name}"]


if __name__ == "__main__":
    pytest.main([__file__])
