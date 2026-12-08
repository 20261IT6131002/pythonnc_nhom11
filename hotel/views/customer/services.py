from __future__ import annotations
import tkinter as tk
from hotel.views.customer.theme import EDGE, GOLD, MUTED, NAVY, WHITE, text


class CustomerServicesMixin:
    def show_services(self):
        self._remember_page('services')
        self._clear()
        self._banner('DỊCH VỤ TIỆN ÍCH', 'Chăm sóc bạn trong từng chi tiết',
                     'Ẩm thực, giặt là và các tiện ích dành cho kỳ nghỉ GrandStay.')
        self._service_features()
        section = self._section()
        text(section, 'Dịch vụ đang cung cấp', 19, NAVY, WHITE,
             'bold').pack(anchor='w', pady=(0, 20))
        text(section, 'Vui lòng liên hệ lễ tân để đặt dịch vụ trong kỳ lưu trú.',
             11, MUTED, WHITE).pack(anchor='w', pady=(0, 10))
        for service in self.c.service_catalog(public=True):
            line = tk.Frame(section, bg=WHITE, highlightbackground=EDGE,
                            highlightthickness=1, padx=18, pady=15)
            line.pack(fill='x', pady=5)
            text(line, service['name'], 12, NAVY, WHITE, 'bold').pack(side='left')
            text(line, f"{service['price']}đ/{service['unit']}", 12, GOLD, WHITE, 'bold').pack(side='right')
            if service['requires_schedule']:
                text(line, f"Lịch hẹn {service['duration_minutes']} phút · {service['slot_capacity']} suất",
                     10, MUTED, WHITE).pack(side='left', padx=16)
        self._public_promotions()
        self._footer()

    def _public_promotions(self):
        section = self._section()
        text(section, 'Khuyến mãi tiền phòng', 18, NAVY, WHITE, 'bold').pack(anchor='w', pady=(0, 12))
        promotions = self.c.promotions(public=True)
        if not promotions:
            text(section, 'Hiện chưa có chương trình khuyến mãi hiệu lực.', 11, MUTED, WHITE).pack(anchor='w')
        for row in promotions:
            discount = f"{row['value']}%" if row['discount_type'] == 'percent' else f"{row['value']}đ"
            text(section, f"{row['code']} · {row['name']} · Giảm {discount} tiền phòng · "
                 f"Đơn từ {row['minimum_amount']}đ · Hạn {row['ends_on']}",
                 11, NAVY, WHITE, wraplength=950).pack(anchor='w', pady=5)
        text(section, 'Mỗi đơn dùng một mã; lượt đã sử dụng được giữ cả khi hủy đơn.',
             10, MUTED, WHITE).pack(anchor='w', pady=(8, 0))
