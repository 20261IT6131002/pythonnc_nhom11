from __future__ import annotations
import tkinter as tk
from hotel.views.customer.theme import EDGE, GOLD, MUTED, NAVY, WHITE, text


class CustomerServicesMixin:
    def show_services(self):
        from hotel.views.customer.travel_ui import services
        return services(self)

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
