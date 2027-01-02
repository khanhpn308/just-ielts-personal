# Dùng JUST IELTS trong ChatGPT Projects

[Hướng dẫn gia sư](agent-runtime/PROJECT.md) · [Các lệnh học](README.md) · [Quy tắc chấm](rules/ielts-academic-assessment.md)

## 1. Chọn cách học

**Đã có repo và tiến độ** — Giữ repo, hai nhánh dữ liệu và phiên hiện tại. Đến bước 3 để kiểm tra kết nối. Khi nâng cấp, làm theo bước 6 trước khi thay hướng dẫn. Không khởi tạo lại.

**Học thử** — Tạo Project và đưa vào chat đề, hình hoặc bài làm bạn có quyền sử dụng. Nếu không đọc được tệp GitHub theo phiên bản, gia sư chỉ dùng dữ liệu thực có trong chat. Lịch sử chat không xác nhận lưu trên GitHub.

**Theo dõi lâu dài** — Bản này yêu cầu repo GitHub **công khai** của người học. Người khác có thể đọc cả Issue, bài nộp, lỗi sai, biên nhận và lịch sử. Không gửi thông tin nhạy cảm, mật khẩu hoặc token. Bạn có thể chọn học không lưu. Không cần cài máy chủ, tự tạo nhánh dữ liệu hay nhập mã cài đặt.

## 2. Tạo repo cá nhân nếu chưa có

