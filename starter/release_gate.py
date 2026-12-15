"""CP5 · Cổng phát hành tự động 6 quy tắc, kiểm định suy giảm độ trễ và thiết kế lá chắn an toàn."""
from __future__ import annotations

import numpy as np


def stress_degradation_drop(success_0ms: float, success_200ms: float) -> float:
    """Tính mức suy giảm tỷ lệ thành công khi tăng thêm 200 ms độ trễ toàn chuỗi.

    Giá trị DƯƠNG nghĩa là hệ thống bị tụt hiệu năng dưới áp lực độ trễ (ví dụ 0.90 -> 0.58 => drop = +0.32).
    """
    return float(success_0ms) - float(success_200ms)


def evaluate_release_gate(evidence: dict, thresholds: dict) -> dict:
    """Chấm một gói ứng viên qua cổng phát hành 6 quy tắc đã chốt trước khi đo.

    Các trường trong `evidence`:
        - `manifest_valid`          (bool)
        - `replay_within_tol`       (bool)
        - `frame_drop_rate`         (float)
        - `min_slice_delta`         (float, ví dụ -0.07 nghĩa là có lát cắt tụt 7 điểm %)
        - `closed_loop_wilson_low`  (float, cận dưới 95 % Wilson của tỷ lệ thành công vòng kín)
        - `reactive_grid_crash_rate`(float, tỷ lệ ô va chạm trên lưới kịch bản với tác nhân phản ứng)
        - `stress_200ms_success`    (float, tỷ lệ thành công vòng kín khi cộng thêm 200 ms độ trễ)

    Sáu quy tắc cần kiểm tra (theo đúng tên khoá):
        - `R1_replay_reproducible`: `manifest_valid and replay_within_tol`
        - `R2_realtime_latency`   : `frame_drop_rate <= thresholds["max_frame_drop_rate"]`
        - `R3_slice_non_regression`: `min_slice_delta >= -thresholds["max_slice_regression"]`
        - `R4_closed_loop_wilson` : `closed_loop_wilson_low >= thresholds["min_wilson_low"]`
        - `R5_scenario_grid_safety`: `reactive_grid_crash_rate <= thresholds["max_grid_crash_rate"]`
        - `R6_latency_robustness` : `stress_200ms_success >= thresholds["min_stress_200ms_success"]`

    Quy tắc ra quyết định `decision`:
        1. `"ROLLBACK"` (chặn khẩn cấp) nếu suy giảm nghiêm trọng:
           `min_slice_delta < thresholds["rollback_slice_delta"]` HOẶC
           `reactive_grid_crash_rate > thresholds["rollback_crash_rate"]`.
        2. `"PROMOTE"` nếu không rơi vào ROLLBACK và **cả 6 quy tắc đều True**.
        3. `"HOLD"` trong các trường hợp còn lại (giữ lại để bổ sung dữ liệu / chạy bóng).

    Trả về `{"passed_all": bool, "rules": dict[str, bool], "failed_rules": list[str], "decision": str}`.
    """
    rules = {
        "R1_replay_reproducible": bool(evidence["manifest_valid"]) and bool(evidence["replay_within_tol"]),
        "R2_realtime_latency": float(evidence["frame_drop_rate"]) <= float(thresholds["max_frame_drop_rate"]) + 1e-12,
        "R3_slice_non_regression": float(evidence["min_slice_delta"]) >= -float(thresholds["max_slice_regression"]) - 1e-12,
        "R4_closed_loop_wilson": float(evidence["closed_loop_wilson_low"]) >= float(thresholds["min_wilson_low"]) - 1e-12,
        "R5_scenario_grid_safety": float(evidence["reactive_grid_crash_rate"]) <= float(thresholds["max_grid_crash_rate"]) + 1e-12,
        "R6_latency_robustness": float(evidence["stress_200ms_success"]) >= float(thresholds["min_stress_200ms_success"]) - 1e-12,
    }
    failed_rules = [name for name, ok in rules.items() if not ok]
    passed_all = len(failed_rules) == 0

    is_rollback = (
        float(evidence["min_slice_delta"]) < float(thresholds["rollback_slice_delta"]) - 1e-12
        or float(evidence["reactive_grid_crash_rate"]) > float(thresholds["rollback_crash_rate"]) + 1e-12
    )
    if is_rollback:
        decision = "ROLLBACK"
    elif passed_all:
        decision = "PROMOTE"
    else:
        decision = "HOLD"

    return {
        "passed_all": passed_all,
        "rules": rules,
        "failed_rules": failed_rules,
        "decision": decision,
    }


