import os

import pandas as pd

from framework.access import AccessPolicy
from framework.filters import FilterSet
from framework.metrics import MetricRegistry


class Dashboard:

    title = "Dashboard"

    cleaning_log_path = ""

    def __init__(self):
        self.sources = {}

        # shared 
        self.metrics = MetricRegistry()
        self.filters = FilterSet()
        self.access = AccessPolicy()

        # subclass setup
        self.setup()

    def setup(self):
        # subclasses add sources metrics filters and roles
        raise NotImplementedError("each dashboard must write its own setup()")

    def add_source(self, source):
        # add a source
        self.sources[source.name] = source

    def load_data(self):
        datasets = {}
        for name in self.sources:
            source = self.sources[name]
            datasets[name] = source.load()
        return datasets

    def cleaning_log(self):
        #  empty table 
        if not os.path.exists(self.cleaning_log_path):
            empty_log = pd.DataFrame()
            return empty_log

        log = pd.read_csv(self.cleaning_log_path)
        return log

    def visible_data(self, datasets, role):
        # remove rows the role may not see
        visible = self.access.limit_all(datasets, role)
        return visible

    def filtered_data(self, visible, selections):
        # apply the filters 
        filtered = self.filters.apply_to_all(visible, selections)
        return filtered

    def metric(self, name, datasets, role):
        # refuse metrics this role may not see
        if not self.access.can_see_metric(role, name):
            return None

        value = self.metrics.calculate(name, datasets)
        return value

    def layout(self, datasets, role, selections):
        raise NotImplementedError("each dashboard must write its own layout()")
