"""Khởi động ứng dụng Tkinter GrandStay."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox


def main() -> None:
    try:
        from hotel.models.database import Base, engine, SessionLocal
        from hotel.models import entities  # noqa: F401
        from hotel.services.n1_core import bootstrap_n1
        from hotel.services.email_schema import migrate_email_columns
        from hotel.services.room_schema import migrate_room_columns
        from hotel.services.service_schema import migrate_service_columns
        from hotel.services.service_categories import backfill_service_categories
        from hotel.controllers.desktop_controller import DesktopController
        from hotel.views.desktop import GrandStayApp

        with engine.connect() as conn:
            conn.exec_driver_sql('SELECT 1')
        migrate_email_columns(engine)
        migrate_room_columns(engine)
        migrate_service_columns(engine)
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            bootstrap_n1(db)
        with SessionLocal.begin() as db:
            backfill_service_categories(db)
    except Exception as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror('Không kết nối được MySQL',
            'Kiểm tra .env, dịch vụ MySQL và quyền tài khoản.\n\n' + str(exc), parent=root)
        root.destroy()
        raise SystemExit(1) from exc

    import threading
    from hotel.services.notifications import run_worker
    controller = DesktopController()
    stop = threading.Event()
    worker = threading.Thread(target=run_worker, args=(SessionLocal, stop), daemon=True)
    app = GrandStayApp(controller)
    worker.start()
    try:
        app.mainloop()
    finally:
        stop.set()


if __name__ == '__main__':
    main()
