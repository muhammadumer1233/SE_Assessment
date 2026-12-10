import pandas as pd


class Filter:

    def __init__(self, column, label, kind):
        self.column = column
        self.label = label
        self.kind = kind


class FilterSet:

    def __init__(self):
        self.filters = []

    def add_date_range(self, column, label):
        # a filter with a start and end date
        new_filter = Filter(column, label, "date_range")
        self.filters.append(new_filter)

    def add_choice(self, column, label):
        # a filter where the user picks values from a list
        new_filter = Filter(column, label, "choice")
        self.filters.append(new_filter)

    def apply_date_range(self, data, column, chosen):
        # keep rows between start and end 
        start_date = pd.Timestamp(chosen[0])
        end_date = pd.Timestamp(chosen[1])
        after_start = data[column] >= start_date
        before_end = data[column] <= end_date
        keep = after_start & before_end
        return data[keep]

    def apply_choice(self, data, column, chosen):
        if len(chosen) == 0:
            return data

        # keep rows whose value was picked
        keep = data[column].isin(chosen)
        return data[keep]

    def apply(self, data, selections):
        for one_filter in self.filters:
            column = one_filter.column

            # skip filters 
            if column not in selections:
                continue
            if column not in data.columns:
                continue

            chosen = selections[column]

            if one_filter.kind == "date_range":
                data = self.apply_date_range(data, column, chosen)
            elif one_filter.kind == "choice":
                data = self.apply_choice(data, column, chosen)

        return data

    def apply_to_all(self, datasets, selections):
        filtered = {}
        for name in datasets:
            filtered[name] = self.apply(datasets[name], selections)
        return filtered
