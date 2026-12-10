"""Import the sanitized GrandStay V24 snapshot into an empty local MySQL database."""
from __future__ import annotations
import argparse, getpass, hashlib, json, os, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

def load_bundle():
    manifest = json.loads((HERE / 'manifest.json').read_text(encoding='utf-8'))
    raw = (HERE / 'grandstay_demo_v24.sql').read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(raw).hexdigest() != manifest['sha256']:
        raise ValueError('Checksum mismatch: SQL differs from the approved demo snapshot.')
    sql = [line for line in raw.decode('utf-8').splitlines() if line and not line.startswith('--')]
    allowed = ('SET NAMES ', 'SET time_zone ', 'SET SESSION sql_mode ', 'SET FOREIGN_KEY_CHECKS=', 'CREATE TABLE `', 'INSERT INTO `')
    if any(not line.startswith(allowed) or not line.endswith(';') for line in sql):
        raise ValueError('Unexpected SQL statement.')
    return manifest, sql

def ident(name):
    if not re.fullmatch(r'[A-Za-z0-9_]{1,64}', name):
        raise ValueError('Invalid database/table identifier.')
    return '`' + name + '`'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='Read-only connection and target check')
    mode.add_argument('--apply', action='store_true', help='Import only into a new/empty database')
    mode.add_argument('--verify-bundle', action='store_true', help='Offline snapshot checksum check')
    parser.add_argument('--database', default='grandstay_demo_v24')
    parser.add_argument('--host', default='127.0.0.1', choices=['127.0.0.1','localhost','::1'])
    parser.add_argument('--port', type=int, default=3306)
    parser.add_argument('--user', default='root')
    args=parser.parse_args()
    manifest, statements=load_bundle()
    print(f"BUNDLE OK: {len(manifest['tables'])} tables; {sum(manifest['tables'].values())} rows.")
    if args.verify_bundle: return 0
    db=ident(args.database)
    # Explicitly protect the original application database and system schemas.
    if not args.database.lower().startswith('grandstay_demo_'):
        raise ValueError('Use a separate database named grandstay_demo_*. The original database is protected.')
    if not 1 <= args.port <= 65535: raise ValueError('Invalid port.')
    import pymysql
    password=getpass.getpass(f'MySQL password for {args.user}: ')
    con=pymysql.connect(host=args.host,port=args.port,user=args.user,password=password,charset='utf8mb4',autocommit=False,connect_timeout=8,read_timeout=60,write_timeout=60)
    del password
    try:
        with con.cursor() as c:
            c.execute('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s',(args.database,))
            exists=c.fetchone() is not None
            if exists:
                c.execute('USE '+db)
                c.execute('SHOW FULL TABLES')
                if c.fetchall():
                    print('STOP: target already contains tables or views. No changes made. Choose another demo database.')
                    return 2
            print(f'TARGET OK: {args.database} ({"empty" if exists else "not yet created"}).')
            if args.check: return 0
            if input(f'Type IMPORT {args.database} to continue: ').strip()!=f'IMPORT {args.database}':
                print('Cancelled. No changes made.'); return 2
            if not exists:
                # No IF NOT EXISTS: a concurrent creator must cause failure, not reuse.
                c.execute('CREATE DATABASE '+db+' CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            c.execute('USE '+db)
            c.execute('SHOW FULL TABLES')
            if c.fetchall(): raise RuntimeError('Target no longer empty; import stopped.')
            for statement in statements: c.execute(statement)
            # Counts plus explicit FK checks: MySQL does not retroactively validate FKs when checks are re-enabled.
            for table, count in manifest['tables'].items():
                c.execute('SELECT COUNT(*) FROM '+ident(table))
                actual=c.fetchone()[0]
                if actual != count: raise RuntimeError(f'Row count mismatch: {table}: {actual} != {count}')
            for table, refs in manifest['foreign_keys'].items():
                for column,parent,pcolumn in refs:
                    k,pk=ident(column),ident(pcolumn)
                    c.execute(f'SELECT COUNT(*) FROM {ident(table)} c LEFT JOIN {ident(parent)} p ON c.{k}=p.{pk} WHERE c.{k} IS NOT NULL AND p.{pk} IS NULL')
                    if c.fetchone()[0]: raise RuntimeError(f'Broken foreign key: {table}.{column}')
            con.commit()
            print('SUCCESS: demo imported and counts/FKs verified.')
            print('Set MYSQL_DATABASE='+args.database+' in your local .env after ensuring the app MySQL user has privileges on the new schema.')
            return 0
    except Exception:
        con.rollback()
        print('Import stopped. MySQL DDL can persist even after rollback; any partial tables remain only in the separate demo database. Do not rerun on that target; choose a new demo name.',file=sys.stderr)
        raise
    finally: con.close()

if __name__=='__main__':
    try: sys.exit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print(f'ERROR: {type(exc).__name__}: {exc}',file=sys.stderr); sys.exit(1)
