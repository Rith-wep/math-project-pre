import json
import unittest
from jsonschema import ValidationError
from classification import fixture
from storage import VERSION


# exercise the offline adapter without constructing any live transport
def sample(**changes):
    item = dict(field="year", value="2023", page="test-0001", imageDigest="a"*64,
                confidence=0.41, uncertainty="cover may show a printing date")
    item.update(changes)
    result = dict(version=VERSION, edition="test", provider="simulated", origin="offline_fixture", suggestions=[item])
    return json.dumps(dict(candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text=json.dumps(result))]))])).encode()


class OfflineClassification(unittest.TestCase):
    # route conflicts to review while keeping the original confirmed year
    def test_preservation(self):
        confirmed = {"year":"2022"}
        args = ("test", {"test-0001":"a"*64}, confirmed)
        self.assertEqual(fixture(sample(), *args)[0]["state"], "REVIEW_REQUIRED")
        self.assertEqual(fixture(sample(field="topic", value="limits"), *args)[0]["state"], "SUGGESTED")
        self.assertEqual(confirmed, {"year":"2022"})

    # reject missing evidence, invented rights and malformed uncertainty scores
    def test_invalid(self):
        args = ("test", {"test-0001":"a"*64}, {})
        with self.assertRaises(ValueError):
            fixture(sample(page="test-0002"), *args)
        for change in (dict(confidence=1.1), dict(field="rights"), dict(approved=True)):
            with self.assertRaises(ValidationError):
                fixture(sample(**change), *args)
