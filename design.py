"""Compact responsive desktop layout and visual themes."""
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

PALETTES={
    'Light':dict(bg='#EDF2F8',panel='#FFFFFF',text='#172B45',muted='#52647B',accent='#1769C2',hover='#0D55A2',select='#1769C2',border='#CDD8E5',stripe='#F1F5FA'),
    'Dark':dict(bg='#111B2A',panel='#1B293B',text='#E8F1FF',muted='#A7B9CF',accent='#1769C2',hover='#267DD7',select='#1769C2',border='#40536B',stripe='#24354A')
}

def theme(root,name='Light'):
    p=PALETTES.get(name,PALETTES['Light']);s=ttk.Style(root);s.theme_use('clam')
    root.configure(background=p['bg'])
    for key in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont'):
        try:tkfont.nametofont(key).configure(size=10)
        except tk.TclError:pass
    s.configure('.',background=p['bg'],foreground=p['text'],font='TkDefaultFont',bordercolor=p['border'],lightcolor=p['border'],darkcolor=p['border'],focuscolor=p['accent'])
    s.configure('TFrame',background=p['bg'])
    s.configure('TLabel',background=p['bg'],foreground=p['text'])
    s.configure('Title.TLabel',font=('TkDefaultFont',19,'bold'),foreground=p['text'])
    s.configure('Muted.TLabel',foreground=p['muted'])
    s.configure('TLabelframe',background=p['bg'],bordercolor=p['border'],relief='solid')
    s.configure('TLabelframe.Label',font=('TkDefaultFont',10,'bold'),foreground=p['accent'])
    s.configure('TButton',background=p['panel'],padding=(7,4),foreground=p['text'])
    s.map('TButton',background=[('active',p['stripe']),('pressed',p['border'])],foreground=[('disabled',p['muted'])])
    s.configure('Accent.TButton',background=p['accent'],foreground='white',padding=(12,6),font=('TkDefaultFont',10,'bold'))
    s.map('Accent.TButton',background=[('disabled',p['border']),('active',p['hover']),('pressed',p['hover'])],foreground=[('disabled',p['muted']),('!disabled','white')])
    s.configure('TEntry',fieldbackground=p['panel'],foreground=p['text'],insertcolor=p['text'],padding=3)
    s.configure('TCombobox',fieldbackground=p['panel'],foreground=p['text'],arrowcolor=p['text'],padding=3)
    s.map('TCombobox',fieldbackground=[('readonly',p['panel'])],selectbackground=[('readonly',p['panel'])],selectforeground=[('readonly',p['text'])])
    root.option_add('*TCombobox*Listbox.background',p['panel']);root.option_add('*TCombobox*Listbox.foreground',p['text']);root.option_add('*TCombobox*Listbox.selectBackground',p['select']);root.option_add('*TCombobox*Listbox.selectForeground','white')
    s.configure('Treeview',background=p['panel'],fieldbackground=p['panel'],foreground=p['text'],rowheight=26)
    s.configure('Treeview.Heading',background=p['stripe'],foreground=p['text'],font=('TkDefaultFont',10,'bold'),padding=5)
    s.map('Treeview',background=[('selected',p['select'])],foreground=[('selected','white')])
    s.configure('TNotebook',background=p['bg'],borderwidth=0)
    s.configure('TNotebook.Tab',background=p['stripe'],padding=(12,7),foreground=p['muted'])
    s.map('TNotebook.Tab',background=[('selected',p['panel']),('active',p['border'])],foreground=[('selected',p['text'])])
    s.configure('Horizontal.TProgressbar',background=p['accent'],troughcolor=p['border'])
    return p

class ScrollPage(ttk.Frame):
    """Keep all controls reachable even when screen height or width is limited."""
    def __init__(self,parent):
        super().__init__(parent)
        self.canvas=tk.Canvas(self,highlightthickness=0,background=PALETTES['Light']['bg'])
        self.v=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        self.h=ttk.Scrollbar(self,orient='horizontal',command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.v.set,xscrollcommand=self.h.set)
        self.canvas.grid(row=0,column=0,sticky='nsew');self.v.grid(row=0,column=1,sticky='ns');self.h.grid(row=1,column=0,sticky='ew')
        self.rowconfigure(0,weight=1);self.columnconfigure(0,weight=1)
        self.body=ttk.Frame(self.canvas,padding=8)
        self.window=self.canvas.create_window((0,0),window=self.body,anchor='nw')
        self.body.bind('<Configure>',self.reflow);self.canvas.bind('<Configure>',self.reflow)
        self.canvas.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
        self.canvas.bind('<Button-4>',lambda e:self.canvas.yview_scroll(-1,'units'))
        self.canvas.bind('<Button-5>',lambda e:self.canvas.yview_scroll(1,'units'))
    def reflow(self,event=None):
        width=max(self.canvas.winfo_width(),self.body.winfo_reqwidth())
        if int(float(self.canvas.itemcget(self.window,'width') or 0))!=width:self.canvas.itemconfigure(self.window,width=width)
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

def toolbar(parent,actions,columns=4):
    for i,(label,cmd) in enumerate(actions):
        ttk.Button(parent,text=label,command=cmd,style='Accent.TButton' if i==0 else 'TButton').grid(row=i//columns,column=i%columns,padx=2,pady=2,sticky='ew')
    for i in range(columns):parent.columnconfigure(i,weight=1)
