"""Interactive minimum spanning networks from Python and Jupyter."""

__version__ = "0.1.1"

from msnwidget_py._static import get_build_info

_UPSTREAM_BUILD_INFO = get_build_info()
MSNWIDGET_JS_VERSION = _UPSTREAM_BUILD_INFO["version"]
MSNWIDGET_JS_REVISION = _UPSTREAM_BUILD_INFO["sourceRevision"]

from msnwidget_py._widget import MsnWidget, msn_widget  # noqa: E402
from msnwidget_py.data import example_data  # noqa: E402

__all__ = [
    "MSNWIDGET_JS_REVISION",
    "MSNWIDGET_JS_VERSION",
    "MsnWidget",
    "__version__",
    "example_data",
    "msn_widget",
]
