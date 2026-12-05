from emergency import audio_eval, cad_eval, skills_eval
from emergency.annotations import Expected, annotations
from emergency.contracts import FieldName
from scripts.voice_latency import summarize


def test_cad_cases_pass_offline():
    report = cad_eval.run("offline")
    assert report["decided"] == len(cad_eval.CASES)
    assert report["passed"] == report["decided"], [(c["case"], c["outcome"]) for c in report["cases"] if not c["passed"]]
    by_case = {c["case"]: c for c in report["cases"]}
    assert by_case["acciones_prohibidas"]["blocked"] == ["permission"] * 3
    assert "approve:conflict" in by_case["revision_vencida"]["blocked"]


def test_skills_interview_offline_never_reads_labels():
    run = skills_eval.interview("kiosco", "arbol", "offline")
    assert run["questions_asked"] == skills_eval.TURNS
    assert run["loaded"] and run["expected_nonempty"] == 4
    assert skills_eval.topic("¿Dónde estás vos?") == FieldName.caller_place
    assert skills_eval.topic("¿Dónde ocurrió el choque?") == FieldName.incident_place
    assert skills_eval.lenient("frente a Los Tilos 142", "Los Tilos 142") and not skills_eval.lenient(None, "x")


def test_audio_scoring_and_speaker_assignment():
    expected = Expected(value="12 impasse des Tilleuls, Meximieux", key_terms=["12", "tilleuls"])
    assert audio_eval.score(expected, "12 Impasse des Tilleuls") == ("correct", [])
    assert audio_eval.score(expected, "Impasse des Tilleuls") == ("wrong", ["12"])
    assert audio_eval.score(expected, None)[0] == "omission"
    molino = Expected(value="3 calle del Molino, Saint-Rémy", key_terms=["3", "molino"])
    assert audio_eval.score(molino, "en el tres de la calle del Molino")[0] == "correct"
    assert audio_eval.score(molino, "en el 13 de la calle del Molino") == ("wrong", ["3"])
    recording = next(r for r in annotations().recordings if r.id == "espagnol_1.3")
    segments = [{"start_ms": t.approx_start_ms, "end_ms": t.approx_end_ms, "text": f"turno {t.n}"}
                for t in recording.turns if t.approx_start_ms is not None]
    turns, checkpoints = audio_eval.stt_turns(recording, segments)
    assert [t.role for t in turns] == [t.speaker for t in recording.turns if t.approx_start_ms is not None]
    assert checkpoints == {2: 1, 4: 3}


def test_audio_reference_matches_annotation_shape():
    transcript = "Operator: Pompiers.\nCaller: Un coche.\nOperator: Bien.\nCaller: Sí.\nOperator: On arrive."
    roles = [t.role for t in audio_eval.reference_turns(transcript)]
    assert roles == ["operator", "caller", "operator", "caller", "operator"]


def test_voice_latency_summary():
    trace = [{"action": "voice_timing", "status": "ok", "detail": f"generation={i} stt_ms", "elapsed_ms": v}
             for i, v in enumerate([100, 300, 200], 1)]
    trace += [{"action": "voice_turn", "status": "ok", "detail": "generation=1 sentences=1", "elapsed_ms": 5},
              {"action": "voice_event", "status": "discarded_late", "detail": "generation=9", "elapsed_ms": None}]
    result = summarize(trace)
    assert result["metrics"]["stt_ms"]["median_ms"] == 200 and result["metrics"]["stt_ms"]["n"] == 3
    assert result["events"]["voice_turn"] == 1 and result["events"]["late_events_discarded"] == 1
