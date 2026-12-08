"""Store the selected room for new requests on existing databases."""
from sqlalchemy import inspect


def migrate_service_columns(engine):
    with engine.begin() as conn:
        inspector = inspect(conn)
        if not inspector.has_table('service_orders'):
            return
        columns = {column['name'] for column in inspector.get_columns('service_orders')}
        if 'room_number' not in columns:
            conn.exec_driver_sql('ALTER TABLE service_orders ADD COLUMN room_number VARCHAR(30) NULL')
