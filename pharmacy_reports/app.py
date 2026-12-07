"""Apex Pharmacy Reports - simple desktop window (offline).
Pick the folders, press Generate. Runs pharmacy_reports.py on this computer only."""
import os, sys, json, subprocess, threading, queue
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'gui_state.json')
NAVY = '#1F3864'


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Apex Hospital - Monthly Pharmacy Reports')
        self.geometry('860x640')
        self.minsize(760, 560)
        self.q = queue.Queue()
        self.proc = None
        st = {}
        try:
            st = json.load(open(STATE, encoding='utf-8'))
        except Exception:
            pass
        self.v = {k: tk.StringVar(value=st.get(k, '')) for k in ('sales', 'grn', 'nm', 'nmp', 'out', 'months')}
        if not self.v['out'].get():
            self.v['out'].set(os.path.join(HERE, 'output'))
        hdr = tk.Frame(self, bg=NAVY)
        hdr.pack(fill='x')
        tk.Label(hdr, text='Monthly Pharmacy Reports', bg=NAVY, fg='white', font=('Segoe UI', 16, 'bold')).pack(anchor='w', padx=16, pady=(10, 0))
        tk.Label(hdr, text='Runs fully offline - your data never leaves this computer.', bg=NAVY, fg='#D9E2F3', font=('Segoe UI', 9)).pack(anchor='w', padx=16, pady=(0, 10))
        body = ttk.Frame(self, padding=14)
        body.pack(fill='x')
        body.columnconfigure(1, weight=1)
        rows = [('sales', '1. Sales files', 'Folder with the pharmacy sales files (sub-folders are fine)', 'folder', True),
                ('grn', '2. GRN file', 'The GRN Excel file, or the folder that holds it', 'both', True),
                ('nm', '3. Non-moving lists (this month)', 'Folder with this month\'s non-moving lists', 'folder', True),
                ('nmp', '4. Previous non-moving lists', 'Optional - last month\'s lists, to flag items still non-moving', 'folder', False),
                ('out', '5. Save reports to', 'Folder where the Excel reports will be written', 'folder', True)]
        for i, (k, lab, hint, mode, req) in enumerate(rows):
            ttk.Label(body, text=lab, font=('Segoe UI', 10, 'bold')).grid(row=2 * i, column=0, columnspan=3, sticky='w', pady=(8, 0))
            ttk.Entry(body, textvariable=self.v[k]).grid(row=2 * i + 1, column=0, columnspan=2, sticky='ew', padx=(0, 6))
            bf = ttk.Frame(body)
            bf.grid(row=2 * i + 1, column=2)
            ttk.Button(bf, text='Folder...', command=lambda k=k: self.pick(k, 'folder')).pack(side='left')
            if mode == 'both':
                ttk.Button(bf, text='File...', command=lambda k=k: self.pick(k, 'file')).pack(side='left', padx=(4, 0))
            if k == 'nmp':
                ttk.Button(bf, text='Clear', command=lambda: self.v['nmp'].set('')).pack(side='left', padx=(4, 0))
            ttk.Label(body, text=hint, foreground='#595959', font=('Segoe UI', 8)).grid(row=2 * i + 1, column=3, sticky='w', padx=(8, 0))
        r = 2 * len(rows)
        ttk.Label(body, text='6. Months (optional)', font=('Segoe UI', 10, 'bold')).grid(row=r, column=0, columnspan=3, sticky='w', pady=(8, 0))
        ttk.Entry(body, textvariable=self.v['months'], width=40).grid(row=r + 1, column=0, sticky='w')
        ttk.Label(body, text='Leave blank to use every month in the sales files. Or type e.g.  2026-10   or   2026-08 2026-09 2026-10',
                  foreground='#595959', font=('Segoe UI', 8)).grid(row=r + 1, column=1, columnspan=3, sticky='w', padx=(8, 0))
        bar = ttk.Frame(self, padding=(14, 4))
        bar.pack(fill='x')
        self.btn = tk.Button(bar, text='Generate Reports', bg=NAVY, fg='white', font=('Segoe UI', 11, 'bold'), padx=18, pady=6, command=self.run)
        self.btn.pack(side='left')
        self.open_btn = ttk.Button(bar, text='Open output folder', command=self.open_out)
        self.open_btn.pack(side='left', padx=10)
        self.status = ttk.Label(bar, text='Ready', foreground='#595959')
        self.status.pack(side='left', padx=10)
        self.pb = ttk.Progressbar(self, mode='indeterminate')
        self.pb.pack(fill='x', padx=14)
        self.log = tk.Text(self, height=12, font=('Consolas', 9), bg='#F7F7F7', wrap='none')
        self.log.pack(fill='both', expand=True, padx=14, pady=10)
        self.log.insert('end', 'Step through 1-5, then press Generate Reports.\nThe first run on large files can take a few minutes.\n')
        self.after(150, self.poll)

    def pick(self, k, mode):
        start = self.v[k].get() or HERE
        start = start if os.path.isdir(start) else os.path.dirname(start) or HERE
        if mode == 'file':
            p = filedialog.askopenfilename(initialdir=start, filetypes=[('Excel', '*.xlsx *.xls *.xlsb'), ('All', '*.*')])
        else:
            p = filedialog.askdirectory(initialdir=start)
        if p:
            self.v[k].set(os.path.normpath(p))

    def open_out(self):
        p = self.v['out'].get()
        if not os.path.isdir(p):
            messagebox.showinfo('Output folder', 'The output folder does not exist yet.')
            return
        try:
            if sys.platform.startswith('win'):
                os.startfile(p)
            elif sys.platform == 'darwin':
                subprocess.Popen(['open', p])
            else:
                subprocess.Popen(['xdg-open', p])
        except Exception as e:
            messagebox.showerror('Open folder', str(e))

    def run(self):
        g = {k: self.v[k].get().strip() for k in self.v}
        miss = [n for k, n in (('sales', 'Sales files'), ('grn', 'GRN file'), ('nm', 'Non-moving lists'), ('out', 'Output folder')) if not g[k]]
        if miss:
            messagebox.showwarning('Missing', 'Please choose: ' + ', '.join(miss))
            return
        for k, n in (('sales', 'Sales files'), ('grn', 'GRN file'), ('nm', 'Non-moving lists')):
            if not os.path.exists(g[k]):
                messagebox.showwarning('Not found', f'{n} path does not exist:\n{g[k]}')
                return
        if g['nmp'] and not os.path.exists(g['nmp']):
            messagebox.showwarning('Not found', f'Previous non-moving path does not exist:\n{g["nmp"]}')
            return
        try:
            json.dump(g, open(STATE, 'w', encoding='utf-8'))
        except Exception:
            pass
        cmd = [sys.executable, '-u', os.path.join(HERE, 'pharmacy_reports.py'), '--output', g['out'],
               '--sales', g['sales'], '--grn', g['grn'], '--nm', g['nm']]
        if g['nmp']:
            cmd += ['--nm-prev', g['nmp']]
        if g['months']:
            cmd += ['--months'] + g['months'].replace(',', ' ').split()
        self.log.delete('1.0', 'end')
        self.btn.config(state='disabled')
        self.pb.start(12)
        self.status.config(text='Working...')
        threading.Thread(target=self.worker, args=(cmd,), daemon=True).start()

    def worker(self, cmd):
        flags = 0x08000000 if sys.platform.startswith('win') else 0  # no console window
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                                         errors='replace', cwd=HERE, creationflags=flags)
            for line in self.proc.stdout:
                self.q.put(('line', line))
            rc = self.proc.wait()
        except Exception as e:
            self.q.put(('line', f'Could not start: {e}\n'))
            rc = 1
        self.q.put(('done', rc))

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == 'line':
                    self.log.insert('end', val)
                    self.log.see('end')
                else:
                    self.pb.stop()
                    self.btn.config(state='normal')
                    txt = self.log.get('1.0', 'end')
                    ok = val == 0 and 'FAILED' not in txt
                    self.status.config(text='Finished' if ok else 'Finished with problems - see log', foreground='#2E7D32' if ok else '#C00000')
                    if ok:
                        if messagebox.askyesno('Done', 'Reports are ready. Open the output folder?'):
                            self.open_out()
                    else:
                        messagebox.showwarning('Check the log', 'Something did not complete. See the log window and the Data_Check file in the output folder.')
        except queue.Empty:
            pass
        self.after(150, self.poll)


if __name__ == '__main__':
    App().mainloop()
