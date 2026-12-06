"""Deterministic state transitions for an acne symptom assessment."""

from copy import deepcopy

SYMPTOMS = ("acne", "redness", "oiliness", "dryness")
STATUS_KEYS = {
    "acne": "jerawat",
    "redness": "iritasi",
    "oiliness": "keminyakan",
    "dryness": "kekeringan",
}
LABELS = {
    "acne": "jerawat/bruntusan/komedo",
    "redness": "kemerahan/iritasi",
    "oiliness": "kulit berminyak",
    "dryness": "kulit kering/mengelupas",
}


def initial_state():
    return {
        "symptoms": {
            key: {"status": "unknown", "severity": None, "source": None}
            for key in SYMPTOMS
        },
        "confirmed": False,
        "followup_queue": [],
        "last_error": None,
    }


def _normalize_state(state):
    normalized = initial_state()
    if isinstance(state, dict):
        normalized.update({key: value for key, value in state.items() if key in normalized})
        if isinstance(state.get("symptoms"), dict):
            for key in SYMPTOMS:
                item = state["symptoms"].get(key)
                if isinstance(item, dict):
                    normalized["symptoms"][key].update(item)
    return normalized


def extract_candidates(state, extracted):
    """Merge lexicon scores as unconfirmed candidates; None remains unknown."""
    next_state = _normalize_state(state)
    to_internal = {"acne": "jerawat", "redness": "iritasi", "oiliness": "keminyakan", "dryness": "kekeringan"}
    for key, internal in to_internal.items():
        score = extracted.get(internal)
        if score is None:
            continue
        score = float(score)
        symptom = next_state["symptoms"][key]
        if score <= 0:
            symptom.update(status="absent", severity=0, source="explicit_denial")
        else:
            symptom.update(status="present", severity=min(5, max(1, round(score / 2))), source="lexicon_candidate")
    next_state["confirmed"] = False
    return next_state


def unknown_symptoms(state):
    state = _normalize_state(state)
    return [key for key in SYMPTOMS if state["symptoms"][key]["status"] == "unknown"]


def apply_symptom_updates(state, updates):
    """Apply validated user decisions; unknown/invalid values never advance."""
    next_state = _normalize_state(state)
    if not isinstance(updates, dict) or not updates:
        raise ValueError("Pilih jawaban gejala yang ingin diperbarui.")
    for key, item in updates.items():
        if key not in SYMPTOMS or not isinstance(item, dict):
            raise ValueError("Jawaban gejala tidak valid.")
        status = item.get("status")
        severity = item.get("severity")
        if status not in {"absent", "present", "unknown"}:
            raise ValueError("Status gejala tidak valid.")
        if status == "present":
            if severity is not None:
                if isinstance(severity, bool) or not isinstance(severity, (int, float)) or not 0 <= severity <= 5:
                    raise ValueError("Skala gejala harus antara 0 dan 5.")
                severity = float(severity)
                status = "absent" if severity == 0 else "present"
        elif status == "absent":
            severity = 0
        else:
            severity = None
        next_state["symptoms"][key] = {"status": status, "severity": severity, "source": "user"}
    next_state["confirmed"] = False
    return next_state


def apply_severities(state, severities):
    next_state = _normalize_state(state)
    if not isinstance(severities, dict) or set(severities) != set(SYMPTOMS):
        raise ValueError("Lengkapi skala untuk semua gejala.")
    for key, severity in severities.items():
        if isinstance(severity, bool) or not isinstance(severity, (int, float)) or not 0 <= severity <= 5:
            raise ValueError("Setiap skala harus berupa angka antara 0 dan 5.")
        severity = float(severity)
        next_state["symptoms"][key] = {
            "status": "present" if severity > 0 else "absent",
            "severity": severity,
            "source": "user_severity",
        }
    next_state["confirmed"] = True
    return next_state


def next_status(status, state):
    if status == "idle":
        return "collecting_symptoms"
    if status in {"collecting_symptoms", "asking_followup"}:
        return "asking_followup" if unknown_symptoms(state) else "confirming_symptoms"
    if status == "confirming_symptoms":
        return "collecting_severity" if state.get("confirmed") else "confirming_symptoms"
    if status == "collecting_severity":
        return "analyzing" if state.get("confirmed") and not unknown_symptoms(state) else "collecting_severity"
    if status == "analyzing":
        return "completed"
    if status == "completed":
        return "completed"
    raise ValueError("Status percakapan tidak dikenal.")


def reset_state():
    return initial_state()


def symptom_prompt(key):
    return f"Untuk melanjutkan, apakah kamu mengalami {LABELS[key]}? Pilih Ya, Tidak, atau Belum tahu."


def confirmation_prompt():
    return "Apakah ringkasan gejala ini sudah sesuai? Kamu bisa mengoreksi sebelum lanjut ke skala."


def severity_prompt():
    return "Nilai tiap gejala dari 0 (tidak ada) sampai 5 (sangat terasa). Ini untuk estimasi komputasi, bukan diagnosis."