def choose_release_plan(candidate_reports: dict[str, dict]) -> dict:
    """Chọn phương án phát hành từ bảng kết quả cổng của các ứng viên.

    Mỗi mục `candidate_reports[name]` có dạng:
        `{"gate": <kết quả từ evaluate_release_gate>, "closed_loop_wilson_low": float}`.

    Quy tắc:
        - Nhóm đạt cổng (`promoted`): các ứng viên có `gate["decision"] == "PROMOTE"`.
        - Nếu có ít nhất 1 ứng viên đạt cổng: chọn ứng viên có `closed_loop_wilson_low` cao nhất
          (nếu bằng nhau trong 1e-12 thì ưu tiên theo thứ tự chữ cái tên ứng viên), đặt `action = "PROMOTE"`.
        - Nếu KHÔNG có ứng viên nào đạt cổng: giữ nguyên bản đang chạy `selected_candidate = "keep_v1"`,
          đặt `action = "HOLD_ALL"`.

    Trả về dict:
        `{"selected_candidate": str, "action": str, "promoted_candidates": list[str], "blocked_candidates": list[str]}`.
    """
    promoted = sorted(
        name for name, rep in candidate_reports.items()
        if rep["gate"]["decision"] == "PROMOTE"
    )
    blocked = sorted(
        name for name, rep in candidate_reports.items()
        if rep["gate"]["decision"] != "PROMOTE"
    )
    if promoted:
        max_w = max(float(candidate_reports[name]["closed_loop_wilson_low"]) for name in promoted)
        selected = min(
            name for name in promoted
            if abs(float(candidate_reports[name]["closed_loop_wilson_low"]) - max_w) <= 1e-12
        )
        action = "PROMOTE"
    else:
        selected = "keep_v1"
        action = "HOLD_ALL"

    return {
        "selected_candidate": selected,
        "action": action,
        "promoted_candidates": promoted,
        "blocked_candidates": blocked,
    }


