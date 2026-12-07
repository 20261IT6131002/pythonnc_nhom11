"""Opt-in actual MySQL, isolated temporary database. No SMTP calls."""
from test_n3_mysql import mysql_factory
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import select, func
from hotel.controllers.desktop_controller import DesktopController
from hotel.services.notifications import enqueue, deliver_one
from hotel.models.entities import EmailQueue, Notification, Booking
from threading import Barrier, Lock
from datetime import timedelta


def test_mysql_queue_concurrent_claim(mysql_factory):
    factory,day=mysql_factory
    DesktopController(factory) # install transaction hooks
    with factory() as db:
        b=db.get(Booking,1); b.checkout_date+=timedelta(days=1);db.commit()
        assert db.scalar(select(func.count(Notification.id)))>=1
        enqueue(db,'test@example.com','MySQL isolated test','No actual email',b'demo','demo.pdf')
    barrier=Barrier(2);sent=[];lock=Lock()
    def transport(*args):
        with lock:sent.append(args)
    def worker(_):
        barrier.wait(timeout=10);return deliver_one(factory,transport=transport)
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(worker,range(2)))
    with factory() as db:
        row=db.scalar(select(EmailQueue).where(EmailQueue.subject=='MySQL isolated test'))
        assert row.status=='sent' and row.attempts==1
    assert len(sent)==1
