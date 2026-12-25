import unittest

import pandas as pd

from features import extract_features, clean_observations


def measurements():
    return pd.DataFrame({
        "mjd": [60000, 60002, 60004, 60006, 60008, 60010],
        "fid": [1] * 6,
        "isdiffpos": [1] * 6,
        "magpsf": [20.0, 19.0, 17.0, 17.5, 18.0, 19.0],
        "sigmapsf": [0.1] * 6
    })


class FeaturesTest(unittest.TestCase):
    def test_peak_and_span(self):
        features = extract_features(measurements())
        self.assertEqual(features["span_days"], 10)
        self.assertEqual(features["brightest_magnitude"], 17)
        self.assertEqual(features["observations"], 6)
        self.assertGreater(features["rise_rate"], 0)
        self.assertGreater(features["fade_rate"], 0)

    def test_insufficient_data(self):
        self.assertIsNone(extract_features(measurements().head(5)))

    def test_window_and_quality(self):
        rows = measurements()
        extra = rows.iloc[[0]].copy()
        extra["mjd"] = 60150
        bad = rows.iloc[[0]].copy()
        bad["sigmapsf"] = 1
        clean = clean_observations(pd.concat([rows, extra, bad]))
        self.assertEqual(len(clean), 6)


if __name__ == "__main__":
    unittest.main()
