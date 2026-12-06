"""Additive schema updates for N2 room catalog fields on existing databases."""
from sqlalchemy import inspect


def migrate_room_columns(engine):
    with engine.begin() as conn:
        inspector = inspect(conn)
        if 'room_types' not in inspector.get_table_names():
            return
        columns = {column['name'] for column in inspector.get_columns('room_types')}
        if 'area_sqm' not in columns:
            conn.exec_driver_sql(
                'ALTER TABLE room_types ADD COLUMN area_sqm NUMERIC(7, 2) NOT NULL DEFAULT 0.00')
