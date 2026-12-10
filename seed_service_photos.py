"""GrandStay V14: import illustrative stock photos into empty demo service albums only."""
import argparse
from pathlib import Path
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import select, inspect
from hotel.models.database import engine, SessionLocal
from hotel.models.entities import HotelService, ServicePhoto
from hotel.services.service_presentation import clean_photo

# Exact names from seed_demo.py and enrich_demo_services.py V14.
PHOTOS = {
    'Bữa sáng buffet': ('buffet', (13871284, 4916557)),
    'Set ăn tối tại phòng': ('dinner', (31235409, 6466289)),
    'Trà chiều GrandStay': ('tea', (20810840, 27294735)),
    'Nước ép trái cây': ('juice', (5946599, 5668181)),
    'Gói minibar tuyển chọn': ('minibar', (40756967, 14917463)),
    'Giặt hấp trong ngày': ('laundry', (28576616, 28576619)),
    'Giặt nhanh 2 giờ': ('express-laundry', (5901632, 7705339)),
    'Massage thảo mộc 60 phút': ('massage', (6187290, 10894305)),
    'Liệu trình spa 90 phút': ('spa', (35884499, 6560270)),
    'Xe đưa đón sân bay': ('airport', (36377043, 36377051)),
    'Trang trí phòng dịp đặc biệt': ('decoration', (13871322, 13871318)),
    'Thuê phòng họp nhỏ': ('meeting', (7534213, 7195543)),
}
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'service_demo_photos'
MAX_BYTES = 15 * 1024 * 1024


def get_photo(slug, index, photo_id, offline=False):
    """Use local file first; otherwise fetch public stock photo on user's computer."""
    for suffix in ('.jpg', '.jpeg', '.png', '.webp'):
        p = CACHE / f'{slug}-{index}{suffix}'
        if p.is_file():
            if p.stat().st_size > MAX_BYTES:
                raise ValueError(f'{p.name}: ảnh quá lớn')
            return clean_photo(p.read_bytes())
    if offline:
        raise FileNotFoundError(f'Thiếu ảnh {slug}-{index}.jpg')
    url = f'https://images.pexels.com/photos/{photo_id}/pexels-photo-{photo_id}.jpeg?auto=compress&cs=tinysrgb&w=1200'
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'image/*'})
    with urlopen(req, timeout=25) as response:
        raw = response.read(MAX_BYTES + 1)
    data = clean_photo(raw)
    CACHE.mkdir(exist_ok=True)
    (CACHE / f'{slug}-{index}.jpg').write_bytes(data)
    return data


def plan(db):
    services = db.execute(select(HotelService.id, HotelService.name, HotelService.active).order_by(HotelService.id)).all()
    occupied = set(db.scalars(select(ServicePhoto.service_id).distinct())) if inspect(db.connection()).has_table('service_photos') else set()
    return [(s.id, s.name, 'existing' if s.id in occupied else 'ready' if s.active and s.name in PHOTOS else 'unmatched' if s.name not in PHOTOS else 'inactive') for s in services]


def insert_albums(db, prepared):
    """Recheck under a service row lock, never delete or replace existing records."""
    inserted = []
    for sid, name, photos in prepared:
        service = db.scalar(select(HotelService).where(HotelService.id == sid).with_for_update())
        if service is None or not service.active or service.name != name:
            print(f'SKIP changed: {name}'); continue
        if db.scalar(select(ServicePhoto.id).where(ServicePhoto.service_id == sid).limit(1).with_for_update()) is not None:
            print(f'SKIP existing: {name}'); continue
        for position, data in enumerate(photos):
            db.add(ServicePhoto(service_id=sid, sort_order=position, data=clean_photo(data)))
        inserted.append((name, len(photos)))
    db.flush()
    return inserted


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply', action='store_true', help='Insert photos after explicit confirmation')
    p.add_argument('--offline', action='store_true', help='Use local image files only')
    args = p.parse_args()
    print('Database:', engine.url.render_as_string(hide_password=True))
    if not inspect(engine).has_table('hotel_services'):
        raise SystemExit('Không tìm thấy bảng hotel_services. Kiểm tra .env.')
    with SessionLocal() as db:
        records = plan(db)
    todo = [(sid, name) for sid, name, state in records if state == 'ready']
    for sid, name, state in records:
        print(f'{state:10} {sid}: {name}')
    print(f'{len(todo)} dịch vụ đủ điều kiện; tối đa {2*len(todo)} ảnh minh họa.')
    if not args.apply:
        print('CHECK ONLY: chưa tải ảnh hoặc thay đổi database.'); return 0
    if not todo:
        print('Không có dịch vụ demo cần thêm ảnh.'); return 0
    token = 'ADD ' + str(engine.url.database)
    if input(f'Nhập chính xác {token} để thêm ảnh: ').strip() != token:
        print('Đã hủy. Không thay đổi database.'); return 1
    def fetch_album(item):
        sid, name = item
        slug, ids = PHOTOS[name]
        photos = []
        for i, pid in enumerate(ids, 1):
            try:
                data = get_photo(slug, i, pid, args.offline)
                if data not in photos: photos.append(data)
                print(f'OK: {name} / ảnh {i}', flush=True)
            except Exception as exc:
                print(f'FAILED: {name} / ảnh {i}: {exc}', flush=True)
        return sid, name, photos
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(fetch_album, todo))
    prepared = [(sid, name, photos) for sid, name, photos in results if photos]
    if not prepared:
        print('Không tải được ảnh nào. Database chưa thay đổi. Kiểm tra Internet hoặc dùng --offline.'); return 2
    ServicePhoto.__table__.create(engine, checkfirst=True)
    with SessionLocal.begin() as db:
        inserted = insert_albums(db, prepared)
    for name, count in inserted:
        print(f'ADDED: {name}: {count} ảnh')
    print(f'SUCCESS: đã thêm {sum(n for _,n in inserted)} ảnh cho {len(inserted)} dịch vụ.')
    print('Không đổi giá, mô tả, đơn đặt phòng, hóa đơn hoặc album cũ.')
    missing = [name for _,name,photos in results if not photos]
    if missing:
        print('Chưa có ảnh (có thể chạy lại): ' + '; '.join(missing))
    return 2 if missing else 0


if __name__ == '__main__':
    raise SystemExit(main())
