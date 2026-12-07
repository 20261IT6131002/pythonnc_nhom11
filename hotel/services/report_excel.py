"""Export authorized financial report rows to a numeric Excel workbook."""
def export_report(rep, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from decimal import Decimal
    wb=Workbook(); ws=wb.active; ws.title='Tổng quan'
    ws.append(['Chỉ số','Giá trị']); ws.append(['Từ ngày',str(rep['date_from'])]);ws.append(['Đến ngày',str(rep['date_to'])])
    for label,key in [('Thu thanh toán','payments_total'),('Thu đặt cọc','deposits_total'),('Hoàn tiền','refunds_total'),('Thực thu thuần','net_revenue'),('Giá trị hóa đơn','total_invoice_amount'),('Còn phải thu (hóa đơn trong kỳ)','total_due')]:ws.append([label,rep[key]])
    ops=rep.get('operations',{})
    if ops:
        ws.append(['',''])
        for label,key in [('Đơn tạo mới','total_bookings'),('Đơn đã hủy','cancelled_bookings'),('Tỷ lệ hủy (%)','cancellation_rate'),('Lượt check-in','checkins_count'),('Lượt check-out','checkouts_count'),('Khách mới','new_customers'),('Khách quay lại','returning_customers')]:
            ws.append([label,ops.get(key,0)])
    for svc in rep.get('top_services',[]):
        ws.append([f"Dịch vụ: {svc['name']} (SL: {svc['quantity']})",svc['amount']])
    tx=wb.create_sheet('Giao dịch');keys=['id','type','code','customer','amount','method','date','reference'];tx.append(['Mã GD','Loại','Mã đơn','Khách','Số tiền','Hình thức','Thời gian','Ghi chú'])
    for row in rep['transactions']:tx.append([row.get(k,'') for k in keys])
    methods=wb.create_sheet('Phương thức');methods.append(['Hình thức','Thanh toán','Đặt cọc','Hoàn tiền','Thực thu thuần'])
    for row in rep['methods'].values():methods.append([row[k] for k in ('name','payment','deposit','refund','net')])
    days=wb.create_sheet('Thực thu theo ngày');days.append(['Ngày','Thực thu thuần'])
    from datetime import timedelta
    current=rep['date_from']
    while current<=rep['date_to']:
        days.append([str(current),rep['daily_net'].get(str(current),0)])
        current+=timedelta(days=1)
    for sheet in wb:
        sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
        for c in sheet[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='18354E')
        for col in sheet.columns:
            width=14
            for c in col:
                if c.data_type=='f':c.data_type='s' # user-entered strings must not become Excel formulas
                if isinstance(c.value,(int,float,Decimal)):c.number_format='#,##0.00'
                width=max(width,len(str(c.value or ''))+3)
            sheet.column_dimensions[get_column_letter(col[0].column)].width=min(50,width)
    wb.save(path)
