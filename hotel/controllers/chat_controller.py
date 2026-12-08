"""N5 chatbot entry points for the existing DesktopController.

MySQL persistence + Gemini intent planner. Every DB operation is controlled by
Python and an authenticated user role; booking creates require confirmation.
"""
from __future__ import annotations

from decimal import Decimal
import json
import logging
import os
import re
from uuid import uuid4
from datetime import date, timedelta

from sqlalchemy import select
from hotel.models.entities import Booking, Customer, HotelService, BookingPromotion, ServiceOrder, Room
from hotel.services import business, pdf_service
from pathlib import Path

from hotel.models.chat import ChatSession, ChatMessage, ChatToolCall
from hotel.models.common import utc_now, hotel_today
from hotel.services import chatbot as legacy_chatbot
from hotel.services.chatbot_engine import execute, wants_to_book, booking_fields, booking_dialogue, mutation_intent, staff_booking_dialogue, _booking_plain
from hotel.services.gemini_client import GeminiError, ROLE_ACTIONS, plan_message
from hotel.services.admin_intents import admin_report_plan
from hotel.services.admin_reports import REPORTS, execute_report
from hotel.services.frontdesk import FRONT_ACTIONS, front_plan, execute_front
from hotel.services.assistant_queries import lookup_plan, run_query


def _as_json(value):
    try:
        return json.loads(value or '{}')
    except (TypeError, ValueError):
        return {}