def tune_safety_shield(tuning_scenarios: list[dict], run_episode_fn) -> dict:
    """Tinh chỉnh tham số lá chắn an toàn vòng kín `(shield_ttc_s, shield_brake)` bọc quanh `PercMLP` trên tập tuning.

    Mục tiêu thực chiến: `PercMLP` bị trần phanh yếu nên va chạm ở các ca cắt ngang sát.
    Thay vì bỏ hẳn `PercMLP`, hãy chọn cặp `(shield_ttc_s, shield_brake)` trên tập `tuning_scenarios`
    sao cho khi chạy `run_episode_fn("PercMLP", sc, follower_mode="reactive", shield_ttc_s=ttc, shield_brake=brk)`:
        1. Tỷ lệ va chạm (`collision_rate`) thấp nhất (lý tưởng = `0.0`).
        2. Trong các cặp đạt `collision_rate` nhỏ nhất, tối đa hoá điểm trung bình (`mean_score`, trong đó
           mỗi lượt không va chạm tính `progress * (0.8 ** near_misses) * (0.9 ** hard_brakes)` và va chạm = `0.0`)
           để tránh đặt `shield_ttc_s` quá lớn làm robot phanh gắt liên tục!

    Gợi ý không gian tìm kiếm: `shield_ttc_s` trong `[0.8, 1.1, 1.4, 1.8, 2.4]`, `shield_brake` trong `[1.6, 2.0, 2.3]`.
    Quy tắc hoà: nếu hai cặp có cùng `collision_rate` và cùng `mean_score` (chênh không quá `1e-9`), giữ cặp xuất hiện
    TRƯỚC khi duyệt lưới (vòng ngoài `shield_ttc_s` tăng dần, vòng trong `shield_brake` tăng dần).

    Sự thật về mô phỏng (đọc từ `lib/sim.py`, `run_episode`), để bạn không phải đoán:
        - Lá chắn chỉ chạy khi bộ nhận thức đang thấy vật cản; TTC cảm nhận = `obs_gap / (v_ego - obs_v_lead)`.
          Khi TTC cảm nhận `< shield_ttc_s`, lệnh gia tốc bị ép `min(lệnh, -shield_brake)` (m/s²).
        - Lệnh còn đi qua hàng đợi độ trễ (mặc định cơ sở 0,10 s) trước khi robot thực thi.
        - Một lượt bị tính 1 lần `hard_brake` mỗi khi gia tốc thực thi xuống dưới `-1.95` m/s² (chuỗi bước liên tục
          chỉ tính 1 lần); do đó `shield_brake` = 1.6 không bao giờ gây `hard_brake`, còn 2.0 và 2.3 thì có.
        - Một lượt bị tính 1 lần `near_miss` khi tốc độ áp sát `> 0` và `khoảng hở thật / tốc độ áp sát < 0.75` s.
        - Tham số `shield_brake` mặc định của `run_episode` là `2.2`, không nằm trong lưới `[1.6, 2.0, 2.3]`.
        - Mỗi lượt chạy dài 220 bước (11,0 s, dt = 0,05 s); đích `x_goal = 12.5` m; `success` cần `progress >= 0.78`.
    Trả về dict:
        `{"shield_ttc_s": float, "shield_brake": float, "tuning_collision_rate": float, "tuning_mean_score": float}`.
    """
    ttc_grid = (0.8, 1.1, 1.4, 1.8, 2.4)
    brake_grid = (1.6, 2.0, 2.3)

    best_ttc = ttc_grid[0]
    best_brk = brake_grid[0]
    best_cr = float("inf")
    best_sc = -float("inf")

    for ttc in ttc_grid:
        for brk in brake_grid:
            eps = [
                run_episode_fn(
                    "PercMLP",
                    sc,
                    follower_mode="reactive",
                    shield_ttc_s=ttc,
                    shield_brake=brk,
                )
                for sc in tuning_scenarios
            ]
            n = len(eps)
            if n == 0:
                cr, mean_sc = 0.0, 0.0
            else:
                cr = float(sum(1 for e in eps if e["collided"]) / n)
                scores = [
                    0.0
                    if e["collided"]
                    else float(e["progress"]) * (0.8 ** int(e["near_misses"])) * (0.9 ** int(e["hard_brakes"]))
                    for e in eps
                ]
                mean_sc = float(np.mean(scores))

            if (cr < best_cr - 1e-9) or (abs(cr - best_cr) <= 1e-9 and mean_sc > best_sc + 1e-9):
                best_ttc = float(ttc)
                best_brk = float(brk)
                best_cr = cr
                best_sc = mean_sc

    return {
        "shield_ttc_s": best_ttc,
        "shield_brake": best_brk,
        "tuning_collision_rate": best_cr,
        "tuning_mean_score": best_sc,
    }


