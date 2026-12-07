"""Run MySQL integration against newly-created disposable schemas only."""
import os
import sys
import subprocess
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from hotel.config import DATABASE_URL
    from sqlalchemy.engine import make_url
    if make_url(DATABASE_URL).get_backend_name() != 'mysql':
        raise SystemExit('Cần cấu hình kết nối MySQL trước.')
    env = dict(os.environ, GRANDSTAY_N3_MYSQL_TEST_URL=DATABASE_URL)
    return subprocess.call([sys.executable, '-m', 'pytest', '-q',
                            'tests/test_n3_mysql.py', 'tests/test_mysql_notifications_v10.py'],
                           cwd=root, env=env)


if __name__ == '__main__':
    raise SystemExit(main())
