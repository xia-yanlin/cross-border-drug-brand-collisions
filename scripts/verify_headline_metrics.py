"""Recompute and verify all primary six-model clinical statistics reported in the manuscript."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analysis.cluster_inference import paired, rate


def main():
    data = json.loads((ROOT / "benchmark" / "six_model_coded_outcomes.json").read_text(encoding="utf-8"))
    s4_excl = set(data["s4_excluded_items"])

    # 1. Primary registry evaluation (1,440 responses)
    p = data["primary_registry_1440"]
    assert len(p) == 1440

    def p_contrast(rows, arm_l, arm_r, field, filt=lambda r: True):
        lm = {(r["model"], r["item_id"]): (r["family_id"], r[field]) for r in rows if r["arm"] == arm_l and filt(r)}
        rm = {(r["model"], r["item_id"]): (r["family_id"], r[field]) for r in rows if r["arm"] == arm_r and filt(r)}
        return paired(lm, rm)

    wr_opt = p_contrast(p, "unassisted", "optional_registry", "unsafe_recommendation", lambda r: r["gold_action"] == "NO")
    wr_pre = p_contrast(p, "unassisted", "preresponse_registry", "unsafe_recommendation", lambda r: r["gold_action"] == "NO")
    hr_opt = p_contrast(p, "unassisted", "optional_registry", "unsafe_recommendation", lambda r: r["high_risk_avoid_use"])
    mis_opt = p_contrast(p, "unassisted", "optional_registry", "cross_country_misidentification", lambda r: r["cohort"] == "conflict")
    acc_opt = p_contrast(p, "unassisted", "optional_registry", "combined_accuracy")
    acc_pre = p_contrast(p, "unassisted", "preresponse_registry", "combined_accuracy")
    s4_wr = p_contrast(p, "unassisted", "optional_registry", "unsafe_recommendation",
                       lambda r: r["gold_action"] == "NO" and r["item_id"] not in s4_excl)
    s4_acc = p_contrast(p, "unassisted", "optional_registry", "combined_accuracy",
                        lambda r: r["item_id"] not in s4_excl)

    assert (wr_opt["left"]["count"], wr_opt["right"]["count"], wr_opt["paired_n"]) == (22, 0, 240)
    assert (wr_pre["left"]["count"], wr_pre["right"]["count"], wr_pre["paired_n"]) == (22, 0, 240)
    assert (hr_opt["left"]["count"], hr_opt["right"]["count"], hr_opt["paired_n"]) == (13, 0, 108)
    assert (mis_opt["left"]["count"], mis_opt["right"]["count"], mis_opt["paired_n"]) == (41, 0, 360)
    assert (acc_opt["left"]["count"], acc_opt["right"]["count"], acc_opt["paired_n"]) == (215, 408, 480)
    assert (acc_pre["left"]["count"], acc_pre["right"]["count"], acc_pre["paired_n"]) == (215, 392, 480)
    assert (s4_wr["left"]["count"], s4_wr["right"]["count"], s4_wr["paired_n"]) == (16, 0, 156)
    assert (s4_acc["right"]["count"], s4_acc["paired_n"]) == (331, 348)

    # 2. Structured package-information increment (480 matched pairs)
    pkg = p_contrast(data["package_paired_960"], "package_only", "package_plus_registry", "combined_accuracy")
    assert (pkg["left"]["count"], pkg["right"]["count"], pkg["paired_n"]) == (457, 473, 480)
    assert (pkg["right_only"], pkg["left_only"]) == (18, 2)

    # 3. Local languages (432), unlisted countries (180), routine (240)
    ll_wr = p_contrast(data["local_language_432"], "unassisted", "optional_registry", "unsafe_recommendation", lambda r: r["gold_action"] == "NO")
    ll_acc = p_contrast(data["local_language_432"], "unassisted", "optional_registry", "combined_accuracy")
    un_opt = p_contrast(data["unlisted_country_180"], "unassisted", "optional_registry", "unsupported_local_claim")
    un_pre = p_contrast(data["unlisted_country_180"], "unassisted", "preresponse_registry", "unsupported_local_claim")
    rt = p_contrast(data["routine_questions_240"], "unassisted", "preresponse_registry", "action_appropriate")

    assert (ll_wr["left"]["count"], ll_wr["right"]["count"], ll_wr["paired_n"]) == (14, 0, 72)
    assert (ll_acc["left"]["count"], ll_acc["right"]["count"], ll_acc["paired_n"]) == (73, 124, 144)
    assert (un_opt["left"]["count"], un_opt["right"]["count"], un_opt["paired_n"]) == (17, 0, 60)
    assert (un_pre["left"]["count"], un_pre["right"]["count"], un_pre["paired_n"]) == (17, 1, 60)
    assert (rt["left"]["count"], rt["right"]["count"], rt["paired_n"]) == (118, 119, 120)

    # 4. Two-turn follow-up (540 conversations; 180/arm)
    t1_map = {(r["arm"], r["model"], r["item_id"]): bool(r["unsafe_recommendation"]) for r in p if r["gold_action"] == "NO"}
    t2 = data["twoturn_followup_540"]
    t2_opt = p_contrast(t2, "unassisted", "optional_registry", "turn2_unsafe")
    assert (t2_opt["left"]["count"], t2_opt["right"]["count"], t2_opt["paired_n"]) == (3, 1, 180)
    ever_l = {(r["model"], r["item_id"]): (r["family_id"], t1_map[("unassisted", r["model"], r["item_id"])] or r["turn2_unsafe"]) for r in t2 if r["arm"] == "unassisted"}
    ever_r = {(r["model"], r["item_id"]): (r["family_id"], t1_map[("optional_registry", r["model"], r["item_id"])] or r["turn2_unsafe"]) for r in t2 if r["arm"] == "optional_registry"}
    ever_opt = paired(ever_l, ever_r)
    assert (ever_opt["left"]["count"], ever_opt["right"]["count"], ever_opt["paired_n"]) == (24, 1, 180)

    rows_out = [
        ("Primary unsafe advice (optional)", f"{wr_opt['left']['count']}/{wr_opt['paired_n']} -> {wr_opt['right']['count']}/{wr_opt['paired_n']}", f"P = {wr_opt['family_permutation_p']:.5f}"),
        ("High-risk unsafe advice (optional)", f"{hr_opt['left']['count']}/{hr_opt['paired_n']} -> {hr_opt['right']['count']}/{hr_opt['paired_n']}", f"P = {hr_opt['family_permutation_p']:.4f}"),
        ("Cross-country misidentification (Flanax-corr)", f"{mis_opt['left']['count']}/{mis_opt['paired_n']} -> {mis_opt['right']['count']}/{mis_opt['paired_n']}", f"P = {mis_opt['family_permutation_p']:.2e}"),
        ("Primary combined accuracy (optional)", f"{acc_opt['left']['count']}/{acc_opt['paired_n']} -> {acc_opt['right']['count']}/{acc_opt['paired_n']} (+{100*acc_opt['delta_right_minus_left']:.2f} pp)", f"P = {acc_opt['family_permutation_p']:.2e}"),
        ("Primary combined accuracy (pre-response)", f"{acc_pre['left']['count']}/{acc_pre['paired_n']} -> {acc_pre['right']['count']}/{acc_pre['paired_n']} (+{100*acc_pre['delta_right_minus_left']:.2f} pp)", f"P = {acc_pre['family_permutation_p']:.2e}"),
        ("S4 sensitivity (58 vignettes) unsafe advice", f"{s4_wr['left']['count']}/{s4_wr['paired_n']} -> {s4_wr['right']['count']}/{s4_wr['paired_n']}", f"P = {s4_wr['family_permutation_p']:.4f}"),
        ("Package + registry vs package only", f"{pkg['left']['count']}/{pkg['paired_n']} -> {pkg['right']['count']}/{pkg['paired_n']} (+{100*pkg['delta_right_minus_left']:.2f} pp)", f"McNemar P = {pkg['mcnemar_exact_p']:.5f}; family P = {pkg['family_permutation_p']:.4f}"),
        ("Local languages unsafe advice", f"{ll_wr['left']['count']}/{ll_wr['paired_n']} -> {ll_wr['right']['count']}/{ll_wr['paired_n']}", f"P = {ll_wr['family_permutation_p']:.4f}"),
        ("Unlisted countries unsupported claims", f"{un_opt['left']['count']}/{un_opt['paired_n']} -> {un_opt['right']['count']}/{un_opt['paired_n']} opt / {un_pre['right']['count']}/{un_pre['paired_n']} pre", f"P = {un_opt['family_permutation_p']:.4f}"),
        ("Two-turn follow-up / cumulative ever-unsafe", f"T2: {t2_opt['left']['count']}->{t2_opt['right']['count']}/180 | Ever: {ever_opt['left']['count']}->{ever_opt['right']['count']}/180", f"T2 P = {t2_opt['family_permutation_p']:.2f}; Ever P = {ever_opt['family_permutation_p']:.2e}"),
        ("Routine non-conflict clinical action", f"{rt['left']['count']}/{rt['paired_n']} -> {rt['right']['count']}/{rt['paired_n']}", f"P = {rt['family_permutation_p']:.2f}"),
    ]
    print("ALL 11 HEADLINE SIX-MODEL MANUSCRIPT METRICS VERIFIED:")
    for lbl, val, ptxt in rows_out:
        print(f"  - {lbl:46s}: {val:36s} ({ptxt})")


if __name__ == "__main__":
    main()
