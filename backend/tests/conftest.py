import pytest


@pytest.fixture(scope="session", autouse=True)
def seed_reference_data():
    """Seed the local reference catalogue before API integration tests run."""
    from app.seed import run

    run()
