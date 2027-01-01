"""Sea-glass palette shared across the Windows notebook and history windows."""
from tkinter import ttk


def apply_ocean(root):
    sea='#EBF8FA'
    ink='#153F50'
    edge='#B1D9DF'
    white='#F9FEFF'
    foam='#BCE9ED'
    teal='#12687A'
    root.configure(bg=sea)
    for key,value in {
        '*Toplevel.background':sea,'*Listbox.background':white,'*Listbox.foreground':ink,
        '*Listbox.selectBackground':foam,'*Listbox.selectForeground':ink,
        '*Text.background':white,'*Text.foreground':ink,'*Listbox.relief':'flat',
        '*Listbox.highlightBackground':edge,'*Listbox.highlightColor':teal,
        '*Canvas.highlightThickness':0,'*TCombobox*Listbox.background':white
    }.items():
        root.option_add(key,value)
    style=ttk.Style(root)
    style.theme_use('clam')
    style.configure('.',background=sea,foreground=ink,bordercolor=edge,
                    lightcolor=sea,darkcolor=edge,focuscolor=teal,
                    selectbackground=foam,selectforeground=ink)
    style.configure('TNotebook',background='#D9EFF2',borderwidth=0,tabmargins=(5,6,5,0))
    style.configure('TNotebook.Tab',padding=(10,7),background='#D9EFF2',foreground='#365F6B')
    style.map('TNotebook.Tab',background=[('selected',sea),('active',foam)],
              foreground=[('selected',teal)])
    style.configure('TButton',background='#C8E9F2',padding=(7,4),borderwidth=1,
                    lightcolor='#C8E9F2',darkcolor=edge,foreground='#104658')
    style.map('TButton',background=[('disabled','#DFECEF'),('pressed','#93D5DA'),('active','#ACE2E6')],
              foreground=[('disabled','#627D87')])
    style.configure('Sea.TButton',background=teal,foreground='white',lightcolor=teal,darkcolor=teal)
    style.map('Sea.TButton',background=[('disabled','#D9EFF2'),('pressed','#104658'),('active','#187D8A')])
    for name in ('TEntry','TCombobox'):
        style.configure(name,fieldbackground=white,padding=4,insertcolor=ink,arrowcolor=teal)
        style.map(name,fieldbackground=[('disabled','#DAEDF0'),('readonly',white)],
                  bordercolor=[('focus',teal)],foreground=[('disabled','#486A73')])
    style.configure('TCheckbutton',indicatorbackground=white,indicatorforeground=ink)
    style.map('TCheckbutton',background=[('active','#D9EFF2')],
              indicatorbackground=[('selected','#95DFCF')])
    style.configure('Sea.TLabel',background='#C9F1E8',foreground='#104E4A',padding=(12,6))
    style.configure('Heading.TLabel',foreground=teal,font=('Malgun Gothic',16,'bold'))