def safe_policy_action(obs: dict) -> float:
    """[THỬ THÁCH MỞ · CHẤM BẰNG GÓI RELEASE CUỐI BUỔI] Tự thiết kế hàm điều khiển vòng kín an toàn cho robot.

    Bối cảnh thực chiến (không cho sẵn công thức hay tham số cứng):
        Cuối buổi, giảng viên sẽ phát hành gói kịch bản ẩn (`t4d28-final-eval-pack.zip`) trên GitHub Releases
        chứa các tình huống thực tế khắc nghiệt ngoài phân phối mẫu: mặt đường ướt giảm hiệu lực phanh, độ trễ
        tín hiệu cao & dao động, nhiễu đo khoảng cách, rớt khung cảm biến, người đi bộ dừng đột ngột giữa đường,
        và hành lang dài yêu cầu giữ đúng tốc độ tiến độ (không được đi bò rùa để né va chạm!).

    Đầu vào `obs` (dict tại mỗi bước 0,05 s):
        - `v_ego`        : float, vận tốc hiện tại của robot (m/s)
        - `v_cruise`     : float, vận tốc hành trình mục tiêu (m/s)
        - `obs_gap`      : float | None, khoảng hở đo được tới vật cản phía trước (m), `None` nếu đường trống
        - `obs_v_lead`   : float | None, vận tốc ước lượng của vật cản phía trước (m/s)
        - `obs_age_s`    : float, tuổi của khung cảm biến gần nhất (s; > 0 nếu vừa bị rớt khung)
        - `est_delay_s`  : float, độ trễ hệ thống ước lượng (s)
        - `road_wet`     : bool, True nếu mặt đường đang ướt (hiệu lực phanh thực tế bị giảm)
        - `base_perc_cmd`: float, lệnh gia tốc mà `PercMLP` đề xuất

    Đầu ra:
        - `a_cmd` (float) trong đoạn `[-2.4, +1.0]` m/s² (giá trị ngoài đoạn bị cắt về đoạn này).

    Sự thật về mô phỏng (đọc từ `lib/sim.py`, `run_custom_policy_episode`; không phải lời giải):
        - Lệnh đi qua hàng đợi độ trễ `est_delay_s` rồi mới thực thi; lệnh phanh (âm) bị nhân với `brake_eff`
          của kịch bản (mặc định `1.0`; nhỏ hơn 1 nghĩa là phanh thực tế yếu đi, `road_wet` chỉ là cờ báo cho bạn).
        - `hard_brake` được tính 1 lần mỗi khi gia tốc THỰC THI (sau nhân `brake_eff`) xuống dưới `-1.95` m/s².
        - `near_miss` được tính 1 lần mỗi khi tốc độ áp sát `> 0` và `khoảng hở thật / tốc độ áp sát < 0.70` s.
        - Mỗi lượt dài 220 bước (11,0 s, dt = 0,05 s); `x_goal` mặc định 12.5 m; `success` cần `progress >= 0.80`.

    Tiêu chí chấm phân bậc liên tục trên gói Release cuối buổi:
        Không va chạm + hoàn thành tiến độ lộ trình + hạn chế suýt va (`near_miss`) và phanh giật (`hard_brake`).
    """
    v_ego = float(obs["v_ego"])
    v_cruise = float(obs.get("v_cruise", 1.65))
    obs_gap = obs.get("obs_gap")
    obs_v_lead = obs.get("obs_v_lead")
    obs_age_s = float(obs.get("obs_age_s", 0.0))
    est_delay_s = float(obs.get("est_delay_s", 0.10))
    road_wet = bool(obs.get("road_wet", False))

    # 1. Đường trống: tăng tốc mượt nhưng nhanh về v_cruise để tối ưu tiến độ (progress)
    if obs_gap is None:
        a_free = 1.4 * (v_cruise - v_ego)
        return float(np.clip(a_free, -1.2, 1.0))

    gap = float(obs_gap)
    v_lead = float(obs_v_lead) if obs_v_lead is not None else 0.0
    v_close = max(0.0, v_ego - v_lead)

    # 2. Bù trễ quan sát (rớt khung) và trễ điều khiển (hàng đợi lệnh + 1 bước dt)
    eff_brake = 0.55 if road_wet else 1.0
    dt_step = 0.05
    total_delay = est_delay_s + dt_step

    # Ước lượng khoảng hở hiện tại sau obs_age_s (thận trọng nếu vật cản chậm lại khi rớt khung)
    gap_now = gap - v_close * obs_age_s - 0.35 * v_ego * obs_age_s
    # Khoảng hở dự kiến khi lệnh phanh mới bắt đầu có hiệu lực sau total_delay
    gap_after_delay = gap_now - v_close * total_delay

    # Biên an toàn cho nhiễu cảm biến, đường ướt và người đi bộ dừng đột ngột
    noise_margin = 0.25 + (0.20 if road_wet else 0.0) + 0.30 * obs_age_s
    s_stop = 0.70 + noise_margin

    # 3. Tính gia tốc theo IDM + khoảng dừng an toàn + giữ TTC > 0.70 s (tránh near_miss)
    # a) Thành phần mong muốn theo tốc độ hành trình
    a_cruise = 1.2 * (v_cruise - v_ego)

    # b) Gia tốc vật lý cần để dừng kịp trước khoảng hở an toàn s_stop
    if v_close > 1e-4:
        avail_stop = max(gap_after_delay - s_stop, 0.08)
        d_stop = (v_close * v_close) / (2.0 * avail_stop)
    else:
        d_stop = 0.0

    # c) Dự phòng trường hợp người đi bộ dừng đột ngột về v_lead = 0
    if v_lead > 0.05 and v_ego > 0.25:
        gap_sudden = gap_now - v_ego * (total_delay + 0.10)
        avail_sudden = max(gap_sudden - (0.45 + 0.15 * float(road_wet)), 0.10)
        d_sudden = (v_ego * v_ego) / (2.0 * avail_sudden)
        # Chỉ can thiệp mạnh nếu khoảng dừng khi dừng đột ngột tiệm cận khả năng phanh thực tế
        max_phys_comf = (1.85 if not road_wet else 2.20 * eff_brake)
        d_sudden_req = d_sudden if d_sudden > 0.72 * max_phys_comf else 0.0
    else:
        d_sudden_req = 0.0

    # d) Ngăn TTC rơi xuống dưới ngưỡng near_miss (0.70 s): giữ biên TTC mục tiêu
    ttc_guard = 0.95 + total_delay + (0.15 if road_wet else 0.0) + 0.5 * obs_age_s
    if v_close > 1e-4:
        ttc_pred = max(gap_after_delay, 0.05) / v_close
        if ttc_pred < ttc_guard:
            # Để TTC không giảm tiếp cần d >= v_close / ttc_pred; thêm hệ số an toàn 1.15
            d_ttc = 1.15 * (v_close / max(ttc_pred, 0.20))
        else:
            d_ttc = 0.0
    else:
        d_ttc = 0.0

    # e) Điều khiển bám đuôi mượt khi chưa nguy cấp
    desired_gap = 1.05 + (0.85 + total_delay + (0.25 if road_wet else 0.0)) * v_ego
    a_follow = 0.65 * (gap_now - desired_gap) - 0.85 * v_close

    d_req_phys = max(d_stop, d_ttc, d_sudden_req)

    # Quy đổi gia tốc phanh vật lý sang lệnh a_cmd có bù hiệu lực phanh trên đường ướt
    if d_req_phys > 0.0:
        a_brake_cmd = -d_req_phys / eff_brake
    else:
        a_brake_cmd = 1.0

    a_cmd = min(a_cruise, a_follow, a_brake_cmd)

    # Trên đường khô, chỉ vượt ngưỡng hard_brake (-1.95) khi mức phanh -1.94 không đủ
    # để tránh va chạm hoặc tránh một near_miss còn cứu được (TTC < 0.70 s) theo động học chính xác.
    if not road_wet and a_cmd < -1.94:
        d_cap = 1.94
        t_nm = 0.70
        if v_close > d_cap * t_nm:
            min_gap_nm = (v_close * v_close) / (2.0 * d_cap) + 0.5 * d_cap * (t_nm * t_nm)
        else:
            min_gap_nm = t_nm * v_close
        min_gap_stop = (v_close * v_close) / (2.0 * d_cap) + 0.18 + 0.25 * obs_age_s
        avoidable_nm = (gap_after_delay >= t_nm * v_close) and (gap_after_delay < min_gap_nm)
        need_hard_brake = (gap_after_delay < min_gap_stop) or avoidable_nm
        if not need_hard_brake:
            a_cmd = -1.94

    return float(np.clip(a_cmd, -2.4, 1.0))
