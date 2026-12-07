from sqlalchemy import select, update, or_, and_, func
from hotel.models.entities import Notification, NotificationRead, EmailQueue
from hotel.models.common import hotel_local_time, utc_now

class NotificationsControllerMixin:
    def _notice_scope(self, db):
        user=self._require_user(db)
        if user.must_change_password: raise PermissionError('Bạn cần đổi mật khẩu trước.')
        scope=(Notification.audience=='staff' if user.role in ('admin','receptionist') else and_(Notification.audience=='customer',Notification.user_id==user.id))
        return user,scope

    def notifications(self, unread_only=False):
        with self._session() as db:
            user,scope=self._notice_scope(db)
            query=select(Notification,NotificationRead.user_id).outerjoin(NotificationRead,and_(NotificationRead.notification_id==Notification.id,NotificationRead.user_id==user.id)).where(scope)
            if unread_only:query=query.where(NotificationRead.user_id.is_(None))
            rows=db.execute(query.order_by(Notification.id.desc()).limit(200)).all()
            return [{'id':n.id,'title':n.title,'body':n.body,'code':n.code,'date':hotel_local_time(n.created_at).strftime('%d/%m/%Y %H:%M'),'read':seen is not None} for n,seen in rows]

    def mark_notification(self, notice_id):
        from sqlalchemy.exc import IntegrityError
        with self._session() as db:
            user,scope=self._notice_scope(db)
            if db.scalar(select(Notification.id).where(scope,Notification.id==int(notice_id))) is None:
                raise PermissionError('Thông báo không thuộc tài khoản của bạn.')
            if not db.get(NotificationRead,(int(notice_id),user.id)):
                db.add(NotificationRead(notification_id=int(notice_id),user_id=user.id))
                try:db.commit()
                except IntegrityError:db.rollback()

    def email_queue(self):
        with self._session() as db:
            self._require_staff(db,admin=True)
            rows=db.scalars(select(EmailQueue).order_by(EmailQueue.id.desc()).limit(200)).all()
            return [{'id':r.id,'recipient':r.recipient,'subject':r.subject,'status':r.status,'attempts':r.attempts,'error':r.last_error,'date':hotel_local_time(r.created_at).strftime('%d/%m/%Y %H:%M')} for r in rows]

    def retry_email(self, mail_id):
        with self._session() as db:
            self._require_staff(db,admin=True)
            count=db.execute(update(EmailQueue).where(EmailQueue.id==int(mail_id),EmailQueue.status=='failed').values(status='pending',attempts=0,next_attempt=utc_now(),last_error='',lease_token=None,lease_until=None)).rowcount
            if not count:raise ValueError('Chỉ gửi lại email đã thất bại.')
            db.commit()
