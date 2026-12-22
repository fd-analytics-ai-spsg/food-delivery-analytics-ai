"""Lets the offline tests run where google-cloud-bigquery is not installed."""
import sys
from types import ModuleType, SimpleNamespace

try:
    import google.cloud.bigquery  # noqa: F401
except ImportError:
    bigquery = ModuleType("google.cloud.bigquery")
    bigquery.Client = object
    bigquery.QueryJobConfig = SimpleNamespace
    cloud = ModuleType("google.cloud")
    cloud.bigquery = bigquery
    google = ModuleType("google")
    google.cloud = cloud
    sys.modules.update({"google": google, "google.cloud": cloud, "google.cloud.bigquery": bigquery})