class ChatControllerMixin:
    # Backward compatibility for existing tests/external screens that call this.
    # The new GUI uses chat_send() for Gemini + persistent role-scoped sessions.
    def ask_chatbot(self, message):
        with self._session() as db:
            return legacy_chatbot.reply(db, message)

    def _chat_identity(self, db):
        if not self.user:
            return 'guest', None
        user = self._require_user(db)
        if user.must_change_password:
            raise PermissionError('Bạn phải đổi mật khẩu tạm trước khi sử dụng chatbot.')
        role = user.role
        if role not in ROLE_ACTIONS:
            raise PermissionError('Vai trò không được hỗ trợ.')
        return role, user.id

    @staticmethod
    def _chat_session(db, public_id, role, user_id):
        session = db.scalar(select(ChatSession).where(ChatSession.public_id == str(public_id)))
        if not session or session.role_context != role or session.user_id != user_id:
            raise PermissionError('Phiên trò chuyện không thuộc tài khoản hiện tại. Hãy tạo chat mới.')
        return session

    @staticmethod
    def _booking_confirmation(token, request):
        return {'token': token, 'label': 'Xác nhận đặt phòng', 'otp_required': False,
                'booking': {k: request.get(k) for k in ('room_number','room_type','checkin',
                    'checkout','guests','nightly_price','total','name','phone','email','notes')}}

    def chat_send(self, message, session_id=None):
        message = str(message).strip()
        if not message or len(message) > 1000:
            raise ValueError('Tin nhắn cần có từ 1 đến 1000 ký tự.')
        with self._session() as db:
            role, user_id = self._chat_identity(db)
            if session_id:
                session = self._chat_session(db, session_id, role, user_id)
            else:
                session = ChatSession(public_id=str(uuid4()), role_context=role, user_id=user_id)
                db.add(session)
                db.flush()
            recent = list(reversed(db.scalars(select(ChatMessage)
                          .where(ChatMessage.session_id == session.id)
                          .order_by(ChatMessage.id.desc()).limit(8)).all()))
            history = [(m.sender, m.content) for m in recent if m.sender == 'user']
            context = _as_json(session.context_json)
            session.updated_at = utc_now()
            public_id = session.public_id
            db.add(ChatMessage(session_id=session.id, sender='user', content=message))
            db.commit()

        # V5: account gate is evaluated BEFORE calling Gemini (including fallback).
        # Pricing / room search remain public. A booking request never calls
        # a date parser or booking tool for unauthenticated guests.
        mutation = mutation_intent(message, role)
        q = _booking_plain(message).strip(' ?!.')
        active_booking = context.get('booking_flow') or context.get('staff_booking_flow')
        active_search = context.get('search_flow')
        draft = active_booking or active_search or context.get('quote') or context.get('search') or {}
        parsed = booking_fields(message, draft, today=hotel_today())
        slot_keys = ('checkin','checkout','guests','nights','room_number','room_numbers','room_count','date_error')
        has_slots = any(parsed.get(k) != draft.get(k) for k in slot_keys)
        selection = bool(re.fullmatch(r'(?:(?:toi |minh |em )?(?:chon|lay|dat)\s+)?(?:phong\s*(?:so\s*)?)?\d{2,5}(?:\s*(?:,|va|;|phong)\s*(?:phong\s*)?\d{2,5})*(?:\s+(?:nhe|a|di|do))?', q))
        choosing = selection and bool(active_booking or active_search or context.get('search') or context.get('quote'))
        booking_intent = wants_to_book(message) or choosing
        guest_booking_gate = role == 'guest' and booking_intent
        booking_action = 'booking_dialogue' if role == 'customer' else 'staff_booking_dialogue'
        stopping = any(x in q for x in ('khong dat nua','huy yeu cau','dung dat phong','thoi khong dat'))
        code_match = re.search(r'\bBK-[A-Za-z0-9]{5,20}\b', message, re.I)
        policy_question = any(x in q for x in ('gio nhan phong','gio tra phong','dia chi khach san','chinh sach'))
        search_intent = any(x in q for x in ('tim phong','phong trong','con phong')) and not wants_to_book(message)
        # A report must have an explicit reporting signal to interrupt a booking.
        # "nhận phòng ngày mai" is a date answer; "khách nhận phòng ngày mai" is a report.
        explicit_report = bool(re.search(r'\b(?:bao nhieu|may phong|tong so|thong ke|bao cao|doanh thu|thuc thu|ty le|cong suat|khach nhan phong|khach tra phong|khach den|khach dang|danh sach|cong viec|cho doi soat|hoa don chua|yeu cau dich vu|bieu do|cao nhat|nhieu nhat|cong no|so don|tong thu)\b', q))
        slot_reply = has_slots or bool(re.search(r'\b(?:ngay|thang|dem|nguoi|khach|phong so|nhan ngay|tra ngay)\b|\d{1,2}/\d{1,2}', q))
        report_plan = admin_report_plan(message, previous=context.get('last_admin_report')) if role == 'admin' else (front_plan(message, previous=context.get('last_front_report')) if role == 'receptionist' else None)
        query_plan = lookup_plan(role, message, context)
        report_selected = False
        if mutation and not (query_plan and query_plan.get('action') == 'assistant_booking' and mutation.get('tool') == 'staff_status' and mutation.get('status') in ('checked_in','checked_out')):
            plan = {'action': 'mutation_prepare', 'args': mutation}
        elif stopping:
            plan = {'action': 'stop_flow', 'args': {}}
        elif query_plan:
            plan = query_plan
        elif role == 'customer' and any(x in q for x in ('dat phong cua toi','lich su dat phong','don cua toi')):
            plan = {'action': 'my_bookings', 'args': {}}
        elif code_match and role != 'guest':
            plan = {'action': 'invoice_lookup' if 'hoa don' in q else ('booking_lookup' if role == 'customer' else 'staff_booking_lookup'), 'args': {'code': code_match[0].upper()}}
        elif guest_booking_gate:
            plan = {'action': 'login_gate', 'args': {}}
        elif role != 'guest' and booking_intent and not policy_question and not explicit_report:
            plan = {'action': booking_action, 'args': {}}
        elif policy_question:
            plan = {'action': 'hotel_info', 'args': {}}
        elif search_intent and 'tim phong' in q:
            plan = {'action': 'search_dialogue', 'args': {}}
        elif active_booking and not explicit_report and (slot_reply or q in ('ok','dong y','chot','tiep tuc')):
            plan = {'action': booking_action, 'args': {}}
        elif (active_search and has_slots and not explicit_report) or (search_intent and (has_slots or not report_plan or 'tim phong' in q)):
            plan = {'action': 'search_dialogue', 'args': {}}
        elif report_plan:
            plan = report_plan
            report_selected = True
        elif any(x in q for x in ('loai phong','gia phong','hang phong')):
            plan = {'action': 'room_prices', 'args': {}}
        elif role in ('guest','customer') and any(x in q for x in ('dich vu','tien ich')):
            plan = {'action': 'service_list', 'args': {}}
        elif q in ('ban la ai','ban co the lam gi','giup toi voi','tro giup','huong dan','ban giup duoc gi'):
            plan = {'action':'reply','args':{},'reply': 'Mình là trợ lý GrandStay. Bạn cứ nói yêu cầu bằng tiếng Việt, không cần theo mẫu. Mình có thể tìm phòng, hỗ trợ đặt phòng và tra cứu thông tin theo quyền tài khoản của bạn.'}
        else:
            try:
                plan = plan_message(role, message, history, context)
                if plan.get('action') == 'reply':
                    # Free conversation is allowed only for non-business topics.
                    # Never publish an unverified model answer about hotel facts.
                    social = bool(re.fullmatch(r'(?:chao|xin chao|hello|hi|cam on(?: ban)?|tam biet|bye|chuc ban ngay tot lanh|ban khoe khong|ban ten gi|ban la ai|rat vui duoc gap ban)(?: nhe| a)?', q))
                    if not social:
                        plan = {'action':'reply','args':{},'reply': 'Mình chưa xác định được yêu cầu này. Bạn nói thêm điều muốn tìm hiểu nhé; nếu đang đặt phòng, mình vẫn giữ thông tin bạn đã cung cấp.'}
            except GeminiError:
                if q in ('ok','dong y','chot','tiep tuc'):
                    reply = 'Được nhé. Bạn muốn mình hỗ trợ tiếp điều gì?'
                elif role == 'admin':
                    reply = 'Bạn muốn xem số phòng, doanh thu, lượt đặt phòng hay dịch vụ?'
                elif role == 'receptionist':
                    reply = 'Bạn muốn xem khách đến, khách trả phòng, phòng trống, thanh toán hay yêu cầu dịch vụ?'
                else:
                    reply = 'Mình có thể tìm phòng, tư vấn giá, hỗ trợ đặt phòng hoặc tra cứu đơn. Bạn muốn làm gì tiếp theo?'
                plan = {'action': 'reply', 'args': {}, 'reply': reply}

        action, args = plan['action'], plan['args']
        with self._session() as db:
            # Revalidate identity after the API response (the user might log out).
            fresh_role, fresh_id = self._chat_identity(db)
            if fresh_role != role or fresh_id != user_id:
                raise PermissionError('Phiên đăng nhập đã thay đổi. Vui lòng mở chat mới.')
            session = self._chat_session(db, public_id, role, user_id)
            context = _as_json(session.context_json)
            pending_request = None
            report_chart = None
            try:
                if action in ('assistant_booking','assistant_phone','assistant_own'):
                    reply_text, changes = run_query(db, role, user_id, action, args)
                elif role == 'admin' and action in REPORTS:
                    reply_text, report_chart = execute_report(db, action, args)
                    changes = {'last_admin_report': {'action': action, 'args': args}}
                elif role == 'receptionist' and action in FRONT_ACTIONS:
                    reply_text, report_chart = execute_front(db, action, args)
                    changes = {'last_front_report': {'action': action, 'args': args}}
                elif action == 'login_gate':
                    # Preserve only non-personal selections from a guest session.
                    previous = context.get('search_flow') or context.get('quote') or context.get('search') or {}
                    selected = booking_fields(message, previous, today=hotel_today())
                    selected['intent'] = 'booking'
                    self._chat_booking_handoff = selected
                    reply_text = ('Để đặt phòng, bạn cần ĐĂNG NHẬP hoặc ĐĂNG KÝ tài khoản '
                                  'khách hàng trước. Nhấn nút “Đăng nhập / Đăng ký” bên dưới. '
                                  'Sau khi đăng nhập, tôi sẽ tiếp tục hỏi thông tin đặt phòng. '
                                  'Chưa có đơn nào được tạo.')
                    changes = {'booking_flow': None}
                elif action == 'stop_flow':
                    self._chat_booking_handoff = None
                    reply_text = 'Mình đã dừng yêu cầu đặt phòng. Chưa tạo đơn mới.'
                    changes = {k: None for k in ('booking_flow','staff_booking_flow','search_flow','quote','search','booking_draft')}
                elif action == 'mutation_prepare':
                    reply_text, pending_request = self._chat_prepare_mutation(db, role, user_id, args)
                    changes = {}
                elif action == 'staff_booking_dialogue':
                    base = context.get('staff_booking_flow') or context.get('search_flow') or context.get('search') or context.get('quote') or {}
                    reply_text, changes, pending_request = staff_booking_dialogue(
                        db, role, user_id, message, {**context, 'staff_booking_flow': {**base, 'active': True}})
                elif action == 'booking_dialogue':
                    base = context.get('booking_flow') or context.get('search_flow') or context.get('search') or context.get('quote') or {}
                    reply_text, changes, pending_request = booking_dialogue(
                        db, role, user_id, message, {**context, 'booking_flow': {**base, 'active': True}})
                elif action in ('search_dialogue', 'room_search'):
                    base = context.get('search_flow') or context.get('booking_flow') or context.get('staff_booking_flow') or context.get('search') or {}
                    base = {k:v for k,v in base.items() if k in ('checkin','checkout','guests','nights','room_count','date_error')}
                    parsed = booking_fields(message, base, today=hotel_today())
                    for k in ('checkin','checkout','guests'):
                        if not parsed.get(k) and args.get(k):
                            parsed[k] = args[k]
                    parsed['active'] = True
                    changes = {'search_flow': parsed, 'booking_flow': None, 'staff_booking_flow': None, 'booking_draft': None, 'quote': None, 'search': None}
                    if parsed.get('date_error'):
                        reply_text = parsed['date_error']
                    elif not parsed.get('checkin'):
                        reply_text = 'Bạn muốn nhận phòng ngày nào?'
                    elif not parsed.get('checkout'):
                        reply_text = 'Mình đã ghi nhận ngày nhận ' + parsed['checkin'] + '. Bạn muốn ở mấy đêm hoặc trả phòng ngày nào?'
                    elif not parsed.get('guests'):
                        reply_text = 'Bạn đi bao nhiêu người để mình tìm phòng phù hợp?'
                    else:
                        search_args = {k: parsed[k] for k in ('checkin','checkout','guests')}
                        search_args['room_count'] = parsed.get('room_count',1)
                        if args.get('room_type'):
                            search_args['room_type'] = args['room_type']
                        try:
                            reply_text, result_changes, _ = execute(db, role, user_id, 'room_search', search_args, context)
                            changes.update(result_changes)
                            if result_changes.get('search'):
                                changes['search_flow'] = None
                                changes['quote'] = None
                            else:
                                changes['search'] = None
                                changes['quote'] = None
                        except ValueError as exc:
                            reply_text = str(exc) + ' Bạn có thể sửa ngày nhận/trả phòng.'
                    pending_request = None
                elif action == 'reply':
                    reply_text = plan.get('reply','').strip() or 'Bạn cần hỗ trợ nghiệp vụ nào?'
                    changes = {}
                elif role == 'guest' and action == 'booking_prepare':
                    previous = context.get('quote') or context.get('search') or {}
                    selected = booking_fields(message, {**previous, **args}, today=hotel_today())
                    selected['intent'] = 'booking'
                    self._chat_booking_handoff = selected
                    reply_text = ('Vui lòng ĐĂNG NHẬP hoặc ĐĂNG KÝ trước khi đặt phòng. '
                                  'Sau đăng nhập tôi sẽ tiếp tục cuộc hội thoại. Chưa tạo đơn.')
                    changes = {}
                elif action == 'booking_prepare' and role != 'guest':
                    flow = 'booking_flow' if role == 'customer' else 'staff_booking_flow'
                    base = context.get(flow) or context.get('quote') or context.get('search') or {}
                    slots = booking_fields(message, base)
                    for k in ('checkin','checkout','guests'):
                        if not slots.get(k) and args.get(k):
                            slots[k] = args[k]
                    if args.get('room_id') and not slots.get('room_number'):
                        slots['room_number'] = str(args['room_id'])
                    handler = booking_dialogue if role == 'customer' else staff_booking_dialogue
                    reply_text, changes, pending_request = handler(db, role, user_id, message, {**context, flow: slots or {'active': True}})
                else:
                    reply_text, changes, pending_request = execute(db, role, user_id,
                                                                   action, args, context)
            except (ValueError, PermissionError) as exc:
                reply_text, changes = str(exc), ({'last_booking_code': None} if action=='assistant_booking' else {})
            if role in ('guest','customer','admin','receptionist'):
                reply_text = re.sub(r'(?i)\b(?:MySQL|SQLAlchemy|SQL|Gemini|API)\b', 'hệ thống', reply_text)
            # Keep an active booking while answering read-only queries. An explicit
            # report clears only an incomplete/stale search, not a valid booking draft.
            if report_selected and not (context.get('booking_flow') or {}).get('active') and not (context.get('staff_booking_flow') or {}).get('active'):
                changes.update({'staff_booking_flow': None, 'booking_flow': None, 'search_flow': None, 'booking_draft': None, 'quote': None, 'search': None})
            if action in REPORTS or action in ('booking_dialogue','staff_booking_dialogue','search_dialogue','room_search','stop_flow','assistant_phone','assistant_own'):
                changes.setdefault('last_booking_code', None)
            context.update(changes)
            login_required = bool(role == 'guest' and action in ('login_gate', 'booking_prepare'))
            if login_required and action == 'booking_prepare' and changes.get('quote'):
                # Preserve only the public quote; never transport customer data.
                quote = changes['quote']
                self._chat_booking_handoff = {
                    k: quote[k] for k in ('room_id','room_number','checkin','checkout','guests')
                    if k in quote
                }
            session.context_json = json.dumps(context, ensure_ascii=False)
            confirmation = None
            if pending_request and (role == 'guest' or user_id is None):
                # Defense in depth: a tool may never write while anonymous.
                pending_request = None
                login_required = True
                reply_text = 'Bạn cần đăng nhập/đăng ký trước khi đặt phòng. Chưa tạo đơn.'
            # Confirmation survives small talk and read-only requests. Only an
            # actual change of booking intent or explicit cancellation invalidates it.
            old_calls = db.scalars(select(ChatToolCall).where(
                ChatToolCall.session_id == session.id,
                ChatToolCall.status == 'awaiting_confirmation').with_for_update()).all()
            invalidates = bool(pending_request or action in ('stop_flow','login_gate','mutation_prepare','booking_dialogue','staff_booking_dialogue','search_dialogue','room_search','booking_prepare'))
            for old in old_calls:
                if invalidates or utc_now() - old.created_at > timedelta(minutes=15):
                    old.status = 'cancelled'
                elif old.tool_name == 'create_booking':
                    confirmation = self._booking_confirmation(old.idempotency_key, _as_json(old.arguments_json))
                else:
                    confirmation = {'token': old.idempotency_key, 'label': 'Xác nhận thao tác', 'otp_required': False}
            if pending_request:
                token = str(uuid4())
                tool_name = pending_request.get('_tool', 'create_booking')
                safe_request = {k:v for k,v in pending_request.items() if k != '_tool'}
                db.add(ChatToolCall(session_id=session.id, tool_name=tool_name,
                    arguments_json=json.dumps(safe_request, ensure_ascii=False),
                    status='awaiting_confirmation', confirmation_required=True,
                    confirmed_by_user=False, idempotency_key=token))
                confirmation = (self._booking_confirmation(token, safe_request) if tool_name == 'create_booking'
                                else {'token': token, 'label': 'Xác nhận thao tác', 'otp_required': False})
            elif action != 'reply':
                # The following is only an audit record, not an authorisation.
                db.add(ChatToolCall(session_id=session.id, tool_name=action,
                    arguments_json=json.dumps(args, ensure_ascii=False),
                    status='completed', idempotency_key=str(uuid4()),
                    confirmation_required=False))
            # Canonical business replies are already natural Vietnamese. Never
            # ask Gemini to rewrite facts, dates, prices, or transaction status.
            assistant_message = ChatMessage(session_id=session.id, sender='assistant', content=reply_text)
            db.add(assistant_message)
            if report_chart is not None:
                db.flush()
                charts = context.get('report_charts') or {}
                charts[str(assistant_message.id)] = report_chart
                context['report_charts'] = dict(list(charts.items())[-20:])
                session.context_json = json.dumps(context, ensure_ascii=False)
            db.commit()
            return {'session_id': public_id, 'reply': reply_text,
                    'confirmation': confirmation, 'login_required': login_required, 'chart': report_chart}

    def chat_sessions(self):
        """List only the authenticated account's own prior chat sessions."""
        with self._session() as db:
            role, user_id = self._chat_identity(db)
            if not user_id:
                return []  # An anonymous guest cannot browse others' chats.
            rows = db.scalars(select(ChatSession).where(
                ChatSession.user_id == user_id, ChatSession.role_context == role)
                .order_by(ChatSession.updated_at.desc()).limit(20)).all()
            return [{'session_id': row.public_id,
                     'when': row.updated_at.strftime('%d/%m/%Y %H:%M')}
                    for row in rows]

    def chat_history(self, session_id):
        with self._session() as db:
            role, user_id = self._chat_identity(db)
            session = self._chat_session(db, session_id, role, user_id)
            rows = list(reversed(db.scalars(select(ChatMessage).where(
                ChatMessage.session_id == session.id).order_by(ChatMessage.id.desc()).limit(40)).all()))
            charts = (_as_json(session.context_json).get('report_charts') or {}) if role in ('admin','receptionist') else {}
            return [{'sender': r.sender, 'content': r.content, 'chart': charts.get(str(r.id))} for r in rows]

    def chat_request_otp(self, session_id, token):
        # Retired in V4. Anonymous bookings are forbidden; registration/login
        # has its own existing N1 OTP flow. Do not re-enable guest booking OTP.
        raise PermissionError('Vui lòng đăng nhập hoặc đăng ký trước khi đặt phòng qua chat.')

    def chat_resume_booking(self):
        """After N1 login, revalidate saved anonymous room selection on MySQL.

        Creates a NEW customer-scoped session, never promotes a guest session.
        Rechecks availability and does NOT write a Booking until explicit click.
        """
        with self._session() as db:
            role, user_id = self._chat_identity(db)
            if role != 'customer' or not user_id:
                raise PermissionError('Chỉ tài khoản khách hàng đã đăng nhập mới được tiếp tục.')
            handoff = getattr(self, '_chat_booking_handoff', None)
            if not handoff:
                return None
            # Clear before processing; a failed quote must not retain stale data.
            self._chat_booking_handoff = None
            session = ChatSession(public_id=str(uuid4()), role_context=role,
                                  user_id=user_id)
            db.add(session)
            db.flush()
            safe_context = {'booking_flow': booking_fields('', handoff)}
            # If visitor has not supplied dates/room, ask one question at a time.
            # If they chose a room, revalidate it before issuing confirmation.
            try:
                if handoff.get('room_number') and handoff.get('checkin') and handoff.get('checkout') and handoff.get('guests'):
                    reply_text, changes, request = execute(
                        db, role, user_id, 'booking_prepare',
                        {'room_id': handoff['room_number'], 'room_numbers':handoff.get('room_numbers'), 'room_count':handoff.get('room_count',1), 'checkin': handoff['checkin'],
                         'checkout': handoff['checkout'], 'guests': handoff['guests']},
                        safe_context)
                    changes['booking_flow'] = dict(handoff)
                else:
                    reply_text, changes, request = booking_dialogue(
                        db, role, user_id, 'Tôi muốn đặt phòng', safe_context)
            except (ValueError, PermissionError) as exc:
                reply_text, changes, request = (
                    'Thông tin phòng đã chọn cần được kiểm tra lại: ' + str(exc) +
                    '. Vui lòng cho biết ngày nhận phòng để bắt đầu lại.',
                    {'booking_flow': {}}, None)
            safe_context.update(changes)
            session.context_json = json.dumps(safe_context, ensure_ascii=False)
            confirmation = None
            if request:
                token = str(uuid4())
                db.add(ChatToolCall(session_id=session.id, tool_name='create_booking',
                    arguments_json=json.dumps(request, ensure_ascii=False),
                    status='awaiting_confirmation', confirmation_required=True,
                    confirmed_by_user=False, idempotency_key=token))
                confirmation = self._booking_confirmation(token, request)
            db.add(ChatMessage(session_id=session.id, sender='assistant',
                               content=reply_text))
            db.commit()
            return {'session_id': session.public_id, 'reply': reply_text,
                    'confirmation': confirmation}

    def _chat_prepare_mutation(self, db, role, user_id, args):
        """Validate ownership/state BEFORE showing a one-time confirmation button."""
        tool = args.get('tool')
        if role == 'guest' or not user_id:
            raise PermissionError('Vui lòng đăng nhập để thực hiện yêu cầu.')
        booking = db.scalar(select(Booking).where(Booking.code == str(args.get('code','')).upper()))
        if not booking:
            raise ValueError('Không tìm thấy mã đặt phòng.')
        if role == 'customer' and not db.scalar(select(Customer.id).where(
                Customer.id == booking.customer_id, Customer.user_id == user_id)):
            raise PermissionError('Bạn chỉ được thao tác trên đơn của chính mình.')
        if tool == 'booking_date_help':
            return ('Để đổi lịch, hãy gửi một tin nhắn gồm mã đơn và cả ngày nhận/trả mới. '
                    'Ví dụ: đổi ngày đơn ' + booking.code + ' sang 21/11/2026 đến 23/11/2026.', None)
        if tool == 'booking_change_dates':
            from datetime import date
            if role == 'customer' and not db.scalar(select(Customer.id).where(
                    Customer.id == booking.customer_id, Customer.user_id == user_id)):
                raise PermissionError('Bạn chỉ được đổi ngày đơn của chính mình.')
            if booking.status != 'pending' or booking.invoice is not None:
                raise ValueError('Chỉ được đổi ngày đơn đang chờ, chưa lập hóa đơn.')
            if db.get(BookingPromotion, booking.id) or db.scalar(select(ServiceOrder.id).where(
                    ServiceOrder.booking_id == booking.id, ServiceOrder.status.in_(('pending','confirmed')))):
                raise ValueError('Đơn có khuyến mãi hoặc yêu cầu dịch vụ đang xử lý; vui lòng liên hệ lễ tân để đổi lịch.')
            start, end = date.fromisoformat(args['checkin']), date.fromisoformat(args['checkout'])
            business.dates_in_order(start, end)
            if db.scalar(business.conflicting_query(booking.room_id, start, end).where(
                    Booking.id != booking.id)) is not None:
                raise ValueError('Phòng đã có lịch trùng trong khoảng ngày mới.')
            return (f'Đổi lịch đơn {booking.code} thành {start:%d/%m/%Y}–{end:%d/%m/%Y}? '
                    'Giá các đêm trùng được giữ, các đêm mới tính theo bảng giá hiện tại.',
                    {'_tool': tool, 'code': booking.code, 'checkin': start.isoformat(), 'checkout': end.isoformat()})
        if tool == 'customer_cancel':
            if role != 'customer' or not db.scalar(select(Customer.id).where(
                    Customer.id == booking.customer_id, Customer.user_id == user_id)):
                raise PermissionError('Bạn chỉ được hủy đơn thuộc tài khoản của mình.')
            if booking.status != 'pending' or booking.invoice is not None:
                raise ValueError('Chatbot chỉ cho phép khách tự hủy đơn đang chờ, chưa lập hóa đơn. Vui lòng liên hệ lễ tân.')
            if db.get(BookingPromotion, booking.id) or db.scalar(select(ServiceOrder.id).where(
                    ServiceOrder.booking_id == booking.id, ServiceOrder.status.in_(('pending','confirmed')))):
                raise ValueError('Đơn có khuyến mãi hoặc dịch vụ đang xử lý; vui lòng liên hệ lễ tân để hủy.')
            return (f'Bạn có chắc muốn HỦY đặt phòng {booking.code}? Thao tác sẽ đổi trạng thái đơn.',
                    {'_tool': tool, 'code': booking.code})
        if role not in ('admin','receptionist'):
            raise PermissionError('Chức năng chỉ dành cho nhân viên.')
        if tool == 'staff_status':
            status = str(args.get('status',''))
            allowed = {'pending': {'confirmed','cancelled'}, 'confirmed': {'checked_in','cancelled'},
                       'checked_in': {'checked_out'}}
            if status not in allowed.get(booking.status, set()):
                raise ValueError(f'Không thể chuyển từ {booking.status} sang {status}.')
            if status == 'checked_out' and (booking.invoice is None or business.invoice_due(booking.invoice) > 0):
                raise ValueError('Không thể trả phòng khi chưa lập và thanh toán đủ hóa đơn.')
            return (f'Nhân viên xác nhận đổi trạng thái đơn {booking.code}: {booking.status} → {status}?',
                    {'_tool': tool, 'code': booking.code, 'status': status})
        if tool == 'staff_add_service':
            service = db.get(HotelService, int(args['service_id']))
            qty = int(args['quantity'])
            if not service or not service.active or not 1 <= qty <= 100:
                raise ValueError('Dịch vụ hoặc số lượng không hợp lệ.')
            if booking.status != 'checked_in' or booking.invoice is not None:
                raise ValueError('Chỉ ghi dịch vụ khi đã nhận phòng và chưa chốt hóa đơn.')
            return (f'Ghi nhận {qty} × {service.name} ({service.price:,.0f}đ/đơn vị) cho {booking.code}?',
                    {'_tool': tool, 'code': booking.code, 'service_id': service.id, 'quantity': qty})
        raise ValueError('Thao tác chưa được hỗ trợ.')

    def _chat_execute_mutation(self, tool, args, role, user_id):
        with self._session() as db:
            new_role, new_id = self._chat_identity(db)
            if (new_role, new_id) != (role, user_id):
                raise PermissionError('Phiên đăng nhập đã thay đổi.')
            booking = db.scalar(select(Booking).where(
                Booking.code == str(args['code']).upper()).with_for_update())
            if not booking:
                raise ValueError('Đơn đặt phòng không tồn tại.')
            if tool == 'booking_change_dates':
                from datetime import date
                from hotel.models.entities import Room
                from hotel.models.entities import BookingPaymentRequest
                if db.get(BookingPaymentRequest, booking.id) or business.booking_hold_expired(booking):
                    raise ValueError('Đơn online đã chốt giá hoặc hết hạn. Vui lòng liên hệ lễ tân hoặc đặt lại.')
                start, end = date.fromisoformat(args['checkin']), date.fromisoformat(args['checkout'])
                business.dates_in_order(start, end)
                if role == 'customer' and not db.scalar(select(Customer.id).where(
                        Customer.id == booking.customer_id, Customer.user_id == user_id)):
                    raise PermissionError('Không thể đổi ngày cho đơn của tài khoản khác.')
                if role not in ('customer','receptionist','admin') or booking.status != 'pending' or booking.invoice is not None:
                    raise ValueError('Chỉ đổi ngày đơn chờ, chưa lập hóa đơn.')
                if db.get(BookingPromotion, booking.id) or db.scalar(select(ServiceOrder.id).where(
                        ServiceOrder.booking_id == booking.id, ServiceOrder.status.in_(('pending','confirmed')))):
                    raise ValueError('Đơn có khuyến mãi hoặc dịch vụ đang xử lý; không đổi lịch qua chatbot.')
                db.scalar(select(Room).where(Room.id == booking.room_id).with_for_update())
                if db.scalar(business.conflicting_query(booking.room_id, start, end).where(
                        Booking.id != booking.id)) is not None:
                    raise ValueError('Phòng không còn trống trong khoảng ngày mới.')
                business.reschedule_booking(db, booking, start, end, user_id)
                return f'Đã đổi lịch {booking.code} thành {start:%d/%m/%Y}–{end:%d/%m/%Y}.', None
            if tool == 'customer_cancel':
                if role != 'customer' or not db.scalar(select(Customer.id).where(
                        Customer.id == booking.customer_id, Customer.user_id == user_id)):
                    raise PermissionError('Bạn chỉ được hủy đơn thuộc tài khoản của mình.')
                if booking.status != 'pending' or booking.invoice is not None:
                    raise ValueError('Đơn không còn đủ điều kiện tự hủy.')
                if db.get(BookingPromotion, booking.id) or db.scalar(select(ServiceOrder.id).where(
                        ServiceOrder.booking_id == booking.id, ServiceOrder.status.in_(('pending','confirmed')))):
                    raise ValueError('Đơn có khuyến mãi/dịch vụ, cần lễ tân hỗ trợ hủy.')
                business.change_booking_status(db, booking, 'cancelled', user_id)
                return f'Đã hủy đơn {booking.code}.', None
            if role not in ('admin','receptionist'):
                raise PermissionError('Chỉ nhân viên được thực hiện thao tác này.')
            if tool == 'staff_status':
                business.validate_stay_schedule(db, booking, args['status'])
                if args['status']=='checked_out' and booking.invoice:
                    from hotel.services.finance import booking_net_paid
                    if booking_net_paid(booking)>booking.invoice.total_amount:
                        raise ValueError('Khách đã trả thừa. Hãy xử lý hoàn tiền trước khi trả phòng.')
                business.change_booking_status(db, booking, args['status'], user_id)
                return f'Đã cập nhật {booking.code} → {args["status"]}.', None
            if tool == 'staff_add_service':
                service = db.get(HotelService, int(args['service_id']))
                if service is None:
                    raise ValueError('Không tồn tại dịch vụ.')
                business.add_service_usage(db, booking, service, int(args['quantity']), user_id)
                return f'Đã thêm dịch vụ {service.name} vào {booking.code}.', None
            raise ValueError('Lệnh không hợp lệ.')

    def chat_export_revenue_pdf(self, date_from, date_to, output_path):
        """Admin only; reuse the existing official PDF report generator."""
        from datetime import date
        start, end = date.fromisoformat(date_from), date.fromisoformat(date_to)
        if start > end or (end - start).days > 366:
            raise ValueError('Khoảng thống kê phải hợp lệ và tối đa 366 ngày.')
        with self._session() as db:
            role, user_id = self._chat_identity(db)
            if role != 'admin':
                raise PermissionError('Chỉ Admin được xuất báo cáo doanh thu.')
            from hotel.services.finance import comprehensive_financial_report
            report = comprehensive_financial_report(db, start, end)
            content = pdf_service.comprehensive_report_pdf(start, end, report)
        destination = Path(output_path).expanduser().resolve()
        if destination.suffix.lower() != '.pdf':
            raise ValueError('Vui lòng chọn đường dẫn tệp PDF.')
        destination.write_bytes(content)
        return {'reply': f'Đã xuất báo cáo tài chính: {destination}', 'confirmation': None}

    def chat_confirm(self, session_id, token, otp=None, booking_form=None):
        # The token is a one-time authorization, scoped to a live user session.
        with self._session() as db:
            role, user_id = self._chat_identity(db)
            session = self._chat_session(db, session_id, role, user_id)
            call = db.scalar(select(ChatToolCall).where(
                ChatToolCall.session_id == session.id,
                ChatToolCall.idempotency_key == str(token)).with_for_update())
            if call and call.tool_name == 'create_booking' and call.status in ('processing','completed') and user_id:
                recovered = db.scalar(select(Booking).where(Booking.notes.like('%N5REF:' + str(token) + '%')))
                if recovered and (role in ('admin','receptionist') or recovered.customer.user_id == user_id):
                    result = f'Đơn {recovered.code} đã được lưu. Bạn có thể dùng mã này để tra cứu.'
                    if role == 'customer':
                        result = f'Đã lưu yêu cầu {recovered.code}. Mở thanh toán để kiểm tra trạng thái hiện tại.'
                    call.status, call.result_text = 'completed', result
                    ctx = _as_json(session.context_json)
                    for key in ('booking_flow','staff_booking_flow','quote','search','search_flow','booking_draft'):
                        ctx.pop(key, None)
                    session.context_json = json.dumps(ctx, ensure_ascii=False)
                    db.commit()
                    return {'session_id': session_id, 'reply': result, 'confirmation': None, 'booking_code': recovered.code, 'open_payment': role == 'customer'}
            if not call or call.status != 'awaiting_confirmation':
                raise ValueError('Yêu cầu đã được xử lý hoặc không còn hiệu lực.')
            if utc_now() - call.created_at > timedelta(minutes=15):
                call.status = 'cancelled'
                db.commit()
                raise ValueError('Yêu cầu đã quá 15 phút, hãy thao tác lại.')
            if role == 'guest' or not user_id:
                raise PermissionError('Phải đăng nhập mới được thực hiện yêu cầu.')
            tool = call.tool_name
            values = _as_json(call.arguments_json)
            if tool not in ('create_booking','customer_cancel','staff_status','staff_add_service','booking_change_dates'):
                raise PermissionError('Loại thao tác chưa được hỗ trợ.')
            if tool == 'create_booking' and role not in ('customer','receptionist','admin'):
                raise PermissionError('Vai trò không hợp lệ để đặt phòng.')
            if tool == 'create_booking':
                if not isinstance(booking_form, dict):
                    raise ValueError('Bạn cần mở và lưu form đặt phòng trước.')
                values['notes'] = str(booking_form.get('notes', ''))[:500].strip()
                values['promotion_code'] = str(booking_form.get('promotion_code', ''))[:80].strip()
                if role in ('admin','receptionist'):
                    for key in ('name','phone','email'):
                        values[key] = str(booking_form.get(key, '')).strip()[:160]
                    if len(values['name']) < 2 or not re.fullmatch(r'\+?\d[\d .-]{6,18}\d', values['phone']):
                        raise ValueError('Vui lòng nhập họ tên và số điện thoại hợp lệ.')
                rooms = [db.get(Room, int(rid)) for rid in (values.get('room_ids') or [values['room_id']])]
                if any(not room or not room.active for room in rooms):
                    raise ValueError('Phòng không còn hoạt động, vui lòng tìm lại phòng.')
                start, end = date.fromisoformat(values['checkin']), date.fromisoformat(values['checkout'])
                total = sum((business.booking_total_price(db, room.room_type, start, end) for room in rooms), Decimal('0'))
                if values.get('nightly_price') is not None and business.money(total / (end-start).days) != business.money(values['nightly_price']):
                    raise ValueError('Giá phòng đã thay đổi. Vui lòng chọn lại phòng để xem giá mới.')
            if tool == 'create_booking' and role == 'customer':
                values.pop('customer_id', None)
                values.update({'name':'', 'phone':'', 'email':''})
                values.pop('guest_otp', None)
            # Single-flight: commit processing status before separate booking transaction.
            call.status = 'processing'
            call.confirmed_by_user = True
            db.commit()
        booking_code = None
        try:
            if tool == 'create_booking':
                # Persist a unique reference in Booking.notes so a crash after
                # business commit can be reconciled without issuing a second booking.
                reference = 'N5REF:' + str(token)
                values['notes'] = (str(values.get('notes',''))[:850] + '\n' + reference).strip()
                with self._session() as db:
                    already = db.scalar(select(Booking.code).where(Booking.notes.like('%' + reference + '%')))
                if already:
                    booking_code = already
                    result = f'Đơn {already} đã được tạo trước đó; không tạo trùng.'
                else:
                    code = self.book(values, online_payment=(role == 'customer'))
                    booking_code = code
                    result = (f'Đã tạo yêu cầu đặt phòng {code}.\nMời bạn hoàn tất thanh toán tiền phòng qua VNPay trong 15 phút. Đơn sẽ được tự động xác nhận ngay sau khi giao dịch thành công.' if role == 'customer' else f'Đặt phòng thành công!\nMã đặt phòng: {code}\nĐơn đã được xác nhận.')
            else:
                result, _ = self._chat_execute_mutation(tool, values, role, user_id)
            status = 'completed'
        except Exception as exc:
            # Business may have committed before a network/GUI exception.
            # Check the one-time booking reference before reporting failure.
            already = None
            if tool == 'create_booking':
                try:
                    with self._session() as db:
                        already = db.scalar(select(Booking.code).where(
                            Booking.notes.like('%N5REF:' + str(token) + '%')))
                except Exception:
                    pass
            if already:
                booking_code = already
                result = f'Đơn {already} đã được lưu. Mở thanh toán để kiểm tra trạng thái.' if role == 'customer' else f'Đặt phòng {already} đã được lưu thành công. Dùng mã này để tra cứu.'
                status = 'completed'
            else:
                if isinstance(exc, (ValueError, PermissionError)):
                    result = 'Không thể hoàn tất yêu cầu: ' + str(exc)
                else:
                    logging.getLogger(__name__).exception('Chat mutation failed')
                    result = 'Chưa thể hoàn tất yêu cầu do lỗi hệ thống. Vui lòng kiểm tra lịch sử đơn trước khi thử lại.'
                status = 'failed'
        try:
            with self._session() as db:
                role2, uid2 = self._chat_identity(db)
                session = self._chat_session(db, session_id, role2, uid2)
                call = db.scalar(select(ChatToolCall).where(
                    ChatToolCall.session_id == session.id,
                    ChatToolCall.idempotency_key == str(token)))
                if call:
                    call.status, call.result_text = status, result
                if booking_code:
                    ctx = _as_json(session.context_json)
                    for key in ('booking_flow','staff_booking_flow','quote','search','search_flow','booking_draft'):
                        ctx.pop(key, None)
                    session.context_json = json.dumps(ctx, ensure_ascii=False)
                db.add(ChatMessage(session_id=session.id, sender='assistant', content=result))
                db.commit()
        except Exception:
            if not booking_code:
                raise
            result += '\nĐơn đã được lưu; lịch sử chat chưa đồng bộ. Bạn vẫn có thể tra cứu bằng mã trên.'
        return {'session_id': session_id, 'reply': result, 'confirmation': None,
                'booking_code': booking_code, 'open_payment': bool(booking_code and role == 'customer')}

    def chat_payment_verified(self, session_id, code):
        from hotel.services import booking_payment
        with self._session(read_committed=True) as db:
            role, uid = self._chat_identity(db)
            session = self._chat_session(db, session_id, role, uid)
            b,row = self._online_payment_access(db,code)
            if booking_payment.state(b,row) != 'verified':
                raise ValueError('Thanh toán chưa được xác minh.')
            reply = f'Đặt phòng thành công! Thanh toán đã được xác minh.\nMã đặt phòng: {b.code}\nBạn có thể tra cứu đơn bằng mã này.'
            if not db.scalar(select(ChatMessage.id).where(ChatMessage.session_id == session.id,ChatMessage.content == reply)):
                db.add(ChatMessage(session_id=session.id,sender='assistant',content=reply))
                db.commit()
            return reply

    def chat_cancel(self, session_id, token):
        with self._session() as db:
            role, user_id = self._chat_identity(db)
            session = self._chat_session(db, session_id, role, user_id)
            call = db.scalar(select(ChatToolCall).where(
                ChatToolCall.session_id == session.id,
                ChatToolCall.idempotency_key == str(token)).with_for_update())
            if not call or call.status != 'awaiting_confirmation':
                raise ValueError('Yêu cầu đã hết hiệu lực.')
            call.status = 'cancelled'
            ctx = _as_json(session.context_json)
            for key in ('booking_flow','staff_booking_flow','quote','search','search_flow','booking_draft'):
                ctx.pop(key, None)
            session.context_json = json.dumps(ctx, ensure_ascii=False)
            reply_text = 'Đã hủy yêu cầu xác nhận. Chưa thực hiện thao tác ghi dữ liệu từ yêu cầu này.'
            db.add(ChatMessage(session_id=session.id, sender='assistant', content=reply_text))
            db.commit()
            return {'session_id': session_id, 'reply': reply_text, 'confirmation': None}
