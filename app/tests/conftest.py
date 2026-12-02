import pytest

from dnet_diag.codes import CodeBook
from dnet_diag.demo import DemoSource, demo_config
from dnet_diag.view import build_view


@pytest.fixture(scope="session")
def book():
    return CodeBook.load()


@pytest.fixture
def demo_vm(book):
    cfg = demo_config()
    return build_view(DemoSource(cfg).read(), cfg, book)
