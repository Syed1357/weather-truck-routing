from django.test import SimpleTestCase

from .services import classify_risk


class ClassifyRiskTests(SimpleTestCase):
    def test_calm_weather_is_low(self):
        self.assertEqual(classify_risk(10, 0, 0, 20000)["label"], "Low")

    def test_heavy_load_in_strong_wind_is_no_travel(self):
        self.assertEqual(classify_risk(50, 0, 0, 35000)["label"], "No Travel")

    def test_heaviest_load_in_high_wind_is_severe(self):
        self.assertEqual(classify_risk(40, 0, 0, 45000)["label"], "Severe")

    def test_extreme_rain_is_no_travel(self):
        self.assertEqual(classify_risk(10, 1.2, 0, 20000)["label"], "No Travel")