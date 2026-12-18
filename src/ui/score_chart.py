"""Session score chart backed by the shared SVG line chart."""

from ui.line_chart import LineChart


class ScoreChart(LineChart):
    def __init__(self):
        super().__init__(title="Average score by session", empty_text="No scored sessions yet")
        self.history = None

    def display(self, history):
        self.history = history
        self.set_values(history.scores)
