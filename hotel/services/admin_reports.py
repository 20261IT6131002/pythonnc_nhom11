"""Read-only reports; a single query result supplies both reply and chart."""
from datetime import date, timedelta
from calendar import monthrange
from decimal import Decimal
from sqlalchemy import select, func
from hotel.models.entities import Room, RoomType, Booking, BookingRoom, HotelService, ServiceUsage
from hotel.services import business, finance
from hotel.models.common import hotel_today, hotel_date_bounds

REPORTS = {'room_count','occupancy','room_available','room_types_count','revenue','revenue_compare','revenue_trend','popular_rooms','top_services','top_services_quantity','arrivals','departures','pending_bookings','booking_count','cancellation_rate','payment_mix'}


def money(v):
    return f'{v:,.0f}đ'


def chart(title, labels, values, unit='', kind='bar', subtitle=''):
    # JSON safe numbers; retain exact decimal representation in value labels.
    return {'title':title,'labels':list(labels),'values':[float(v) for v in values],
            'display':[money(v) if unit=='đ' else f'{v:,}' for v in values],
            'unit':unit,'kind':kind,'subtitle':subtitle}


def execute_report(db, action, args):
    today=hotel_today()
    start=date.fromisoformat(args.get('date_from') or str(today-timedelta(days=29)))
    end=date.fromisoformat(args.get('date_to') or str(today))
    if start>end or (end-start).days>366:
        raise ValueError('Khoảng thời gian chưa hợp lệ. Bạn chọn lại giúp tôi nhé.')
    period=f'{start:%d/%m/%Y} – {end:%d/%m/%Y}'
    utc_start,utc_end=hotel_date_bounds(start,end)
    if action in {'room_count','occupancy','room_available','room_types_count'}:
        rooms=db.scalars(select(Room).order_by(Room.number)).all()
        active={r.id for r in rooms if r.active}
        occupied=business.occupied_room_ids(db) & active
        total=len(rooms); n=len(active); used=len(occupied); free=n-used
        if action=='room_count':
            reply=f'Khách sạn hiện có {total} phòng, trong đó {n} phòng đang kinh doanh.'
            if total-n: reply+=f' {total-n} phòng đang ngừng kinh doanh.'
            reply+=f' Hiện có {used} phòng đang có khách và {free} phòng chưa có khách.'
            return reply, chart('Tình trạng phòng',['Đang có khách','Chưa có khách','Ngừng kinh doanh'],[used,free,total-n],'phòng','donut')
        if action=='occupancy':
            if start!=today or end!=today: return 'Tỷ lệ này phản ánh tình trạng lưu trú hiện tại. Bạn có thể xem lịch phòng để tra cứu ngày khác.',None
            if not n: return 'Hiện chưa có phòng nào đang kinh doanh nên chưa thể tính tỷ lệ lấp đầy.',None
            summary=(f'Tỷ lệ phòng chưa có khách hiện tại là {free/n*100:.1f}% ({free}/{n} phòng). Một số phòng có thể đã được đặt trước.' if args.get('metric')=='vacant' else f'Tỷ lệ lấp đầy hiện tại là {used/n*100:.1f}% ({used}/{n} phòng đang có khách). {free} phòng chưa có khách.')
            return summary, chart('Tỷ lệ phòng đang có khách',['Đang có khách','Chưa có khách'],[used,free],'phòng','donut',f'{today:%d/%m/%Y}')
        if action=='room_types_count':
            counts={}
            for r in rooms:
                if r.active: counts[r.room_type.name]=counts.get(r.room_type.name,0)+1
            return (f'Có {len(counts)} loại phòng đang kinh doanh, gồm '+', '.join(f'{k}: {v} phòng' for k,v in counts.items())+'.' if counts else 'Hiện chưa có loại phòng nào đang kinh doanh.'), chart('Số phòng theo loại',counts.keys(),counts.values(),'phòng') if counts else None
        # A same-day question asks about the upcoming night, not just empty rooms now.
        if start<today: return 'Bạn muốn kiểm tra phòng còn đặt được từ ngày nào? Tôi chỉ có thể kiểm tra lịch đặt hiện tại và tương lai.',None
        checkout=end if end>start else start+timedelta(days=1)
        blocked={rid for b in db.scalars(select(Booking).where(business.active_booking_clause(), Booking.checkin_date<checkout,Booking.checkout_date>start)).all() for rid in business.assigned_room_ids(b)}
        if start==today: blocked |= occupied
        available=[r.number for r in rooms if r.id in active-blocked]
        reply=f'Từ {start:%d/%m/%Y} đến {checkout:%d/%m/%Y}, còn {len(available)}/{n} phòng kinh doanh có thể đặt.'
        if available: reply+=' Các phòng: '+', '.join(available[:20])+('…' if len(available)>20 else '.')
        return reply,chart('Khả dụng theo lịch',['Có thể đặt','Không thể đặt'],[len(available),n-len(available)],'phòng','donut',f'{start:%d/%m} – {checkout:%d/%m}') if n else None
    if action=='payment_mix':
        report=finance.comprehensive_financial_report(db,start,end)
        rows=list(report['methods'].values()); labels=[r['name'] for r in rows]; values=[r['net'] for r in rows]
        return f'Thực thu theo phương thức thanh toán trong kỳ {period}:\n'+'\n'.join(f'• {k}: {money(v)}' for k,v in zip(labels,values)),chart('Thực thu theo phương thức',labels,values,'đ',subtitle=period)
    if action=='cancellation_rate':
        rows=db.scalars(select(Booking).where(Booking.created_at>=utc_start,Booking.created_at<utc_end)).all()
        total=len(rows); cancelled=sum(b.status=='cancelled' for b in rows)
        if not total:return f'Trong kỳ {period} chưa có đơn được tạo, nên chưa tính được tỷ lệ hủy.',None
        return f'Trong số {total} đơn được tạo trong kỳ {period}, hiện có {cancelled} đơn đã hủy ({cancelled/total*100:.1f}%). Không tính đơn hết hạn hoặc khách không đến là đơn hủy.',chart('Tỷ lệ đơn đã hủy',['Đã hủy','Trạng thái khác'],[cancelled,total-cancelled],'đơn','donut',period)
    if action=='revenue':
        r=finance.comprehensive_financial_report(db,start,end)
        p,d,refund,net=(r[k] for k in ('payments_total','deposits_total','refunds_total','net_revenue'))
        reply=(f'Từ {start:%d/%m/%Y} đến {end:%d/%m/%Y}:\nThực thu thuần là {money(net)}.\n'
               f'• Thu thanh toán: {money(p)}\n• Thu đặt cọc: {money(d)}\n• Hoàn tiền: {money(refund)}\n'
               'Đây là số tiền thực nhận sau khi trừ hoàn tiền, không phải doanh thu kế toán.')
        if args.get('metric')=='invoice':
            reply=f'Tổng giá trị hóa đơn lập trong kỳ {period} là {money(r["total_invoice_amount"])}; đây không phải số tiền đã thu.'
            return reply,chart('Giá trị hóa đơn',['Giá trị hóa đơn','Còn phải thu trên hóa đơn'],[r['total_invoice_amount'],r['total_due']],'đ',subtitle=period)
        if args.get('metric')=='due': return f'Các hóa đơn lập trong kỳ {period} hiện còn phải thu {money(r["total_due"])}.',None
        if args.get('metric')=='refund': return f'Tiền đã hoàn cho khách trong kỳ {period} là {money(refund)}.',None
        if args.get('metric')=='deposit': return f'Tiền đặt cọc đã thu trong kỳ {period} là {money(d)}.',None
        return reply,chart('Dòng tiền trong kỳ',['Thanh toán','Đặt cọc','Hoàn tiền','Thực thu thuần'],[p,d,-refund,net],'đ',subtitle=period)
    if action=='revenue_compare':
        if args.get('compare')=='month':
            prev_end=start.replace(day=1)-timedelta(days=1); prev_start=prev_end.replace(day=1)
            if end.day<monthrange(end.year,end.month)[1]: prev_end=prev_start.replace(day=min(end.day,prev_end.day))
        else:
            prev_end=start-timedelta(days=1);prev_start=prev_end-(end-start)
        curr=finance.comprehensive_financial_report(db,start,end)['net_revenue']; prev=finance.comprehensive_financial_report(db,prev_start,prev_end)['net_revenue']; delta=curr-prev
        change=('không đổi' if delta==0 else f'{"tăng" if delta>0 else "giảm"} {money(abs(delta))}')
        if prev>0 and delta: change+=f' ({abs(delta)/prev*100:.1f}%)'
        return f'Thực thu thuần kỳ {period}: {money(curr)}.\nKỳ {prev_start:%d/%m/%Y} – {prev_end:%d/%m/%Y}: {money(prev)}.\nSo với kỳ trước, thực thu {change}.',chart('So sánh thực thu',[f'{prev_start:%d/%m}–{prev_end:%d/%m}',f'{start:%d/%m}–{end:%d/%m}'],[prev,curr],'đ')
    if action=='revenue_trend':
        months=int(args.get('months') or 6)
        if not 2<=months<=12: raise ValueError('Bạn chọn từ 2 đến 12 tháng để xem xu hướng nhé.')
        labels=[]; values=[]
        for offset in range(months-1,-1,-1):
            y,m=divmod(today.year*12+today.month-1-offset,12);m+=1
            first=date(y,m,1);last=min(today,date(y,m,monthrange(y,m)[1]))
            labels.append(f'{m:02d}/{y}');values.append(finance.comprehensive_financial_report(db,first,last)['net_revenue'])
        return f'Tổng thực thu thuần trong {months} tháng gần đây là {money(sum(values))}. Tháng hiện tại tính đến {today:%d/%m/%Y}.\n'+'\n'.join(f'• {k}: {money(v)}' for k,v in zip(labels,values)),chart('Thực thu theo tháng',labels,values,'đ','line')
    if action in {'top_services','top_services_quantity'}:
        qty=func.sum(ServiceUsage.quantity);amount=func.sum(ServiceUsage.quantity*ServiceUsage.unit_price)
        rows=db.execute(select(HotelService.name,qty,amount).join(ServiceUsage,ServiceUsage.service_id==HotelService.id).where(ServiceUsage.created_at>=utc_start,ServiceUsage.created_at<utc_end).group_by(HotelService.id,HotelService.name).order_by((qty if action.endswith('quantity') else amount).desc(),HotelService.name).limit(10)).all()
        if not rows:return f'Trong kỳ {period}, chưa ghi nhận dịch vụ đã sử dụng.',None
        names=[r[0] for r in rows]; values=[int(r[1]) if action.endswith('quantity') else r[2] for r in rows]; unit='đơn vị' if action.endswith('quantity') else 'đ'
        title='Dịch vụ theo số lượng sử dụng' if unit!='đ' else 'Giá trị dịch vụ phát sinh'
        reply=f'{title} trong kỳ {period}:\n'+'\n'.join(f'• {r[0]}: {r[1]} đơn vị, {money(r[2])}' for r in rows)
        if unit=='đ':reply+='\nĐây là giá trị dịch vụ đã ghi nhận, chưa chắc đã được thanh toán.'
        else:reply+='\nXếp theo tổng số lượng đã ghi nhận; mỗi dịch vụ có thể dùng đơn vị tính khác nhau.'
        return reply,chart(title,names,values,unit,subtitle=period)
    if action=='popular_rooms':
        count=func.count(Booking.id)
        rows=db.execute(select(Room.number,count).join(Booking, (Booking.room_id==Room.id) | Booking.room_assignments.any(BookingRoom.room_id==Room.id)).where(Booking.status.in_(('confirmed','checked_in','checked_out')),Booking.checkin_date>=start,Booking.checkin_date<=end).group_by(Room.id,Room.number).order_by(count.desc(),Room.number).limit(10)).all()
        if not rows:return f'Trong kỳ {period}, chưa có lượt đặt phòng đã xác nhận theo ngày nhận phòng.',None
        return f'Các phòng được đặt nhiều nhất trong kỳ {period} (theo ngày nhận phòng):\n'+'\n'.join(f'• Phòng {r[0]}: {r[1]} lượt' for r in rows),chart('Lượt đặt theo phòng',[f'Phòng {r[0]}' for r in rows],[r[1] for r in rows],'lượt',subtitle=period)
    if action in {'arrivals','departures','pending_bookings','booking_count'}:
        if action=='arrivals': cond=(Booking.checkin_date>=start,Booking.checkin_date<=end,Booking.status=='confirmed'); title='Đơn dự kiến nhận phòng'
        elif action=='departures': cond=(Booking.checkout_date>=start,Booking.checkout_date<=end,Booking.status=='checked_in');title='Đơn dự kiến trả phòng'
        elif action=='pending_bookings': cond=(Booking.status=='pending',business.active_booking_clause());title='Đơn đang chờ xác nhận'
        else: cond=(Booking.created_at>=utc_start,Booking.created_at<utc_end);title='Đơn đặt phòng được tạo'
        rows=db.scalars(select(Booking).where(*cond).order_by(Booking.id.desc())).all()
        label='hiện tại' if action=='pending_bookings' else f'trong kỳ {period}'
        reply=f'{title} {label}: {len(rows)} đơn.'
        if action!='booking_count':
            if rows:reply+='\n'+'\n'.join(f'• {r.code} – phòng {business.assigned_room_numbers(r)}' for r in rows[:10])+ (f'\nVà {len(rows)-10} đơn khác.' if len(rows)>10 else '')
            return reply,None
        statuses={'pending':'Chờ xác nhận','confirmed':'Đã xác nhận','checked_in':'Đang ở','checked_out':'Đã trả','cancelled':'Đã hủy','expired':'Hết hạn','no_show':'Không đến'}; counts={}
        for r in rows:
            key=business.effective_booking_status(r); label=statuses.get(key,key); counts[label]=counts.get(label,0)+1
        return reply+ ('\n'+'\n'.join(f'• {k}: {v}' for k,v in counts.items()) if counts else ''),chart('Đơn đặt phòng theo trạng thái',counts.keys(),counts.values(),'đơn',subtitle=period) if counts else None
    raise ValueError('Tôi chưa hỗ trợ loại thống kê này.')
