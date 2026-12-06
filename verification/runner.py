"""独立验证套件的可重复执行入口。

用法（在仓库根目录 /workspace）::

    python3 -m verification.runner all            # 全量：穷举 + GF5 边界 + 变异 + HTTP
    python3 -m verification.runner all --quick    # 快速冒烟档（矩阵缩小，约 10~20 秒）
    python3 -m verification.runner exhaustive     # 仅 GF(2)/GF(3) 完整覆盖域
    python3 -m verification.runner boundary       # 仅 GF(5) 近 128 次边界
    python3 -m verification.runner mutations      # 仅三类缺陷的变异负控
    python3 -m verification.runner http           # 仅真实 HTTP 传输层抽样
    python3 -m verification.runner matrix         # 打印覆盖矩阵计数与预算公式
    python3 -m verification.runner locate --case case.json   # 把一个失败输入缩到约束

产物：``verification/reports/verification-report.json``（机器可读总报告）、
``VERIFICATION_REPORT.md``（人读覆盖结论）、``mutation-evidence.json``
（每个变异的检出约束与定位证据）、``failures/``（真实 lane 失败的完整证据）。

退出码：0 全部通过；1 存在真实失败或变异漏检；2 用法/案例文件错误。
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from polyanvil.algebra.errors import InputError  # noqa: E402
from polyanvil.proof.verify import verify as receipt_verify  # noqa: E402
from polyanvil.web.server import create_server  # noqa: E402

from . import indalgebra as ia  # noqa: E402
from . import matrix as M  # noqa: E402
from .checks import (  # noqa: E402
    CONSTRAINT_CATALOG,
    Report,
    validate_division,
    validate_gcd,
    validate_power,
)
from .mutations import BUG_CLASSES, build_mutation_specs  # noqa: E402

REPORT_DIR = Path(__file__).resolve().parent / "reports"


def log(msg: str) -> None:
    print(f"[verify] {msg}", flush=True)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# 通用：跑一个服务请求 + 独立判定 + 凭证复算旁证
# ---------------------------------------------------------------------------

def _validate_op(op: str, p: int, args: dict, result: dict, *,
                gcd_maximality: str = "enum", direct_prefix: bool = False) -> Report:
    if op == "divide":
        return validate_division(p, args, result)
    if op == "gcd":
        return validate_gcd(p, args, result, maximality=gcd_maximality)
    if op == "power":
        return validate_power(p, args, result, direct_prefix=direct_prefix)
    raise KeyError(op)


def run_case_through_service(request: dict, *, gcd_maximality: str = "enum",
                             direct_prefix: bool = False,
                             lineage: bool = True):
    """返回 ``(report, receipt_or_None, lineage_error)``。

    服务入口异常向上抛给 lane 处理（零除式拒绝是预期路径，由调用方识别）。
    """
    from polyanvil.service.engine import run as service_run
    receipt = service_run(request)
    rep = _validate_op(request["operation"], request["p"],
                       receipt["request"]["arguments"], receipt["result"],
                       gcd_maximality=gcd_maximality, direct_prefix=direct_prefix)
    lineage_error = None
    if lineage:
        try:
            receipt_verify(receipt)
        except Exception as exc:  # 凭证同源复算不一致是独立的严重信号
            lineage_error = f"{type(exc).__name__}: {exc}"
    return rep, receipt, lineage_error


# ---------------------------------------------------------------------------
# 穷举 lane
# ---------------------------------------------------------------------------

def run_exhaustive(quick: bool = False) -> dict:
    lanes = M.exhaustive_lanes(quick)
    summaries: list[dict] = []
    failure_evidence: list[dict] = []
    code_counter: Counter[str] = Counter()
    tag_totals: Counter[str] = Counter()
    combo_counter: Counter[str] = Counter()
    total_cases = total_validated = total_passed = total_rejected = 0
    lane_start = time.time()

    for lane in lanes:
        t0 = time.time()
        polys = ia.all_polys(lane.p, lane.degree)
        lane_cases = lane_validated = lane_passed = lane_rejected = 0
        lane_tag_counts: Counter[str] = Counter()
        lane_failure_codes: Counter[str] = Counter()
        log(f"lane {lane.lane_id}: 计划 {lane.case_count()} 格 "
            f"（p={lane.p}, D={lane.degree}, 多项式 {lane.poly_count} 个）")

        def progress(done: int) -> None:
            if done and done % 20000 == 0:
                log(f"  {lane.lane_id}: {done}/{lane.case_count()} 已处理，"
                    f"用时 {time.time()-t0:.1f}s")

        if lane.operation == "divide":
            for a in polys:
                for b in polys:
                    lane_cases += 1
                    req = {"p": lane.p, "operation": "divide",
                           "arguments": {"a": list(a), "b": list(b)}}
                    tags = M.classify_divide(lane.p, a, b)
                    for k, v in tags.items():
                        if v:
                            lane_tag_counts[k] += 1
                    # 组合条件共现计数（零输入 × 非首一 × 可约 必须真的在同一格出现）
                    if not a and b and b[-1] != 1:
                        combo_counter["divide:zero_a+nonmonic_b"] += 1
                    if b and b[-1] != 1 and ia.degree(b) >= 2 and M.is_reducible(lane.p, b):
                        combo_counter["divide:nonmonic_b+reducible_b"] += 1
                    if not b:
                        combo_counter["divide:zero_b_rejection"] += 1
                        try:
                            from polyanvil.service.engine import run as service_run
                            service_run(req)
                            evidence = {"lane": lane.lane_id, "request": req,
                                        "problem": "零除式未被拒绝（服务应返回 422）"}
                            failure_evidence.append({"kind": "genuine_failure", **evidence})
                            lane_failure_codes["DIV_ZERO_DIVISOR_NOT_REJECTED"] += 1
                        except InputError as exc:
                            lane_rejected += 1
                            if "除式不能为零多项式" not in str(exc):
                                failure_evidence.append({"kind": "genuine_failure",
                                                         "lane": lane.lane_id, "request": req,
                                                         "problem": f"零除式拒绝信息异常：{exc}"})
                                lane_failure_codes["DIV_ZERO_DIVISOR_BAD_MESSAGE"] += 1
                        except Exception as exc:  # noqa: BLE001
                            failure_evidence.append({"kind": "genuine_failure",
                                                     "lane": lane.lane_id, "request": req,
                                                     "problem": f"零除式路径异常：{type(exc).__name__}: {exc}",
                                                     "traceback": traceback.format_exc()})
                            lane_failure_codes["DIV_ZERO_DIVISOR_EXCEPTION"] += 1
                        progress(lane_cases)
                        continue
                    try:
                        rep, _receipt, lineage_error = run_case_through_service(req)
                    except Exception as exc:  # noqa: BLE001
                        failure_evidence.append({"kind": "genuine_failure", "lane": lane.lane_id,
                                                 "request": req,
                                                 "problem": f"服务/判定执行异常：{type(exc).__name__}: {exc}",
                                                 "traceback": traceback.format_exc()})
                        lane_failure_codes["SERVICE_EXCEPTION"] += 1
                        progress(lane_cases)
                        continue
                    lane_validated += 1
                    if lineage_error:
                        lane_failure_codes["RECEIPT_RECOMPUTE"] += 1
                        failure_evidence.append({"kind": "lineage_failure", "lane": lane.lane_id,
                                                 "request": req, "problem": lineage_error})
                    if rep.ok:
                        lane_passed += 1
                    else:
                        for f in rep.failures():
                            code_counter[f.code] += 1
                            lane_failure_codes[f.code] += 1
                        if len([e for e in failure_evidence if e.get("lane") == lane.lane_id]) < 50:
                            failure_evidence.append({"kind": "algebra_failure", "lane": lane.lane_id,
                                                      "request": req, "report": rep.to_dict()})
                    progress(lane_cases)

        elif lane.operation == "gcd":
            for a in polys:
                for b in polys:
                    lane_cases += 1
                    req = {"p": lane.p, "operation": "gcd",
                           "arguments": {"a": list(a), "b": list(b)}}
                    tags = M.classify_gcd(lane.p, a, b)
                    for k, v in tags.items():
                        if v:
                            lane_tag_counts[k] += 1
                    if not a and not b:
                        combo_counter["gcd:both_zero"] += 1
                    if (not a or not b) and ((b and b[-1] != 1) or (a and a[-1] != 1)):
                        combo_counter["gcd:zero_operand+nonmonic_other"] += 1
                    if ((a and ia.degree(a) >= 2 and a[-1] != 1 and M.is_reducible(lane.p, a))
                            or (b and ia.degree(b) >= 2 and b[-1] != 1 and M.is_reducible(lane.p, b))):
                        combo_counter["gcd:nonmonic+reducible_operand"] += 1
                    try:
                        rep, _r, lineage_error = run_case_through_service(
                            req, gcd_maximality=lane.maximality)
                    except Exception as exc:  # noqa: BLE001
                        failure_evidence.append({"kind": "genuine_failure", "lane": lane.lane_id,
                                                 "request": req,
                                                 "problem": f"服务/判定执行异常：{type(exc).__name__}: {exc}",
                                                 "traceback": traceback.format_exc()})
                        lane_failure_codes["SERVICE_EXCEPTION"] += 1
                        progress(lane_cases)
                        continue
                    lane_validated += 1
                    if lineage_error:
                        lane_failure_codes["RECEIPT_RECOMPUTE"] += 1
                        failure_evidence.append({"kind": "lineage_failure", "lane": lane.lane_id,
                                                 "request": req, "problem": lineage_error})
                    if rep.ok:
                        lane_passed += 1
                    else:
                        for f in rep.failures():
                            code_counter[f.code] += 1
                            lane_failure_codes[f.code] += 1
                        if len([e for e in failure_evidence if e.get("lane") == lane.lane_id]) < 50:
                            failure_evidence.append({"kind": "algebra_failure", "lane": lane.lane_id,
                                                     "request": req, "report": rep.to_dict()})
                    progress(lane_cases)

        elif lane.operation == "power":
            moduli = [m for m in polys if ia.degree(m) >= 1]
            for base in polys:
                for m in moduli:
                    tags = M.classify_power(lane.p, base, m)
                    # 多项式条件的组合共现按 (base,modulus) 对计数（与指数无关）
                    if not base and m[-1] != 1:
                        combo_counter["power:zero_base+nonmonic_m"] += 1
                    if not base and M.is_reducible(lane.p, m):
                        combo_counter["power:zero_base+reducible_m"] += 1
                    if m[-1] != 1 and M.is_reducible(lane.p, m):
                        combo_counter["power:nonmonic_m+reducible_m"] += 1
                    if tags["base_shares_modulus_factor"] and M.is_reducible(lane.p, m):
                        combo_counter["power:shared_factor+reducible_m"] += 1
                    for e in lane.exponents or ():
                        lane_cases += 1
                        req = {"p": lane.p, "operation": "power",
                               "arguments": {"base": list(base), "modulus": list(m), "exponent": e}}
                        for k, v in tags.items():
                            if v:
                                lane_tag_counts[k] += 1
                        try:
                            rep, _r, lineage_error = run_case_through_service(
                                req, direct_prefix=lane.direct_prefix)
                        except Exception as exc:  # noqa: BLE001
                            failure_evidence.append({"kind": "genuine_failure", "lane": lane.lane_id,
                                                     "request": req,
                                                     "problem": f"服务/判定执行异常：{type(exc).__name__}: {exc}",
                                                     "traceback": traceback.format_exc()})
                            lane_failure_codes["SERVICE_EXCEPTION"] += 1
                            progress(lane_cases)
                            continue
                        lane_validated += 1
                        if lineage_error:
                            lane_failure_codes["RECEIPT_RECOMPUTE"] += 1
                            failure_evidence.append({"kind": "lineage_failure", "lane": lane.lane_id,
                                                     "request": req, "problem": lineage_error})
                        if rep.ok:
                            lane_passed += 1
                        else:
                            for f in rep.failures():
                                code_counter[f.code] += 1
                                lane_failure_codes[f.code] += 1
                            if len([e for e in failure_evidence if e.get("lane") == lane.lane_id]) < 50:
                                failure_evidence.append({"kind": "algebra_failure", "lane": lane.lane_id,
                                                          "request": req, "report": rep.to_dict()})
                        progress(lane_cases)

        elapsed = time.time() - t0
        total_cases += lane_cases
        total_validated += lane_validated
        total_passed += lane_passed
        total_rejected += lane_rejected
        tag_totals.update(lane_tag_counts)
        summaries.append({
            "lane_id": lane.lane_id, "p": lane.p, "max_degree": lane.degree,
            "operation": lane.operation, "note": lane.note,
            "planned_cases": lane.case_count(), "executed_cases": lane_cases,
            "validated_through_service": lane_validated,
            "expected_rejections": lane_rejected,
            "passed": lane_passed, "failed": lane_cases - lane_rejected - lane_passed
            if lane.operation == "divide" else lane_cases - lane_passed,
            "elapsed_seconds": round(elapsed, 3),
            "tag_counts": dict(lane_tag_counts),
            "failure_codes": dict(lane_failure_codes),
        })
        log(f"lane {lane.lane_id} 完成：通过 {lane_passed}，失败 "
            f"{summaries[-1]['failed']}，拒绝格 {lane_rejected}，{elapsed:.1f}s")

    elapsed_total = time.time() - lane_start
    # 组合覆盖必备类别断言（计数层面证明三类输入条件确实进入矩阵）
    required_tags = {
        "zero_input": tag_totals.get("zero_input", 0) > 0,
        "zero_divisor_rejected": tag_totals.get("zero_divisor_rejected", 0) > 0,
        "nonmonic_divisor": tag_totals.get("nonmonic_divisor", 0) > 0,
        "nonmonic_modulus": tag_totals.get("nonmonic_modulus", 0) > 0,
        "reducible_modulus": tag_totals.get("reducible_modulus", 0) > 0,
        "both_zero": tag_totals.get("both_zero", 0) > 0,
        "zero_base": tag_totals.get("zero_base", 0) > 0,
    }
    # 更严格的“同一格内条件共现”组合断言
    required_combos = {
        "divide:zero_a+nonmonic_b": combo_counter.get("divide:zero_a+nonmonic_b", 0) > 0,
        "divide:nonmonic_b+reducible_b": combo_counter.get("divide:nonmonic_b+reducible_b", 0) > 0,
        "gcd:both_zero": combo_counter.get("gcd:both_zero", 0) > 0,
        "gcd:zero_operand+nonmonic_other": combo_counter.get("gcd:zero_operand+nonmonic_other", 0) > 0,
        "power:zero_base+nonmonic_m": combo_counter.get("power:zero_base+nonmonic_m", 0) > 0,
        "power:zero_base+reducible_m": combo_counter.get("power:zero_base+reducible_m", 0) > 0,
        "power:nonmonic_m+reducible_m": combo_counter.get("power:nonmonic_m+reducible_m", 0) > 0,
        "power:shared_factor+reducible_m": combo_counter.get("power:shared_factor+reducible_m", 0) > 0,
    }
    return {
        "lane": "exhaustive", "quick": quick,
        "elapsed_seconds": round(elapsed_total, 3),
        "budget_seconds": M.BUDGET["declared_lane_seconds"]["exhaustive"],
        "budget_ok": elapsed_total <= M.BUDGET["declared_lane_seconds"]["exhaustive"],
        "total_cases": total_cases, "total_validated": total_validated,
        "total_passed": total_passed, "total_expected_rejections": total_rejected,
        "tag_totals": dict(tag_totals), "required_tag_coverage": required_tags,
        "combo_counts": dict(combo_counter), "required_combo_coverage": required_combos,
        "failure_code_counts": dict(code_counter),
        "lanes": summaries, "failures": failure_evidence,
        "ok": not failure_evidence and all(required_tags.values()) and all(required_combos.values()),
    }


# ---------------------------------------------------------------------------
# GF(5) 边界 lane
# ---------------------------------------------------------------------------

def run_boundary(quick: bool = False) -> dict:
    cases = M.boundary_cases(quick)
    t0 = time.time()
    summaries = []
    failure_evidence: list[dict] = []
    code_counter: Counter[str] = Counter()
    log(f"boundary lane：{len(cases)} 个 GF(5) 近边界案例")
    for c in cases:
        ct = time.time()
        req = {"p": c.p, "operation": c.operation, "arguments": c.arguments}
        entry: dict = {"case_id": c.case_id, "operation": c.operation, "p": c.p,
                       "tags": list(c.tags), "construction": c.construction}
        try:
            rep, _receipt, lineage_error = run_case_through_service(
                req, gcd_maximality=c.maximality, direct_prefix=c.direct_prefix)
            # 构造依据交叉核验（power 的最终 residue 即余式环余式，复用 expected_remainder）
            res = _receipt["result"]
            rem_key = "residue" if c.operation == "power" else "remainder"
            if c.expected_quotient is not None and list(ia.as_poly(c.p, res["quotient"])) == \
                    list(ia.as_poly(c.p, c.expected_quotient)):
                rep.add("CONSTRUCT_EXPECTED_QUOTIENT", True, "服务商与构造预期商一致")
            elif c.expected_quotient is not None:
                rep.add("CONSTRUCT_EXPECTED_QUOTIENT", False, "服务商与构造预期不一致",
                        expected=c.expected_quotient, actual=res.get("quotient"))
            if c.expected_remainder is not None and list(ia.as_poly(c.p, res[rem_key])) == \
                    list(ia.as_poly(c.p, c.expected_remainder)):
                rep.add("CONSTRUCT_EXPECTED_REMAINDER", True,
                        "服务余式/终值与构造预期一致" if c.operation == "power"
                        else "服务余式与构造预期一致")
            elif c.expected_remainder is not None:
                rep.add("CONSTRUCT_EXPECTED_REMAINDER", False, "服务余式/终值与构造预期不一致",
                        expected=c.expected_remainder, actual=res.get(rem_key))
            if c.expected_gcd is not None and list(ia.as_poly(c.p, res["gcd"])) == \
                    list(ia.as_poly(c.p, c.expected_gcd)):
                rep.add("CONSTRUCT_EXPECTED_GCD", True, "服务 gcd 与构造认证的 G 一致")
            elif c.expected_gcd is not None:
                rep.add("CONSTRUCT_EXPECTED_GCD", False, "服务 gcd 与构造认证的 G 不一致",
                        expected=c.expected_gcd, actual=res.get("gcd"))
            if lineage_error:
                rep.add("RECEIPT_RECOMPUTE", False, f"凭证同源复算异常：{lineage_error}")
            entry["ok"] = rep.ok
            entry["failure_codes"] = rep.codes(ok=False)
            entry["elapsed_seconds"] = round(time.time() - ct, 3)
            if not rep.ok:
                for f in rep.failures():
                    code_counter[f.code] += 1
                failure_evidence.append({"kind": "boundary_failure", "case_id": c.case_id,
                                         "request": req, "report": rep.to_dict()})
        except Exception as exc:  # noqa: BLE001
            entry["ok"] = False
            entry["failure_codes"] = ["SERVICE_EXCEPTION"]
            entry["error"] = f"{type(exc).__name__}: {exc}"
            entry["traceback"] = traceback.format_exc()
            entry["elapsed_seconds"] = round(time.time() - ct, 3)
            failure_evidence.append({"kind": "boundary_exception", "case_id": c.case_id,
                                      "request": req, "error": entry["error"],
                                      "traceback": entry["traceback"]})
        summaries.append(entry)
        log(f"  {c.case_id}: {'OK' if entry['ok'] else 'FAIL ' + ','.join(entry['failure_codes'])} "
            f"({entry['elapsed_seconds']}s)")
    elapsed = time.time() - t0
    return {
        "lane": "boundary", "quick": quick, "p": 5,
        "elapsed_seconds": round(elapsed, 3),
        "budget_seconds": M.BUDGET["declared_lane_seconds"]["boundary"],
        "budget_ok": elapsed <= M.BUDGET["declared_lane_seconds"]["boundary"],
        "case_count": len(cases), "passed": sum(1 for s in summaries if s["ok"]),
        "failure_code_counts": dict(code_counter),
        "cases": summaries, "failures": failure_evidence,
        "ok": not failure_evidence,
    }


# ---------------------------------------------------------------------------
# 变异负控 lane
# ---------------------------------------------------------------------------

def run_mutations() -> dict:
    specs = build_mutation_specs()
    evidence: list[dict] = []
    missed: list[dict] = []
    t0 = time.time()
    log(f"mutation lane：{len(specs)} 个变异夹具（三类目标缺陷 + 对照）")
    from polyanvil.service.engine import run as service_run
    for spec in specs:
        req = {"p": spec.p, "operation": spec.operation, "arguments": spec.arguments}
        item: dict = {"mid": spec.mid, "bug_class": spec.bug_class,
                      "bug_class_zh": BUG_CLASSES.get(spec.bug_class, spec.bug_class),
                      "title": spec.title, "description": spec.description,
                      "p": spec.p, "operation": spec.operation,
                      "expected_codes": list(spec.expected_codes),
                      "require_code_ok": list(spec.require_code_ok)}
        try:
            receipt = service_run(req)
            genuine_result = receipt["result"]
            gen_rep = _validate_op(spec.operation, spec.p,
                                   receipt["request"]["arguments"], genuine_result,
                                   gcd_maximality=spec.maximality,
                                   direct_prefix=spec.direct_prefix)
            mutated = spec.mutate(spec.p, spec.arguments, copy.deepcopy(genuine_result))
            mut_rep = _validate_op(spec.operation, spec.p,
                                   receipt["request"]["arguments"], mutated,
                                   gcd_maximality=spec.maximality,
                                   direct_prefix=spec.direct_prefix)
            fail_codes = mut_rep.codes(ok=False)
            ok_codes = set(mut_rep.codes(ok=True))
            detected = all(code in fail_codes for code in spec.expected_codes)
            required_still_ok = all(code in ok_codes for code in spec.require_code_ok)
            source_clean = gen_rep.ok
            # 旧凭证复算 lane 对篡改凭证的反应（只给“不一致”，不给代数定位）
            tampered_receipt = {**receipt, "result": mutated}
            legacy_rejects = False
            legacy_msg = ""
            try:
                receipt_verify(tampered_receipt)
            except InputError as exc:
                legacy_rejects = True
                legacy_msg = str(exc)
            except Exception as exc:  # noqa: BLE001
                legacy_msg = f"{type(exc).__name__}: {exc}"
            primary = next((f for f in mut_rep.failures() if f.code in spec.expected_codes),
                            mut_rep.failures()[0] if mut_rep.failures() else None)
            localization = None
            if primary is not None:
                cat = CONSTRAINT_CATALOG.get(primary.code, {})
                localization = {"constraint": primary.code,
                                "constraint_title": cat.get("title", primary.code),
                                "locate_hint": cat.get("locate", ""),
                                "message": primary.message, "evidence": primary.evidence}
            item.update({
                "detected": detected,
                "source_result_passes": source_clean,
                "required_constraints_still_pass": required_still_ok,
                "actual_failure_codes": fail_codes,
                "legacy_recompute_rejects_tampered_receipt": legacy_rejects,
                "legacy_recompute_message": legacy_msg,
                "localization": localization,
                "mutation_report": mut_rep.to_dict(),
            })
            if not (detected and required_still_ok and source_clean and legacy_rejects):
                missed.append({"mid": spec.mid, "detected": detected,
                               "source_clean": source_clean,
                               "required_still_ok": required_still_ok,
                               "fail_codes": fail_codes})
        except Exception as exc:  # noqa: BLE001
            item.update({"detected": False, "error": f"{type(exc).__name__}: {exc}",
                         "traceback": traceback.format_exc()})
            missed.append({"mid": spec.mid, "error": item["error"]})
        evidence.append(item)
        log(f"  {spec.mid}: {'检出' if item.get('detected') else '漏检！'} "
            f"-> {item.get('actual_failure_codes', item.get('error'))}")
    elapsed = time.time() - t0
    return {
        "lane": "mutations", "elapsed_seconds": round(elapsed, 3),
        "budget_seconds": M.BUDGET["declared_lane_seconds"]["mutations"],
        "budget_ok": elapsed <= M.BUDGET["declared_lane_seconds"]["mutations"],
        "total": len(specs), "detected": sum(1 for e in evidence if e.get("detected")),
        "missed": missed, "evidence": evidence,
        "ok": not missed,
    }


# ---------------------------------------------------------------------------
# HTTP 传输 lane
# ---------------------------------------------------------------------------

def _http_call(port: int, route: str, data: dict | None = None, expected: int = 200):
    url = f"http://127.0.0.1:{port}/anvil/v1/{route}"
    body = None if data is None else json.dumps(data).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=15) as resp:
            status = resp.status
            payload = json.load(resp)
    except HTTPError as exc:
        with exc:
            status = exc.code
            payload = json.load(exc)
    assert status == expected, (route, status, expected, payload)
    return payload


def run_http() -> dict:
    t0 = time.time()
    server = create_server(0)
    port = server.server_port
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    calls = 0
    failures: list[dict] = []
    case_summaries = []
    try:
        samples = _http_call(port, "samples")
        calls += 1
        assert set(samples) == {"normalize", "arithmetic", "divide", "gcd", "evaluate",
                                "interpolate", "multiplicity", "power", "crt"}
        for req in M.http_smoke_requests():
            calls += 1
            receipt = _http_call(port, "run", req)
            rep = _validate_op(req["operation"], req["p"],
                                receipt["request"]["arguments"], receipt["result"],
                                gcd_maximality="enum", direct_prefix=True)
            # 凭证端点同源复算
            calls += 1
            verified = _http_call(port, "verify", receipt)
            if verified != receipt:
                failures.append({"kind": "http_verify_mismatch", "request": req})
            ok = rep.ok
            if not ok:
                failures.append({"kind": "http_algebra_failure", "request": req,
                                 "report": rep.to_dict()})
            case_summaries.append({"request": req, "ok": ok,
                                   "failure_codes": rep.codes(ok=False)})
            log(f"  HTTP {req['p']} {req['operation']}: {'OK' if ok else rep.codes(ok=False)}")
        # 篡改凭证必须被 /verify 以 422 拒绝（旧 lane 完整性信号）
        tampered_req = M.http_smoke_requests()[2]
        receipt = _http_call(port, "run", tampered_req)
        bad = copy.deepcopy(receipt)
        bad["result"]["remainder"] = [999]
        calls += 1
        rejected_payload = _http_call(port, "verify", bad, expected=422)
        if "error" not in rejected_payload:
            failures.append({"kind": "http_tamper_not_rejected", "payload": rejected_payload})
    finally:
        server.shutdown()
        thread.join(timeout=10)
    elapsed = time.time() - t0
    return {
        "lane": "http", "elapsed_seconds": round(elapsed, 3),
        "budget_seconds": M.BUDGET["declared_lane_seconds"]["http"],
        "budget_ok": elapsed <= M.BUDGET["declared_lane_seconds"]["http"],
        "http_calls": calls, "max_calls_budget": M.BUDGET["max_http_calls"],
        "case_count": len(case_summaries),
        "passed": sum(1 for c in case_summaries if c["ok"]),
        "cases": case_summaries, "failures": failures,
        "ok": not failures and calls <= M.BUDGET["max_http_calls"],
    }


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------

def _md_table(rows: list[list[str]], headers: list[str]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def build_markdown(report: dict) -> str:
    lines: list[str] = []
    lines.append("# PolyAnvil 独立正确性验证报告")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：{report['generated_at']}")
    lines.append(f"- 入口命令：`{report['command']}`")
    lines.append(f"- Python：{report['python']}；工作目录：`{report['cwd']}`")
    lines.append(f"- 总耗时：{report['elapsed_seconds']}s；声明总预算："
                 f"{M.BUDGET['declared_total_seconds']}s；预算判定："
                 f"{'通过' if report['budget_ok'] else '超预算'}")
    s = report["summary"]
    lines.append(f"- 结论：**{'全部通过' if report['ok'] else '存在失败'}**；"
                 f"穷举用例 {s['exhaustive_cases']}，边界案例 {s['boundary_cases']}，"
                 f"变异夹具 {s['mutations_total']}（检出 {s['mutations_detected']}），"
                 f"HTTP 调用 {s['http_calls']}")
    lines.append("")
    lines.append("## 1. 覆盖矩阵与预算")
    lines.append("")
    lines.append("计数公式：GF(p) 次数 ≤ D 的规范多项式恰有 p^(D+1) 个；"
                 "首一候选数 Σ_{k=0}^D p^k。预算常量见 `verification/matrix.py` 的 `BUDGET`。")
    lines.append("")
    ex = report["lanes"]["exhaustive"]
    rows = []
    for ln in ex["lanes"]:
        rows.append([ln["lane_id"], f"GF({ln['p']})", f"≤{ln['max_degree']}",
                     ln["operation"], ln["planned_cases"], ln["passed"], ln["failed"],
                     ln["expected_rejections"], ln["elapsed_seconds"]])
    lines.append(_md_table(rows, ["lane", "域", "次数界", "操作", "计划格数", "通过", "失败",
                                  "预期拒绝", "耗时s"]))
    lines.append("")
    lines.append(f"穷举 lane 耗时 {ex['elapsed_seconds']}s / 预算 {ex['budget_seconds']}s；"
                 f"组合类别覆盖计数：`{json.dumps(ex['tag_totals'], ensure_ascii=False)}`")
    lines.append("")
    lines.append("必备组合类别检查（零输入 / 零除式拒绝 / 非首一除式或模 / 可约模 / 两零）：")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(ex["required_tag_coverage"], ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("")
    lines.append("同一格内条件共现的组合计数（组合验证的直接证据）：")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps({"counts": ex.get("combo_counts", {}),
                             "required_coverage": ex.get("required_combo_coverage", {})},
                            ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("")
    bd = report["lanes"]["boundary"]
    lines.append("## 2. GF(5) 近次数边界案例")
    lines.append("")
    rows = [[c["case_id"], c["operation"], "OK" if c["ok"] else "FAIL",
             ",".join(c.get("failure_codes", [])), c["elapsed_seconds"]] for c in bd["cases"]]
    lines.append(_md_table(rows, ["案例", "操作", "结果", "失败约束", "耗时s"]))
    lines.append("")
    lines.append("构造依据（每个案例的因子/种子/次数关系）：")
    for c in bd["cases"]:
        lines.append(f"- `{c['case_id']}`：{c['construction']}")
    lines.append("")
    mu = report["lanes"]["mutations"]
    lines.append("## 3. 三类缺陷的变异检出证据")
    lines.append("")
    rows = []
    for e in mu["evidence"]:
        loc = e.get("localization") or {}
        rows.append([e["mid"], e["bug_class_zh"], "检出" if e.get("detected") else "漏检",
                     ",".join(e.get("expected_codes", [])),
                     ",".join(e.get("actual_failure_codes", [])[:4]),
                     loc.get("constraint", "")])
    lines.append(_md_table(rows, ["变异", "缺陷类别", "判定", "预期约束", "实际失败约束", "定位约束"]))
    lines.append("")
    lines.append("关键区分度：M1 夹具的 `DIV_IDENTITY` 仍通过而 `DIV_REMAINDER_BOUND` 失败；"
                 "M2 夹具的 `G_DIVIDES_A/B`、`G_MONIC` 仍通过而最大性约束失败；"
                 "M3 夹具的 `P_FINAL_LINK`/`P_ORACLE_FINAL`/`P_BITS` 可保持通过，"
                 "仅 `P_PREFIX_CHAIN`/`P_FINAL_LINK` 定位前缀错误。")
    lines.append("")
    ht = report["lanes"]["http"]
    lines.append("## 4. 真实 HTTP 传输层")
    lines.append("")
    lines.append(f"- 调用数 {ht['http_calls']}（预算上限 {ht['max_calls_budget']}）；"
                 f"抽样案例 {ht['case_count']}，通过 {ht['passed']}；"
                 f"篡改凭证 /verify 422 与 /verify 一致性均已核验：{'是' if ht['ok'] else '否'}")
    lines.append("")
    lines.append("## 5. 覆盖边界与证明强度")
    lines.append("")
    lines.append("**证明级（全空间覆盖）**：GF(2) D≤5 与 GF(3) D≤3 的全部多项式组成的"
                 " divide/gcd/power 矩阵、GF(3) D≤4 的全部 divide/gcd 对，逐格经过真实 "
                 "`engine.run`（HTTP 路由共用入口）并通过直接关系判据；gcd 最大性在小域由"
                 "全部首一公因式枚举给出无遗漏证明；power 指数集 E_CORE 内每条二进制前缀"
                 "另有重复乘直算。任何这些范围内的输入若破坏声明关系，都会被对应约束编号捕获。")
    lines.append("")
    lines.append("**关系证明但非空间穷举**：所有 lane 的 `DIV_IDENTITY`+`DIV_REMAINDER_BOUND`、"
                 "`G_DIVIDES*`+`G_MONIC`+`G_BEZOUT`、`P_PREFIX_CHAIN`+`P_FINAL_LINK` 都是对"
                 "单产物声明关系的直接系数核验，对 GF(5) 128 次边界案例同样构成代数证明；"
                 "其中 gcd 的贝祖恒等式在数学上单独蕴含最大性。")
    lines.append("")
    lines.append("**仅覆盖变形/构造关系（不声称 GF(5) 全空间）**：GF(5) 近 128 次的受控因子"
                 "构造、固定种子 LCG 随机格与 53 位指数，用于覆盖规模边界、非首一、可约模、"
                 "共享因子、最大指数位链等无法穷举的情形；`G_MAXIMAL_ORACLE` 是独立第二实现"
                 "交叉意见，不构成 5^129 空间的枚举证明。HTTP lane 只覆盖传输/序列化与凭证端点。")
    lines.append("")
    if report["failures"]:
        lines.append("## 6. 失败证据")
        lines.append("")
        for f in report["failures"][:20]:
            lines.append(f"- `{f.get('kind')}` / `{f.get('lane') or f.get('case_id')}`："
                         f"{f.get('problem') or ''}")
        lines.append("")
        lines.append("完整证据见 `verification/reports/failures/` 与 "
                     "`mutation-evidence.json`；用 "
                     "`python3 -m verification.runner locate --case <证据文件>` 可把任一失败"
                     "缩到具体约束与系数/下标。")
    else:
        lines.append("## 6. 失败证据")
        lines.append("")
        lines.append("真实服务矩阵与边界 lane 无失败；全部变异均被预期约束检出。"
                     "变异的完整定位证据见 `mutation-evidence.json`。")
    lines.append("")
    lines.append("## 7. 约束编号目录")
    lines.append("")
    rows = [[code, meta["title"], meta["locate"]] for code, meta in CONSTRAINT_CATALOG.items()]
    lines.append(_md_table(rows, ["约束", "含义", "定位位置"]))
    lines.append("")
    return "\n".join(lines)


def write_reports(report: dict, report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json(report_dir / "verification-report.json", report)
    mut = report["lanes"]["mutations"]
    write_json(report_dir / "mutation-evidence.json",
               {"generated_at": report["generated_at"], "evidence": mut["evidence"],
                "missed": mut["missed"], "total": mut["total"], "detected": mut["detected"]})
    failures_dir = report_dir / "failures"
    if report["failures"]:
        failures_dir.mkdir(exist_ok=True)
        for i, f in enumerate(report["failures"]):
            write_json(failures_dir / f"failure-{i:03d}.json", f)
    md = build_markdown(report)
    (report_dir / "VERIFICATION_REPORT.md").write_text(md, encoding="utf-8")


# ---------------------------------------------------------------------------
# locate 子命令
# ---------------------------------------------------------------------------

def cmd_locate(args: argparse.Namespace) -> int:
    path = Path(args.case)
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"无法读取案例文件 {path}: {exc}", file=sys.stderr)
        return 2
    # 支持三种形态：直接案例 / 完整凭证 / runner 失败证据（含 report 时直接重放其判定）
    if isinstance(obj, dict) and "report" in obj and isinstance(obj["report"], dict) \
            and "findings" in obj["report"]:
        rep_dict = obj["report"]
        print(json.dumps(rep_dict, ensure_ascii=False, indent=2))
        return 1 if not rep_dict.get("ok", True) else 0
    if isinstance(obj, dict) and "request" in obj and "result" in obj and isinstance(obj["request"], dict):
        receipt = obj
        req = receipt["request"]
        args_dict = req.get("arguments", {})
        result = receipt["result"]
        p = int(req["p"]); op = req["operation"]
    elif isinstance(obj, dict) and {"p", "operation", "arguments", "result"} <= set(obj):
        p = int(obj["p"]); op = obj["operation"]; args_dict = obj["arguments"]; result = obj["result"]
    elif isinstance(obj, dict) and "receipt" in obj:
        return cmd_locate(argparse.Namespace(case=str(_write_tmp_receipt(obj["receipt"])),
                                             json=args.json, maximality=args.maximality,
                                             direct_prefix=args.direct_prefix))
    else:
        print("案例文件需为 {p, operation, arguments, result}、完整凭证或失败证据 JSON", file=sys.stderr)
        return 2
    rep = _validate_op(op, p, args_dict, result,
                       gcd_maximality=args.maximality, direct_prefix=args.direct_prefix)
    if args.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"# 定位结果 p={p} operation={op}  ok={rep.ok}")
        for f in rep.findings:
            mark = "PASS" if f.ok else "FAIL"
            cat = CONSTRAINT_CATALOG.get(f.code, {})
            print(f"[{mark}] {f.code} {cat.get('title', '')}: {f.message}")
            if not f.ok:
                print(f"      定位: {cat.get('locate', '')}")
                ev = {k: v for k, v in f.evidence.items() if k not in ("expected", "actual")}
                if ev:
                    print(f"      证据: {json.dumps(ev, ensure_ascii=False)[:1200]}")
    return 0 if rep.ok else 1


def _write_tmp_receipt(receipt: dict) -> Path:
    tmp = REPORT_DIR / "locate-receipt-tmp.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
    return tmp


def cmd_matrix(_args: argparse.Namespace) -> int:
    quick = False
    print("覆盖矩阵（默认全量档）")
    total = 0
    for lane in M.exhaustive_lanes(quick):
        n = lane.case_count()
        total += n
        print(f"  {lane.lane_id:24s} p={lane.p} D={lane.degree:<3d} {lane.operation:8s} "
              f"polys={lane.poly_count:<4d} cases={n}")
    print(f"  穷举计划合计：{total} 格（预算上限 {M.BUDGET['max_exhaustive_cases']}）")
    print(f"  GF(5) 边界案例：{len(M.boundary_cases(False))} 个（预算上限 "
          f"{M.BUDGET['max_boundary_cases']}）")
    print(f"  变异夹具：{len(build_mutation_specs())} 个；HTTP 抽样：{len(M.http_smoke_requests())} 请求组")
    print("预算常量：")
    print(json.dumps(M.BUDGET, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def run_all(quick: bool, report_dir: Path, command: str) -> int:
    overall_t0 = time.time()
    log(f"PolyAnvil 独立验证开始（quick={quick}）；报告目录 {report_dir}")
    ex = run_exhaustive(quick)
    bd = run_boundary(quick)
    mu = run_mutations()
    ht = run_http()
    elapsed = time.time() - overall_t0

    failures = list(ex["failures"]) + list(bd["failures"]) + list(ht["failures"])
    ok = ex["ok"] and bd["ok"] and mu["ok"] and ht["ok"]
    case_budget_ok = (
        ex["total_cases"] <= M.BUDGET["max_exhaustive_cases"]
        and bd["case_count"] <= M.BUDGET["max_boundary_cases"]
        and ht["http_calls"] <= M.BUDGET["max_http_calls"]
        and mu["total"] <= 40
    )
    budget_ok = elapsed <= M.BUDGET["declared_total_seconds"] and case_budget_ok \
        and ex["budget_ok"] and bd["budget_ok"] and mu["budget_ok"] and ht["budget_ok"]

    report = {
        "suite": "polyanvil-independent-verification",
        "schema_version": 1,
        "generated_at": utc_now_iso(),
        "command": command,
        "python": sys.version.split()[0],
        "cwd": str(ROOT),
        "quick": quick,
        "elapsed_seconds": round(elapsed, 3),
        "budget_ok": budget_ok,
        "case_budget_ok": case_budget_ok,
        "budget": M.BUDGET,
        "ok": ok,
        "summary": {
            "exhaustive_cases": ex["total_cases"],
            "exhaustive_validated": ex["total_validated"],
            "exhaustive_passed": ex["total_passed"],
            "exhaustive_rejections": ex["total_expected_rejections"],
            "boundary_cases": bd["case_count"],
            "boundary_passed": bd["passed"],
            "mutations_total": mu["total"],
            "mutations_detected": mu["detected"],
            "http_calls": ht["http_calls"],
            "http_cases": ht["case_count"],
            "http_passed": ht["passed"],
            "total_failure_evidence": len(failures),
        },
        "lanes": {"exhaustive": ex, "boundary": bd, "mutations": mu, "http": ht},
        "failures": failures,
    }
    write_reports(report, report_dir)
    log("=" * 72)
    log(f"结论：{'全部通过 ✅' if ok else '存在失败 ❌'}；总耗时 {elapsed:.1f}s；预算判定 {'OK' if budget_ok else 'OVER'}")
    log(f"穷举 {ex['total_cases']} 格（通过 {ex['total_passed']}，预期拒绝 {ex['total_expected_rejections']}）；"
        f"边界 {bd['passed']}/{bd['case_count']}；变异检出 {mu['detected']}/{mu['total']}；"
        f"HTTP {ht['passed']}/{ht['case_count']} 案例、{ht['http_calls']} 调用")
    log(f"报告：{report_dir / 'verification-report.json'}")
    log(f"人读报告：{report_dir / 'VERIFICATION_REPORT.md'}")
    if not ok:
        log(f"失败证据目录：{report_dir / 'failures'}")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m verification.runner",
                                     description="PolyAnvil 三类运算的独立正确性验证套件")
    parser.add_argument("--report-dir", default=str(REPORT_DIR), help="报告输出目录")
    sub = parser.add_subparsers(dest="command", required=True)

    p_all = sub.add_parser("all", help="运行全部 lane 并落盘报告")
    p_all.add_argument("--quick", action="store_true", help="缩小矩阵的快速冒烟档")

    p_ex = sub.add_parser("exhaustive", help="GF(2)/GF(3) 完整覆盖域")
    p_ex.add_argument("--quick", action="store_true")

    sub.add_parser("boundary", help="GF(5) 近 128 次边界案例")
    sub.add_parser("mutations", help="三类缺陷变异负控")
    sub.add_parser("http", help="真实 HTTP 传输层抽样")
    sub.add_parser("matrix", help="打印覆盖矩阵计数与预算")

    p_loc = sub.add_parser("locate", help="把单个失败案例定位到具体约束")
    p_loc.add_argument("--case", required=True, help="案例 JSON：{p,operation,arguments,result}、凭证或失败证据")
    p_loc.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    p_loc.add_argument("--maximality", choices=["enum", "oracle", "none"], default="enum")
    p_loc.add_argument("--direct-prefix", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report_dir = Path(args.report_dir)
    if args.command == "all":
        return run_all(args.quick, report_dir, "python3 -m verification.runner all"
                        + (" --quick" if args.quick else ""))
    if args.command == "exhaustive":
        ex = run_exhaustive(args.quick)
        write_json(report_dir / "exhaustive-report.json", ex)
        log(f"exhaustive ok={ex['ok']} 用时 {ex['elapsed_seconds']}s；报告 {report_dir/'exhaustive-report.json'}")
        return 0 if ex["ok"] else 1
    if args.command == "boundary":
        bd = run_boundary(False)
        write_json(report_dir / "boundary-report.json", bd)
        return 0 if bd["ok"] else 1
    if args.command == "mutations":
        mu = run_mutations()
        write_json(report_dir / "mutation-evidence.json",
                   {"generated_at": utc_now_iso(), "total": mu["total"],
                    "detected": mu["detected"], "missed": mu["missed"],
                    "evidence": mu["evidence"]})
        return 0 if mu["ok"] else 1
    if args.command == "http":
        ht = run_http()
        write_json(report_dir / "http-report.json", ht)
        return 0 if ht["ok"] else 1
    if args.command == "matrix":
        return cmd_matrix(args)
    if args.command == "locate":
        return cmd_locate(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
