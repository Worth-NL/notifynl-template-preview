import pytest

from app.config import Config, configs


@pytest.mark.parametrize("environment", ["development", "testnl", "production"])
def test_nl_workers_exit_on_broker_connection_loss(environment):
    # a worker that reconnects in-process stops polling SQS (celery/kombu#2768); Kubernetes restarts it instead
    celery_config = configs[environment].CELERY

    assert celery_config["broker_connection_retry"] is False
    assert celery_config["broker_connection_retry_on_startup"] is True


def test_upstream_celery_config_is_left_alone():
    assert "broker_connection_retry" not in Config.CELERY
