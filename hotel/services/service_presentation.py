"""Service marketing data, independent of prices, scheduling and usage ledger."""
from io import BytesIO
from PIL import Image, ImageOps
from sqlalchemy import select, delete
from hotel.models.service_presentation import ServicePresentation, ServicePhoto
from hotel.models.entities import HotelService

FIELDS = {'content': 4000, 'location': 250, 'hours': 250, 'conditions': 2000}
MAX_PHOTOS = 6


def clean_photo(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 15 * 1024 * 1024:
        raise ValueError('Ảnh phải có dung lượng từ 1 byte đến 15 MB.')
    try:
        with Image.open(BytesIO(raw)) as src:
            if src.format not in ('JPEG', 'PNG', 'WEBP') or src.width * src.height > 40_000_000:
                raise ValueError('Chỉ nhận JPG, PNG, WEBP tối đa 40 megapixel.')
            im = ImageOps.exif_transpose(src).convert('RGB')
            im.thumbnail((1440, 1080), Image.Resampling.LANCZOS)
            out = BytesIO(); im.save(out, format='JPEG', quality=84, optimize=True)
            return out.getvalue()
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError('Tệp ảnh không hợp lệ hoặc bị hỏng.') from exc


def presentation_map(db, service_ids):
    result = {i: dict(**{k: '' for k in FIELDS}, photo_ids=[]) for i in service_ids}
    if not result: return result
    for row in db.scalars(select(ServicePresentation).where(ServicePresentation.service_id.in_(result))):
        result[row.service_id].update({k: getattr(row,k) for k in FIELDS})
    for sid, pid in db.execute(select(ServicePhoto.service_id, ServicePhoto.id).where(ServicePhoto.service_id.in_(result)).order_by(ServicePhoto.sort_order, ServicePhoto.id)):
        result[sid]['photo_ids'].append(pid)
    return result


def update(db, service, values, photos=None):
    clean = {}
    for key, limit in FIELDS.items():
        if key in values:
            value = str(values[key] or '').strip()
            if len(value)>limit: raise ValueError(f'{key}: tối đa {limit} ký tự.')
            clean[key] = value
    if photos is not None:
        if not isinstance(photos, list) or len(photos)>MAX_PHOTOS:
            raise ValueError('Tối đa 6 ảnh dịch vụ.')
        existing = {row.id: row for row in db.scalars(select(ServicePhoto).where(ServicePhoto.service_id==service.id))}
        used = set(); new = []
        for item in photos:
            if type(item) is int:
                if item not in existing or item in used: raise ValueError('Ảnh không thuộc album dịch vụ hoặc bị lặp.')
                used.add(item); new.append(existing[item])
            else:
                new.append(ServicePhoto(service_id=service.id,data=clean_photo(item)))
        for pid, row in existing.items():
            if pid not in used: db.delete(row)
        for idx,row in enumerate(new):
            row.sort_order=idx; db.add(row)
    p = db.get(ServicePresentation, service.id)
    if p is None:
        p = ServicePresentation(service_id=service.id); db.add(p)
    for key,val in clean.items(): setattr(p,key,val)


def photo(db, service_id, photo_id, *, public=True):
    query = select(ServicePhoto.data).join(HotelService,HotelService.id==ServicePhoto.service_id).where(ServicePhoto.id==int(photo_id),ServicePhoto.service_id==int(service_id))
    if public: query=query.where(HotelService.active.is_(True))
    data = db.scalar(query)
    if data is None: raise ValueError('Ảnh dịch vụ không tồn tại hoặc đã ngừng cung cấp.')
    return data
