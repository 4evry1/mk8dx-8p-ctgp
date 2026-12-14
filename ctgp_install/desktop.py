"""File chooser for players preparing a local SD ZIP from the installer release."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import Tk, filedialog, messagebox, ttk

from .builder import SD_ZIP_NAME, build_files
from .layout import GAME_VERSION


def main():
    root = Tk()
    root.title('Mario Kart 8 Deluxe · Make SD ZIP')
    root.withdraw()
    try:
        confirmed = messagebox.askyesno(
            'Check your game version',
            f'On your Switch HOME Menu, highlight Mario Kart 8 Deluxe and press +. '
            f'Does it show Ver. {GAME_VERSION}?', parent=root, default='no')
        if not confirmed:
            return
        source = filedialog.askopenfilename(
            parent=root, title='Choose your CTGP Deluxe 1.1.1 ZIP or MSP',
            filetypes=[('CTGP Deluxe archive', '*.zip *.msp'), ('All files', '*')])
        if not source:
            return
        folder = filedialog.askdirectory(parent=root, title='Choose a folder on your computer for the SD ZIP')
        if not folder:
            return
        output = Path(folder) / f'MK8DX-{GAME_VERSION}-SD'
        if output.exists() or output.is_symlink():
            messagebox.showerror('Output folder already exists',
                                 f'Move the existing folder or choose another location.\n\n{output}', parent=root)
            return

        root.deiconify()
        ttk.Label(root, text='Building and verifying your SD ZIP…', padding=16).pack()
        bar = ttk.Progressbar(root, mode='indeterminate')
        bar.pack(fill='x', padx=16, pady=(0, 16))
        bar.start()
        root.protocol('WM_DELETE_WINDOW', lambda: messagebox.showinfo(
            'Build in progress', 'Keep this window open until verification finishes.', parent=root))
        with ThreadPoolExecutor(max_workers=1) as worker:
            job = worker.submit(build_files, Path(source), output, as_zip=True)

            def finish():
                if not job.done():
                    root.after(250, finish)
                    return
                bar.stop()
                error = job.exception()
                if error:
                    messagebox.showerror('Could not build SD ZIP', str(error), parent=root)
                else:
                    messagebox.showinfo(
                        'SD ZIP ready',
                        f'{output / SD_ZIP_NAME}\n\nExtract it on your computer. Follow the README to back up '
                        'existing mods and copy the three folders into the matching locations under atmosphere. '
                        'For DBI, open 1: SD Card.', parent=root)
                root.quit()

            root.after(250, finish)
            root.mainloop()
    finally:
        root.destroy()
