import json

import pytest
from pydantic import ValidationError

from emergency.annotations import ANNOTATIONS_PATH, Annotations, annotations


def test_seventeen_recordings_are_annotated():
    data = annotations()
    assert len(data.recordings) == 17
    assert len({r.id for r in data.recordings}) == 17
    for recording in data.recordings:
        callers = [t for t in recording.turns if t.speaker == "caller"]
        assert callers and all(t.expected is not None for t in callers)
        assert any(t.expected for t in callers), recording.id


def test_pilot_hashes_match_documented_sources():
    by_id = {r.id: r.sha256 for r in annotations().recordings}
    assert by_id["espagnol_1.3"] == "49578725dddb9d73ff5193224ae52cc01d8fc0b4090d43784c3fa3321e1c4eb4"


@pytest.mark.parametrize("change,message", [
    (lambda d: d["recordings"][0]["turns"][1].pop("expected"), "estado esperado"),
    (lambda d: d["recordings"][0]["turns"][1]["expected"]["incident"].update(key_terms=["volcán"]), "Términos clave"),
    (lambda d: d["recordings"][0]["turns"].pop(0), "sin huecos"),
    (lambda d: d["recordings"][0]["turns"][1].update(flags=["inventado"]), "sin definir"),
    (lambda d: d["recordings"][0]["turns"][1]["expected"].update(telefono={"value": "x"}), "telefono"),
])
def test_schema_rejects_inconsistent_annotations(change, message):
    data = json.loads(ANNOTATIONS_PATH.read_text(encoding="utf-8"))
    change(data)
    with pytest.raises(ValidationError, match=message):
        Annotations.model_validate(data)
