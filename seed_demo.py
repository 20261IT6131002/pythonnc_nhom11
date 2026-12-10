"""GrandStay V13: isolated, deterministic fictional demo database; no production writes."""
from __future__ import annotations
import argparse, os, sys, random, json
from datetime import timedelta, datetime, time, timezone, date
from decimal import Decimal as D
from pathlib import Path

PASSWORD = 'GrandStay@2026'
MARKER = 'grandstay_demo_seed_v13'
DB_DEFAULT = 'grandstay_demo_v13'

def seed(db, root):
    from sqlalchemy import select, func
    from hotel.models.entities import (User, Customer, CustomerProfile, RoomType, Room, Amenity, RoomImage, RoomPresentation, HotelService, ServiceCategory, ServiceCategoryAssignment, ServiceDetails, Booking, BookingRoom, BookingNight, BookingGuest, BookingDeposit, BookingPaymentRequest, BookingCancellation, Stay, StayRoom, Invoice, InvoiceCustomerSnapshot, Payment, ServiceUsage, ServiceOrder, Notification, NotificationRead, SystemSetting, Refund, AuditLog)
    from hotel.models.common import hotel_today, utc_now, HOTEL_TZ
    from hotel.services.security import hash_password
    from hotel.services.n1_core import attach_role_and_employee
    from hotel.services.business import room_prepayment_due, invoice_due
    from hotel.services.finance import booking_net_paid, comprehensive_financial_report
    rng=random.Random(1306); today=hotel_today(); now=utc_now()
    def stamp(day, hour=10, minute=0):
        return datetime.combine(day,time(hour,minute),HOTEL_TZ).astimezone(timezone.utc).replace(tzinfo=None)
    def day(n): return today+timedelta(days=n)
    def add(cls, **kw):
        obj=cls(**kw); db.add(obj); db.flush(); return obj
    def account(username,name,role,idx):
        # Reserved invalid TLD; synthetic phones deliberately not deliverable by app.
        return add(User,username=username,full_name=name,role=role,password_hash=hash_password(PASSWORD),email=f'{username}@grandstay.example',email_verified_at=stamp(day(-100)),phone=None)
    admin=account('demo_admin','Trần Hoàng Nam','admin',0); desk=account('demo_letan','Lê Thu Trang','receptionist',1); desk2=account('demo_letan2','Phạm Đức Minh','receptionist',2)
    for u in (admin,desk,desk2): attach_role_and_employee(db,u)
    names=['Nguyễn Minh Anh','Trần Gia Hân','Lê Hoàng Phúc','Phạm Thảo Linh','Vũ Tuấn Kiệt','Đỗ Ngọc Hà','Bùi Khánh Vy','Nguyễn Đức Anh','Hoàng Mai Chi','Trần Nhật Minh','Lý Thanh Tâm','Phan Hải Yến','Đặng Quốc Bảo','Võ Thùy Dương','Ngô Minh Khang','Hà Bảo Ngọc','Mai Anh Quân','Dương Tú Anh','Tạ Quang Huy','Đinh Hà My','Cao Hoàng Long','Lương Thùy An','Vương Gia Bảo','Hồ Phương Nhi']
    customers=[]; users=[]
    for i,name in enumerate(names):
        # Số demo dùng định dạng Việt Nam, không gửi SMS/điện thoại.
        phone=f'+84000{i:06d}'
        u=account('demo_khach' if i==0 else f'demo_khach{i+1:02}',name,'customer',i+3) if i<8 else None
        if u: u.phone=phone; attach_role_and_employee(db,u)
        users.append(u)
        c=add(Customer,user_id=u.id if u else None,full_name=name,phone=phone,email=u.email if u else f'walkin{i+1}@grandstay.example',created_at=stamp(day(-100-i)))
        add(CustomerProfile,customer_id=c.id,category=['regular','normal','vip','corporate','group'][i%5],address=['Hà Nội','Hải Phòng','Đà Nẵng','TP. Hồ Chí Minh','Ninh Bình'][i%5],preferences=['Phòng yên tĩnh','Tầng cao','Gần thang máy','Không hút thuốc'][i%4])
        customers.append(c)
    amenities={s:add(Amenity,name=s) for s in ['Wi-Fi tốc độ cao','Smart TV','Điều hòa','Bàn làm việc','Minibar','Két an toàn','Vòi sen','Bồn tắm','Ban công','Phòng khách riêng','Máy pha cà phê','Giường King']}
    specs=[('Standard',850000,2,28,'standard',10,'Không gian thanh lịch với giường đôi, bàn làm việc và cửa sổ đón ánh sáng tự nhiên.', ['Wi-Fi tốc độ cao','Smart TV','Điều hòa','Bàn làm việc','Vòi sen']),('Deluxe',1450000,3,42,'deluxe',8,'Phòng rộng rãi, nội thất gỗ ấm áp, khu vực thư giãn và tiện nghi cao cấp.',['Wi-Fi tốc độ cao','Smart TV','Điều hòa','Minibar','Két an toàn','Bồn tắm','Giường King']),('VIP Suite',2650000,4,68,'vip-suite',6,'Không gian nghỉ dưỡng sang trọng với khu tiếp khách riêng, minibar và tiện nghi cao cấp.',['Wi-Fi tốc độ cao','Smart TV','Điều hòa','Minibar','Két an toàn','Bồn tắm','Phòng khách riêng','Máy pha cà phê','Giường King'])]
    rooms=[]; photos=0
    for typ,(name,price,cap,area,slug,count,desc,features) in enumerate(specs):
        t=add(RoomType,name=name,nightly_price=D(price),capacity=cap,area_sqm=D(area),description=desc)
        t.amenities.extend(amenities[f] for f in features)
        images=[]
        for j in (1,2):
            p=f'assets/rooms/grandstay-demo/{slug}-{j}.jpg'
            if (root/p).is_file():
                add(RoomImage,room_type_id=t.id,image_url=p,caption=f'{name} – ảnh minh họa {j}',sort_order=j); images.append({'path':p,'caption':f'{name} – ảnh minh họa {j}'}); photos+=1
        for j in range(count):
            floor=(2+j//5 if typ==0 else 4+j//4 if typ==1 else 6+j//3)
            num=str(floor*100+(j%(5 if typ==0 else 4 if typ==1 else 3))+1)
            r=add(Room,number=num,floor=floor,room_type_id=t.id,active=True)
            add(RoomPresentation,room_id=r.id,description=desc,view_label='',images_json=json.dumps(images,ensure_ascii=False)); rooms.append(r)
    services=[]; cats={}
    for cat,name,price,unit,desc,scheduled,duration in [
        ('Ẩm thực','Bữa sáng buffet',180000,'suất','Buffet sáng với món Việt và món quốc tế.',False,60),('Ẩm thực','Set ăn tối tại phòng',420000,'set','Thực đơn theo mùa phục vụ tại phòng.',False,60),('Ẩm thực','Trà chiều GrandStay',250000,'set','Trà và bánh ngọt theo phong cách khách sạn.',False,60),('Minibar','Gói minibar tuyển chọn',220000,'gói','Đồ uống và đồ ăn nhẹ tại phòng.',False,60),('Giặt là','Giặt hấp trong ngày',120000,'lượt','Giặt và là quần áo, trả trong ngày.',False,60),('Giặt là','Giặt nhanh 2 giờ',200000,'lượt','Dịch vụ giặt nhanh theo yêu cầu.',False,120),('Spa & thư giãn','Massage thảo mộc 60 phút',650000,'lượt','Liệu trình thư giãn với tinh dầu thảo mộc.',True,60),('Spa & thư giãn','Liệu trình spa 90 phút',950000,'lượt','Chăm sóc cơ thể và thư giãn chuyên sâu.',True,90),('Đưa đón','Xe đưa đón sân bay',450000,'chuyến','Xe riêng đưa đón khách theo lịch hẹn.',True,60),('Tiện ích','Trang trí phòng dịp đặc biệt',500000,'gói','Trang trí phòng theo yêu cầu dịp kỷ niệm.',True,60),('Ẩm thực','Nước ép trái cây',75000,'ly','Nước ép tươi phục vụ tại phòng.',False,15),('Tiện ích','Thuê phòng họp nhỏ',350000,'giờ','Không gian họp có màn hình và Wi-Fi.',True,60)]:
        if cat not in cats: cats[cat]=add(ServiceCategory,name=cat)
        s=add(HotelService,name=name,price=D(price),active=True); services.append(s)
        add(ServiceCategoryAssignment,service_id=s.id,category_id=cats[cat].id)
        add(ServiceDetails,service_id=s.id,category=cat,unit=unit,description=desc,requires_schedule=scheduled,duration_minutes=duration,slot_capacity=2 if scheduled else 1)
    for k,v in {'hotel_name':'GrandStay Hotel','hotel_address':'Hà Nội – địa chỉ minh họa','hotel_phone':'','checkin_time':'14:00','checkout_time':'12:00','early_checkin_fee':'0','late_checkout_fee':'0','cancel_full_days':'0','cancel_partial_percent':'0'}.items(): add(SystemSetting,key=k,value=v)
    bookings=[]; reserved={r.id:[] for r in rooms}; n=0
    def booking(ci,ri,start,end,status,online=False,extras=0,second=None):
        nonlocal n
        if online and users[ci] is None: online=False
        n+=1; c=customers[ci]; rs=[rooms[ri]]+([rooms[second]] if second is not None else []); a,b=day(start),day(end); nights=(b-a).days
        for r in rs:
            if status not in ('cancelled','no_show'):
                assert not any(a<y and x<b for x,y in reserved[r.id]),(r.number,a,b)
                reserved[r.id].append((a,b))
        paid=status!='pending'; created=now-timedelta(minutes=1) if not paid else min(now-timedelta(hours=3,minutes=n),stamp(a-timedelta(days=1+rng.randrange(3)),9+n%8,n%60))
        price=sum((r.room_type.nightly_price for r in rs),D(0)); total=price*nights; guests=2 if len(rs)==1 else 4
        code=f'BK-DEMO-{n:04d}'; checkin=stamp(a,14,10) if status in ('checked_in','checked_out') else None; checkout=stamp(b,10,30) if status=='checked_out' else None
        actor=desk if n%2 else desk2
        bk=add(Booking,code=code,customer_id=c.id,room_id=rs[0].id,checkin_date=a,checkout_date=b,guests=guests,nightly_price=price,status=status,notes='Dữ liệu minh họa GrandStay',created_at=created,checked_in_at=checkin,checked_out_at=checkout)
        bookings.append(bk)
        for r in rs: add(BookingRoom,booking_id=bk.id,room_id=r.id,guests=2,nightly_price=r.room_type.nightly_price)
        for j in range(nights): add(BookingNight,booking_id=bk.id,day=a+timedelta(days=j),amount=price)
        add(BookingGuest,booking_id=bk.id,full_name=c.full_name,is_primary=True)
        dep=None; ref=f'DEMO-{n:06d}'; receipt_time=created+timedelta(minutes=2)
        if paid:
            dep=add(BookingDeposit,booking_id=bk.id,amount=total,method='vnpay' if online else ['cash','bank_transfer','card_manual'][n%3],reference=ref,status='paid',recorded_by=actor.id,created_at=receipt_time,notes='DEMO – thu đủ 100% tiền phòng, không giao dịch thật')
        if online:
            add(BookingPaymentRequest,booking_id=bk.id,amount=total,room_amount=total,discount=D(0),method='vnpay',status='verified' if paid else 'awaiting',reference=ref if paid else '',verified_reference=f'vnpay:{ref}' if paid else None,verified_at=receipt_time if paid else None,deposit_id=dep.id if dep else None,review_note='Dữ liệu demo, không gọi cổng ngân hàng')
        if status in ('cancelled','no_show'):
            add(BookingCancellation,booking_id=bk.id,refundable=D(0),refunds_before=D(0),policy='DEMO – Hủy/không đến: không hoàn tiền',days_ahead=max(0,start),created_at=max(receipt_time,min(now,stamp(a-timedelta(days=1),18))) if status=='cancelled' else stamp(a+timedelta(days=1),9))
        if checkin:
            stay=add(Stay,booking_id=bk.id,checked_in_at=checkin,checked_out_at=checkout,status='checked_out' if checkout else 'in_house')
            for r in rs: add(StayRoom,stay_id=stay.id,room_id=r.id,started_at=checkin,ended_at=checkout,reason='Check-in')
        service_total=D(0)
        for j in range(extras):
            s=services[[0,3,4,1,10][(n+j)%5]]; qty=2 if s==services[0] else 1; used=checkin+timedelta(minutes=45+j*60)
            usage=add(ServiceUsage,booking_id=bk.id,service_id=s.id,quantity=qty,unit_price=s.price,created_at=used)
            add(ServiceOrder,booking_id=bk.id,room_number=rs[0].number,service_id=s.id,service_name=s.name,quantity=qty,unit_price=s.price,status='completed',requested_by=actor.id,confirmed_by=actor.id,created_at=used-timedelta(minutes=20),completed_at=used,usage_id=usage.id,request_token=f'demo-{n}-{j}')
            service_total+=s.price*qty
        if status=='checked_out' or (status=='checked_in' and end==0):
            invoice_time=checkout-timedelta(minutes=15) if checkout else now-timedelta(minutes=5)
            inv=add(Invoice,booking_id=bk.id,room_amount=total,services_amount=service_total,discount_amount=D(0),total_amount=total+service_total,created_at=invoice_time)
            add(InvoiceCustomerSnapshot,invoice_id=inv.id,full_name=c.full_name,phone=c.phone,email=c.email,document_no='')
            if service_total and checkout: add(Payment,invoice_id=inv.id,amount=service_total,method='bank_transfer',reference=f'DEMO-EXTRA-{n:04d}',recorded_by=actor.id,created_at=checkout-timedelta(minutes=5))
        if users[ci]:
            msg={'checked_out':'Đã hoàn tất kỳ lưu trú','checked_in':'Đã nhận phòng','confirmed':'Đặt phòng đã xác nhận','pending':'Đơn đang chờ thanh toán','cancelled':'Đặt phòng đã hủy','no_show':'Khách không đến'}[status]
            eventtime=checkout or checkin or (receipt_time if paid else created)
            if status in ('cancelled','no_show'): eventtime=min(now,stamp(a,16))
            notif=add(Notification,event_key=f'demo:{code}',audience='customer',user_id=users[ci].id,title=msg,body=f'{code} · Phòng {", ".join(r.number for r in rs)} · {a:%d/%m/%Y} – {b:%d/%m/%Y}. '+('Đã ghi nhận đủ tiền phòng (demo).' if paid else 'Chưa thu tiền.'),code=code,created_at=eventtime)
            if status=='checked_out': add(NotificationRead,notification_id=notif.id,user_id=users[ci].id)
        add(AuditLog,actor_id=actor.id,action='demo.booking.seed',details=f'{code}: {status}',created_at=created)
        return bk
    # Past completed stays across 30 days; independent non-overlapping intervals.
    for i in range(45):
        start=-31+(i*7%25); end=start+1+i%4
        ri=i%24
        while any(day(start)<y and x<day(end) for x,y in reserved[rooms[ri].id]): ri=(ri+1)%24
        booking(0 if i in (4,20,37) else 1+i%23,ri,start,end,'checked_out',online=i%3!=0,extras=i%4)
    # Current occupancy, including the showcase customer and a group.
    active=[]
    for i,ri in enumerate([0,1,2,3,4,5,6,18,20]): active.append(booking(0 if i==0 else i,ri,-2 if i%2==0 else -1,0 if i==8 else 2+i%3,'checked_in',online=i%2==0,extras=1+i%3))
    # Arrivals today and upcoming; one multi-room booking.
    for i in range(8): booking(0 if i==3 else 9+i,10+i,0 if i<3 else 2+i%4,2 if i<3 else 4+i%4,'confirmed',online=(i%2==0 or i==3),second=19 if i==5 else None)
    booking(0,20,3,5,'cancelled',online=True)
    booking(18,21,-4,-2,'no_show',online=False)
    booking(7,22,1,3,'pending',online=True); booking(20,23,1,4,'pending',online=False)
    # Pending and confirmed service requests do not become charges until completed.
    for i,bk in enumerate(active[:5]):
        s=services[4 if i%2==0 else 6]; sd=db.get(ServiceDetails,s.id)
        start_at=stamp(day(1),10+i,0) if sd.requires_schedule else None
        add(ServiceOrder,booking_id=bk.id,room_number=bk.room.number,service_id=s.id,service_name=s.name,quantity=1,unit_price=s.price,status='confirmed' if i%2 else 'pending',requested_by=desk.id,confirmed_by=desk.id if i%2 else None,scheduled_at=start_at,scheduled_until=start_at+timedelta(minutes=sd.duration_minutes) if start_at else None,created_at=now-timedelta(minutes=20+i),request_token=f'demo-open-{i}')
    for bk,title in [(active[-1],'Khách đến hạn trả phòng'),(bookings[54],'Khách dự kiến đến hôm nay'),(bookings[-2],'Đơn online đang chờ thanh toán')]:
        add(Notification,event_key=f'demo:staff:{bk.code}',audience='staff',title=title,body=f'{bk.code} · Phòng {bk.room.number} · {bk.customer.full_name}',code=bk.code,created_at=now-timedelta(minutes=10))
    db.flush(); db.expire_all()
    for bk in bookings:
        assert booking_net_paid(bk)==(D(0) if bk.status=='pending' else bk.invoice.total_amount if bk.status=='checked_out' else bk.nightly_price*(bk.checkout_date-bk.checkin_date).days), bk.code
        if bk.status in ('confirmed','checked_in','checked_out'): assert room_prepayment_due(db,bk)==0
        if bk.invoice: assert invoice_due(bk.invoice)==(D(0) if bk.status=='checked_out' else bk.invoice.services_amount)
    assert db.scalar(select(func.count()).select_from(Refund))==0
    report=comprehensive_financial_report(db,day(-29),today)
    assert report['net_revenue'] > 0
    from sqlalchemy import text
    if db.bind.dialect.name=='sqlite': assert not db.execute(text('PRAGMA foreign_key_check')).all()
    summary={'rooms':len(rooms),'room_types':len(specs),'customers':len(customers),'services':len(services),'bookings':len(bookings),'completed':45,'in_house':9,'confirmed':8,'cancelled_no_show':2,'pending':2,'invoices':46,'room_photos':photos,'refunds':0}
    add(SystemSetting,key=MARKER,value=json.dumps(summary,ensure_ascii=False))
    db.flush(); print(json.dumps(summary,ensure_ascii=False,indent=2)); return summary


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--project',default='.'); p.add_argument('--database',default=DB_DEFAULT); p.add_argument('--launch',action='store_true'); p.add_argument('--self-test',action='store_true'); args=p.parse_args()
    root=Path(args.project).resolve(); os.chdir(root); sys.path.insert(0,str(root))
    if not (root/'hotel/models/room_presentation.py').is_file(): raise SystemExit('Cần dự án GrandStay V13 có room_presentation.py.')
    import re
    from sqlalchemy import create_engine, inspect, select
    from sqlalchemy.engine import make_url
    if args.self_test:
        os.environ.update(GRANDSTAY_TEST_MODE='1',DATABASE_URL='sqlite:///:memory:')
    else:
        if not re.fullmatch(r'grandstay_demo_[a-z0-9_]{1,35}',args.database): raise SystemExit('Tên database phải bắt đầu grandstay_demo_.')
        from hotel.config import DATABASE_URL
        source=make_url(DATABASE_URL)
        if source.get_backend_name()!='mysql' or not source.database: raise SystemExit('Cần cấu hình MySQL hợp lệ trong dự án.')
        if source.database.casefold()==args.database.casefold(): raise SystemExit('Database demo trùng database trong .env; từ chối thao tác.')
        target=source.set(database=args.database)
        # Use server-level connection only for creating the dedicated schema.
        server=create_engine(source.set(database=None))
        try:
            with server.connect().execution_options(isolation_level='AUTOCOMMIT') as conn:
                conn.exec_driver_sql(f'CREATE DATABASE IF NOT EXISTS `{args.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
        finally: server.dispose()
        import hotel.config as cfg
        cfg.DATABASE_URL=target.render_as_string(hide_password=False)
        os.environ['MYSQL_DATABASE']=args.database
        os.environ['DATABASE_URL']=cfg.DATABASE_URL
        # Do not contact real external systems in demo, including during launch.
        for k in ('EMAIL_SMTP_HOST','EMAIL_SMTP_USER','EMAIL_SMTP_PASSWORD','EMAIL_FROM','VNPAY_TMN_CODE','VNPAY_HASH_SECRET','GEMINI_API_KEY','OPENAI_API_KEY'): os.environ[k]=''
    from hotel.models.database import engine, SessionLocal, Base
    from hotel.models import entities, chat
    from hotel.models.entities import SystemSetting
    if args.self_test:
        from sqlalchemy import event
        @event.listens_for(engine,'connect')
        def fk(conn, rec): conn.execute('PRAGMA foreign_keys=ON')
    tables=inspect(engine).get_table_names()
    if tables:
        if 'system_settings' not in tables: raise SystemExit('Database demo có bảng sẵn không nhận diện được; không ghi đè.')
        with SessionLocal() as db:
            marker=db.get(SystemSetting,MARKER)
            if not marker: raise SystemExit('Database đã tồn tại nhưng không có dấu demo V13; không ghi đè. Chọn --database khác.')
            print('Database demo đã tồn tại, giữ nguyên:',marker.value)
    else:
        Base.metadata.create_all(engine)
        with SessionLocal.begin() as db: seed(db,root)
        print('PASS: tạo dữ liệu và kiểm tra bất biến tài chính.')
    if args.self_test:
        from hotel.controllers.desktop_controller import DesktopController
        from hotel.models.common import hotel_today
        c=DesktopController(); t=hotel_today()
        catalog=c.public_room_catalog(str(t),str(t+timedelta(days=1)))
        assert len(catalog)==24 and any(r['bookable'] for r in catalog) and any(not r['bookable'] for r in catalog)
        assert len(c.public_types())==3 and len(c.public_services())==12
        assert c.login('demo_khach',PASSWORD)['role']=='customer'
        assert len(c.customer_history())>=6 and len(c.own_invoices())>=3 and c.own_transactions() and c.notifications()
        c.logout(); assert c.login('demo_letan',PASSWORD)['role']=='receptionist'; assert c.frontdesk_overview() and c.notifications()
        c.logout(); assert c.login('demo_admin',PASSWORD)['role']=='admin'; overview=c.admin_overview(); assert overview['rooms']==24 and overview['occupied']==9
        print('PASS: public catalog, customer history/invoices/transactions, notifications, receptionist and admin controllers; all 3 logins.')
    if args.launch and not args.self_test:
        import main as app
        print(f'DEMO database: {args.database}. SMTP/VNPay/AI thật đã tắt cho phiên này.')
        app.main()

if __name__=='__main__': main()
