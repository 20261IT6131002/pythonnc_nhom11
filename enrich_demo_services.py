"""Optional demo content: existing known demo services only, no price or history changes."""
import argparse
from sqlalchemy import select
from hotel.models.database import engine, SessionLocal
from hotel.models.entities import HotelService, ServicePresentation, ServicePhoto
from hotel.services.service_presentation import update

# Explicitly illustrative descriptions for the GrandStay demo, not verified hotel facts.
DEMO = {
 'Bữa sáng buffet': ('Bữa sáng gồm món nóng, bánh mì, trái cây, đồ uống và các món theo thực đơn trong ngày.','Nhà hàng khách sạn','06:30–10:00','Một suất cho một khách; vui lòng thông báo dị ứng thực phẩm.'),
 'Set ăn tối tại phòng': ('Set ăn tối với món chính, món phụ và tráng miệng theo thực đơn từng ngày; giao đến phòng lưu trú.','Tại phòng','17:30–21:30','Lễ tân xác nhận thực đơn và thời gian giao; thông báo dị ứng trước khi đặt.'),
 'Trà chiều GrandStay': ('Trà pha nóng hoặc lạnh, bánh ngọt và món ăn nhẹ; thích hợp cho thời gian thư giãn.','Khu lounge','14:00–17:00','Một set theo danh mục; lễ tân xác nhận thành phần thực tế.'),
 'Nước ép trái cây': ('Nước ép từ trái cây theo mùa, phục vụ theo ly; có thể yêu cầu ít đá hoặc không thêm đường.','Tại phòng / nhà hàng','07:00–21:00','Phụ thuộc loại trái cây còn phục vụ; thông báo dị ứng nếu có.'),
 'Gói minibar tuyển chọn': ('Gói đồ uống và đồ ăn nhẹ trong minibar, nhân viên kiểm tra và bổ sung theo yêu cầu.','Tại phòng','Theo giờ phục vụ của lễ tân','Một gói theo danh mục; xác nhận thành phần trước khi sử dụng.'),
 'Giặt hấp trong ngày': ('Nhận quần áo tại phòng, kiểm tra số lượng và loại vải, giặt và là theo hướng dẫn chăm sóc.','Nhận và trả tại phòng','08:00–18:00','Lễ tân xác nhận thời gian trả và phạm vi mỗi lượt; thông báo chất liệu đặc biệt.'),
 'Giặt nhanh 2 giờ': ('Dịch vụ giặt nhanh ưu tiên, nhận và trả quần áo theo giờ đã thống nhất với lễ tân.','Nhận và trả tại phòng','08:00–17:00','Thời gian dự kiến 2 giờ sau khi tiếp nhận; xác nhận loại vải và số lượng.'),
 'Massage thảo mộc 60 phút': ('Liệu trình 60 phút gồm tư vấn ngắn và massage thư giãn với tinh dầu thảo mộc.','Khu spa','09:00–21:00','Đặt lịch trước; thông báo dị ứng, thai kỳ hoặc tình trạng sức khỏe cần lưu ý.'),
 'Liệu trình spa 90 phút': ('Liệu trình thư giãn 90 phút, kết hợp chăm sóc cơ thể và massage theo nhu cầu đã trao đổi.','Khu spa','09:00–21:00','Đặt lịch trước, đến đúng giờ; thông báo tình trạng sức khỏe cho kỹ thuật viên.'),
 'Xe đưa đón sân bay': ('Xe riêng đưa hoặc đón khách theo chuyến, lễ tân xác nhận địa điểm, giờ và thông tin chuyến bay.','Sảnh khách sạn / sân bay','Theo lịch xác nhận','Cần đặt lịch trước; cung cấp số chuyến bay, số khách và hành lý.'),
 'Trang trí phòng dịp đặc biệt': ('Chuẩn bị trang trí phòng cho dịp kỷ niệm với chủ đề và thời gian được xác nhận trước.','Tại phòng','Theo lịch xác nhận','Không tự ý sử dụng nến hoặc vật dụng gây nguy hiểm; xác nhận nội dung trang trí.'),
 'Thuê phòng họp nhỏ': ('Không gian họp nhỏ với bàn ghế, Wi-Fi và màn hình; phù hợp trao đổi công việc theo giờ.','Khu phòng họp','08:00–20:00','Đặt lịch trước; xác nhận số người, thiết bị và thời lượng sử dụng.'),
}

def main():
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');args=p.parse_args()
    print('Database:',engine.url.render_as_string(hide_password=True))
    if args.apply:
        if input('Nhập DEMO để điền nội dung minh họa còn trống: ').strip()!='DEMO':return
        ServicePresentation.__table__.create(engine,checkfirst=True);ServicePhoto.__table__.create(engine,checkfirst=True)
    with SessionLocal() as db:
        records=db.scalars(select(HotelService).where(HotelService.name.in_(DEMO))).all()
        print(f'{len(records)} dịch vụ demo khớp tên.')
        if not args.apply:
            for r in records:print('-',r.name)
            print('Chưa thay đổi dữ liệu.');return
        count=0
        for r in records:
            r=db.scalar(select(HotelService).where(HotelService.id==r.id).with_for_update())
            old=db.get(ServicePresentation,r.id);values={k:v for k,v in zip(('content','location','hours','conditions'),DEMO[r.name]) if not old or not getattr(old,k)}
            if values:update(db,r,values);count+=1
        db.commit();print(f'Đã bổ sung nội dung cho {count} dịch vụ. Không thay giá, ảnh, lịch sử hoặc hóa đơn.')
if __name__=='__main__':main()
