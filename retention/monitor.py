"""What is the running service doing? Numbers for a monitoring tool such as Prometheus, without any customer data."""
from collections import deque
from threading import Lock

import pandas as pd
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

from retention.data import FEATURES
from retention.drift import compare

ENOUGH, KEEP, EVERY = 500, 2000, 100     # customers


class Monitor:
    def __init__(self, reference: pd.DataFrame, version: int):
        self.registry = r = CollectorRegistry()
        self.requests = Counter("planner_requests", "Requests by path and status", ["path", "status"], registry=r)
        self.seconds = Histogram("planner_seconds", "Time per request", ["path"], registry=r)
        self.scored = Counter("planner_customers_scored", "Customers scored", registry=r)
        self.offers = Counter("planner_offers_proposed", "Offers proposed", registry=r)
        self.drafts = Counter("planner_drafts", "Drafts by writer", ["written_by"], registry=r)
        self.drift = Gauge("planner_drift_psi", "Largest PSI among recent customers. Above 0.25: check the data", registry=r)
        Gauge("planner_model_version", "Model version in use", registry=r).set(version)
        self.reference, self.recent, self.since, self.lock = reference, deque(maxlen=KEEP), 0, Lock()

    def saw(self, customers: pd.DataFrame, offers: int):
        """Remember the features of recent customers, in memory only and without the customer number."""
        self.scored.inc(len(customers))
        self.offers.inc(offers)
        with self.lock:
            self.recent.extend(customers[FEATURES].to_dict("records"))
            self.since += len(customers)
            if len(self.recent) >= ENOUGH and self.since >= EVERY:
                self.drift.set(compare(self.reference, pd.DataFrame(self.recent))["psi"].max())
                self.since = 0
