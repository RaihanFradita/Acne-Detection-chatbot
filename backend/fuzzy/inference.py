"""Mamdani inference, centroid defuzzification, and symptom recommendation."""

import json
from pathlib import Path

import skfuzzy as fuzz
from skfuzzy import control as ctrl

from .membership_functions import (
    iritasi, jerawat, keminyakan, kekeringan, tingkat_masalah,
)
from .rules import RULES
from models.schemas import FuzzyInput

_SYSTEM = ctrl.ControlSystem(RULES)
_VARIABLES = {
    "jerawat": jerawat,
    "iritasi": iritasi,
    "keminyakan": keminyakan,
    "kekeringan": kekeringan,
}
_RULE_SPECS = (
    ("IF iritasi TINGGI THEN masalah BERAT", (("iritasi", "tinggi"),), "berat"),
    ("IF jerawat TINGGI AND keminyakan TINGGI THEN masalah BERAT", (("jerawat", "tinggi"), ("keminyakan", "tinggi")), "berat"),
    ("IF jerawat TINGGI AND iritasi SEDANG THEN masalah BERAT", (("jerawat", "tinggi"), ("iritasi", "sedang")), "berat"),
    ("IF kekeringan TINGGI AND iritasi SEDANG THEN masalah BERAT", (("kekeringan", "tinggi"), ("iritasi", "sedang")), "berat"),
    ("IF iritasi SEDANG THEN masalah SEDANG", (("iritasi", "sedang"),), "sedang"),
    ("IF jerawat SEDANG THEN masalah SEDANG", (("jerawat", "sedang"),), "sedang"),
    ("IF jerawat TINGGI THEN masalah SEDANG", (("jerawat", "tinggi"),), "sedang"),
    ("IF keminyakan TINGGI THEN masalah SEDANG", (("keminyakan", "tinggi"),), "sedang"),
    ("IF kekeringan TINGGI THEN masalah SEDANG", (("kekeringan", "tinggi"),), "sedang"),
    ("IF keminyakan SEDANG AND kekeringan SEDANG THEN masalah SEDANG", (("keminyakan", "sedang"), ("kekeringan", "sedang")), "sedang"),
    ("IF iritasi RENDAH AND jerawat RENDAH AND keminyakan RENDAH AND kekeringan RENDAH THEN masalah RINGAN",
     (("iritasi", "rendah"), ("jerawat", "rendah"), ("keminyakan", "rendah"), ("kekeringan", "rendah")), "ringan"),
    ("IF iritasi RENDAH AND jerawat RENDAH AND keminyakan SEDANG THEN masalah RINGAN",
     (("iritasi", "rendah"), ("jerawat", "rendah"), ("keminyakan", "sedang")), "ringan"),
    ("IF iritasi RENDAH AND jerawat RENDAH AND kekeringan SEDANG THEN masalah RINGAN",
     (("iritasi", "rendah"), ("jerawat", "rendah"), ("kekeringan", "sedang")), "ringan"),
    ("IF iritasi RENDAH AND jerawat RENDAH AND keminyakan RENDAH THEN masalah RINGAN",
     (("iritasi", "rendah"), ("jerawat", "rendah"), ("keminyakan", "rendah")), "ringan"),
)
_KNOWLEDGE_PATH = Path(__file__).resolve().parents[1] / "knowledge_base" / "acne_knowledge.json"
with _KNOWLEDGE_PATH.open(encoding="utf-8") as _file:
    KNOWLEDGE = json.load(_file)


def analyze(oiliness, acne, irritation, dryness):
    """Return fuzzy score and severity label using the existing Mamdani rules."""
    inputs = FuzzyInput.model_validate({
        "keminyakan": oiliness, "jerawat": acne,
        "iritasi": irritation, "kekeringan": dryness,
    })
    simulation = ctrl.ControlSystemSimulation(_SYSTEM)
    for name, (variable, value) in {
        "keminyakan": (keminyakan, inputs.keminyakan),
        "jerawat": (jerawat, inputs.jerawat),
        "iritasi": (iritasi, inputs.iritasi),
        "kekeringan": (kekeringan, inputs.kekeringan),
    }.items():
        simulation.input[name] = float(value)
    simulation.compute()
    score = float(simulation.output["tingkat_masalah"])
    label = "ringan" if score < 35 else "sedang" if score < 65 else "berat"
    return score, label


def recommend(oiliness, acne, irritation, dryness):
    symptoms = FuzzyInput.model_validate({
        "keminyakan": oiliness, "jerawat": acne,
        "iritasi": irritation, "kekeringan": dryness,
    }).model_dump()
    dominant, value = max(symptoms.items(), key=lambda item: item[1])
    if value < 3:
        dominant = "normal"
    return dominant, KNOWLEDGE["REKOMENDASI"][dominant]


def explain_mamdani(oiliness, acne, irritation, dryness):
    """Compute full Mamdani trace: fuzzification degrees, active MIN-MAX rules, and centroid output."""
    inputs = FuzzyInput.model_validate({
        "keminyakan": oiliness, "jerawat": acne,
        "iritasi": irritation, "kekeringan": dryness,
    }).model_dump()
    score, severity = analyze(oiliness, acne, irritation, dryness)
    dominant, recommendation = recommend(oiliness, acne, irritation, dryness)

    memberships = {}
    for key, var in _VARIABLES.items():
        val = float(inputs[key])
        memberships[key] = {
            term: round(float(fuzz.interp_membership(var.universe, var[term].mf, val)), 2)
            for term in ("rendah", "sedang", "tinggi")
        }

    active_rules = []
    for text_rule, conds, out_term in _RULE_SPECS:
        alpha = min(memberships[var_name][term] for var_name, term in conds)
        if alpha > 0:
            active_rules.append({
                "rule": text_rule,
                "alpha": round(alpha, 2),
                "output": out_term,
            })
    active_rules.sort(key=lambda item: item["alpha"], reverse=True)

    return {
        "inputs_10": {k: round(float(v), 1) for k, v in inputs.items()},
        "fuzzifikasi": memberships,
        "aturan_aktif": active_rules,
        "skor_centroid": round(score, 1),
        "tingkat_masalah": severity,
        "gejala_dominan": dominant,
        "rekomendasi_fokus": recommendation,
    }


# Preserve the engine's existing guidance and follow-up content.
SOLUSI = KNOWLEDGE["SOLUSI"]
KAPAN_KE_DOKTER = KNOWLEDGE["KAPAN_KE_DOKTER"]
DARURAT = KNOWLEDGE["DARURAT"]
PERTANYAAN_LANJUT = KNOWLEDGE["PERTANYAAN_LANJUT"]
