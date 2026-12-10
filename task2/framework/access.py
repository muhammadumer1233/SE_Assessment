class AccessPolicy:

    def __init__(self):
        # role name to what the role may see
        self.roles = {}

    def add_role(self, role, metrics="all", row_limits=None):
        # no row limits means every row is visible
        if row_limits is None:
            row_limits = {}

        rules = {}
        rules["metrics"] = metrics
        rules["row_limits"] = row_limits
        self.roles[role] = rules

    def check_role(self, role):
        # refuse unknown roles instead of showing everything
        if role not in self.roles:
            raise PermissionError("unknown role: " + str(role))

    def can_see_metric(self, role, metric_name):
        self.check_role(role)
        allowed = self.roles[role]["metrics"]

        # all gives access to every metric
        if allowed == "all":
            return True
        if metric_name in allowed:
            return True
        return False

    def limit_rows(self, data, role):
        self.check_role(role)
        row_limits = self.roles[role]["row_limits"]

        for column in row_limits:
            # hide data that cannot be split by this column
            if column not in data.columns:
                empty_data = data.iloc[0:0]
                return empty_data

            # keep only rows the role may see
            allowed_values = row_limits[column]
            keep = data[column].isin(allowed_values)
            data = data[keep]

        return data

    def limit_all(self, datasets, role):
        # apply the row limits to every dataset
        limited = {}
        for name in datasets:
            limited[name] = self.limit_rows(datasets[name], role)
        return limited
