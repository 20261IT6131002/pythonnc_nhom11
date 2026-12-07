"""Vietnamese intent routing for read-only admin reports."""
import re
import unicodedata
from datetime import date, timedelta
from calendar import monthrange
from hotel.models.common import hotel_today


def plain(message):
    return ''.join(c for c in unicodedata.normalize('NFD', str(message).lower()) if unicodedata.category(c) != 'Mn').replace('đ','d')


def admin_report_plan(message, today=None, previous=None):
    today=today or hotel_today(); q=plain(message).strip(); args={}; previous=previous or {}
    def reply(s):return {'action':'reply','args':{},'reply':s}
    if re.search(r'\bBK-[A-Za-z0-9]{5,20}\b',str(message),re.I):return None
    if re.search(r'\b(?:huy|xoa|sua|doi|tao|ghi nhan|xac nhan)\s+(?:don|hoa don|giao dich|dat phong|thanh toan|bao cao)\b',q) and not any(w in q for w in ('ty le huy','so don huy','bao nhieu don huy','don bi huy')): return None
    if re.search(r'\b(?:toi muon|giup toi|hay|can)\s+(?:dat|thue|chot)\s+phong\b',q):return None
    if any(w in q for w in ('ty le lap day','ty le phong','cong suat phong','phong dang co khach','phong dang o','phong dang luu tru','bao nhieu phong co khach','bao nhieu phong dang co khach')):action='occupancy'
    elif 'dich vu' in q and any(w in q for w in ('cao nhat','nhieu nhat','pho bien','top','doanh thu','gia tri phat sinh')):
        action='top_services_quantity' if any(w in q for w in ('su dung','luot','pho bien','so luong')) and not any(w in q for w in ('gia tri','doanh thu','tien')) else 'top_services'
    elif any(w in q for w in ('phong duoc thue nhieu','phong duoc dat nhieu','phong nao duoc thue nhieu','phong nao duoc dat nhieu','phong pho bien','top phong')):action='popular_rooms'
    elif any(w in q for w in ('don cho xac nhan','dat phong cho xac nhan','don cho xu ly','don dang cho','don nao cho')):action='pending_bookings'
    elif any(w in q for w in ('nhan phong','check-in','check in','khach den','khach du kien den')) and not any(w in q for w in ('gio','chinh sach')):action='arrivals'
    elif any(w in q for w in ('tra phong','check-out','check out','khach du kien tra')) and not any(w in q for w in ('gio','chinh sach')):action='departures'
    elif any(w in q for w in ('phuong thuc thanh toan','hinh thuc thanh toan')) and any(w in q for w in ('thong ke','co cau','thuc thu','bao nhieu','theo')):action='payment_mix'
    elif any(w in q for w in ('doanh thu','tien thu','thuc thu','dong tien','tong thu','thu duoc','tien coc','dat coc','hoan tien','cong no','gia tri hoa don','tong gia tri hoa don')) and not re.search(r'\bBK-[A-Za-z0-9]+\b',str(message),re.I):
        action='revenue_compare' if 'so sanh' in q else 'revenue_trend' if any(w in q for w in ('xu huong','tung thang','hang thang','theo thang')) or re.search(r'\b\d+\s*thang\s*(gan day|qua)',q) else 'revenue'
        if action=='revenue':
            if 'hoa don' in q:args['metric']='invoice'
            if 'cong no' in q:args['metric']='due'
            elif 'hoan tien' in q and not any(w in q for w in ('doanh thu','thuc thu','tong thu')):args['metric']='refund'
            elif any(w in q for w in ('tien coc','dat coc')) and not any(w in q for w in ('doanh thu','thuc thu','tong thu')):args['metric']='deposit'
    elif any(w in q for w in ('ty le huy','bao nhieu don huy','so don huy','don bi huy','ty le don huy')):action='cancellation_rate'
    elif any(w in q for w in ('bao nhieu don','so don dat','tong don dat','thong ke dat phong','so luot dat phong')):action='booking_count'
    elif any(w in q for w in ('bao nhieu loai phong','may loai phong','so loai phong','phong theo loai')):action='room_types_count'
    elif (re.search(r'\bcon\s+(?:bao nhieu|may)\s+phong\b',q) or any(w in q for w in ('phong trong','con phong','phong con trong','phong nao con trong','phong co the dat','phong kha dung'))) and any(w in q for w in ('bao nhieu','may phong','con phong','phong trong','phong nao con trong','phong kha dung')):action='room_available'
    elif re.search(r'(?:bao nhieu|may|tong so|so luong|tat ca)\s+(?:can\s+)?phong\b',q) or 'tong so phong' in q:action='room_count'
    elif previous.get('action') and re.fullmatch(r'(?:con\s+|the\s+|vay\s+)?(?:hom nay|hom qua|ngay mai|thang nay|thang truoc|tuan nay|tuan truoc|nam nay|nam truoc|thang\s+\d{1,2}(?:\s+nam\s+\d{4})?)(?:\s+(?:thi sao|the nao|thi the nao|nhe))?[?!. ]*',q):
        action=previous['action'];args={k:v for k,v in previous.get('args',{}).items() if k in ('metric',)}
    elif previous.get('action') and re.fullmatch(r'(?:cho (?:toi|minh) |hay |ve |hien |xem |hien thi )*(?:bieu do|do thi)(?:\s+(?:di|nhe|voi))?[?!. ]*',q):return previous
    elif q in ('xin chao','chao','hello','hi','chao ban'):return reply('Xin chào! Bạn muốn xem tình hình phòng, đặt phòng hay doanh thu hôm nay?')
    elif q in ('cam on','cam on ban','thank you','thanks'):return reply('Rất vui được hỗ trợ bạn!')
    else:return None
    if action=='revenue_trend':
        m=re.search(r'\b(\d+)\s*thang\b',q)
        if m:args['months']=m[1]
        return {'action':action,'args':args}
    dates=[]
    # Prefer explicit full date spans, then day/month notation, preserving order.
    pattern=r'(?<!\d)(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}(?:/\d{4})?|(?:ngay\s+)?\d{1,2}\s+thang\s+\d{1,2}(?:\s+nam\s+\d{4})?)(?!\d)'
    try:
        short_span=re.search(r'\b(?:tu\s+)?(?:ngay\s+)?(\d{1,2})\s*(?:den|toi|-)\s*(?:ngay\s+)?(\d{1,2})\s*(?:/|thang\s+)(\d{1,2})(?:\s*(?:/|nam\s+)(\d{4}))?\b',q)
        if short_span:
            a,b,m,y=short_span.groups();y=int(y or today.year);dates=[date(y,int(m),int(a)),date(y,int(m),int(b))]
        for m in ([] if short_span else re.finditer(pattern,q)):
            s=m[0]
            if '-' in s:d=date.fromisoformat(s)
            elif '/' in s:
                p=list(map(int,s.split('/')));d=date(p[2] if len(p)==3 else today.year,p[1],p[0])
            else:
                p=list(map(int,re.findall(r'\d+',s)));d=date(p[2] if len(p)==3 else today.year,p[1],p[0])
            dates.append(d)
        month=re.search(r'\bthang\s+(\d{1,2})(?:\s+nam\s+(\d{4}))?\b',q)
        if dates:start,end=dates[0],dates[-1]
        elif month:
            m=int(month[1]);y=int(month[2] or today.year);start=date(y,m,1);end=date(y,m,monthrange(y,m)[1]);end=min(end,today) if start<=today<=end else end
        elif 'thang nay' in q:start,end=today.replace(day=1),today
        elif 'thang truoc' in q:
            end=today.replace(day=1)-timedelta(days=1);start=end.replace(day=1)
        elif 'tuan nay' in q:start,end=today-timedelta(days=today.weekday()),today
        elif 'tuan truoc' in q:
            end=today-timedelta(days=today.weekday()+1);start=end-timedelta(days=6)
        elif 'nam nay' in q:start,end=today.replace(month=1,day=1),today
        elif 'nam truoc' in q:start,end=date(today.year-1,1,1),date(today.year-1,12,31)
        elif any(w in q for w in ('hom nay','hom qua','ngay mai','ngay kia')):
            start=end=today+timedelta(days=-1 if 'hom qua' in q else 2 if 'ngay kia' in q else 1 if 'ngay mai' in q else 0)
        elif action in ('occupancy','room_count','room_available','room_types_count','arrivals','departures','pending_bookings'):start=end=today
        else:
            m=re.search(r'\b(\d+)\s*ngay\s*(?:gan day|qua|tro lai day)',q);days=int(m[1]) if m else 30
            if not 1<=days<=366:return reply('Bạn chọn khoảng từ 1 đến 366 ngày nhé.')
            start,end=today-timedelta(days=days-1),today
        if start>end or (end-start).days>366:return reply('Khoảng ngày thống kê chưa hợp lệ. Bạn kiểm tra lại giúp tôi nhé.')
    except ValueError:return reply('Ngày thống kê chưa hợp lệ. Bạn kiểm tra lại giúp tôi nhé.')
    if action=='occupancy' and (start!=today or end!=today):return reply('Tỷ lệ phòng đang có khách phản ánh tình trạng hiện tại. Bạn có thể xem lịch phòng để tra cứu ngày khác.')
    if action=='room_count' and (start!=today or end!=today):return reply('Tôi có thể cho bạn biết tổng số phòng hiện tại hoặc số phòng còn đặt được vào một ngày cụ thể. Bạn muốn xem thông tin nào?')
    if action=='occupancy' and 'ty le phong trong' in q:args['metric']='vacant'
    if action=='revenue_compare' and ('thang nay' in q or 'thang truoc' in q) and not dates:args['compare']='month'
    args.update(date_from=str(start),date_to=str(end))
    return {'action':action,'args':args}
