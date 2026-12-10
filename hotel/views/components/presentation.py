"""Presentation-only formatting. Never use display strings for booking or payment inputs."""
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from hotel.models.common import HOTEL_TZ
from hotel.services.admin_intents import plain

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?$")


def display_datetime(value, *, utc=False):
    if value is None or value == '': return ''
    s=str(value)
    if not ISO.fullmatch(s): return s
    try:
        if len(s)==10: return date.fromisoformat(s).strftime('%d/%m/%Y')
        d=datetime.fromisoformat(s.replace('Z','+00:00'))
        if d.tzinfo is not None: d=d.astimezone(HOTEL_TZ)
        elif utc: d=d.replace(tzinfo=timezone.utc).astimezone(HOTEL_TZ)
        return d.strftime('%d/%m/%Y %H:%M')
    except ValueError: return s


def display_cell(key, value, title=''):
    date_keys={'date','checkin','checkout','created_at','updated_at','scheduled_at','scheduled_until','payment_deadline','birth_date','checked_in_at','checked_out_at','paid_at','expires_at'}
    if key in date_keys:
        return display_datetime(value,utc='UTC' in title or key in {'checked_in_at','checked_out_at'})
    return value


def sort_key(value):
    s=str(value or '').strip()
    if not s: return (3,'')
    for fmt in ('%d/%m/%Y %H:%M:%S','%d/%m/%Y %H:%M','%d/%m/%Y','%Y-%m-%d %H:%M:%S','%Y-%m-%d %H:%M','%Y-%m-%d'):
        try: return (0,datetime.strptime(s,fmt))
        except ValueError: pass
    try:
        number=s.replace('₫','').replace('VNĐ','').replace('VND','').replace(' đ','').replace(',','').strip()
        if re.fullmatch(r'[-+]?\d+(?:\.\d+)?',number):return (1,Decimal(number))
    except InvalidOperation: pass
    return (2,plain(s))


def matches(query, values):
    words=plain(query).strip().split()
    hay=' '.join(plain(v) for v in values)
    return all(w in hay for w in words)


def page_slice(rows, page, size):
    size=max(1,int(size)); pages=max(1,(len(rows)+size-1)//size)
    page=max(0,min(int(page),pages-1))
    return rows[page*size:(page+1)*size],page,pages
