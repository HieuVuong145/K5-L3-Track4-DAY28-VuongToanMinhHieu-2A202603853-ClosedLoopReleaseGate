# Phản tư và khai báo sử dụng AI · Lab Day 28 (Buổi 13)

## 1. Khai báo sử dụng công cụ AI

- Công cụ đã dùng (ghi `Không sử dụng` nếu tự làm hoàn toàn): Antigravity
- Mục đích sử dụng: Tổng quan tài liệu bài lab (`README.md`, `BENCHMARK.md`, `RUBRIC.md`, `RULES.md`), gợi ý CP0–CP6, gợi ý mã giả các hàm trong `starter/*.py`, thiết kế bộ điều khiển `safe_policy_action`, và rà soát đối chiếu số liệu từ `results/*.json` vào `submission/REPORT.md`.

## 2. Kiểm chứng độc lập

- **Kiểm chứng bằng kiểm thử đơn vị và kịch bản khắc nghiệt ngoài phân phối cho `safe_policy_action` và các quy tắc cổng:**
  - Chạy toàn bộ 26 ca kiểm thử công khai (`python run.py test`) và bộ đánh giá công khai (`python evaluate.py`, đạt `70.0/70.0` trên `P1, P2`), đồng thời kiểm tra `python run.py submit-check` để xác nhận không sửa bất kỳ tệp nào trong `FROZEN.sha256` và băm SHA256 của `starter/` khớp hoàn toàn với `results/`.
  - Tự thiết kế thêm 5 bộ kịch bản stress-test khắc nghiệt ngoài tập mẫu (200 lượt mô phỏng gồm đường ướt giảm `brake_eff` xuống `0,45–0,70`, trễ `0,20–0,35 s` kèm nhiễu đo `0,15–0,35 m`, rớt khung cảm biến `30–60 %`, người đi bộ dừng đột ngột và hành lang dài `15,5 m`) để kiểm chứng hàm `safe_policy_action`. Qua kiểm chứng số đã phát hiện phiên bản đầu tiên kích hoạt phanh gắt (`hard_brake < -1,95 m/s²`) không cần thiết trên 13/20 ca của `P2` (điểm preview chỉ đạt `0,93`, `14,4/15,0`) và trên bộ trễ+nhiễu (`hb = 1,28`); sau khi dùng điều kiện động học chính xác `g_after_delay >= v_c²/(2d) + 0,5·d·T_nm²` tại `d = 1,94 m/s²` để chỉ mở khóa phanh > `1,94 m/s²` khi thật sự cần tránh va chạm hoặc `near_miss` còn cứu được, điểm preview tăng lên `1,00` trên cả `P1` và `P2` (`15,0/15,0`) và giữ `0,0 %` va chạm trên cả 200 ca khắc nghiệt.
  - Kiểm chứng tay kết quả `rule_of_three_upper_bound(30, 0.05) = 1 - 0,05^(1/30) = 0,095034`, `wilson_interval(50, 50) = [0,9289; 1,0000]`, và kiểm chứng trực tiếp rằng đường cong `latency_stress_curve` thực đo trên MSHV `2A202603853` phẳng trong dải `0–200 ms` (`[0,60; 0,60; 0,60]` cho `v2` chưa vá và `[0,9833; 0,9833; 0,9833]` cho `v2` đã vá) khớp đúng ghi chú kỹ thuật trong `BENCHMARK.md`.
