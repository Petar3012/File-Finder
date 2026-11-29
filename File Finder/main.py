import os
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import date
from decimal import Decimal, InvalidOperation
from search import Criteria, search

BG, BLUE = '#c0c0c0', '#000080'

class Finder(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('File Finder')
        self.geometry('1000x650')
        self.minsize(720, 490)
        self.configure(bg=BG)
        self.option_add('*Font', ('Tahoma', 10))
        self.option_add('*Background', BG)
        self.option_add('*Entry.background', 'white')
        self.option_add('*Button.relief', 'raised')
        self.option_add('*Button.borderWidth', 2)
        self.f = {k: tk.StringVar() for k in ('name','ext','folder','min','max','after','before')}
        self.exact = tk.BooleanVar()
        self.status = tk.StringVar(value='Ready. Enter search criteria.')
        self.count = tk.StringVar(value='0 matches')
        self.events = queue.Queue(maxsize=4096)
        self.worker = None
        self.cancel = threading.Event()
        self.rows = {}
        self.reverse = {}
        self.make_ui()
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(40, self.poll)

    def field(self, parent, label, key, row, col):
        tk.Label(parent,text=label).grid(row=row,column=col,sticky='w',padx=5,pady=3)
        e=tk.Entry(parent,textvariable=self.f[key],bd=2,relief='sunken')
        e.grid(row=row,column=col+1,sticky='ew',padx=5,pady=3)
        return e

    def make_ui(self):
        tk.Label(self,text=' [ FIND ]  FILE FINDER',font=('Courier New',16,'bold'),
                 bg=BLUE,fg='white',anchor='w',relief='raised',bd=2,pady=5).pack(fill='x',padx=8,pady=8)
        tk.Label(self,text='Windows file search utility  |  Python / Tkinter',anchor='w').pack(fill='x',padx=10)
        a=tk.LabelFrame(self,text=' Search criteria ',padx=5,pady=5,bd=2,relief='groove')
        a.pack(fill='x',padx=8,pady=5)
        a.columnconfigure(1,weight=3); a.columnconfigure(3,weight=1)
        entry=self.field(a,'File name:','name',0,0)
        self.field(a,'Extension:','ext',0,2)
        tk.Label(a,text='Example: player  /  png or .png  |  Capitalization is ignored.',fg='#444444').grid(row=1,column=0,columnspan=4,sticky='w')
        tk.Checkbutton(a,text='Exact name (otherwise partial match)',variable=self.exact).grid(row=2,column=0,columnspan=4,sticky='w')
        b=tk.LabelFrame(self,text=' Optional information ',padx=5,pady=5,bd=2,relief='groove')
        b.pack(fill='x',padx=8,pady=4)
        b.columnconfigure(1,weight=1); b.columnconfigure(3,weight=1)
        tk.Label(b,text='Folder / drive:').grid(row=0,column=0,sticky='w',padx=5)
        tk.Entry(b,textvariable=self.f['folder'],relief='sunken',bd=2).grid(row=0,column=1,columnspan=3,sticky='ew',padx=5)
        tk.Button(b,text='Browse...',command=self.browse).grid(row=0,column=4,padx=5)
        tk.Label(b,text='Leave folder blank to search all local drives and USB drives.',fg='#444444').grid(row=1,column=0,columnspan=5,sticky='w')
        self.field(b,'Min size (MB):','min',2,0); self.field(b,'Max size (MB):','max',2,2)
        self.field(b,'Modified from:','after',3,0); self.field(b,'Modified until:','before',3,2)
        tk.Label(b,text='Dates: YYYY-MM-DD. Leave unknown fields blank.',fg='#444444').grid(row=4,column=0,columnspan=5,sticky='w')
        c=tk.Frame(self); c.pack(fill='x',padx=8,pady=5)
        self.go=tk.Button(c,text=' SEARCH ',width=13,command=self.start,font=('Tahoma',10,'bold')); self.go.pack(side='left')
        self.stopbtn=tk.Button(c,text='Stop',width=10,state='disabled',command=self.stop); self.stopbtn.pack(side='left',padx=5)
        self.clearbtn=tk.Button(c,text='Clear',width=10,command=self.clear); self.clearbtn.pack(side='left')
        tk.Label(c,textvariable=self.count,relief='sunken',bd=2,padx=8,font=('Courier New',10)).pack(side='right')
        r=tk.LabelFrame(self,text=' Search results ',padx=4,pady=4,bd=2,relief='groove')
        r.pack(fill='both',expand=True,padx=8,pady=3)
        r.columnconfigure(0,weight=1); r.rowconfigure(0,weight=1)
        style=ttk.Style(self); style.theme_use('clam')
        style.configure('Treeview',background='white',fieldbackground='white',foreground='black',rowheight=23,relief='sunken',borderwidth=2)
        style.configure('Treeview.Heading',background=BG,foreground='black',relief='raised',font=('Tahoma',10,'bold'))
        style.map('Treeview',background=[('selected',BLUE)],foreground=[('selected','white')])
        self.tree=ttk.Treeview(r,columns=('name','size','date','path'),show='headings',selectmode='browse')
        for k,title,w in [('name','File name',200),('size','Size',95),('date','Modified',110),('path','Full path',520)]:
            self.tree.heading(k,text=title,command=lambda k=k:self.sort(k))
            self.tree.column(k,width=w,minwidth=70,stretch=(k=='path'))
        self.tree.grid(row=0,column=0,sticky='nsew')
        sy=ttk.Scrollbar(r,orient='vertical',command=self.tree.yview); sy.grid(row=0,column=1,sticky='ns')
        sx=ttk.Scrollbar(r,orient='horizontal',command=self.tree.xview); sx.grid(row=1,column=0,sticky='ew')
        self.tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        self.tree.bind('<Double-1>',self.double_click)
        self.tree.bind('<Return>',lambda e:self.open_folder())
        d=tk.Frame(self); d.pack(fill='x',padx=8,pady=5)
        tk.Button(d,text='Open containing folder',command=self.open_folder).pack(side='left')
        tk.Button(d,text='Copy path',command=self.copy).pack(side='left',padx=5)
        tk.Label(d,text='Double-click a result to open Explorer.',fg='#444444').pack(side='right')
        tk.Label(self,textvariable=self.status,anchor='w',relief='sunken',bd=2,padx=5).pack(fill='x',padx=8,pady=(0,8))
        entry.focus_set(); entry.bind('<Return>',lambda e:self.start())

    def browse(self):
        path=filedialog.askdirectory(parent=self)
        if path: self.f['folder'].set(os.path.normpath(path))

    def args(self):
        f={k:v.get().strip() for k,v in self.f.items()}
        ext=f['ext'].removeprefix('*.').lstrip('.')
        name=f['name']
        if any(c in ext for c in '\\/:*?"<>|.'): raise ValueError('Enter one extension, e.g. png.')
        if any(c in name for c in '\\/:*?"<>|'): raise ValueError('Enter a filename, not a path or wildcard.')
        if ext and name.casefold().endswith('.'+ext.casefold()): name=name[:-(len(ext)+1)]
        sizes=[]
        for k in ('min','max'):
            if not f[k]: sizes.append(''); continue
            try:
                n=Decimal(f[k])*1000000
                if not n.is_finite() or n<0 or n>2**64-1: raise ValueError
                sizes.append(str(int(n)))
            except (InvalidOperation,ValueError,OverflowError): raise ValueError('Enter valid non-negative sizes in MB.') from None
        if all(sizes) and int(sizes[0])>int(sizes[1]): raise ValueError('Minimum size exceeds maximum size.')
        for k in ('after','before'):
            if f[k] and date.fromisoformat(f[k]).isoformat()!=f[k]: raise ValueError('Use YYYY-MM-DD for dates.')
        if f['after'] and f['before'] and f['after']>f['before']: raise ValueError('The date range is reversed.')
        if not any((name,ext,*sizes,f['after'],f['before'])): raise ValueError('Enter at least one name, extension, size or date filter.')
        folder=os.path.expandvars(os.path.expanduser(f['folder'].strip('"')))
        if len(folder)==2 and folder[1]==':': folder+='\\'
        if folder and not os.path.isdir(folder): raise ValueError('The selected folder does not exist or is inaccessible.')
        return Criteria(name,ext,folder,self.exact.get(),*(int(x) if x else None for x in sizes),f['after'],f['before'])

    def start(self):
        if self.worker is not None: return
        try: criteria=self.args()
        except ValueError as e: messagebox.showwarning('Check criteria',str(e)); return
        self.reset(); self.cancel.clear()
        self.go.config(state='disabled'); self.clearbtn.config(state='disabled'); self.stopbtn.config(state='normal')
        self.status.set('Starting search...')
        self.worker=threading.Thread(target=self.run_search,args=(criteria,),daemon=True)
        self.worker.start()

    def run_search(self,criteria):
        try:
            summary=search(criteria,self.cancel,lambda kind,value:self.events.put((kind,value)))
            self.events.put(('done',summary))
        except Exception as e:
            self.events.put(('error',str(e)))

    def poll(self):
        for _ in range(250):
            try: kind,v=self.events.get_nowait()
            except queue.Empty: break
            if kind in ('done','error'):
                self.worker=None
                self.go.config(state='normal'); self.clearbtn.config(state='normal'); self.stopbtn.config(state='disabled')
                if kind=='error': self.status.set('Error: '+v)
                else:
                    scanned,matches,skipped=v
                    label='Stopped' if self.cancel.is_set() else 'Finished'
                    self.status.set(f'{label}. Scanned {scanned:,} files; {matches:,} matches; {skipped:,} skipped.')
            elif kind=='result':
                name,size,modified,path=v
                item=self.tree.insert('','end',values=(name,self.format_size(size),modified,path))
                self.rows[item]=v
            elif kind=='status' and not self.cancel.is_set(): self.status.set(v)
        self.count.set(f'{len(self.rows):,} matches')
        self.after(40,self.poll)

    @staticmethod
    def format_size(n):
        if n<1000: return f'{n} B'
        if n<1000000: return f'{n/1000:.1f} KB'
        if n<1000000000: return f'{n/1000000:.2f} MB'
        return f'{n/1000000000:.2f} GB'

    def sort(self,col):
        i=('name','size','date','path').index(col)
        def key(item):
            x=self.rows[item][i]; return x.casefold() if isinstance(x,str) else x
        rev=self.reverse.get(col,False)
        for pos,item in enumerate(sorted(self.rows,key=key,reverse=rev)): self.tree.move(item,'',pos)
        self.reverse[col]=not rev

    def selected(self):
        s=self.tree.selection()
        if s: return self.rows[s[0]][3]
        messagebox.showinfo('Select a file','Select a result first.')

    def double_click(self,e):
        item=self.tree.identify_row(e.y)
        if item: self.tree.selection_set(item); self.open_folder()

    def open_folder(self):
        p=self.selected()
        if p:
            try:
                if os.name=='nt': os.startfile(os.path.dirname(p))
                elif __import__('sys').platform=='darwin': subprocess.Popen(['open',os.path.dirname(p)])
                else: subprocess.Popen(['xdg-open',os.path.dirname(p)])
            except OSError as e: messagebox.showerror('Cannot open folder',str(e))

    def copy(self):
        p=self.selected()
        if p: self.clipboard_clear(); self.clipboard_append(p)

    def stop(self):
        if self.worker is not None:
            self.cancel.set(); self.status.set('Stopping...'); self.stopbtn.config(state='disabled')

    def reset(self):
        for item in self.tree.get_children(): self.tree.delete(item)
        self.rows.clear(); self.reverse.clear(); self.count.set('0 matches')

    def clear(self):
        if self.worker is not None: return
        for x in self.f.values(): x.set('')
        self.exact.set(False); self.reset(); self.status.set('Ready. Enter search criteria.')

    def close(self):
        self.cancel.set()
        self.destroy()

if __name__=='__main__':
    Finder().mainloop()
