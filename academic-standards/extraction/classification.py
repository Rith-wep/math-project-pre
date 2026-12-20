"""Offline classification proposals for the existing page evidence pipeline."""
from jsonschema import Draft202012Validator
from schemas import ID, PAGE, SCORE, SHA, enum, many, record, shape
from providers import envelope

FIELDS = ("khmerTitle alternativeTitle type grade subject year session stream language "
          "author publisher curriculumVersion topic")
SUGGESTION = shape(dict(field=enum(FIELDS), value={"type":"string", "minLength":1, "maxLength":200},
                        page=PAGE, imageDigest=SHA, confidence=SCORE, uncertainty={"type":"string", "maxLength":200}))
CONTRACT = record(edition=ID, provider=ID, origin=enum("offline_fixture ai_suggestion"),
                  suggestions=many(SUGGESTION))
VALIDATOR = Draft202012Validator(CONTRACT)


# bind each suggestion to an authorized page image and preserve existing decisions
def proposals(payload, edition, evidence, confirmed):
    VALIDATOR.validate(payload)
    if payload["edition"] != edition:
        raise ValueError("edition mismatch")
    result = []
    for item in payload["suggestions"]:
        if evidence.get(item["page"]) != item["imageDigest"]:
            raise ValueError("unbound evidence")
        result.append(dict(item, origin=payload["origin"], provider=payload["provider"],
                           edition=edition, state="REVIEW_REQUIRED" if item["field"] in confirmed else "SUGGESTED"))
    return result


# decode only simulated responses through the existing provider adapter
def fixture(raw, edition, evidence, confirmed):
    payload = envelope(raw)
    if payload.get("origin") != "offline_fixture":
        raise ValueError("fixture required")
    return proposals(payload, edition, evidence, confirmed)
