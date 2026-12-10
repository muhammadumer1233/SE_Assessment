class MetricRegistry:

    def __init__(self):
        # metric name to its details
        self.metrics = {}

    def add(self, name, function, source, label, description=""):
        # stop two metrics from sharing a name
        if name in self.metrics:
            raise ValueError("metric already exists: " + name)

        # keep the function with the dataset it reads
        details = {}
        details["function"] = function
        details["source"] = source
        details["label"] = label
        details["description"] = description
        self.metrics[name] = details

    def calculate(self, name, datasets):
        # look up the metric and its dataset
        metric = self.metrics[name]
        source_name = metric["source"]
        data = datasets[source_name]

        # run the metric function on that dataset
        metric_function = metric["function"]
        result = metric_function(data)
        return result

    def label(self, name):
        # the readable name shown on the dashboard
        metric = self.metrics[name]
        return metric["label"]

    def names(self):
        # every metric name, in the order added
        name_list = []
        for name in self.metrics:
            name_list.append(name)
        return name_list
