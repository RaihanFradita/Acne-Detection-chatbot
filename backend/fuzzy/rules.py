"""Mamdani rule base for acne severity."""

from skfuzzy import control as ctrl

from .membership_functions import (
    iritasi, jerawat, keminyakan, kekeringan, tingkat_masalah,
)

R = ctrl.Rule
# Guard 'sedang' rules against severe triggers so high inputs reach 'berat' instead of saturating at 64.3.
RULES = [
    R(iritasi["tinggi"], tingkat_masalah["berat"]),
    R(jerawat["tinggi"], tingkat_masalah["berat"]),
    R(jerawat["tinggi"] & keminyakan["tinggi"], tingkat_masalah["berat"]),
    R(jerawat["tinggi"] & iritasi["sedang"], tingkat_masalah["berat"]),
    R(kekeringan["tinggi"] & iritasi["sedang"], tingkat_masalah["berat"]),
    R(keminyakan["tinggi"] & kekeringan["tinggi"], tingkat_masalah["berat"]),
    R(iritasi["sedang"] & (~jerawat["tinggi"]) & (~kekeringan["tinggi"]), tingkat_masalah["sedang"]),
    R(jerawat["sedang"] & (~iritasi["tinggi"]) & (~jerawat["tinggi"]), tingkat_masalah["sedang"]),
    R(keminyakan["tinggi"] & (~iritasi["tinggi"]) & (~jerawat["tinggi"]) & (~kekeringan["tinggi"]), tingkat_masalah["sedang"]),
    R(kekeringan["tinggi"] & (~iritasi["tinggi"]) & (~iritasi["sedang"]) & (~jerawat["tinggi"]) & (~keminyakan["tinggi"]), tingkat_masalah["sedang"]),
    R(keminyakan["sedang"] & kekeringan["sedang"] & (~iritasi["tinggi"]) & (~jerawat["tinggi"]), tingkat_masalah["sedang"]),
    R(iritasi["rendah"] & jerawat["rendah"] & keminyakan["rendah"] & kekeringan["rendah"], tingkat_masalah["ringan"]),
    R(iritasi["rendah"] & jerawat["rendah"] & keminyakan["sedang"] & kekeringan["rendah"], tingkat_masalah["ringan"]),
    R(iritasi["rendah"] & jerawat["rendah"] & kekeringan["sedang"] & keminyakan["rendah"], tingkat_masalah["ringan"]),
]
