from __future__ import annotations
import tkinter as tk
import shutil
from pathlib import Path
from uuid import uuid4
from datetime import date
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
from hotel.views.operations_theme import BACKGROUND, DANGER, EDGE, MUTED, NAVY, PANEL_TINT, SUCCESS, WHITE, text
from hotel.views.components.widget_helpers import center_dialog, choice_id, form_dialog


class RoomsScreenMixin:
    _project_root = Path(__file__).resolve().parents[3]

    def _room_photo(self, parent, image_path, width=330, height=190):
        preview = tk.Label(parent, bg=PANEL_TINT, fg=MUTED,
                           text='Chưa có ảnh phòng', anchor='center')
        preview.pack(fill='both', expand=True)
        if not image_path:
            return preview
        path = Path(image_path)
        if not path.is_absolute():
            path = self._project_root / path
        try:
            with Image.open(path) as source:
                source = source.convert('RGB')
                source.thumbnail((width, height), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(source.copy())
            preview.configure(image=photo, text='', width=width, height=height)
            preview.image = photo
        except (OSError, ValueError):
            preview.configure(text='Ảnh không đọc được\n' + str(image_path))
        return preview

    def _type_options(self):
        return [text for _, text in self.c.choices('types')]

    def _edit_type(self, edit):
        row = self._chosen() if edit else {}
        fields = [] if edit else [('name', 'Tên loại phòng', '')]
        fields += [('capacity', 'Sức chứa', row.get('capacity', 2)),
                   ('area_sqm', 'Diện tích (m²)', row.get('area_sqm', '0')),
                   ('price', 'Giá một đêm (VND)', row.get('price', '350000')),
                   ('description', 'Mô tả', row.get('description', ''))]
        values = form_dialog(self, 'Sửa loại phòng' if edit else 'Thêm loại phòng', fields)
        if values is not None:
            self.c.save_type(values, row.get('id'))
            self._done()

    def _edit_room(self, edit):
        from hotel.views.admin.modern_workspace import room_editor
        return room_editor(self, edit)

    def _manage_room_images(self):
        selected = self._chosen()
        room_type = ({'id': selected['type_id'], 'name': selected['type']}
                     if 'type_id' in selected else selected)
        window = tk.Toplevel(self.winfo_toplevel())
        window.title(f"Ảnh phòng · {room_type['name']}")
        window.minsize(760, 500)
        window.transient(self.winfo_toplevel())
        window.configure(bg=BACKGROUND)
        panel = tk.Frame(window, bg=WHITE, padx=18, pady=18, highlightbackground=EDGE, highlightthickness=1)
        panel.pack(fill='both', expand=True, padx=14, pady=14)
        text(panel, f"Hình ảnh loại phòng: {room_type['name']}", 18, NAVY,
             WHITE, 'bold').pack(anchor='w')
        text(panel, 'Ảnh được lưu trong output/room_images trên máy này và liên kết với loại phòng.',
             10, MUTED, WHITE).pack(anchor='w', pady=(5, 14))
        body = tk.Frame(panel, bg=WHITE)
        body.pack(fill='both', expand=True)
        list_area = tk.Frame(body, bg=WHITE)
        list_area.pack(side='left', fill='y', padx=(0, 16))
        tree = ttk.Treeview(list_area, columns=('caption', 'path'), show='headings', height=16)
        tree.heading('caption', text='Tên ảnh / chú thích')
        tree.heading('path', text='Đường dẫn tương đối')
        tree.column('caption', width=180)
        tree.column('path', width=220)
        tree.pack(fill='y', expand=True)
        preview_area = tk.Frame(body, bg=PANEL_TINT, width=430, height=360,
                                highlightbackground=EDGE, highlightthickness=1)
        preview_area.pack(side='left', fill='both', expand=True)
        preview_area.pack_propagate(False)
        preview = tk.Label(preview_area, text='Chọn ảnh để xem trước', bg=PANEL_TINT, fg=MUTED)
        preview.pack(fill='both', expand=True)
        status = tk.Label(panel, text='', bg=WHITE, fg=SUCCESS, anchor='w')
        status.pack(fill='x', pady=(10, 4))
        records = {}
        pending = {}

        def show_image(_event=None):
            selected = tree.selection()
            if not selected:
                return
            row = records.get(int(selected[0]))
            if not row:
                return
            path = Path(row['image_url'])
            if not path.is_absolute():
                path = self._project_root / path
            try:
                with Image.open(path) as source:
                    source = source.convert('RGB')
                    source.thumbnail((420, 350), Image.Resampling.LANCZOS)
                    photo = ImageTk.PhotoImage(source.copy())
                preview.configure(image=photo, text='')
                preview.image = photo
                status.configure(text='Ảnh chưa lưu · Bấm Lưu ảnh.' if int(selected[0]) < 0 else row['image_url'], fg=MUTED)
            except (OSError, ValueError):
                preview.configure(image='', text='Không mở được ảnh:\n' + row['image_url'])
                preview.image = None

        def reload_images():
            tree.delete(*tree.get_children())
            records.clear()
            for item in self.c.room_images(room_type['id']):
                records[item['id']] = item
                tree.insert('', 'end', iid=str(item['id']),
                            values=(item['caption'] or 'Ảnh phòng', item['image_url']))
            for key, source in pending.items():
                records[key] = {'image_url': str(source)}
                tree.insert('', 'end', iid=str(key), values=(source.stem + ' (chưa lưu)', str(source)))
            save_button.configure(state='normal' if pending else 'disabled')
            if tree.get_children():
                tree.selection_set(tree.get_children()[0])
                show_image()
            else:
                preview.configure(image='', text='Chưa có ảnh phòng')
                preview.image = None

        def add_image():
            selected = filedialog.askopenfilename(
                parent=window, title='Chọn ảnh phòng',
                filetypes=[('Ảnh phòng', '*.png *.jpg *.jpeg *.webp *.bmp'),
                           ('Tất cả tệp', '*.*')])
            if not selected:
                return
            source = Path(selected)
            try:
                with Image.open(source) as image:
                    image.verify()
                if source in pending.values():
                    return
                key = min(pending, default=0) - 1
                pending[key] = source
                reload_images()
                tree.selection_set(str(key))
                tree.see(str(key))
                show_image()
            except Exception as exc:
                status.configure(text=str(exc), fg=DANGER)

        def save_images():
            try:
                folder = self._project_root / 'output' / 'room_images'
                folder.mkdir(parents=True, exist_ok=True)
                for key, source in list(pending.items()):
                    destination = folder / f'{uuid4().hex}{source.suffix.lower()}'
                    try:
                        shutil.copy2(source, destination)
                        self.c.save_room_image(room_type['id'], destination.relative_to(self._project_root).as_posix(), source.stem[:250])
                    except Exception:
                        destination.unlink(missing_ok=True)
                        raise
                    del pending[key]
                reload_images()
                messagebox.showinfo('Ảnh phòng', 'Đã lưu ảnh vào album.', parent=window)
            except Exception as exc:
                reload_images()
                status.configure(text=str(exc), fg=DANGER)

        def delete_image():
            selected = tree.selection()
            if not selected:
                status.configure(text='Chọn một ảnh trong danh sách trước.', fg=DANGER)
                return
            image_id = int(selected[0])
            if image_id in pending:
                del pending[image_id]
                reload_images()
                return
            if not messagebox.askyesno('Xóa ảnh khỏi loại phòng',
                    'Ảnh sẽ được gỡ khỏi danh sách phòng. File gốc vẫn được giữ trên máy.',
                    parent=window):
                return
            self.c.delete_room_image(image_id)
            status.configure(text='Đã gỡ liên kết ảnh khỏi loại phòng.', fg=SUCCESS)
            reload_images()

        tree.bind('<<TreeviewSelect>>', show_image)
        actions = ttk.Frame(panel)
        actions.pack(before=body, fill='x', pady=(0, 10))
        ttk.Button(actions, text='Thêm ảnh từ máy', command=add_image,
                   style='Accent.TButton').pack(side='left', padx=(0, 8))
        save_button = ttk.Button(actions, text='Lưu ảnh', command=save_images, style='Accent.TButton')
        save_button.pack(side='left', padx=(0, 8))
        ttk.Button(actions, text='Gỡ ảnh đã chọn', command=delete_image, style='Danger.TButton').pack(side='left')
        ttk.Button(actions, text='Đóng', command=window.destroy).pack(side='right')
        reload_images()
        center_dialog(window, 920, 610)

    def _preview_room_image(self):
        row = self._chosen()
        window = tk.Toplevel(self.winfo_toplevel())
        window.title(f"Ảnh phòng {row['number']} · {row['type']}")
        window.transient(self.winfo_toplevel())
        window.configure(bg=BACKGROUND)
        panel = tk.Frame(window, bg=WHITE, padx=18, pady=18, highlightbackground=EDGE, highlightthickness=1)
        panel.pack(fill='both', expand=True, padx=14, pady=14)
        text(panel, f"Phòng {row['number']} · {row['type']}", 18, NAVY,
             WHITE, 'bold').pack(anchor='w', pady=(0, 14))
        photo_area = tk.Frame(panel, bg=PANEL_TINT, width=700, height=430,
                              highlightbackground=EDGE, highlightthickness=1)
        photo_area.pack(fill='both', expand=True)
        photo_area.pack_propagate(False)
        self._room_photo(photo_area, row.get('image_path'), 680, 410)
        ttk.Button(panel, text='Đóng', command=window.destroy).pack(anchor='e', pady=(12, 0))
        center_dialog(window, 760, 560)

    def _manage_type_amenities(self):
        selected = self._chosen()
        room_type = ({'id': selected['type_id'], 'name': selected['type']}
                     if 'type_id' in selected else selected)
        window = tk.Toplevel(self.winfo_toplevel())
        window.title(f"Tiện nghi · {room_type['name']}")
        window.transient(self.winfo_toplevel())
        window.configure(bg=BACKGROUND)
        panel = tk.Frame(window, bg=WHITE, padx=18, pady=18, highlightbackground=EDGE, highlightthickness=1)
        panel.pack(fill='both', expand=True, padx=14, pady=14)
        text(panel, f"Tiện nghi loại phòng: {room_type['name']}", 18, NAVY,
             WHITE, 'bold').pack(anchor='w')
        text(panel, 'Đánh dấu tiện nghi áp dụng cho tất cả phòng thuộc loại này.',
             10, MUTED, WHITE).pack(anchor='w', pady=(5, 12))
        assignment = tk.Frame(panel, bg=PANEL_TINT, padx=12, pady=12,
                              highlightbackground=EDGE, highlightthickness=1)
        assignment.pack(fill='x')
        checks = tk.Frame(assignment, bg=PANEL_TINT)
        checks.pack(fill='x')
        management = tk.Frame(panel, bg=WHITE)
        management.pack(fill='both', expand=True, pady=(15, 0))
        tree = ttk.Treeview(management, columns=('name', 'description'), show='headings', height=10)
        tree.heading('name', text='Tiện nghi')
        tree.heading('description', text='Mô tả')
        tree.column('name', width=220)
        tree.column('description', width=450)
        tree.pack(fill='both', expand=True)
        status = tk.Label(panel, text='', bg=WHITE, fg=SUCCESS, anchor='w')
        status.pack(fill='x', pady=(8, 0))
        variables = {}
        records = {}

        def reload_rows():
            data = self.c.room_type_amenities(room_type['id'])
            for child in checks.winfo_children():
                child.destroy()
            variables.clear()
            records.clear()
            tree.delete(*tree.get_children())
            for index, item in enumerate(data):
                records[item['id']] = item
                var = tk.BooleanVar(value=item['selected'])
                variables[item['id']] = var
                ttk.Checkbutton(checks, text=item['name'], variable=var).grid(
                    row=index // 3, column=index % 3, sticky='w', padx=8, pady=4)
                tree.insert('', 'end', iid=str(item['id']),
                            values=(item['name'], item['description']))
            for col in range(3):
                checks.grid_columnconfigure(col, weight=1)

        def save_assignment():
            self.c.set_room_type_amenities(room_type['id'],
                [key for key, variable in variables.items() if variable.get()])
            status.configure(text='Đã lưu danh sách tiện nghi cho loại phòng.', fg=SUCCESS)

        def save_amenity(edit=False):
            chosen = tree.selection()
            row = records.get(int(chosen[0])) if chosen and edit else {}
            values = form_dialog(window, 'Sửa tiện nghi' if edit else 'Thêm tiện nghi', [
                ('name', 'Tên tiện nghi', row.get('name', '')),
                ('description', 'Mô tả', row.get('description', '')),
            ])
            if values is None:
                return
            self.c.save_amenity(values['name'], values['description'], row.get('id'))
            reload_rows()
            status.configure(text='Đã lưu tiện nghi. Hãy đánh dấu và bấm Lưu gán tiện nghi nếu cần.',
                             fg=SUCCESS)

        def delete_amenity():
            chosen = tree.selection()
            if not chosen:
                status.configure(text='Chọn tiện nghi cần xóa.', fg=DANGER)
                return
            item_id = int(chosen[0])
            if messagebox.askyesno('Xóa tiện nghi', 'Xóa tiện nghi này khỏi danh mục và các loại phòng?',
                                   parent=window):
                self.c.delete_amenity(item_id)
                reload_rows()
                status.configure(text='Đã xóa tiện nghi.', fg=SUCCESS)

        buttons = ttk.Frame(panel)
        buttons.pack(fill='x', pady=(12, 0))
        ttk.Button(buttons, text='Thêm tiện nghi', command=lambda: save_amenity(False),
                   style='Accent.TButton').pack(side='left', padx=(0, 7))
        ttk.Button(buttons, text='Sửa tiện nghi', command=lambda: save_amenity(True)).pack(side='left', padx=7)
        ttk.Button(buttons, text='Xóa tiện nghi', command=delete_amenity,
                   style='Danger.TButton').pack(side='left', padx=7)
        ttk.Button(buttons, text='Lưu gán tiện nghi', command=save_assignment,
                   style='Accent.TButton').pack(side='right', padx=(7, 0))
        ttk.Button(buttons, text='Đóng', command=window.destroy).pack(side='right')
        reload_rows()
        center_dialog(window, 760, 620)

    def _manage_room_rates(self):
        selected = self._chosen()
        room_type = ({'id': selected['type_id'], 'name': selected['type']}
                     if 'type_id' in selected else selected)
        window = tk.Toplevel(self.winfo_toplevel())
        window.title(f"Bảng giá · {room_type['name']}")
        window.transient(self.winfo_toplevel())
        window.configure(bg=BACKGROUND)
        panel = tk.Frame(window, bg=WHITE, padx=18, pady=18, highlightbackground=EDGE, highlightthickness=1)
        panel.pack(fill='both', expand=True, padx=14, pady=14)
        ttk.Label(panel, text=f"Bảng giá: {room_type['name']}",
                  style='FormTitle.TLabel').pack(anchor='w', pady=(0, 12))
        tree = ttk.Treeview(panel, columns=('kind', 'start', 'end', 'price'), show='headings', height=14)
        for key, title, width in [('kind', 'Loại giá', 150), ('start', 'Từ ngày', 140),
                                  ('end', 'Đến ngày', 140), ('price', 'Giá / đêm (VND)', 180)]:
            tree.heading(key, text=title)
            tree.column(key, width=width)
        tree.pack(fill='both', expand=True)
        records = {}
        status = ttk.Label(panel, text='Ngày bắt đầu và kết thúc được tính bao gồm cả hai ngày.')
        status.pack(anchor='w', pady=(8, 0))

        def load():
            records.clear()
            tree.delete(*tree.get_children())
            for item in self.c.room_rates(room_type['id']):
                records[item['id']] = item
                tree.insert('', 'end', iid=str(item['id']), values=(item['rate_kind'],
                    item['start_date'], item['end_date'], item['price']))

        def edit_rate(edit=False):
            selection = tree.selection()
            row = records.get(int(selection[0])) if selection and edit else {}
            values = form_dialog(window, 'Sửa mức giá' if edit else 'Thêm mức giá theo ngày', [
                ('rate_kind', 'Loại giá', row.get('rate_kind', 'weekday'),
                 ['weekday', 'weekend', 'holiday', 'season']),
                ('start_date', 'Từ ngày (YYYY-MM-DD)', row.get('start_date', str(date.today()))),
                ('end_date', 'Đến ngày (YYYY-MM-DD)', row.get('end_date', str(date.today()))),
                ('price', 'Giá mỗi đêm (VND)', row.get('price', '')),
            ])
            if values is None:
                return
            self.c.save_room_rate(room_type['id'], values['start_date'], values['end_date'],
                                  values['price'], values['rate_kind'], row.get('id'))
            load()
            status.configure(text='Đã lưu mức giá. Holiday > season > weekday/weekend > giá cơ bản.')

        def remove_rate():
            selection = tree.selection()
            if not selection:
                status.configure(text='Chọn mức giá cần xóa.')
                return
            self.c.delete_room_rate(int(selection[0]))
            load()

        actions = ttk.Frame(panel)
        actions.pack(fill='x', pady=(10, 0))
        ttk.Button(actions, text='Thêm mức giá', command=lambda: edit_rate(False),
                   style='Accent.TButton').pack(side='left', padx=(0, 7))
        ttk.Button(actions, text='Sửa mức giá', command=lambda: edit_rate(True)).pack(side='left', padx=7)
        ttk.Button(actions, text='Xóa mức giá', command=remove_rate,
                   style='Danger.TButton').pack(side='left', padx=7)
        ttk.Button(actions, text='Đóng', command=window.destroy).pack(side='right')
        load()
        center_dialog(window, 820, 520)
