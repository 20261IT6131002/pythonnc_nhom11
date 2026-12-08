"""Category management and upgrade of the original text labels."""
from unicodedata import normalize

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from hotel.models.entities import HotelService, ServiceCategory, ServiceCategoryAssignment, ServiceDetails
from hotel.services.business import log_event
from hotel.services.catalog import checked_name, positive_int


DEFAULT_CATEGORY = 'Tiện ích'
LEGACY_SEED_CATEGORIES = {'Ăn uống': 'Ăn uống', 'Giặt là': 'Giặt là', 'Đưa đón': 'Đưa đón'}


def legacy_category(service_name, label=None):
    return (label or '').strip() or LEGACY_SEED_CATEGORIES.get(service_name, DEFAULT_CATEGORY)


def _name(value):
    return checked_name(normalize('NFC', ' '.join(str(value or '').split())), 1, 80)


def _find_by_name(db, name, *, except_id=None):
    query = select(ServiceCategory)
    if except_id is not None:
        query = query.where(ServiceCategory.id != except_id)
    # Honor MySQL's collation as well as Unicode case differences in SQLite.
    match = db.scalar(query.where(ServiceCategory.name == name))
    if match is not None:
        return match
    folded_name = name.casefold()
    return next((row for row in db.scalars(query) if row.name.casefold() == folded_name), None)


def _get_or_create(db, value):
    name = _name(value)
    row = _find_by_name(db, name)
    if row is not None:
        return row
    try:
        with db.begin_nested():
            row = ServiceCategory(name=name)
            db.add(row)
            db.flush()
    except IntegrityError:
        # Another session may have created this category first.
        row = db.scalar(select(ServiceCategory).where(ServiceCategory.name == name).with_for_update())
        if row is None:
            raise
    return row


def save_category(db, actor_id, name, category_id=None):
    name = _name(name)
    row = None
    if category_id is not None:
        row = db.get(ServiceCategory, int(category_id), with_for_update=True)
        if row is None:
            raise ValueError('Loại dịch vụ không tồn tại.')
    if _find_by_name(db, name, except_id=row.id if row else None) is not None:
        raise ValueError('Tên loại dịch vụ đã tồn tại.')
    action = 'service.category.rename' if row is not None else 'service.category.create'
    detail = f'{row.name} → {name}' if row is not None else name
    if row is None:
        row = ServiceCategory()
        db.add(row)
    row.name = name
    try:
        db.flush()
    except IntegrityError as exc:
        raise ValueError('Tên loại dịch vụ đã tồn tại.') from exc
    log_event(db, actor_id, action, detail)
    db.commit()
    return row.id


def assign_category(db, service, *, category_id=None, category_name=None):
    assignment = db.get(ServiceCategoryAssignment, service.id)
    if category_id is not None:
        category_id = positive_int(category_id, 1, 2147483647)
        category = db.get(ServiceCategory, category_id)
        if category is None:
            raise ValueError('Loại dịch vụ không tồn tại.')
    else:
        if category_name is None:
            if assignment is not None:
                return
            details = db.get(ServiceDetails, service.id)
            category_name = legacy_category(service.name, details.category if details else None)
        category = _get_or_create(db, category_name)
    if assignment is None:
        db.add(ServiceCategoryAssignment(service_id=service.id, category_id=category.id))
    else:
        assignment.category_id = category.id


def backfill_service_categories(db):
    """Assign existing catalog items without rewriting services or order history."""
    unassigned = db.execute(
        select(HotelService, ServiceDetails.category)
        .outerjoin(ServiceDetails, ServiceDetails.service_id == HotelService.id)
        .outerjoin(ServiceCategoryAssignment, ServiceCategoryAssignment.service_id == HotelService.id)
        .where(ServiceCategoryAssignment.service_id.is_(None))
        .order_by(HotelService.id).with_for_update()
    ).all()
    for service, label in unassigned:
        assign_category(db, service, category_name=legacy_category(service.name, label))
