import os

# Tests run in parallel, so each test process gets its own database
os.environ["DATABASE_URL"] = ("postgresql+psycopg://launchpad:test@127.0.0.1:55432/test_"
                              + os.getenv("PYTEST_XDIST_WORKER", "main"))
os.environ["API_TOKEN"] = "test-token"
os.environ["CHART_COMMIT"] = "c" * 40

from tests.pretend import tables, world  # noqa: E402, F401  (fixtures)