1. Mở [just-ielts-template](https://github.com/khanhpn308/just-ielts-template). Chọn **Fork** trực tiếp về tài khoản của bạn, chỉ sao chép nhánh main. Hoặc chọn **Use this template → Create a new repository** và đặt chế độ **Public**.
2. Giữ nguyên nội dung main cho đến khi khởi tạo xong. Hệ thống kiểm tra quan hệ với repo mẫu và phiên bản gốc. Sao chép thủ công các tệp sang repo trống sẽ không đủ.
3. Sao chép URL trang chủ repo cá nhân. Mở **Settings → General → Features** và bật **Issues**. Trong **Actions**, bật workflow nếu GitHub yêu cầu và kiểm tra có **IELTS file learner worker**.

## 3. Kiểm tra khả năng của chat

Tạo hoặc mở Project. Kết nối GitHub trong phần cài đặt ứng dụng của ChatGPT bằng tài khoản chủ repo. Cho phép truy cập đúng repo cá nhân. Trong chat của Project, chọn GitHub qua dấu **+** hoặc gọi tên ứng dụng nếu cần. Việc dán URL vào Instructions không tự cấp quyền.

| Việc cần làm | Khả năng cần có trong chat |
|---|---|
| Lấy đề, đọc tiến độ | Đọc đúng repo, nhánh, mã commit và nội dung tệp. Kết quả tìm kiếm đơn thuần chưa đủ. |
| Khởi tạo, mở phiên, lưu | Tạo Issue dưới danh tính chủ repo, tính SHA-256 chính xác, đọc lại kết quả worker. GitHub Actions phải chạy được. |
| Xác minh lưu và tiếp tục | Đọc lịch sử tệp, commit cha, biên nhận, các bản ghi, checkpoint và khóa phiên. |
| Thử lại yêu cầu cũ | Cần quyền bình luận trên Issue gốc khi dùng cách thử lại bằng bình luận. |

Quyền thực tế tùy tài khoản, ứng dụng và giao diện đang dùng. Một số kết nối GitHub chỉ đọc. Không kết luận từ tên gói Free, Plus hay Pro. Không tạo Issue thử để dò quyền. Khi không đủ quyền, chỉ học không lưu hoặc đọc phần có thể kiểm chứng.

Tham khảo [Projects trong ChatGPT](https://help.openai.com/en/articles/10169521-projects-in-chatgpt), [kết nối GitHub](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt) và [quyền của ứng dụng](https://help.openai.com/en/articles/11487775-connected-apps-in-chatgpt).

## 4. Cài ChatGPT Project Instructions

1. Mở [agent-runtime/PROJECT.md](agent-runtime/PROJECT.md) ở **main** của phiên bản đã cài. Chọn **Raw** và sao chép toàn bộ văn bản, kể cả các dòng đầu.
2. Trong Project, mở **⋯ → Project settings → Instructions**, thay hướng dẫn cũ bằng nội dung vừa sao chép. Không dán cả SETUP.md, không chỉ dán đường dẫn.
3. Thay URL và múi giờ trong ba dòng dưới đây. Giữ mục tiêu 7.5 hoặc điều chỉnh khi cài mới.

```text
Personal repository URL: https://github.com/<OWNER>/<PERSONAL_REPO>
Learner timezone: <IANA_TIMEZONE>
IELTS Academic target: 7.5
```

Ví dụ với một repo giả định

```text
Personal repository URL: https://github.com/your-github-name/my-ielts
Learner timezone: Asia/Ho_Chi_Minh
IELTS Academic target: 7.5
```

4. Lưu cài đặt. Với repo đã hoạt động, dùng múi giờ và mục tiêu của hồ sơ hiện có. Đổi chữ trong Project không thay đổi hồ sơ đã lưu. Không ghi URL riêng vào repo mẫu.

## 5. Kiểm tra một buổi học

1. Gửi **“Xem tiến độ, chỉ đọc, không mở phiên.”** Nếu mới tạo repo, kết quả `NOT_INITIALIZED` là bình thường. Nếu đã học, đối chiếu checkpoint và phiên đang mở. Dừng thao tác ghi nếu sai repo hoặc thiếu một nhánh.
2. Gửi **“Bắt đầu buổi học”**. Lần đầu, xem thông báo công khai và cho phép khởi tạo. Worker tạo `learning-content` và `learning-state`. Nếu có phiên đang mở, tiếp tục phiên đó. Không mở phiên thứ hai.
3. Thử **“Luyện Reading mock 3”**, **“Luyện Writing WR-AUTH-T1-006”** hoặc **“Luyện Speaking SP-AUTH-009 Part 2”**. Kiểm tra đúng đề và đủ hình. Nếu hình không hiển thị, mở đúng tệp ở phiên bản đã chọn hoặc gửi ảnh vào chat trước khi đánh giá dữ liệu.
4. Nộp bài thật. Với Reading mock, nộp đủ 40 câu rồi yêu cầu **“Chấm band”** nếu cần quy đổi tham khảo. Chỉ điểm thô được lưu. Gửi **“Chỉ nhận xét”** nếu bạn không muốn hiển thị hay lưu điểm. Sáu bài đọc lẻ dùng để luyện. Writing và Speaking trả nhận xét theo bốn tiêu chí trong phạm vi có bằng chứng. Chưa có hiệu chuẩn độc lập để cấp band số. Giọng TTS chỉ dùng để luyện.
5. Gửi **“Lưu kết quả buổi học”**. Kiểm tra dữ liệu sẽ công khai, sửa nếu cần rồi xác nhận bản cuối. Gia sư gửi một Issue, worker ghi dữ liệu, gia sư đối chiếu [SE-07](agent-runtime/contracts/session.md). Chỉ `SAVE_VERIFIED` xác nhận đã kiểm tra đầy đủ. Issue được tạo hoặc workflow màu xanh riêng lẻ chưa đủ.
6. Sang chat mới trong cùng Project, gửi **“Tiếp tục học”** để đối chiếu mốc đã lưu. Phần chưa lưu của chat cũ có thể không khôi phục được.

## 6. Cập nhật bản đã cài

- **Mã và quy tắc** nằm trên main. Chủ repo cập nhật bản đã kiểm tra, gồm agent-runtime, rules, file_learning và workflow liên quan. Giữ nguyên nhánh dữ liệu. Kiểm tra phiên bản mới trước khi dùng lệnh đồng bộ học liệu.
- **Học liệu** nằm trên learning-content. Gửi **“Cập nhật học liệu”** để xem trước thay đổi và định danh, sau đó phê duyệt nếu phù hợp. Nếu đã đồng bộ đúng phiên bản, kết quả là `UP_TO_DATE`. Không thay toàn bộ nhánh bằng main.
- **Tiến độ** nằm trên learning-state. Không xóa, đặt lại hay chép đè nhánh này. Giữ nguyên mã cài đặt, biên nhận và phiên mở. Bài đang làm tiếp tục dùng phiên bản đề ban đầu.
- **Project Instructions** do bạn thay ở bước 4. Cập nhật GitHub không tự thay văn bản đã dán vào Project. Sau đó lặp lại bước kiểm tra chỉ đọc.

## 7. Nếu gặp lỗi

| Dấu hiệu | Xử lý |
|---|---|
| Không xác minh được repo hoặc phiên bản | Kiểm tra URL, chủ sở hữu, nguồn fork/template và quyền đọc đúng nhánh. Không dùng repo mẫu để lưu. |
| Có thể đọc nhưng không tạo được Issue | Kiểm tra tích hợp có thao tác ghi dưới danh tính chủ repo, quyền truy cập và mục Issues. Nếu chưa có, tiếp tục học không lưu. |
| Đã gửi nhưng chưa có biên nhận | Giữ Issue gốc, nội dung đã duyệt và mã yêu cầu. Kiểm tra tab Actions, bình luận worker và trạng thái nhánh. Không gửi trùng. |
| Phiên đang mở hoặc phản hồi không rõ | Đọc lại trạng thái và checkpoint. Chỉ thử lại yêu cầu gốc sau khi kiểm tra và được phép. Không sửa nội dung đã duyệt. |
| Không chấm được band | Xem lý do cụ thể trong phản hồi. Thiếu câu, hình, âm thanh thật hoặc hiệu chuẩn đều có thể chặn điểm. Không gán 0 cho dữ liệu thiếu. |

Xem [quy trình yêu cầu và phục hồi](agent-runtime/contracts/requests.md) và [đồng bộ học liệu](agent-runtime/contracts/sync.md).
