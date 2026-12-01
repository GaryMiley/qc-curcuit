"""A shared palette for the desktop controls and result views."""

from tkinter import font, ttk

from .artwork import (ACCENT, BORDER, GATE_BORDER, GATE_FILL, INK, MUTED, PALETTE, PAPER, SELECTION,
                      SELECTION_FILL, SURFACE, WIRE, Symbols)


def _rounded_controls(root, style):
    images = root.control_images = Symbols(root)
    neutral = ((PALETTE, BORDER), (GATE_FILL, GATE_BORDER), (SURFACE, BORDER))
    choice = ((PAPER, BORDER), (PALETTE, WIRE), (PAPER, BORDER))
    variants = (
        ('Button', 'TButton', SURFACE, neutral),
        ('PaletteButton', 'Panel.TButton', PALETTE, neutral),
        ('Primary', 'Primary.TButton', SURFACE,
         ((ACCENT, ACCENT), ('#c7dcff', '#c7dcff'), (PAPER, BORDER))),
        ('PanelPrimary', 'PanelPrimary.TButton', PALETTE,
         ((ACCENT, ACCENT), ('#c7dcff', '#c7dcff'), (PAPER, BORDER))),
        ('Choice', 'Choice.TRadiobutton', SURFACE, choice),
        ('Toggle', 'Choice.TCheckbutton', PALETTE, choice),
        ('ResultTab', 'TNotebook.Tab', SURFACE,
         ((SURFACE, SURFACE), (PALETTE, BORDER), (SURFACE, SURFACE))),
    )
    for name, control, background, colors in variants:
        def image(fill, border):
            return images.image(24, 24, 8, fill, border, background=background)

        normal, hover, disabled = (image(fill, border) for fill, border in colors)
        selected = image(SELECTION_FILL, SELECTION)
        focused = image(colors[0][0], ACCENT)
        style.element_create(f'Round{name}', 'image', normal, ('disabled', disabled),
                             ('selected', selected), ('focus', focused), ('active', hover),
                             border=9, padding=0)
        if name == 'ResultTab':
            layout = style.layout('TNotebook.Tab')
            style.layout('TNotebook.Tab', [(f'Round{name}', layout[0][1])])
        else:
            style.layout(control, [(f'Round{name}', {
                'sticky': 'nswe', 'children': [('Button.padding', {
                    'sticky': 'nswe', 'children': [('Button.label', {'sticky': 'nswe'})]})]})])


def configure(root):
    root.configure(background=SURFACE)
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', background=SURFACE, foreground=INK, font='TkDefaultFont',
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                    selectbackground=GATE_FILL, selectforeground=INK, fieldbackground=PAPER,
                    insertcolor=INK, arrowcolor=MUTED)
    style.configure('TLabel', foreground=MUTED)
    style.configure('Palette.TFrame', background=PALETTE)
    style.configure('Palette.TLabel', background=PALETTE, foreground=INK)
    style.configure('PanelTitle.TLabel', background=PALETTE, foreground=INK)
    style.configure('Palette.Horizontal.TScale', background=WIRE, troughcolor=PAPER)
    style.map('Palette.Horizontal.TScale', background=[('active', ACCENT)])
    style.configure('TCheckbutton', indicatorbackground=PAPER, indicatorforeground=ACCENT)
    style.configure('Palette.TCheckbutton', background=PALETTE)
    default_font = font.nametofont('TkDefaultFont', root=root)
    selection_font = default_font.actual()
    action_font = (selection_font['family'], max(12, abs(selection_font['size']) + 2), 'bold')
    style.configure('PanelTitle.TLabel', font=(selection_font['family'], 11, 'bold'))
    style.configure('WorkbenchTitle.TLabel', foreground=INK, font=(selection_font['family'], 16, 'bold'))
    _rounded_controls(root, style)
    style.configure('TButton', background=SURFACE, padding=(11, 5))
    style.configure('Panel.TButton', background=PALETTE)
    style.configure('Compact.Panel.TButton', padding=(6, 4), width=0)
    style.configure('Compact.TButton', padding=(6, 4), width=0)
    style.map('TButton', foreground=[('disabled', WIRE)])
    for primary, background in (('Primary.TButton', SURFACE), ('PanelPrimary.TButton', PALETTE)):
        style.configure(primary, background=background, foreground=SURFACE, font=action_font, padding=(14, 6))
        style.map(primary, foreground=[('disabled', MUTED), ('active', SURFACE)])
    style.configure('TNotebook', background=SURFACE, borderwidth=0, tabmargins=(0, 0, 0, 4))
    style.configure('TNotebook.Tab', padding=(11, 6), foreground=MUTED)
    style.map('TNotebook.Tab', foreground=[('selected', SELECTION), ('active', INK)])
    style.configure('Result.TFrame', background=PAPER)
    style.configure('Result.TLabel', background=PAPER)
    style.configure('Treeview', background=PAPER, fieldbackground=PAPER, rowheight=24)
    style.configure('Treeview.Heading', background=PALETTE, foreground=INK)
    style.map('Treeview.Heading', background=[('active', GATE_FILL)])
    style.configure('Choice.TRadiobutton', background=PAPER, foreground=INK, padding=(8, 4),
                    anchor='center')
    style.map('Choice.TRadiobutton', foreground=[('selected', SELECTION)])
    style.configure('Choice.TCheckbutton', background=PALETTE, foreground=INK, padding=(10, 5), anchor='center')
    style.map('Choice.TCheckbutton', foreground=[('selected', SELECTION)])
    style.configure('TScrollbar', background=BORDER, troughcolor=SURFACE, arrowsize=12)
    style.map('TScrollbar', background=[('active', WIRE)])
