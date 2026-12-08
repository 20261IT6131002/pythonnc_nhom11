"""Tk canvas charts, no additional dependencies. Values come from the report."""
import tkinter as tk
from hotel.views import operations_theme as ops

COLORS=['#285d83','#72aa94','#a5aebd','#bb9563','#7e8cba','#bf7780']
STAFF_COLORS = (ops.ACCENT, '#45a28c', '#7cb1d6', '#b17f35', '#7867a2', '#b75572')


class ReportChart(tk.Canvas):
    def __init__(self,parent,data,width=640):
        staff = ops.is_staff_theme(parent)
        self._colors = STAFF_COLORS if staff else COLORS
        self._ink = ops.NAVY if staff else '#18354e'
        self._muted = ops.MUTED if staff else '#71859a'
        self._axis = ops.EDGE if staff else '#c6d2df'
        self._negative = ops.DANGER if staff else '#bf7780'
        self.data=data
        n=len(data['labels'])
        h=240 if data['kind'] in ('donut','line') else max(160,90+34*n)
        super().__init__(parent,width=width,height=h,bg='white',highlightthickness=1,
                         highlightbackground=ops.EDGE if staff else '#dce4ec')
        self.bind('<Configure>',self.draw)
        self._draw_job=self.after_idle(self._initial_draw)

    def _initial_draw(self):
        self._draw_job=None
        self.draw()

    def destroy(self):
        if self._draw_job is not None:
            self.after_cancel(self._draw_job)
            self._draw_job=None
        super().destroy()

    def draw(self,event=None):
        self.delete('all'); w=max(300,self.winfo_width());h=int(self.cget('height'));d=self.data
        labels=d['labels'];v=d['values']; display=d['display'];unit=d.get('unit','')
        colors = self._colors
        self.create_text(16,14,text=d['title'],anchor='nw',font=('Segoe UI',11,'bold'),fill=self._ink)
        self.create_text(16,39,text=d.get('subtitle',''),anchor='nw',font=('Segoe UI',9),fill=self._muted)
        if not v:return
        if d['kind']=='donut':
            total=sum(v); start=90
            if total:
                for i,x in enumerate(v):
                    if not x:continue
                    extent=-360*x/total
                    if abs(extent)>=359.999:self.create_oval(24,65,170,211,fill=colors[i%len(colors)],outline='')
                    else:self.create_arc(24,65,170,211,start=start,extent=extent,fill=colors[i%len(colors)],outline='')
                    start+=extent
                self.create_oval(55,96,139,180,fill='white',outline='')
            self.create_text(97,132,text=f'{total:,.0f}',font=('Segoe UI',19,'bold'),fill=self._ink)
            self.create_text(97,154,text=unit,font=('Segoe UI',9),fill=self._muted)
            for i,(name,x) in enumerate(zip(labels,display)):
                y=90+i*35;self.create_rectangle(190,y-6,202,y+6,fill=colors[i%len(colors)],outline='')
                self.create_text(211,y,text=f'{name}: {x}',anchor='w',font=('Segoe UI',10),fill=self._ink)
        elif d['kind']=='line':
            left=52;right=w-24;top=78;bottom=h-45;lo=min(0,min(v));hi=max(0,max(v));span=hi-lo or 1
            def yy(x):return bottom-(x-lo)/span*(bottom-top)
            self.create_line(left,yy(0),right,yy(0),fill=self._axis)
            coords=[]
            for i,x in enumerate(v):
                xx=left+(right-left)*i/max(1,len(v)-1);y=yy(x);coords.extend((xx,y))
                if i%max(1,(len(v)+5)//6)==0 or i==len(v)-1:self.create_text(xx,bottom+17,text=labels[i],font=('Segoe UI',8),fill=self._muted)
                dot=self.create_oval(xx-4,y-4,xx+4,y+4,fill=colors[0],outline='')
                self.tag_bind(dot,'<Enter>',lambda e,t=f'{labels[i]}: {display[i]}':self._tip(t))
                self.tag_bind(dot,'<Leave>',lambda e:self.delete('tip'))
            if len(coords)>2:
                line=self.create_line(*coords,fill=colors[0],width=2);self.tag_lower(line)
            self.create_text(left,top-12,text=f'{hi:,.0f} {unit}',anchor='w',font=('Segoe UI',8),fill=self._muted)
        else:
            left=min(155,w*.31);right=w-116;lo=min(0,min(v));hi=max(0,max(v));span=hi-lo or 1
            def xx(x):return left+(x-lo)/span*max(20,right-left)
            zero=xx(0);self.create_line(zero,64,zero,h-16,fill='#b6c4d0')
            for i,(name,x,value) in enumerate(zip(labels,v,display)):
                y=76+34*i
                self.create_text(14,y,text=name if len(name)<=20 else name[:19]+'…',anchor='w',font=('Segoe UI',9),fill=self._ink)
                if x:self.create_rectangle(min(zero,xx(x)),y-8,max(zero,xx(x)),y+8,fill=self._negative if x<0 else colors[i%len(colors)],outline='')
                else:self.create_oval(zero-2,y-2,zero+2,y+2,fill='#9aaebf',outline='')
                self.create_text(w-10,y,text=value+(' '+unit if unit and unit!='đ' else ''),anchor='e',font=('Segoe UI',9,'bold'),fill=self._ink)

    def _tip(self,text):
        self.delete('tip');self.create_text(16,57,text=text,anchor='nw',font=('Segoe UI',9,'bold'),fill=self._ink,tags='tip')
