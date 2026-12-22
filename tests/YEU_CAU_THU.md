# 6 yêu cầu để thử Studio trên máy thật

Test tự động dùng Qwen giả nên chỉ chứng minh code chạy đúng, không chứng minh video đẹp. Muốn biết Studio có làm được
nhiều loại video không thì chạy 6 yêu cầu này với **cùng một video mẫu** dài 15 đến 35 giây, đừng sửa tay gì.

| # | Loại | Dán vào ô yêu cầu |
|---|---|---|
| 1 | Bán đồ vật | sửa thành video quảng cáo bàn chải đánh răng lông mềm, nữ việt nam, cuối video kêu mua ngay |
| 2 | Đồ ăn | đổi sang quảng cáo quán bún bò huế, quay cảnh tô bún nóng, giá 45k, quán ở đà nẵng |
| 3 | Dịch vụ | làm video giới thiệu dịch vụ dọn nhà theo giờ cho người bận rộn, giọng thân thiện, không nói giá |
| 4 | Hướng dẫn | t muốn video hướng dẫn trồng hành lá tại nhà cho người mới, 3 bước, không bán hàng |
| 5 | Kể chuyện | kể chuyện một ông cụ sửa đồng hồ ở phố cổ hà nội, giọng trầm ấm, không quảng cáo gì |
| 6 | Toàn chữ | làm video toàn chữ và đồ họa, 5 mẹo tiết kiệm điện mùa hè, không có người |

Mỗi video ghi lại:

- **Máy hiểu là:** đúng hay sai chủ thể, thể loại.
- **Số cảnh đúng / tổng số cảnh:** hình đúng thứ cần có, không chữ méo, không thừa tay.
- **Lời:** có câu nào dính nội dung video mẫu hoặc số tự bịa không.
- **Chấm nhầm:** cảnh ổn mà bị báo đỏ, hoặc cảnh sai mà lọt qua.
- **Thời gian chạy.**

Lý do từng cảnh bị chấm chưa đạt nằm trong `out\studio\<mã>\nhat_ky.txt`.
