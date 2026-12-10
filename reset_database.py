"""Reset only the GrandStay MySQL database configured by this project."""
from __future__ import annotations
import argparse
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', default='.')
    parser.add_argument('--apply', action='store_true', help='Actually delete data after typed confirmation')
    parser.add_argument('--seed-demo', action='store_true', help='Populate demo data in the same transaction')
    args = parser.parse_args()
    root = Path(args.project).resolve()
    if not (root / '.env').is_file() or not (root / 'hotel/models/entities.py').is_file():
        raise SystemExit('Run from the GrandStay project containing .env and hotel/.')
    os.chdir(root)
    sys.path.insert(0, str(root))
    from sqlalchemy import inspect, text
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import Session
    from hotel.config import DATABASE_URL
    url = make_url(DATABASE_URL)
    if url.get_backend_name() != 'mysql' or not url.database:
        raise SystemExit('Only a configured MySQL database is supported.')
    if url.host not in ('localhost', '127.0.0.1', '::1'):
        raise SystemExit('Refusing non-local MySQL host; this reset tool is for local development only.')
    if url.database.lower() in ('mysql', 'sys', 'performance_schema', 'information_schema'):
        raise SystemExit('Refusing a MySQL system schema.')
    from hotel.models.database import Base, engine
    from hotel.models import entities, chat  # register model tables
    if args.seed_demo:
        from seed_demo import seed
    with engine.connect() as conn:
        actual = conn.exec_driver_sql('SELECT DATABASE()').scalar_one()
        if actual != url.database:
            raise SystemExit('Connected schema does not match configuration.')
        names = sorted(inspect(conn).get_table_names())
        known = {table.name for table in Base.metadata.tables.values()}
        unknown = set(names) - known
        if not names or unknown or not {'users', 'bookings', 'rooms'} <= set(names):
            raise SystemExit('Unexpected schema or tables; no changes made. Unknown: ' + ', '.join(sorted(unknown)))
        if args.seed_demo and known - set(names):
            raise SystemExit('Missing model tables; start V13 once to initialize schema, then retry. Missing: ' + ', '.join(sorted(known-set(names))))
        tables = conn.execute(text('SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=:db AND TABLE_TYPE=\'BASE TABLE\''), {'db': actual}).all()
        if set(n for n, _ in tables) != set(names) or any(str(e).lower() != 'innodb' for _, e in tables):
            raise SystemExit('All tables must be InnoDB to allow rollback; no changes made.')
        triggers = conn.execute(text('SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=:db'), {'db': actual}).all()
        if triggers:
            raise SystemExit('Unexpected database triggers; no changes made.')
        quote = conn.dialect.identifier_preparer.quote
        print(f'Database: {actual} | Host: {url.host}:{url.port or 3306}')
        print('Tables to clear:')
        total = 0
        for n in names:
            count = conn.exec_driver_sql(f'SELECT COUNT(*) FROM {quote(n)}').scalar_one()
            total += count
            print(f'  {n}: {count}')
        print(f'Total rows: {total}; tables: {len(names)}. Mode: '+('DELETE + DEMO' if args.seed_demo else 'DELETE ONLY'))
        conn.rollback()
        if not args.apply:
            print('CHECK ONLY: no data changed. Add --apply to execute.')
            return
        expected = 'DELETE ' + actual
        print('Stop GrandStay and any other process using this database. Back up before proceeding.')
        if input(f'Type exactly {expected} to confirm: ') != expected:
            print('Cancelled. No changes made.')
            return
        try:
            with conn.begin():
                conn.exec_driver_sql('SET SESSION FOREIGN_KEY_CHECKS=0')
                for n in names:
                    conn.exec_driver_sql(f'DELETE FROM {quote(n)}')
                conn.exec_driver_sql('SET SESSION FOREIGN_KEY_CHECKS=1')
                for n in names:
                    if conn.exec_driver_sql(f'SELECT COUNT(*) FROM {quote(n)}').scalar_one() != 0:
                        raise RuntimeError(f'Table not empty: {n}')
                if args.seed_demo:
                    with Session(bind=conn, autoflush=False, expire_on_commit=False) as db:
                        seed(db, root)
                        db.flush()
            print('SUCCESS: old data deleted; '+('demo data inserted.' if args.seed_demo else 'all application tables empty.'))
        finally:
            # The connection setting is not transactional; restore it even after errors.
            conn.exec_driver_sql('SET SESSION FOREIGN_KEY_CHECKS=1')
            conn.rollback()
    engine.dispose()

if __name__ == '__main__':
    main()
