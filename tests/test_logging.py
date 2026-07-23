import logging


def test_logging_middleware_logs_request(client, caplog):
    caplog.set_level(logging.INFO)
    client.get("/api/v1/health")

    middleware_logs = [
        message
        for logger_name, _level, message in caplog.record_tuples
        if logger_name == "middleware"
    ]

    assert "GET /api/v1/health ->" in " ".join(middleware_logs)
